"""Durable official-site library; development never reads or writes this namespace."""
import base64
from contextlib import contextmanager
import json
import os
from pathlib import Path
import tempfile
import threading
import fcntl

from server.library_promotion import canonical, sha
from server.storage_diagnostics import storage_step

PREFIX = "church-machine/official-library/v1/"
LIMIT = 128 * 1024 * 1024
_runtime_names = {"save-runtime-diagnostics.jsonl"}


class AppStorageClient:
    """SDK-backed storage with GCS generation checks for the mutable head.

    The pinned Replit SDK has no public conditional-write option. Its Blob
    accessor is isolated here; refuse service if that adapter changes rather
    than silently publish an unconditional, last-writer-wins head.
    """
    def __init__(self):
        with storage_step("client-init"):
            bucket_id = os.environ.get("OFFICIAL_LIBRARY_BUCKET_ID", "").strip()
            if not bucket_id:
                raise RuntimeError(
                    "Set OFFICIAL_LIBRARY_BUCKET_ID to the existing official "
                    "App Storage bucket ID before using the saved library")
            from replit.object_storage import Client
            # Never rediscover the bucket or silently select a different one.
            self.client = Client(bucket_id=bucket_id)
            self.blob = getattr(self.client, "_Client__object", None)
            if not callable(self.blob):
                raise RuntimeError("App Storage conditional-write adapter is unavailable")

    def exists(self, name):
        with storage_step("snapshot-exists"):
            return self.client.exists(name)

    def download_as_bytes(self, name):
        with storage_step("snapshot-read"):
            return self.client.download_as_bytes(name)

    def upload_from_bytes(self, name, data):
        with storage_step("snapshot-write"):
            return self.client.upload_from_bytes(name, data)

    def load_head(self):
        from google.api_core.exceptions import NotFound
        with storage_step("bucket-resolution"):
            blob = self.blob(PREFIX + "head.json")
        try:
            with storage_step("head-metadata", missing=(NotFound,)):
                blob.reload(timeout=20)
        except NotFound:
            return None, 0
        generation = int(blob.generation)
        with storage_step("head-read"):
            raw = blob.download_as_bytes(if_generation_match=generation, timeout=20)
        return raw, generation

    def compare_head(self, generation, raw):
        with storage_step("bucket-resolution"):
            blob = self.blob(PREFIX + "head.json")
        with storage_step("head-write"):
            blob.upload_from_string(
                raw, content_type="application/json", if_generation_match=generation,
                timeout=20)


def managed(name):
    parts = Path(name).parts
    if not parts or any(p in (".", "..") or p.startswith(".") for p in parts):
        return False
    if len(parts) == 1:
        return name.endswith((".json", ".lump")) and name not in _runtime_names
    return parts[0] == "design-drafts" and name.endswith(".json")


def capture(root):
    root = Path(root)
    result, size = {}, 0
    for path in root.rglob("*"):
        name = path.relative_to(root).as_posix()
        if not managed(name) or not path.is_file():
            continue
        if path.is_symlink():
            continue  # Packaged legacy aliases are not durable canonical files.
        if any(p.is_symlink() for p in path.parents):
            raise ValueError("Library storage refuses symlink parents")
        raw = path.read_bytes()
        size += len(raw)
        if size > LIMIT:
            raise ValueError("Official library exceeds its configured storage limit")
        result[name] = base64.b64encode(raw).decode()
    return result


def write_files(root, files):
    """Atomic individual replacements; caller serializes the complete operation."""
    root = Path(root)
    for name, raw in files.items():
        if not managed(name):
            raise ValueError("Invalid official-library storage path")
        path = root / name
        if path.is_symlink() or any(p.is_symlink() for p in path.parents):
            raise ValueError("Official library refuses symlink destinations")
        if path.is_file() and path.read_bytes() == raw:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(prefix=".library-", dir=path.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp, path)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)


class DurableLibrary:
    def __init__(self, root, client_factory, coordinator):
        self.root = Path(root)
        self.client_factory, self.coordinator = client_factory, coordinator
        self.revision = None
        self.pending = False
        self.lock = threading.RLock()
        self.client = None

    def read_head(self, client):
        raw, generation = client.load_head()
        self.generation = generation
        if raw is None:
            return None
        head = json.loads(raw)
        revision = head.get("sha256", "")
        if len(revision) != 64 or any(c not in "0123456789abcdef" for c in revision):
            raise ValueError("Official-library head has invalid integrity metadata")
        return revision

    def sync(self, client):
        revision = self.read_head(client)
        if revision == self.revision:
            return
        if revision is None:
            if self.revision:
                raise ValueError("Official-library head disappeared; refusing packaged defaults")
            return
        raw = client.download_as_bytes(PREFIX + "revisions/" + revision + ".json")
        if len(raw) > LIMIT * 2 or sha(raw) != revision:
            raise ValueError("Official-library snapshot failed its integrity check")
        records = json.loads(raw)
        if not isinstance(records, dict) or any(not managed(name) for name in records):
            raise ValueError("Invalid official-library snapshot")
        files = {name: base64.b64decode(value, validate=True) for name, value in records.items()}
        if sum(map(len, files.values())) > LIMIT:
            raise ValueError("Official-library snapshot is too large")
        # Remove only entries tracked by the preceding durable snapshot.
        # Newly packaged files are not silently deleted.
        previous = getattr(self, "_tracked", set())
        write_files(self.root, files)
        for name in previous - set(files):
            (self.root / name).unlink(missing_ok=True)
        self._tracked = set(files)
        self.revision = revision

    def flush(self, client, records):
        raw = canonical(records)
        revision = sha(raw)
        if revision != self.revision:
            # Local serialization plus a storage-generation CAS prevents an
            # overlapping publish from overwriting another VM's saved work.
            current = self.read_head(client)
            if current not in (self.revision, revision):
                raise ValueError("Official library changed elsewhere; local changes need operator reconciliation")
            key = PREFIX + "revisions/" + revision + ".json"
            if not client.exists(key):
                client.upload_from_bytes(key, raw)
            if sha(client.download_as_bytes(key)) != revision:
                raise ValueError("Official-library upload verification failed")
            if current != revision:
                client.compare_head(self.generation, canonical({"sha256": revision}))
            if self.read_head(client) != revision:
                raise ValueError("Official-library commit could not be verified")
            self.revision = revision
            self._tracked = set(records)
        self.pending = False

    @contextmanager
    def transaction(self):
        with self.lock, self.coordinator():
            if self.client is None:
                self.client = self.client_factory()
            client = self.client
            if self.pending:
                self.flush(client, capture(self.root))
            self.sync(client)
            yield client


def local_coordinator():
    """Serialize workers sharing this VM; object generation also guards other VMs."""
    @contextmanager
    def coordinate():
        with open(Path(tempfile.gettempdir()) / "church-official-library.lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield
    return coordinate
