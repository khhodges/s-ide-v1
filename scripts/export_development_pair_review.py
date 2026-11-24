#!/usr/bin/env python3
"""Expose a retained, non-Genesis pair in the IDE's read-only review catalog.

This does not recompile, rebind, install, or start an image.
"""
import argparse
from contextlib import ExitStack, redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import socket
import sqlite3
import struct
import sys
import threading
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))


def export(directory, destination):
    from server.development_build_review import create_pair_review, publish_review
    from server.offline_preparation import offline_backend

    def forbidden(*args, **kwargs):
        raise RuntimeError("Offline review attempted database, network, or thread startup.")

    # Use the normal intrinsic source decoder without live-server startup.
    # Do not retain application startup logs as review evidence.
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        with ExitStack() as guards:
            for owner, name in ((socket.socket, "connect"), (socket.socket, "bind"),
                                (sqlite3, "connect"), (threading.Thread, "start")):
                guards.enter_context(patch.object(owner, name, forbidden))
            backend = guards.enter_context(offline_backend())

            def intrinsic(raw):
                words = struct.unpack(f">{len(raw)//4}I", raw)
                return backend._parse_intrinsic_lump_content(words)

            review, image = create_pair_review(directory, intrinsic)
        # Publish only after the private backend's preservation checks passed.
        identifier = publish_review(destination, review, image)
    return dict(id=identifier, sizeBytes=len(image),
                namespaces=[ns["name"] for ns in review["namespaces"]],
                bindings=review["bindingSummary"],
                sourceFrames=sum(slot["lump"]["embeddedSource"] is not None
                                 for ns in review["namespaces"] for slot in ns["slots"]
                                 if slot["lump"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--destination", type=Path,
                        default=REPO / "generated-artifacts/private-build-reviews")
    args = parser.parse_args()
    print(json.dumps(export(args.directory.resolve(), args.destination.resolve()), indent=2))
