"""Offline Git/byte-evidence tests. Never replay selections or import server.app."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from scripts import check_post_merge_namespace as gate
from server import boot_image
from server.lump_approvals import sign_compiler_record

REPO = Path(__file__).resolve().parents[1]
TEST_KEY = b"offline-post-merge-fixture-only"


def test_hydrated_lfs_evidence():
    raw = b"exact frozen FPGA evidence"
    pointer = (b"version https://git-lfs.github.com/spec/v1\n"
               + b"oid sha256:" + hashlib.sha256(raw).hexdigest().encode()
               + b"\nsize " + str(len(raw)).encode() + b"\n")
    oid = hashlib.sha1(b"blob " + str(len(pointer)).encode() + b"\0" + pointer).hexdigest()
    assert gate.working_blob_matches(raw, pointer, "sha1", oid)
    assert not gate.working_blob_matches(raw + b"x", pointer, "sha1", oid)
    assert not gate.working_blob_matches(b"X" + raw[1:], pointer, "sha1", oid)
    assert not gate.working_blob_matches(pointer, pointer, "sha1", oid)
    assert not gate.working_blob_matches(raw, pointer.replace(b"size ", b"size -"), "sha1", oid)


def test_ordinary_blob_evidence():
    raw = b"ordinary source"
    oid = hashlib.sha1(b"blob 15\0" + raw).hexdigest()
    assert gate.working_blob_matches(raw, raw, "sha1", oid)
    assert not gate.working_blob_matches(raw + b"x", raw, "sha1", oid)


@pytest.mark.parametrize("mutation", [
    None, "absolute", "escape", "cycle", "missing", "untracked",
    "retarget", "regular_replacement", "directory",
])
def test_historical_alias_verification(tmp_path, mutation):
    root = tmp_path
    lumps = root / gate.LUMPS
    lumps.mkdir(parents=True)
    body = lumps / "body.lump"
    body.write_bytes(b"body")
    alias = lumps / "alias.lump"
    middle = lumps / "middle.lump"
    alias.symlink_to(middle.name)
    middle.symlink_to(body.name)
    if mutation == "absolute":
        middle.unlink(); middle.symlink_to(body)
    elif mutation == "escape":
        middle.unlink(); middle.symlink_to("../body.lump")
    elif mutation == "cycle":
        middle.unlink(); middle.symlink_to(alias.name)
    elif mutation == "directory":
        body.unlink(); body.mkdir()
    entries = {}
    for path in lumps.iterdir():
        raw = path.readlink().as_posix().encode() if path.is_symlink() else b"body"
        entries[gate.LUMPS + path.name] = (
            "120000" if path.is_symlink() else "100644", "blob",
            hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest())
    if mutation == "missing":
        body.unlink()
    elif mutation == "untracked":
        entries.pop(gate.LUMPS + body.name)
    elif mutation == "retarget":
        alias.unlink(); alias.symlink_to(body.name)
    elif mutation == "regular_replacement":
        alias.unlink(); alias.write_bytes(b"middle.lump")
    if mutation is None:
        gate.verify_lump_alias(root, gate.LUMPS + alias.name, entries, "sha1")
    else:
        with pytest.raises(ValueError):
            gate.verify_lump_alias(root, gate.LUMPS + alias.name, entries, "sha1")


def test_unchanged_alias_retains_catalog_only_classification(repo):
    body = repo / gate.LUMPS / "historical.lump"
    body.write_bytes(b"historical")
    alias = repo / gate.LUMPS / "alias.lump"
    alias.symlink_to(body.name)
    commit(repo)
    add_catalog(repo)
    commit(repo)
    assert assert_read_only(repo)["ok"]
    # The terminal body remains byte-verified even if Git hides worktree edits.
    git(repo, "update-index", "--assume-unchanged", str(body.relative_to(repo)))
    body.write_bytes(b"tampered")
    result = assert_read_only(repo)
    assert not result["ok"]
    assert "Working evidence differs" in str(result["errors"])


def git(root, *args):
    return subprocess.check_output(
        ["git", "-C", str(root), *args], stderr=subprocess.PIPE).decode().strip()


def write(root, path, value):
    out = root / path
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(value))


def commit(root):
    git(root, "add", ".")
    git(root, "commit", "-qm", "isolated fixture")


def snapshot(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file() and ".git" not in p.parts}


@pytest.fixture
def repo(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "fixture@example.invalid")
    git(root, "config", "user.name", "Offline fixture")
    for name in (gate.STATE, gate.IMAGE, gate.PROVENANCE, gate.RECEIPT, gate.CONFIG):
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / name, target)
    state = json.loads((root / gate.STATE).read_bytes())
    selected = {row["filename"] for row in state["abstractions"] if row.get("filename")}
    for name in selected:
        shutil.copyfile(REPO / gate.LUMPS / name, root / gate.LUMPS / name)
    manifest = json.loads((REPO / gate.MANIFEST).read_bytes())
    write(root, gate.MANIFEST, [row for row in manifest if row.get("filename") in selected])
    approvals = json.loads((REPO / gate.APPROVALS).read_bytes())
    approvals["approvals"] = {key: value for key, value in approvals["approvals"].items()
                              if value.get("filename") in selected}
    # Exercise real authentication with an explicit fixture key, not workspace
    # credentials. Do not weaken the production verification function.
    for row in approvals["approvals"].values():
        if row.get("compiler_record"):
            row["compiler_record"] = sign_compiler_record(row["compiler_record"], signing_key=TEST_KEY)
    write(root, gate.APPROVALS, approvals)
    monkeypatch.setattr(boot_image, "compiler_record_verification_key", lambda _: TEST_KEY)
    write(root, "server/policy.py", "initial policy")
    commit(root)
    return root


def add_catalog(root):
    manifest = json.loads((root / gate.MANIFEST).read_bytes())
    manifest.append({"filename": "ide.Unselected.1.12345678.lump",
                     "token": "12345678", "abstraction": "ide.Unselected"})
    write(root, gate.MANIFEST, manifest)
    (root / gate.LUMPS / "ide.Unselected.1.12345678.lump").write_bytes(b"unselected")
    write(root, gate.LUMPS + "unselected.variants.json", {"fixture": True})
    approvals = json.loads((root / gate.APPROVALS).read_bytes())
    # New entries must not affect any existing selected approval.
    approvals["approvals"]["0" * 64] = {"binary_hash": "0" * 64,
                                       "trust_origin": "untrusted-upload"}
    write(root, gate.APPROVALS, approvals)


def assert_read_only(root):
    before = snapshot(root)
    result = gate.check(root)
    assert snapshot(root) == before
    assert result["readOnly"]
    return result


def test_unrelated_additions_preserve_reviewed_preparation(repo):
    add_catalog(repo)
    commit(repo)
    result = assert_read_only(repo)
    assert result["ok"], result
    assert result["scope"] == "reviewed preparation only; existing image not certified or replaced"


@pytest.mark.parametrize("mutation", [
    "selected_bytes", "selected_manifest", "selected_alias", "approval",
    "receipt", "state", "config", "provenance", "image", "missing_receipt",
    "missing_provenance", "policy", "unclassified", "overwrite", "bad_auth",
])
def test_image_affecting_changes_fail_closed(repo, mutation):
    add_catalog(repo)
    state = json.loads((repo / gate.STATE).read_bytes())
    actor = next(r for r in state["abstractions"] if r["slot"] == 16)
    if mutation == "selected_bytes":
        (repo / gate.LUMPS / actor["filename"]).write_bytes(b"damaged")
    elif mutation in ("selected_manifest", "selected_alias"):
        manifest = json.loads((repo / gate.MANIFEST).read_bytes())
        if mutation == "selected_manifest":
            manifest[0]["lump_version"] = 123456
        else:
            manifest.append({"filename": "other.lump", "abstraction": actor["name"]})
        write(repo, gate.MANIFEST, manifest)
    elif mutation in ("approval", "bad_auth"):
        approvals = json.loads((repo / gate.APPROVALS).read_bytes())
        approvals["approvals"][actor["binary_hash"]]["compiler_record"]["signature"] = "0" * 64
        write(repo, gate.APPROVALS, approvals)
        if mutation == "bad_auth":
            # Poisoned evidence already present in the parent must also fail.
            commit(repo)
            write(repo, gate.LUMPS + "another.variants.json", {})
    elif mutation == "receipt":
        receipt = json.loads((repo / gate.RECEIPT).read_bytes())
        receipt["designs"] = []
        write(repo, gate.RECEIPT, receipt)
    elif mutation == "state":
        state["abstractions"][0]["name"] = "Changed"
        write(repo, gate.STATE, state)
    elif mutation in ("config", "provenance", "policy"):
        path = {"config": gate.CONFIG, "provenance": gate.PROVENANCE,
                "policy": "server/policy.py"}[mutation]
        (repo / path).write_bytes((repo / path).read_bytes() + b"\n")
    elif mutation == "image":
        path = repo / gate.IMAGE
        raw = bytearray(path.read_bytes())
        raw[4096] ^= 1
        path.write_bytes(raw)
    elif mutation.startswith("missing_"):
        (repo / {"missing_receipt": gate.RECEIPT,
                 "missing_provenance": gate.PROVENANCE}[mutation]).unlink()
    elif mutation == "unclassified":
        write(repo, gate.LUMPS + "settings.json", {})
    elif mutation == "overwrite":
        commit(repo)
        (repo / gate.LUMPS / "ide.Unselected.1.12345678.lump").write_bytes(b"replacement")
    commit(repo)
    result = assert_read_only(repo)
    assert not result["ok"], result


def test_preexisting_image_corruption_is_not_grandfathered(repo):
    image = repo / gate.IMAGE
    raw = bytearray(image.read_bytes())
    raw[4096] ^= 1
    image.write_bytes(raw)
    commit(repo)
    add_catalog(repo)
    commit(repo)
    assert not assert_read_only(repo)["ok"]


def test_missing_parent_evidence_fails_closed(repo):
    assert not assert_read_only(repo)["ok"]


def test_uncommitted_and_hidden_worktree_changes_fail_closed(repo):
    add_catalog(repo)
    commit(repo)
    path = repo / gate.CONFIG
    path.write_bytes(path.read_bytes() + b"\n")
    assert not assert_read_only(repo)["ok"]
    git(repo, "update-index", "--assume-unchanged", gate.CONFIG)
    assert not assert_read_only(repo)["ok"]


def test_every_merge_parent_is_checked(repo):
    git(repo, "checkout", "-qb", "other")
    write(repo, "server/policy.py", "different policy")
    commit(repo)
    git(repo, "checkout", "-q", "main")
    add_catalog(repo)
    commit(repo)
    git(repo, "merge", "-q", "--no-ff", "-s", "ours", "other", "-m", "fixture merge")
    # First parent matches; second parent has differing policy. Combined merge
    # diffs or looking only at the first parent would incorrectly allow this.
    result = assert_read_only(repo)
    assert not result["ok"], result
    assert any("policy" in error for error in result["errors"])


def test_unrelated_merge_parents_pass(repo):
    git(repo, "checkout", "-qb", "other")
    write(repo, gate.LUMPS + "other-unselected.variants.json", {})
    commit(repo)
    git(repo, "checkout", "-q", "main")
    add_catalog(repo)
    commit(repo)
    git(repo, "merge", "-q", "--no-ff", "other", "-m", "fixture merge")
    assert assert_read_only(repo)["ok"]


@pytest.mark.parametrize("path", [
    "verilog/church_core.v", "verilog/church_tang_nano_20k.v",
    "other-layout/board.sv", "other-layout/board.cst",
    "Makefile", "build_fpga.sh", "relocated/launch",
    "relocated/toolchain.settings", "docs/build-input.md",
    "scripts/test_named_but_executable.py",
])
@pytest.mark.parametrize("second_parent_only", [False, True])
def test_rtl_and_catalog_changes_always_require_full_admission(repo, path, second_parent_only):
    write(repo, path, "baseline synthesis input")
    commit(repo)
    if second_parent_only:
        git(repo, "checkout", "-qb", "rtl-change")
        write(repo, path, "changed synthesis input")
        commit(repo)
        git(repo, "checkout", "-q", "main")
        add_catalog(repo)
        commit(repo)
        git(repo, "merge", "-q", "--no-ff", "-s", "ours", "rtl-change", "-m", "fixture merge")
    else:
        write(repo, path, "changed synthesis input")
        add_catalog(repo)
        commit(repo)
    result = assert_read_only(repo)
    assert not result["ok"], result
    assert any(path in error for error in result["errors"]), result


@pytest.mark.parametrize("change", ["new", "deleted", "renamed", "mode", "dirty"])
def test_unclassified_build_inputs_fail_closed(repo, change):
    path = "relocated/launch"
    write(repo, path, "baseline launcher")
    commit(repo)
    add_catalog(repo)
    if change == "new":
        write(repo, "unknown/new-input", "unclassified")
    elif change == "deleted":
        (repo / path).unlink()
    elif change == "renamed":
        git(repo, "mv", path, "relocated/renamed")
    elif change == "mode":
        (repo / path).chmod(0o755)
    if change != "dirty":
        commit(repo)
    else:
        commit(repo)
        write(repo, path, "uncommitted policy")
    assert not assert_read_only(repo)["ok"]


def test_normal_full_admission_is_retained(repo):
    state = json.loads((repo / gate.STATE).read_bytes())
    state["abstractions"] = [r for r in state["abstractions"] if r["slot"] not in (16, 17)]
    write(repo, gate.STATE, state)
    commit(repo)
    result = assert_read_only(repo)
    assert result["ok"] and result["scope"] == "full image admission", result


def test_exact_table_only_transition_is_retained(repo):
    current = json.loads((repo / gate.STATE).read_bytes())
    prior = dict(current, abstractions=[r for r in current["abstractions"] if r["slot"] not in (16, 17)])
    prior.pop("save_mode")
    write(repo, gate.STATE, prior)
    commit(repo)
    write(repo, gate.STATE, current)
    commit(repo)
    result = assert_read_only(repo)
    assert result["ok"] and "not certified" in result["scope"], result


def test_new_selected_variant_evidence_requires_full_admission(repo):
    manifest = json.loads((repo / gate.MANIFEST).read_bytes())
    manifest[0]["variant_bundle_id"] = "selected-bundle"
    write(repo, gate.MANIFEST, manifest)
    commit(repo)
    write(repo, gate.LUMPS + "selected-bundle.variants.json", {})
    commit(repo)
    assert not assert_read_only(repo)["ok"]


def test_new_selected_approval_is_not_unrelated_catalog_evidence(repo):
    approvals = json.loads((repo / gate.APPROVALS).read_bytes())
    state = json.loads((repo / gate.STATE).read_bytes())
    actor = next(r for r in state["abstractions"] if r["slot"] == 16)
    removed = approvals["approvals"].pop(actor["binary_hash"])
    write(repo, gate.APPROVALS, approvals)
    commit(repo)
    approvals["approvals"][actor["binary_hash"]] = removed
    write(repo, gate.APPROVALS, approvals)
    commit(repo)
    assert not assert_read_only(repo)["ok"]


@pytest.mark.parametrize("valid", [True, False])
def test_setup_validation_branch_is_wired_without_running_side_effects(repo, valid):
    add_catalog(repo)
    if not valid:
        (repo / gate.IMAGE).write_bytes(b"damaged")
    commit(repo)
    source = (REPO / "scripts/post-merge.sh").read_text()
    gate_position = source.index("if ! python3 scripts/check_post_merge_namespace.py; then")
    for replay in ("python3 -m server.wukong_callhome_selection",
                   "python3 -m server.alice_mallory_thread_selection"):
        assert source.index(replay) > gate_position
    # Execute the exact validation branch only; no selection replay, external
    # sync, database recording, live app, or workflow is run.
    branch = source[source.index("if ! python3 scripts/check_post_merge_namespace.py; then"):
                    source.index("\n# Use a file lock")]
    branch = branch.replace("scripts/check_post_merge_namespace.py",
                            str(REPO / "scripts/check_post_merge_namespace.py"))
    # Inject only the explicit test key in a separate process. This executes the
    # real verifier and CLI, never a fake success response or workspace secrets.
    runner = repo.parent / "fixture_runner.py"
    runner.write_text(
        "import sys, runpy\n"
        f"sys.path.insert(0, {str(REPO)!r})\n"
        "from server import boot_image\n"
        f"boot_image.compiler_record_verification_key = lambda _: {TEST_KEY!r}\n"
        "sys.argv = sys.argv[1:]\n"
        "runpy.run_path(sys.argv[0], run_name='__main__')\n")
    branch = f'python3() {{ command python3 "{runner}" "$@"; }}\n' + branch
    before = snapshot(repo)
    result = subprocess.run(["bash", "-c", branch], cwd=repo, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    if valid:
        assert "existing image not certified or replaced" in result.stdout
    else:
        assert "publication blocked" in result.stderr
        assert "image admission remains blocked" in result.stdout
    assert snapshot(repo) == before


@pytest.mark.parametrize("admission_exit", [0, 1, 2, 127])
def test_full_setup_skips_every_side_effect_when_admission_fails(tmp_path, admission_exit):
    """Exercise the entire shell script with command traps, never live services."""
    import os
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls = tmp_path / "calls"
    python = bin_dir / "python3"
    python.write_text(
        "#!/bin/sh\n"
        'if [ "$1" = "scripts/check_post_merge_namespace.py" ]; then\n'
        f"  exit {admission_exit}\n"
        "fi\n"
        'printf "python %s\\n" "$*" >> "$CALLS"\n')
    python.chmod(0o755)
    bash = bin_dir / "bash"
    bash.write_text('#!/bin/sh\nprintf "bash %s\\n" "$*" >> "$CALLS"\n')
    bash.chmod(0o755)
    env = dict(os.environ, PATH=str(bin_dir) + os.pathsep + os.environ["PATH"],
               CALLS=str(calls))
    result = subprocess.run(
        [shutil.which("bash"), str(REPO / "scripts/post-merge.sh")],
        cwd=tmp_path, env=env, text=True, capture_output=True, timeout=40)
    assert result.returncode == 0, result.stdout + result.stderr
    if admission_exit:
        assert not calls.exists(), "Failed admission must not replay, sync, or record completion"
        assert "image admission NOT APPROVED" in result.stderr
        assert "environment setup succeeded" in result.stdout
    else:
        assert calls.read_text().splitlines() == [
            "python -m server.wukong_callhome_selection",
            "python -m server.alice_mallory_thread_selection",
            "bash scripts/sync-to-github.sh",
        ]
