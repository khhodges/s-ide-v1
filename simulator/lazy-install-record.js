'use strict';
// Historical LLI1 codec: offline tooling only, NOT the selected native SR input.
// Receiver evidence is the selected native direction. NOT admission,
// authentication, native execution, a resolver, or a Namespace writer.
const crypto = require('node:crypto');
const MAGIC = 0x4c4c4931, VERSION = 1, HEADER_WORDS = 32;
const hash = bytes => crypto.createHash('sha256').update(bytes).digest();

function uint(value, label, max = 0xffffffff) {
    if (!Number.isInteger(value) || value < 0 || value > max)
        throw new Error(`${label}: expected unsigned integer <= ${max}`);
    return value;
}
function nonzero(value, label) {
    uint(value, label);
    if (!value) throw new Error(`${label}: zero is reserved`);
    return value;
}
function capacity(maxWords) {
    uint(maxWords, 'maxWords', 0x3fffffff);
    if (maxWords < HEADER_WORDS) throw new Error('maxWords: smaller than record header');
}
function words(value, label, count) {
    if (!Array.isArray(value) || (count !== undefined && value.length !== count))
        throw new Error(`${label}: expected ${count ?? 'an array of'} words`);
    value.forEach((w,i) => uint(w, `${label}[${i}]`));
}
function encodeInstallRecord(input, {maxWords}) {
    capacity(maxWords);
    words(input.namespace, 'namespace', 4);
    words(input.session, 'session', 2);
    if (!input.session.some(Boolean)) throw new Error('session: zero is unestablished');
    uint(input.slot, 'slot', 0xffff);
    if (input.slot < 3) throw new Error('slot: fixed slots are not installation targets');
    uint(input.generation, 'generation', 511);
    nonzero(input.request, 'request');
    nonzero(input.profile, 'profile');
    words(input.payload, 'payload');
    words(input.plan, 'plan');
    if (!input.payload.length) throw new Error('payload: empty installation');
    const length = HEADER_WORDS + input.payload.length + input.plan.length;
    if (length > maxWords) throw new Error('record exceeds receiver capacity');
    const bytes = Buffer.alloc(length * 4);
    const put = (offset, word) => bytes.writeUInt32BE(word, offset * 4);
    [MAGIC, VERSION, length, input.payload.length, ...input.namespace,
        input.slot, input.generation, ...input.session, input.request,
        input.profile, input.plan.length, 0].forEach((w,i) => put(i,w));
    input.payload.forEach((w,i) => put(HEADER_WORDS+i,w));
    input.plan.forEach((w,i) => put(HEADER_WORDS+input.payload.length+i,w));
    hash(bytes.subarray(HEADER_WORDS*4, (HEADER_WORDS+input.payload.length)*4))
        .copy(bytes, 16*4);
    return bytes;
}
function decodeInstallRecord(bytes, {maxWords, supportedProfiles}) {
    capacity(maxWords);
    if (!(supportedProfiles instanceof Set) || !supportedProfiles.size)
        throw new Error('supportedProfiles: explicit nonempty profile set required');
    for (const profile of supportedProfiles) nonzero(profile, 'supported profile');
    if (!Buffer.isBuffer(bytes) || bytes.length % 4 || bytes.length < HEADER_WORDS*4)
        throw new Error('record: truncated or unaligned bytes');
    if (bytes.length/4 > maxWords) throw new Error('record exceeds receiver capacity');
    const get = i => bytes.readUInt32BE(i*4);
    if (get(0)!==MAGIC || get(1)!==VERSION) throw new Error('record magic/schema unsupported');
    const total=get(2), size=get(3), planSize=get(14);
    // JS uses exact integer arithmetic here; the native counterpart must
    // check addition overflow before doing equivalent 32-bit calculations.
    if (!size || total!==bytes.length/4 || HEADER_WORDS+size+planSize!==total)
        throw new Error('record length mismatch');
    if (get(8)<3 || get(8)>0xffff || get(9)>511)
        throw new Error('record target slot/generation invalid');
    if ((!get(10) && !get(11)) || !get(12)) throw new Error('record session/request invalid');
    if (!supportedProfiles.has(get(13))) throw new Error('artifact profile unsupported');
    if (get(15) || Array.from({length:8},(_,i)=>get(24+i)).some(Boolean))
        throw new Error('record reserved words must be zero');
    const payloadBytes=bytes.subarray(HEADER_WORDS*4, (HEADER_WORDS+size)*4);
    const digest=hash(payloadBytes);
    if (!crypto.timingSafeEqual(digest,bytes.subarray(16*4,24*4)))
        throw new Error('payload digest mismatch');
    const readWords = (start,count) => Array.from({length:count},(_,i)=>get(start+i));
    return Object.freeze({
        namespace: Object.freeze(readWords(4,4)),
        slot:get(8), generation:get(9), session:Object.freeze(readWords(10,2)),
        request:get(12), profile:get(13),
        payload:Object.freeze(readWords(HEADER_WORDS,size)),
        plan:Object.freeze(readWords(HEADER_WORDS+size,planSize)),
        payloadDigest:digest.toString('hex'),
    });
}
module.exports = {MAGIC, VERSION, HEADER_WORDS, encodeInstallRecord, decodeInstallRecord};
