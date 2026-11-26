# Tuple type system: first-stage specification and future options

**Status:** proposal for review, not an implemented extension or approval to
change saved designs. Prepared 2026-11-26.

This document defines a proposed first-stage extension of named tuples and
records the later options from the supplied type-system examples. Existing
behavior is identified separately. All new syntax below is illustrative until
its grammar and implementation are approved.

## 1. Goals and boundaries

- Describe data by names and types instead of programmer-maintained heap offsets.
- Preserve ordinary native execution, CR5 authority checks, and explicit
  destination reservation.
- Keep exact source schema, approved layout, initialization, and current values
  distinct.
- Support fixed-size data first without introducing a host allocator, runtime
  string registry, implicit scheduler, or new ISA instructions.
- Never interpret an ordinary numeric field as newly granted capability authority.
- Do not migrate an existing tuple, change a saved executable, initialize a
  running Thread, or activate an image merely because a type is declared.

This is a language and storage proposal, not a hardware qualification claim.
No proposed type changes the 32-bit Golden Token format.

## 2. Existing support

The current named-tuple compiler supports:

- `U32` and `I32` scalar declarations with literal initial values.
- Named records containing those scalar fields.
- Standalone named `DREAD` and `DWRITE` operations on scalar fields.
- Integrity-covered schema/access metadata and explicit per-instance reservations.

The existing Thread designer also represents bounded `utf8` and raw `words`
fields. Those are not yet equivalent to typed source-level string and array
operations. A designer representation alone is not compiler or runtime support.

See [Program tuples by abstraction name](program-tuples-by-name.md) for the
current source grammar, reservation workflow, and preparation boundaries.

There are two distinct existing context paths:

| Path | Meaning |
| --- | --- |
| Ordinary source-defined instance | Source uses names such as `Turn` or `Progress.count`; reviewed reservations use the abstraction prefix, such as `ide.threads.Turn`. Additional instances have explicit abstraction-qualified names and separate localized executable copies. |
| Native root Thread environment | The separately reviewed Amoeba root path uses `thread.self.Turn` and explicit fresh-root initialization. It denotes originating Thread state, not the executing executable's SELF. |

Neither path implicitly initializes or adopts the other. New types must preserve
this distinction rather than create a second authoritative schema for one source.
Names prevent collisions; they do not provide privacy between code sharing a
Thread's ordinary data authority.

## 3. First-stage scope

The proposed first stage is fixed-layout and bounded:

1. Existing `U32`, `I32`, and scalar records remain compatible.
2. Add `Bool`, `U8`, `U16`, `I8`, `I16`, and `Char`.
3. Add explicitly valued, payload-free enums.
4. Add fixed arrays and nested records.
5. Expose bounded UTF-8 strings and bounded byte buffers through typed operations.

Exclude wide arithmetic, floating-point arithmetic, dynamic allocation,
references, payload-bearing variants, and capability-valued data fields from
this stage.

### 3.1 Representation

The machine storage unit is a 32-bit word. The first stage uses **word-aligned,
unpacked scalar storage**. This trades space for straightforward native access
and avoids read-modify-write hazards on adjacent narrow fields.

| Type | Words | Accepted values / representation |
| --- | ---: | --- |
| `U8` | 1 | 0–255; unused high bits zero |
| `U16` | 1 | 0–65,535; unused high bits zero |
| `U32` | 1 | 0–4,294,967,295 |
| `I8` | 1 | −128–127, sign-extended to 32 bits |
| `I16` | 1 | −32,768–32,767, sign-extended to 32 bits |
| `I32` | 1 | −2,147,483,648–2,147,483,647 |
| `Bool` | 1 | `false` = 0; `true` = 1; other encodings invalid |
| `Char` | 1 | Unicode scalar value U+0000–U+10FFFF, excluding U+D800–U+DFFF |
| Payload-free enum | 1 | One explicitly declared unsigned 32-bit discriminant |
| `[T; N]` | `N × words(T)` | Positive constant length; fixed-size element type |
| Record | Sum of field sizes | Declaration order, recursively word-aligned |
| `Bytes<N>` | `ceil(N / 4)` | Exactly N bytes of capacity; no implicit runtime length |
| `Utf8<N>` | `1 + ceil(N / 4)` | Byte-length word followed by N bytes of UTF-8 capacity |

