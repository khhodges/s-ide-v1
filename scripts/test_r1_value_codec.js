'use strict';
const assert = require('node:assert/strict');
const {TYPES:T, TypedValueError, encode, decode, encodeDecimal, encodeKey,
    encodeString} = require('./r1_value_codec');
const MASK = (1n << 56n) - 1n;
// Independent serial CRC recurrence; production uses polynomial long division.
function crc(type, payload) {
    const message = (BigInt(type) << 56n) | payload;
    let r = 0;
    for (let bit = 58; bit >= -5; bit--) {
        const incoming = bit < 0 ? 0 : Number((message >> BigInt(bit)) & 1n);
        const top = r & 16;
        r = ((r << 1) | incoming) & 31;
        if (top) r ^= 5;
    }
    return r;
}
function raw(type, payload) {
    return [type * 2**29 + crc(type, payload) * 2**24 + Number(payload >> 32n),
        Number(payload & 0xffffffffn)];
}
function pair(word) { return [Number(word >> 32n), Number(word & 0xffffffffn)]; }
function word(words) { return (BigInt(words[0]) << 32n) | BigInt(words[1]); }
function rejects(words, code, expected) {
    const before = [...words];
    assert.throws(() => decode(words, expected),
        e => e instanceof TypedValueError && e.code === code);
    assert.deepEqual(words, before, 'Validation must never repair input');
}
const zero = encodeDecimal({mantissa:0n});
assert.deepEqual(zero, [0x32000000, 0]);
assert.deepEqual(encode(T.Binary56, 0n), [0x41000000, 0]);
assert.deepEqual(encode(T.Binary56, MASK), [0x4cffffff, 0xffffffff]);
assert.deepEqual(encodeKey('A'), [0x71000000, 0x41]);
assert.deepEqual(encodeString('HELLO'), [0x9a48454c, 0x4c4f0000]);
for (const negative of [false, true])
    for (const exponent of [-99, -1, 0, 1, 99]) {
        const args = {negative, mantissa:1234567890n, exponent};
        assert.deepEqual(decode(encodeDecimal(args)).value, args);
    }
for (const mantissa of [1000000000n, 9999999999n])
    assert.equal(decode(encodeDecimal({mantissa, exponent:99})).value.mantissa, mantissa);
for (let key = 65; key <= 90; key++)
    assert.equal(decode(encodeKey(String.fromCharCode(key))).value, String.fromCharCode(key));
for (const text of ['', ' ', 'A', 'HELLO', 'abc XYZ', '1234567'])
    assert.equal(decode(encodeString(text)).value, text);
for (let byte = 32; byte <= 126; byte++)
    assert.equal(decode(encodeString(String.fromCharCode(byte))).value, String.fromCharCode(byte));
for (const value of [0n, 1n, MASK]) {
    assert.equal(decode(encode(T.Binary56, value)).value, value);
    const escape = decode(encode(T.Escape, value));
    assert.equal(escape.value, value);
    assert.equal(escape.opaque, true);
}
for (const type of [0, 6, 7]) rejects(raw(type, 0n), 'UNSUPPORTED_TYPE');
rejects(zero, 'TYPE_MISMATCH', T.String);
rejects([zero[0] ^ 1, zero[1]], 'CHECK', T.String); // CRC precedes type.
for (let digit = 0; digit < 12; digit++)
    rejects(raw(T.Decimal10, 0x1000000000n | (0xan << BigInt(digit*4))), 'DECIMAL_DIGIT');
for (const shift of [48n, 52n])
    for (let sign = 2n; sign <= 15n; sign++)
        rejects(raw(T.Decimal10, 0x1000000000n | (sign << shift)), 'DECIMAL_SIGN');
for (const payload of [1n, 0x10000000000000n, 0x00010000000000n, 0x01001000000000n])
    rejects(raw(T.Decimal10, payload), 'DECIMAL_CANONICAL');
for (const payload of [0n, 0x40n, 0x5bn, 0x141n]) rejects(raw(T.Key, payload), 'KEY_ENCODING');
for (const payload of [0x41004200000000n, 0x1f000000000000n, 0x7f000000000000n])
    rejects(raw(T.String, payload), 'STRING_ENCODING');
for (const input of [[], [0], [0,0,0], [-1,0], [2**32,0], [0,NaN],
    [0,1.5], [0,'0'], [0,0n]]) rejects(input, 'WORD_PAIR');
for (const payload of [-1n, 1n<<56n, 1, NaN])
    assert.throws(() => encode(T.Binary56, payload), RangeError);
for (const input of ['a', 'AA', '', 'é']) assert.throws(() => encodeKey(input), RangeError);
for (const input of ['12345678', 'A\0B', '\n', 'é'])
    assert.throws(() => encodeString(input), RangeError);
for (const args of [{mantissa:1n}, {mantissa:0n,negative:true}, {mantissa:0n,exponent:1},
    {mantissa:10000000000n}, {mantissa:1000000000n,exponent:100}])
    assert.throws(() => encodeDecimal(args));
// CRC-only classification: malformed payload validation must not inflate coverage.
function syndrome(words) {
    const type = words[0] >>> 29;
    const payload = (BigInt(words[0] & 0xffffff) << 32n) | BigInt(words[1]);
    return crc(type, payload) ^ ((words[0] >>> 24) & 31);
}
const signatures = Array.from({length:64}, (_,i) => syndrome(pair(1n << BigInt(i))));
assert(signatures.every(Boolean), 'Every single-bit error has a nonzero syndrome');
assert.equal(signatures.flatMap((s,i) => signatures.slice(i+1).filter(t => t===s)).length, 35);
const fixtures = [zero, encodeDecimal({mantissa:9999999999n,negative:true,exponent:-99}),
    encode(T.Binary56, MASK), encodeKey('Z'), encodeString('abc XYZ'), encode(T.Escape, 0x123456789abcden)];
for (const fixture of fixtures) {
    assert.deepEqual(raw(decode(fixture).type, decode(fixture).payload), fixture);
    const original = word(fixture);
    for (let i = 0; i < 64; i++) rejects(pair(original ^ (1n<<BigInt(i))), 'CHECK');
    let undetected = 0;
    for (let i = 0; i < 64; i++) for (let j = i+1; j < 64; j++) {
        const changed = pair(original ^ (1n<<BigInt(i)) ^ (1n<<BigInt(j)));
        if (syndrome(changed)) rejects(changed, 'CHECK');
        else undetected++;
    }
    assert.equal(undetected, 35);
}
// A concrete double-bit corruption can become another valid Binary56 value.
const binary = encode(T.Binary56, 0n);
const changed = pair(word(binary) ^ 1n ^ (1n<<31n));
assert.notEqual(decode(changed).value, decode(binary).value);
console.log('PASS R1 offline codec: type/canonical/vector tests; six fixtures × 64 single and 2,016 double flips.');
console.log('CRC detects 64/64 single and 1,981/2,016 double flips; 35 double patterns escape. No native Hard Fault execution claimed.');
