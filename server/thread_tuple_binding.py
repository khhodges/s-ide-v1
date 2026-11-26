"""Resolve source tuple requirements against an explicitly selected saved design.

Read-only. This neither reserves nor initializes runtime memory.
"""
from hardware.thread_design import thread_layout
from server.thread_tuple_evidence import (
    validate_approvals, validate_target, tuple_words,
)


def resolve_layout(target, config, rows):
    if not isinstance(target, dict):
        raise ValueError("Select the originating Thread in the Thread designer.")
    matches = []
    for key in ("threadInitialDesigns", "threadTupleDesign"):
        for design in validate_approvals(config.get(key, [])):
            if design["target"] == target and design not in matches:
                matches.append(design)
    if len(matches) != 1:
        raise ValueError(
            "No unique approved tuple layout matches the selected Thread generation. "
            "Save its tuple design for the next build, then compile again. "
            "No heap or saved LUMP was changed."
        )
    design = matches[0]
    validate_target(design, rows)
    geometry = thread_layout(design["sizeWords"], design["stackWords"])
    reservations = []
    for item in design["tuples"]:
        fields = item["fields"]
        scalar = len(fields) == 1 and fields[0]["type"] in ("uint32", "int32")
        reservations.append({
            "name": item["name"], "offset": item["offset"],
            "words": tuple_words(item),
            "type": ("U32" if fields[0]["type"] == "uint32" else "I32") if scalar else "record",
            "initial": fields[0]["initial"] if scalar else None,
        })
    return {
        "thread": target["name"], "instance": "thread.self",
        "heapWords": geometry["heap_end"] - geometry["heap_start"] + 1,
        "reservations": reservations,
        "target": dict(target),
    }
