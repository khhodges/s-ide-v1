"""Source-defined scalar tuple requirements and explicit local reservations.

No runtime lookup, allocator, scheduler or live-memory writer lives here.
"""
import copy
import hashlib
import json
import re

IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,31}$")
DOT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,31}(?:\.[A-Za-z_][A-Za-z0-9_]{0,31})*$")
FAULT = 0xF7000000


def symbols(metadata, cw, words=None, occupied=None):
    if not isinstance(metadata, dict) or metadata.get("version") != 1:
        raise ValueError("Invalid named tuple metadata")
    requirements, accesses = metadata.get("requirements"), metadata.get("accesses")
    if not isinstance(requirements, list) or not 1 <= len(requirements) <= 64 or not isinstance(accesses, list):
        raise ValueError("Tuple requirements/accesses must be bounded lists")
    names, result, total = set(), {}, 0
    for t in requirements:
        if (not isinstance(t, dict) or not isinstance(t.get("name"), str)
                or not IDENT.fullmatch(t["name"]) or t["name"].lower() in names
                or type(t.get("scalar")) is not bool or not isinstance(t.get("fields"), list)
                or not 1 <= len(t["fields"]) <= 64):
            raise ValueError("Invalid or duplicate tuple name/fields")
        names.add(t["name"].lower())
        if t["scalar"] and (len(t["fields"]) != 1 or t["fields"][0].get("name") != "value"):
            raise ValueError("Scalar tuples require one value field")
        used = set()
        for index, f in enumerate(t["fields"]):
            if not isinstance(f, dict):
                raise ValueError("Invalid tuple field")
            name, typ, initial = f.get("name"), f.get("type"), f.get("initial")
            lo, hi = (-2147483648, 2147483647) if typ == "int32" else (0, 0xFFFFFFFF)
            if (not isinstance(name, str) or not IDENT.fullmatch(name) or name.lower() in used
                    or typ not in ("int32", "uint32") or type(f.get("size")) is not int
                    or f["size"] != 1 or type(initial) is not int or not lo <= initial <= hi):
                raise ValueError("Tuple fields require unique names, U32/I32 types and in-range literals")
            used.add(name.lower())
            key = t["name"] if t["scalar"] else t["name"] + "." + name
            result[key] = (t, f, index)
            total += 1
    if total > 1024:
        raise ValueError("Tuple requirements exceed native immediate geometry")
    seen = occupied if occupied is not None else set()
    for s in accesses:
        if (not isinstance(s, dict) or s.get("name") not in result
                or s.get("operation") not in ("DREAD", "DWRITE")
                or any(type(s.get(k)) is not int for k in
                       ("register", "condition", "source_line", "word_offset"))
                or not 0 <= s["register"] <= 15 or not 0 <= s["condition"] <= 15
                or s["source_line"] < 1 or not 1 <= s["word_offset"] <= cw
                or s["word_offset"] in seen
                or (words is not None and words[s["word_offset"]] != FAULT)):
            raise ValueError("Invalid, overlapping or already localized named tuple access")
        seen.add(s["word_offset"])
    return result


def validate_instances(design):
    """Validate explicit qualified reservations, never infer an instance."""
    instances = design.get("tupleInstances", [])
    if not isinstance(instances, list) or len(instances) > 64:
        raise ValueError("At most 64 local tuple instances")
    names, used, paths = set(), set(), set()
    reservations = {t["name"]: t for t in design["tuples"]}
    for instance in instances:
        name = instance.get("name") if isinstance(instance, dict) else None
        if (not isinstance(name, str) or len(name) > 96 or not DOT.fullmatch(name)
                or name.lower() in names or not isinstance(instance.get("filename"), str)
                or "/" in instance["filename"] or "\\" in instance["filename"]
                or not re.fullmatch(r"[0-9a-f]{64}", str(instance.get("binary_hash", "")))):
            raise ValueError("Instances require distinct dot-names and an exact saved filename/hash")
        names.add(name.lower())
        metadata = {"version": 1, "requirements": instance.get("requirements"), "accesses": []}
        symbols(metadata, 0)
        for requirement in instance["requirements"]:
            qualified = name + "." + requirement["name"]
            scalar_paths = ([qualified] if requirement["scalar"] else
                            [qualified + "." + f["name"] for f in requirement["fields"]])
            for path in scalar_paths:
                if path.lower() in paths:
                    raise ValueError(f"{path}: ambiguous qualified scalar name; choose a distinct abstraction-qualified instance")
                paths.add(path.lower())
            reserved = reservations.get(qualified)
            if (qualified in used or not reserved or reserved["policy"] != "initialize"
                    or reserved["fields"] != requirement["fields"]):
                raise ValueError(f"{qualified}: reservation conflicts with source schema/initial values; review a new binding")
            if reserved["offset"] + len(reserved["fields"]) > 1024:
                raise ValueError(f"{qualified}: reservation exceeds native DREAD/DWRITE immediate geometry")
            used.add(qualified)
    return copy.deepcopy(instances)


