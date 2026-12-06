'use strict';
// Offline reference codec only. Not loaded by the IDE, compiler or simulator.
// A TypedValueError is a host validation rejection, NOT a native CM Hard Fault.
const TYPES = Object.freeze({Decimal10: 1, Binary56: 2, Key: 3, String: 4, Escape: 5});
const MASK56 = (1n << 56n) - 1n;
class TypedValueError extends Error {
    constructor(code) {
        super(`R1 typed value rejected: ${code}`);
        this.name = 'TypedValueError';
        this.code = code;
    }
}
function reject(code) { throw new TypedValueError(code); }
function payloadBits(payload) {
    if (typeof payload !== 'bigint' || payload < 0n || payload > MASK56)
        throw new RangeError('Payload must be an unsigned 56-bit BigInt');
}
function checksum(type, payload) {
    let remainder = ((BigInt(type) << 56n) | payload) << 5n;
    for (let bit = 63n; bit >= 5n; bit--)
        if (remainder & (1n << bit)) remainder ^= 0x25n << (bit - 5n);
    return Number(remainder);
}
function bcd(value, digits) {
    let result = 0;
    for (let i = digits - 1; i >= 0; i--) {
        const digit = Number((value >> BigInt(i * 4)) & 15n);
        if (digit > 9) reject('DECIMAL_DIGIT');
        result = result * 10 + digit;
    }
    return result;
}
function validatePayload(type, payload) {
    if (!Object.values(TYPES).includes(type)) reject('UNSUPPORTED_TYPE');
    if (type === TYPES.Decimal10) {
        const negative = Number(payload >> 52n);
        const exponentNegative = Number((payload >> 48n) & 15n);
        if (negative > 1 || exponentNegative > 1) reject('DECIMAL_SIGN');
        const mantissa = bcd(payload & ((1n << 40n) - 1n), 10);
        const exponent = bcd((payload >> 40n) & 255n, 2);
        if ((mantissa === 0 && payload !== 0n) ||
            (mantissa !== 0 && mantissa < 1000000000) ||
            (exponent === 0 && exponentNegative))
            reject('DECIMAL_CANONICAL');
        return Object.freeze({negative: !!negative, mantissa: BigInt(mantissa),
            exponent: exponentNegative ? -exponent : exponent});
    }
    if (type === TYPES.Key) {
        if (payload < 0x41n || payload > 0x5an) reject('KEY_ENCODING');
        return String.fromCharCode(Number(payload));
    }
    if (type === TYPES.String) {
        let ended = false;
        let text = '';
        for (let i = 6; i >= 0; i--) {
            const byte = Number((payload >> BigInt(i * 8)) & 255n);
            if (byte === 0) { ended = true; continue; }
            if (ended || byte < 0x20 || byte > 0x7e) reject('STRING_ENCODING');
            text += String.fromCharCode(byte);
        }
        return text;
    }
    // Escape is opaque: no extension identifier layout or interpretation yet.
    return payload;
}
function encode(type, payload) {
    payloadBits(payload);
    validatePayload(type, payload);
    return Object.freeze([
        Number((BigInt(type) << 29n) |
            (BigInt(checksum(type, payload)) << 24n) | (payload >> 32n)),
        Number(payload & 0xffffffffn)
    ]);
}
function decode(words, expectedType) {
    if (!Array.isArray(words) || words.length !== 2 ||
        !words.every(w => Number.isInteger(w) && w >= 0 && w <= 0xffffffff))
        reject('WORD_PAIR');
    const type = words[0] >>> 29;
    const payload = (BigInt(words[0] & 0xffffff) << 32n) | BigInt(words[1]);
    if (checksum(type, payload) !== ((words[0] >>> 24) & 31)) reject('CHECK');
    if (!Object.values(TYPES).includes(type)) reject('UNSUPPORTED_TYPE');
    if (expectedType !== undefined && expectedType !== type) reject('TYPE_MISMATCH');
    const value = validatePayload(type, payload);
    return Object.freeze({type, payload, value, opaque: type === TYPES.Escape});
}
function packedBCD(integer, digits) {
    return BigInt('0x' + integer.toString().padStart(digits, '0'));
}
function encodeDecimal({negative = false, mantissa, exponent = 0}) {
    if (typeof negative !== 'boolean' || typeof mantissa !== 'bigint' ||
        mantissa < 0n || mantissa > 9999999999n ||
        !Number.isInteger(exponent) || exponent < -99 || exponent > 99)
        throw new RangeError('Decimal needs a boolean sign, ten-digit BigInt mantissa and exponent -99..99');
    return encode(TYPES.Decimal10, (BigInt(negative) << 52n) |
        (BigInt(exponent < 0) << 48n) |
        (packedBCD(Math.abs(exponent), 2) << 40n) | packedBCD(mantissa, 10));
}
function encodeKey(key) {
    if (typeof key !== 'string' || !/^[A-Z]$/.test(key))
        throw new RangeError('Key must be one uppercase A-Z character');
    return encode(TYPES.Key, BigInt(key.charCodeAt(0)));
}
function encodeString(text) {
    if (typeof text !== 'string' || !/^[\x20-\x7e]{0,7}$/.test(text))
        throw new RangeError('String must contain zero to seven printable ASCII characters');
    let payload = 0n;
    for (let i = 0; i < 7; i++)
        payload = (payload << 8n) | BigInt(i < text.length ? text.charCodeAt(i) : 0);
    return encode(TYPES.String, payload);
}
module.exports = Object.freeze({TYPES, TypedValueError, encode, decode,
    encodeDecimal, encodeKey, encodeString});
