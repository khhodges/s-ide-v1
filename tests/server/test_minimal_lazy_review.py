"""Review downloads stay tied to exact verified candidate bytes."""
import base64
import hashlib
from html.parser import HTMLParser
import json

import pytest

from scripts.prepare_minimal_lazy_image import write_bundle, write_review


@pytest.fixture
def bundle(tmp_path):
    folder = tmp_path / "candidate"
    report = write_bundle(folder)
    return folder, report


class Downloads(HTMLParser):
    def __init__(self):
        super().__init__()
        self.downloads = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and "download" in attrs:
            self.downloads[attrs["download"]] = base64.b64decode(attrs["href"].split(",", 1)[1])


def test_self_contained_review_downloads_match_exact_bundle(bundle):
    folder, report = bundle
    evidence = dict(artifactSha256=report["artifactSha256"],
                    scope="test-only record, not installation approval")
    write_review(folder, evidence)
    page = (folder / "review.html").read_text()
    downloads = Downloads()
    downloads.feed(page)
    assert set(downloads.downloads) == {
        "image.bin", "test.Installed.le.bin", "test.Installed.drx1",
        "candidate.json", "verification.json"}
    for name, raw in downloads.downloads.items():
        assert raw == (folder / name).read_bytes()
    assert hashlib.sha256(downloads.downloads["image.bin"]).hexdigest() == report["artifactSha256"]
    assert "Physical installation and START require separate authorization" in page
    assert "fault-driven unresolved CALL resumption" in page
    assert "<script" not in page
    assert json.loads(downloads.downloads["candidate.json"])["installationAllowed"] is False


@pytest.mark.parametrize("tamper", ["image.bin", "test.Installed.le.bin",
                                   "test.Installed.drx1", "system.cloomc"])
def test_review_refuses_changed_candidate_bytes(bundle, tamper):
    folder, report = bundle
    path = folder / tamper
    raw = path.read_bytes()
    path.write_bytes(bytes([raw[0] ^ 1]) + raw[1:])
    with pytest.raises(ValueError, match="changed before review"):
        write_review(folder, dict(artifactSha256=report["artifactSha256"]))
    assert not (folder / "review.html").exists()


def test_review_refuses_evidence_from_another_image(bundle):
    folder, _ = bundle
    with pytest.raises(ValueError, match="another image"):
        write_review(folder, dict(artifactSha256="0" * 64))
    assert not (folder / "review.html").exists()
