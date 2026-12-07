'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const C=require('./cloomc_compiler'),B=require('./lump_builder');
const Codec=require('./lump-api-codec'),Frame=require('./lump-content-frame');
const Guard=require('./symbolic-lump-guard');
const {buildSource}=require('../scripts/pocket_native_source');
function fixture() {
    const source=`abstraction test.Portable {
capabilities { SELF E }
tuples { point { x: I32 = -2147483648; y: U32 = 4294967295; } flag: U32 = 0; }
method Run() {
DREAD DR2, point.x
DWRITE DR3, point.y
DREADEQ DR4, flag
RETURN
}
}`;
    const result=new C().compile(source,[]);assert.deepEqual(result.errors,[]);
    const base=B.buildLump(result),api=B.buildApiDefinition(result,base.words);
    const words=B.embedSelfDefinition(base.words,api,'',0);
    // Manufacture only the OLD, already-supported wire representation for a
    // compatibility fixture. No production writer needs a legacy-output flag.
    const json=Buffer.from(JSON.stringify(api)),cw=base.cw,cc=base.words[0]&255;
    let size=64,n=0;while(size<1+cw+cc+1+Math.ceil(json.length/4)){size*=2;n++;}
    const legacy=Array(size).fill(0);
    legacy[0]=((31<<27)|(n<<23)|(cw<<10)|cc)>>>0;
    base.words.slice(1,cw+1).forEach((w,i)=>legacy[i+1]=w);
    base.words.slice(-cc).forEach((w,i)=>legacy[size-cc+i]=w);
    legacy[cw+1]=(0xAB000000|json.length)>>>0;
    for(let i=0;i<json.length;i++)legacy[cw+2+Math.floor(i/4)]|=json[i]<<((3-i%4)*8);
    return {api,words,legacy:legacy.map(w=>w>>>0)};
}
const copy=x=>JSON.parse(JSON.stringify(x));
async function run() {
    const small=fixture(),original=copy(small.api),packed=Codec.packBindings(original);
    assert.deepEqual(Codec.expandBindings(packed),original);
    assert.deepEqual(small.api,original,'packing does not mutate source');
    assert.deepEqual(Frame.lumpDecodeContentFrameApi(small.words),original);
    assert.deepEqual(Frame.lumpDecodeContentFrameApi(small.legacy),original);
    assert(Guard.validate(small.words).symbolic);
    assert(Guard.validate(small.legacy).symbolic);
    const canonical=Codec.encode(original,{cw:(small.words[0]>>>10)&8191,cc:small.words[0]&255});
    const compactMethodsWords=B.embedSelfDefinition(small.words,canonical,'',0);
    assert.deepEqual(Frame.lumpDecodeContentFrameApi(compactMethodsWords),canonical);
    for(const mutate of [
        t=>t.encoding='future-unknown',t=>t.version=2,
        t=>t.accesses[0][0]=-1,t=>t.accesses[0][0]=9999,
        t=>t.accesses[0][1]=2,t=>t.accesses[0][2]=16,
        t=>t.accesses[0][3]=16,t=>t.accesses[0][4]=0,
        t=>t.accesses[0][5]=1.5,t=>t.accesses.push(copy(t.accesses[0])),
        t=>t.accesses[0].pop(),t=>t.requirements[0][2][0][1]=2,
        t=>t.requirements[0][1]=1,t=>t.unknown='must not disappear',
    ]) {
        const bad=copy(packed);mutate(bad.symbolic_binding.tuples);
        assert.throws(()=>Codec.expandBindings(bad));
    }
    const extended=copy(original);
    extended.symbolic_binding.tuples.accesses[0].futureExtension={proof:'retained'};
    assert.deepEqual(Codec.packBindings(extended),extended,'extensions never disappear');
    const native=new C().compile(buildSource(),[]);
    assert.deepEqual(native.errors,[]);
    const raw=B.buildLump(native),api=B.buildApiDefinition(native,raw.words);
    const compact=Codec.packBindings(api);
    assert.deepEqual(Codec.expandBindings(compact),api);
    const sizes={expanded:Buffer.byteLength(JSON.stringify(api)),stored:Buffer.byteLength(JSON.stringify(compact))};
    assert(sizes.expanded>65535&&sizes.stored<65535);
    const words=B.embedSelfDefinition(raw.words,api,'',0);
    assert.equal(words.length,8192);
    assert.deepEqual(Guard.validate(words).contract,api.symbolic_binding);
    const bytes=Buffer.alloc(words.length*4);
    words.forEach((w,i)=>bytes.writeUInt32BE(w>>>0,i*4));
    const built=require('../scripts/build_pocket_candidate').build();
    assert.equal(built.candidates[0].byteOrder,'big-endian');
    assert.equal(built.candidates[0].portableSha256,
        require('node:crypto').createHash('sha256').update(bytes).digest('hex'));
    const browser=vm.createContext({TextEncoder,TextDecoder,Uint8Array,console});
    for(const file of ['lump-api-contract.js','lump-api-codec.js','named-tuples.js','lump-content-frame.js'])
        vm.runInContext(fs.readFileSync('simulator/'+file,'utf8'),browser);
    const fromBrowser=browser.LumpApiCodec.packBindings(api);
    assert.deepEqual(copy(fromBrowser),compact);
    const canonicalHeader={cw:raw.cw,cc:raw.words[0]&255};
    assert.deepEqual(copy(browser.LumpApiCodec.encode(api,canonicalHeader)),
        Codec.encode(api,canonicalHeader),'oversized canonical serialization uses the same lossless encoding');
    const frame=await browser.lumpBuildContentFrame(api,'',{profile:'api'});
    assert.equal(frame.frameWords[0]&65535,sizes.stored);
    assert.deepEqual(copy(browser.lumpDecodeContentFrameApi(words)),api);
    console.log('PASS lossless binding rows: native byte limit, all records, legacy, malformed input and browser parity',sizes);
}
if(process.argv.includes('--fixture'))console.log(JSON.stringify(fixture()));
else if(require.main===module)run().catch(e=>{console.error(e);process.exitCode=1;});
module.exports={fixture};