def verify_artifacts(design, load):
    for instance in validate_instances(design):
        words, digest = load(instance["filename"])
        from server.symbolic_binding import embedded
        contract = embedded(words)
        metadata = contract and contract.get("tuples")
        if (digest != instance["binary_hash"] or not metadata
                or metadata["requirements"] != instance["requirements"]):
            raise ValueError(f'{instance["name"]}: saved executable/schema changed; reselect the exact artifact')
        if instance["name"] != contract["owner"] and not instance["name"].startswith(contract["owner"] + "."):
            raise ValueError("Use the declared abstraction name as the reservation prefix")


def reserve(design, name, filename, words, digest):
    """Produce a reviewed draft only. Existing reservations remain unchanged."""
    from hardware.thread_design import thread_layout
    from server.symbolic_binding import embedded
    metadata = (embedded(words) or {}).get("tuples")
    if not metadata:
        raise ValueError("Selected saved LUMP has no source-defined tuple requirements; compile and save it first")
    owner = embedded(words)["owner"]
    if not name:
        name = owner
    if name != owner and not str(name).startswith(owner + "."):
        raise ValueError(f'Use abstraction-qualified reservations: "{owner}" or "{owner}.instanceName"')
    proposed = copy.deepcopy(design)
    instances = validate_instances(proposed)
    if any(i["name"].lower() == str(name).lower() for i in instances):
        raise ValueError("Local instance already exists; no reservation or runtime value was replaced")
    layout = thread_layout(design["sizeWords"], design["stackWords"])
    heap = layout["heap_end"] - layout["heap_start"] + 1
    from server.thread_tuple_evidence import tuple_words
    spans = [(t["offset"], t["offset"] + tuple_words(t)) for t in proposed["tuples"]]
    for t in metadata["requirements"]:
        width, at = len(t["fields"]), 0
        for lo, hi in sorted(spans):
            if at + width <= lo:
                break
            at = max(at, hi)
        if at + width > min(heap, 1024):
            raise ValueError(f'{name}.{t["name"]}: no disjoint native-addressable heap reservation fits')
        proposed["tuples"].append({"name": str(name) + "." + t["name"], "offset": at,
                                  "policy": "initialize", "fields": copy.deepcopy(t["fields"])})
        spans.append((at, at + width))
    proposed["tupleInstances"] = instances + [{"name": name, "filename": filename,
        "binary_hash": digest, "requirements": copy.deepcopy(metadata["requirements"])}]
    validate_instances(proposed)
    return proposed


def localize(words, design, instance_name):
    """Return patched private words + an initialization plan, not runtime writes."""
    from server.symbolic_binding import embedded
    from hardware.thread_design import thread_layout
    validate_instances(design)
    matches = [i for i in design.get("tupleInstances", []) if i["name"] == instance_name]
    if len(matches) != 1:
        raise ValueError("Select exactly one approved local instance")
    instance = matches[0]
    digest = hashlib.sha256(b"".join(w.to_bytes(4, "big") for w in words)).hexdigest()
    metadata = (embedded(words) or {}).get("tuples")
    if (digest != instance["binary_hash"] or not metadata
            or metadata["requirements"] != instance["requirements"]):
        raise ValueError("Stale instance executable/schema; no runtime bytes changed")
    syms = symbols(metadata, (words[0] >> 10) & 8191, words)
    reserved = {t["name"]: t for t in design["tuples"]}
    result, writes, ranges = list(words), [], []
    layout = thread_layout(design["sizeWords"], design["stackWords"])
    for t in metadata["requirements"]:
        r = reserved[instance_name + "." + t["name"]]
        for index, f in enumerate(t["fields"]):
            writes.append({"offset": r["offset"] + index, "value": f["initial"] & 0xFFFFFFFF})
        ranges.append({"name": r["name"], "offset": r["offset"], "words": len(t["fields"]),
                       "fields": t["fields"]})
    for s in metadata["accesses"]:
        t, _, index = syms[s["name"]]
        offset = reserved[instance_name + "." + t["name"]]["offset"] + index
        result[s["word_offset"]] = (((16 if s["operation"] == "DREAD" else 17) << 27)
            | (s["condition"] << 23) | (s["register"] << 19) | (5 << 15) | (offset << 4))
    return result, {"instance": instance_name, "binary_hash": digest, "target": copy.deepcopy(design["target"]),
        "sizeWords": design["sizeWords"], "stackWords": design["stackWords"],
        "heapStart": layout["heap_start"], "heapWords": layout["heap_end"] - layout["heap_start"] + 1,
        "writes": writes, "ranges": ranges,
        "bindingHash": hashlib.sha256(json.dumps(design, sort_keys=True).encode()).hexdigest()}
