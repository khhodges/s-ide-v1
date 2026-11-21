---
name: LUMP footprint composition
description: Embedded API/source frames and allocation steps, not instruction words, dominate whole-LUMP size; per-instance copies repeat them.
---
In a full-source LUMP, roughly 80% of the installed bytes are the embedded API JSON and source text and roughly 7% is code. Observed LUMP sizes were 512, 1,024 and 2,048 words (the rounding rule was not verified), so trimming a few instructions rarely changes a LUMP's size. Every task or gate instance is its own LUMP copy, so identical API and source frames repeat per instance.

**Why:** A first-pass audit of the taxi demonstration found 15 instance LUMPs (about 1,000 code words, roughly 4 KB) occupying 52 KiB, which with Threads and data matched the Wukong upload region (16,384 words minus the 1,280-word fixed region) with no headroom.

**How to apply:** Plan image size from whole-LUMP sizes and instance count (consistent with the capacity advisory). Before cutting code words, weigh the API-only build variant and fewer instances. API-only sizes for the taxi set were an estimate, not a measurement; measure before relying on them.
