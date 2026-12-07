'use strict';
// Exercise the existing source frame, not a new whole-file or runtime format.
const assert=require('node:assert/strict');
const zlib=require('node:zlib');
const {Duplex}=require('node:stream');
const Compiler=require('./cloomc_compiler');
const Builder=require('./lump_builder');
const Codec=require('./lump-api-codec');
const Contract=require('./lump-api-contract');
const Frame=require('./lump-content-frame');
const {buildSource}=require('../scripts/pocket_native_source');

// Node 20 lacks deflate-raw Web Streams. Adapt its native zlib stream for the
// production browser decoder; actual browsers use their native implementation.
global.DecompressionStream=class {
    constructor(format) {
        assert.equal(format,'deflate-raw');
        return Duplex.toWeb(zlib.createInflateRaw());
    }
};
async function run() {
    const source=buildSource(),compiled=new Compiler().compile(source,[]);
    assert.deepEqual(compiled.errors,[]);
    const base=Builder.buildLump(compiled),api=Builder.buildApiDefinition(compiled,base.words);
    const snapshot=JSON.stringify(api);
    const canonical=Codec.encode(api,{cw:base.cw,cc:base.words[0]&255});
    assert(Buffer.byteLength(Contract.serialize(canonical,{cw:base.cw,cc:1}))<65536);
    assert.deepEqual(Codec.expand(canonical,base.words).symbolic_binding,api.symbolic_binding,
        'the real compiler serialization path retains every binding record');
    const apiOnly=Builder.embedSelfDefinition(base.words,api,'',0);
    assert.deepEqual(Builder.embedSelfDefinition(base.words,api,source,0),apiOnly);
    for(const [tier,flags,expected] of [
        [1,0x05,Builder.stripComments(source,api.language)],
        [2,0x07,source],
    ]) {
        const words=Builder.embedSelfDefinition(base.words,api,source,tier);
        assert(words.length<=32768);
        assert.equal((words[base.cw+1]>>>16)&255,flags);
        assert.deepEqual(words.slice(1,base.cw+1),base.words.slice(1,base.cw+1));
        assert.deepEqual(words.slice(-(base.words[0]&255)),base.words.slice(-(base.words[0]&255)));
        assert.deepEqual(Frame.lumpDecodeContentFrameApi(words),api);
        const recovered=await Frame.lumpInspectContentFrameSource(words);
        assert.equal(recovered.status,'source',recovered.error);
        assert.equal(recovered.source,expected);
    }
    const tiny=new Compiler().compile('abstraction test.Small {\nmethod Run() {\nRETURN\n}\n}',[]);
    assert.deepEqual(tiny.errors,[]);
    const small=Builder.buildLump(tiny),smallApi=Builder.buildApiDefinition(tiny,small.words);
    for(const tier of [1,2]) {
        const words=Builder.embedSelfDefinition(small.words,smallApi,'// retained\nRETURN',tier);
        assert.equal((words[small.cw+1]>>>16)&255,tier===1?1:3,
            'already fitting output remains uncompressed');
    }
    const prefix='// π🙂\r\n',suffix='\r\n';
    const remainder=128*1024-Buffer.byteLength(prefix+suffix);
    const unicode=prefix+'é'.repeat(Math.floor(remainder/2))+(remainder%2?'a':'')+suffix;
    assert.equal(Buffer.byteLength(unicode),128*1024);
    const unicodeWords=Builder.embedSelfDefinition(small.words,smallApi,unicode,2);
    assert.equal((unicodeWords[small.cw+1]>>>16)&255,7);
    assert.equal((await Frame.lumpInspectContentFrameSource(unicodeWords)).source,unicode);
    const noise=require('node:crypto').randomBytes(200000).toString('hex');
    assert.throws(()=>Builder.embedSelfDefinition(small.words,smallApi,noise,2),/does not fit/);
    assert.throws(()=>Builder.embedSelfDefinition(small.words,
        {...smallApi,padding:'x'.repeat(65536)},source,2),/API definition size out of range/);
    assert.equal(JSON.stringify(api),snapshot);
    console.log('PASS bounded source fallback: existing flags, exact Full/Compact recovery, canonical compiler API, unchanged code/C-list/API-only, preserved fitting output and limits');
}
run().catch(error=>{console.error(error);process.exitCode=1;});