`Char` is not a UTF-8 byte and is not a grapheme cluster. `Utf8<N>` capacity and
length count bytes, not characters.

For byte containers, logical byte `i` is in payload word `floor(i / 4)`, at
bits `8 × (i mod 4)` through `8 × (i mod 4) + 7`: first byte in the low eight
bits. Unused final-word bytes are zero on initialization and whole-value
assignment. This is a proposed typed-container contract; it does not redefine
the existing LUMP file serialization or silently reinterpret old reservations.
The existing designer UTF-8 encoding must be checked for exact compatibility
before a reservation is exposed through these operations.

Arrays of `U8` are intentionally different from `Bytes<N>`: `[U8; N]` uses N
words, whereas `Bytes<N>` is packed. There is no implicit conversion or alias.

Do not add implicit per-record headers or hidden object pointers.
Zero-sized arrays and recursive by-value records are excluded from this stage.
Every allocation must fit both the actual approved heap and supported access
encoding. Existing immediate accesses are limited to offsets 0–1023; a larger
heap is not permission to silently extend that limit.

### 3.2 Illustrative declarations

The following mixes existing scalar notation with **proposed new syntax**:

```text
enum Phase : U32 {
    Idle = 0;
    Ready = 1;
    Finished = 2;
}

record Sample {
    count: U32;
    valid: Bool;
}

tuples {
    Turn: U32 = 1;
    Enabled: Bool = true;
    Code: U16 = 200;
    Delta: I8 = -1;
    Marker: Char = 'A';
    State: Phase = Phase.Idle;
    Samples: [Sample; 4] = repeat({ count: 0, valid: false }, 4);
    Packet: Bytes<64> = zero;
    Label: Utf8<32> = "controller";
}
```

`record`, `enum`, `repeat`, `zero`, and the container/character syntax above are
proposals, not currently accepted language features. An initial value is
required for every stored field, either directly or through an explicit
aggregate initializer. Missing values must not silently become zero or inherit
untracked runtime contents. Repeat counts must agree with declared lengths.

Enum values must be distinct and stable. Reordering a declaration must not
renumber its discriminants.

### 3.3 Field and indexed access

Proposed scalar-leaf expressions include:

```text
DREAD DR3, Samples[2].count
DWRITE DR4, Samples[2].valid
```

These are not implemented syntax. Constant field/index expressions can resolve
at compile time; an out-of-range constant is a compilation error.

Dynamic indexing must check the index against the declared array length before
any target access. Negative or out-of-range indices HardFault; they do not
wrap, clamp, select element zero, or access an adjacent reservation.

Existing scalar `U32`/`I32` DREAD/DWRITE behavior remains unchanged. New narrow,
Boolean, character, and enum operations validate their value domains:

- Invalid literal initializers are compilation errors.
- Invalid typed writes fault before modifying the target.
- Invalid stored encodings fault on typed reads rather than being repaired.
- Narrowing requires an explicit checked conversion; truncation or wrapping
  must be requested explicitly through separately defined operations.

These checks are compiler-generated native software, not a new hardware type
boundary. Existing raw native memory operations remain available and can
produce invalid typed encodings. Do not claim type invariants hold against
arbitrary code with the same write authority.

### 3.4 Strings, bytes, and aggregate operations

Whole strings and aggregates do not fit one data register. Do not overload a
single scalar DREAD to mean an undocumented pointer or host object.

Provide separately specified operations for:

- UTF-8 byte length, checked text assignment, and validated text reading.
- Byte-buffer indexing and bounded copying.
- Record/array initialization and assignment.

Exact operation names and register ABI remain review decisions. UTF-8 assignment
must validate encoding and capacity before mutation; no implicit truncation,
replacement characters, allocation, or hidden resizing. Raw byte edits do not
become validated string edits automatically.

Before an aggregate write, validate sizes, ranges, and input domains. Do not
promise transactional or atomic multiword writes: a later native authority
fault can leave an already-written prefix, and prevalidation does not eliminate
that possibility. No rollback, retry, or recovery is implied.

## 4. Binding, initialization, and compatibility

Source owns field names, types, order, array bounds, enum discriminants,
container capacities, and initial values. The approved destination owns exact
Thread/Namespace generations, geometry, instance identity, and disjoint ranges.

