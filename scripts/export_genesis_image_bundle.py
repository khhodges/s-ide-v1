"""Export exact installation inputs as a portable, inert data bundle.

Reads a retained request, verifies its image/packet hashes and strips board
identity, session and approval. This script never accesses the network.
"""
import argparse
import base64
import hashlib
import json
from pathlib import Path


def export_bundle(request, name):
    result = {"format": "church-genesis-image-bundle/v1", "name": name}
    for data_key, hash_key in (
        ("source_image_base64", "artifact_sha256"),
        ("lazy_packet_base64", "lazy_packet_sha256"),
    ):
        if data_key == "lazy_packet_base64" and data_key not in request:
            continue
        raw = base64.b64decode(request[data_key], validate=True)
        if hashlib.sha256(raw).hexdigest() != request[hash_key]:
            raise ValueError(f"{data_key} does not match its retained hash")
        result[data_key], result[hash_key] = request[data_key], request[hash_key]
    for key in ("namespace_base", "system_slot", "sr_slot"):
        value = request[key]
        if type(value) is not int or value < 0:
            raise ValueError(f"{key} must be an explicit nonnegative integer")
        result[key] = value
    if "runtime_provenance" in request and request["runtime_provenance"] is not None:
        if not isinstance(request["runtime_provenance"], list):
            raise ValueError("runtime_provenance must be a list of provenance records")
        result["runtime_provenance"] = request["runtime_provenance"]
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    bundle = export_bundle(json.loads(Path(args.request).read_text()), args.name)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(bundle, indent=2) + "\n")
    print(f"Exported {output.name}: exact bytes verified; no board identity or command included")
