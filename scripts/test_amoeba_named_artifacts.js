'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const crypto=require('node:crypto');
const Compiler=require('../simulator/cloomc_compiler');
const Builder=require('../simulator/lump_builder');
const {exportArtifacts}=require('./build_amoeba_named');
const sha=x=>crypto.createHash('sha256').update(x).digest('hex');
const out=fs.mkdtempSync(path.join(os.tmpdir(),'amoeba-named-'));
const live=path.join(__dirname,'../server/lumps/manifest.json');
const original=sha(fs.readFileSync(live));
try{
    const {manifest}=exportArtifacts(out);
    assert.equal(manifest.installed,false);
    assert.equal(manifest.artifacts.length,3);
    assert.equal(manifest.binding.entries.length,6);
    for(const row of manifest.artifacts){
        const bytes=fs.readFileSync(path.join(out,row.filename));
        assert.equal(sha(bytes),row.sha256);
        assert.equal(sha(Buffer.concat([Buffer.from(row.name),bytes])).slice(0,8),row.token);
        const words=Array.from({length:bytes.length/4},(_,i)=>bytes.readUInt32BE(i*4));
        const cw=(words[0]>>>10)&8191,cc=words[0]&255;
        assert.equal(1<<(((words[0]>>>23)&15)+6),words.length);
        assert.equal(cw,row.cw);assert.equal(cc,row.cc);
        assert(words.slice(-cc).every(w=>w===0),'no bound portable authority');
        let p=1+cw;
        const frame=words[p++];
        assert.equal(frame>>>24,0xab);
        const apiLength=frame&0xffff;
        const api=JSON.parse(bytes.subarray(p*4,p*4+apiLength).toString('utf8'));
        p+=Math.ceil(apiLength/4);
        const length=words[p++];
        const source=bytes.subarray(p*4,p*4+length).toString('utf8');
        assert.equal(source,fs.readFileSync(path.join(out,row.name+'.cloomc'),'utf8'));
        assert.equal(sha(source),row.source_sha256);
        assert.deepEqual(api,JSON.parse(fs.readFileSync(path.join(out,row.name+'.api.json'))));
        const c=new Compiler().compile(source,[]);
        assert.deepEqual(c.errors,[]);
        const rebuilt=Builder.buildLump(c);
        assert.deepEqual(rebuilt.words.slice(1,1+cw),words.slice(1,1+cw),
            'exported source compiles to exact executable bytes');
        assert(p+Math.ceil(length/4)<=words.length-cc);
    }
    const template=fs.readFileSync(path.join(out,'instance-template.bin'));
    assert.equal(template.length,256);
    assert.equal(template.readUInt32BE(12),701);
    assert.equal(template.readUInt32BE(16),4);
    assert(template.subarray(59*4).every(x=>x===0));
    assert.equal(sha(fs.readFileSync(live)),original,'live manifest untouched');
    console.log('PASS portable source/API/code roundtrip, hashes, allocation, zero grants and no live mutation');
}finally{fs.rmSync(out,{recursive:true,force:true});}