The integrity-covered type schema should include a versioned canonical layout
description with computed word spans and a deterministic schema identity.
Changing representation, packing, capacity, type, order, or initial intent
requires explicit schema review; equal word counts do not establish compatibility.

Ordinary local-instance preparation must continue to:

- Verify exact saved executable bytes and the approved source/layout binding.
- Localize only private destination copies, never canonical saved binaries.
- Initialize only explicitly reviewed fresh reservations.
- Preserve current values when the unchanged instance is prepared again.
- Reject stale generations, overlaps, unknown state, or conflicting schemas.

The native Amoeba root path continues to initialize declared Thread state
through its explicit native startup statement on fresh entry only. Resuming a
continuation must not rerun that startup.

Larger initializers need a bounded native code-generation strategy; materializing
every element may exceed code capacity. Do not substitute hidden host writes
for native root initialization.

No automatic field insertion, offset migration, default reset, or live upgrade
is part of this specification. Existing actor counters and controller Turn
reservations remain unchanged until separately reviewed.

## 5. Future options

All entries in this section are deferred possibilities, not approved scope or
promises of available operations.

### 5.1 Wide integers: U64, U128, I64, I128

- Proposed storage: two or four consecutive words, least-significant word first;
  signed values use two's complement across the complete width.
- Initializers and metadata must preserve exact integers, for example through
  canonical decimal strings or explicit words, never lossy JavaScript Numbers.
- Define carry/borrow, comparison, shifts, multiply/divide, conversion, and
  overflow policy before claiming arithmetic support.
- Define multi-register operation ABIs and scratch-register effects.
- Multiword storage does not imply atomic reads or writes.

These are software implementation candidates without assumed new ISA support.
The word-order choice needs explicit approval before it becomes a portable ABI.

### 5.2 Floating point: F32 and F64

- Possible storage: IEEE 754 binary32 in one word and binary64 in two words.
- Define NaNs, infinities, signed zero, subnormals, rounding, exceptions,
  comparison, and integer/text conversions.
- Choose bit-preserving storage semantics versus canonicalized NaNs explicitly.
- Arithmetic needs a reviewed software library or separately approved machine
  support. Reinterpreting integer bits is not floating-point arithmetic.
- No implicit conversion from stored GTs or capability identities.

### 5.3 Product types and packing

- Positional tuples `(T1, T2, ...)` complement named records; positions and types
  must be retained in the schema.
- Named reusable record definitions, aliases, and parameterized fixed-size
  records can reduce repetition.
- Packed narrow arrays, bitsets, and packed records could reduce footprint.
  They require explicit representation annotations, masks, signed extraction,
  and read-modify-write rules; they must not silently change existing layouts.
- Recursive by-value types remain invalid because their extent is unbounded.

### 5.4 Sum types and tagged unions

Proposed representation: a one-word discriminant followed by space for the
largest variant payload, recursively word-aligned.

- Explicit stable discriminants; reject invalid tags.
- Construction initializes the selected payload and clears inactive payload
  storage to avoid disclosing a prior value.
- Access requires the matching variant; exhaustive matching is checked by the
  compiler when a high-level matching construct is provided.
- Raw native writes can still violate the representation.
- A multiword variant transition is not automatically atomic.

Do not use padding, pointer encodings, or NULL GT patterns as implicit variant
tags without a separately reviewed representation.

### 5.5 Option<T> / Maybe

`None` or `Some(T)` is a specialized tagged union. A straightforward proposal
is tag 0 for None and tag 1 for Some, followed by payload storage.

Absence is distinct from numeric zero and from a NULL capability. Unwrapping
None must use a defined checked operation, not an unchecked payload read.

### 5.6 Result<T, E> / Either

`Ok(T)` or `Err(E)` is another tagged union. Define explicit tags and matching
operations before use.

This does **not** replace the existing common API convention: DR1 = 0 for
success, nonzero for failure; HardFault remains separate. A Result return ABI
would need its own explicit review and compatibility strategy.

### 5.7 Unit and Never

- `Unit` / `()` has one value and no payload. It is useful for generic types and
  side-effect-only results; proposed size is zero, with no ordinary DREAD/DWRITE
  target or standalone owned memory span.
- `Never` / `!` has no values. Use it to describe non-returning control flow,
  not as an instantiable field with an initializer.
- Zero-sized types need compiler/layout handling before they are admitted into
  stored aggregate schemas.

### 5.8 Slices and bounded views

A slice describes a view, not ownership of newly allocated memory.

Possible descriptor: an explicitly authorized backing-object reference,
element offset, and element count. A bare address/length pair must not acquire
authority merely because its fields form a valid slice shape.

Check arithmetic overflow and the complete span against both the backing
authority and the declared element extent. Define mutability, lifetime,
generation, and dangling-view rejection. Cross-Thread or cross-Namespace views
must not assume local offsets refer to the same object.

### 5.9 Vectors and dynamic strings

These require allocation, capacity, ownership, and destruction policies beyond
fixed tuples.

- Define allocator authority, maximum capacity, allocation failure, growth,
  movement, and explicit release.
- Specify how outstanding views behave after movement or destruction.
- Avoid implicit heap growth and silent fallback to host memory.
- Dynamic UTF-8 strings retain encoding and byte-length invariants.
- Consider bounded inline vectors first: fixed maximum capacity plus a checked
  length, avoiding a general allocator.

### 5.10 Capability types: Cap<T>

`Cap<T>` could annotate an existing GT's intended target kind and permissions.
It must integrate with C-list/capability operations rather than silently store
or load authority through ordinary data-register operations.

The supplied generic description of capabilities is not a replacement for
Church Machine's actual rules. A type annotation does not create, authenticate,
upgrade, or make a GT secret. Runtime authority, generation, type, and permission
checks remain authoritative.

Review representation, load/store paths, permitted conversions, transfer and
revocation behavior, and whether fields name C-list rows or another already
authorized capability-bearing structure. Do not change the GT format or invent
new hardware instructions as an incidental tuple extension.

### 5.11 References and borrows: &T and &mut T

Only claim borrowing guarantees after implementing alias and lifetime analysis.
A readonly annotation alone does not establish shared immutable borrowing,
and a writable annotation does not establish exclusive access.

Consider references tied to an approved object/instance identity plus checked
offsets rather than unrestricted host-style pointers. Define escape,
reentrancy, suspension, destruction, and generation rules. Do not infer
isolation between two fields on the same Thread.

### 5.12 Functions and callable values: Fn(A) -> B

A callable value would need an authorized executable GT, method selector,
signature, and optional explicit environment binding. A numeric code address
alone is insufficient.

Define CALL/RETURN ABI, argument/result placement, scratch registers, captured
state ownership, and exact executable/schema identity. Existing native CALL
behavior must not become hidden contextual dispatch. Closures and captured
capabilities require additional ownership review.

## 6. Required evidence for any implementation

A storage schema is not a complete feature. Each accepted type needs coverage
through source parsing, embedded API, server validation, designer display,
reservation, localization, initialization, native execution, and inspection.

First-stage acceptance should cover:

- Every scalar minimum/maximum and invalid value, including negative narrow
  integers, invalid Boolean words, Unicode surrogates, and unknown enum tags.
- Exact layouts for nested records, arrays, bytes, and UTF-8 at capacity edges.
- Constant and dynamic index bounds, including address-arithmetic overflow.
- UTF-8 validity, empty text, multibyte text, and over-capacity assignment.
- Invalid typed writes leaving the target unchanged before their first write;
  separately document possible partial aggregate writes on later native faults.
- Conditional access behavior consistent with existing native predication.
- Exact schema round-trips through saved binaries, including API-only output.
- Stale generation/schema and overlap rejection without guessing or repair.
- Independent instances and Threads; preservation of adjacent reservations.
- Fresh initialization and repeated preparation/continuation without resets.
- Existing U32/I32 programs, raw native forms, actor counters, and the separately
  approved native Amoeba root path.

Simulator results do not establish physical FPGA acceptance. No implementation,
saved design, prepared image, or hardware change is authorized by this document.

## 7. Decisions still requiring review

1. Final grammar for type definitions, arrays, containers, and aggregate values.
2. Whether all proposed first-stage types should ship together or in subsets.
3. Exact checked-access operation ABIs and fault reason reporting.
4. Canonical container byte encoding and compatibility with designer text fields.
5. Maximum schema depth, capacity, generated code size, and operation work bounds.
6. Metadata versioning and how incompatible historical schemas stay inspectable.
7. Which deferred type family, if any, should follow fixed-layout data support.

No pending choice is permission to silently choose a layout for existing data.
