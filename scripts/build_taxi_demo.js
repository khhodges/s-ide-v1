#!/usr/bin/env node
'use strict';
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const {compileSource}=require('./build_amoeba_flag');
const S=require('../simulator/taxi_sources'),Thread=require('../simulator/thread_design');
const out=path.resolve(__dirname,'../generated-artifacts/taxi-demo');
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
async function build(){
    // Only this script writes here. Remove superseded builds so the directory
    // holds exactly the current candidate bytes and nothing stale.
    fs.rmSync(out,{recursive:true,force:true});
    fs.mkdirSync(out,{recursive:true});
    const sources=S.sources(Thread.layout(512,128).heapWords);
    const programs={},manifest={status:'isolated-native-demonstration',installed:false,
        qualification:'Disposable simulator only; not live adoption or physical qualification',artifacts:[]};
    for(const [key,source]of Object.entries(sources)){
        const a=compileSource(source);
        programs[key]={words:a.words,cc:a.cc,cw:a.cw};
        const filename=`${a.api.name}.1.${sha(Buffer.concat([Buffer.from(a.api.name),a.bytes])).slice(0,8)}.lump`;
        fs.writeFileSync(path.join(out,filename),a.bytes);
        fs.writeFileSync(path.join(out,key+'.cloomc'),source);
        fs.writeFileSync(path.join(out,key+'.api.json'),JSON.stringify(a.api,null,2));
        manifest.artifacts.push({key,filename,sha256:sha(a.bytes),source_sha256:sha(source),words:a.words.length});
    }
    fs.writeFileSync(path.join(out,'programs.json'),JSON.stringify(programs));
    fs.writeFileSync(path.join(out,'manifest.json'),JSON.stringify(manifest,null,2));
    await require('esbuild').build({
        entryPoints:[path.resolve(__dirname,'../simulator/taxi_browser_entry.js')],
        bundle:true,platform:'browser',format:'iife',define:{global:'globalThis'},
        outfile:path.resolve(__dirname,'../simulator/taxi-demo/runtime.generated.js'),
        plugins:[{name:'offline-only-browser',setup(build){
            build.onResolve({filter:/^(node:assert\/strict)$/},()=>({path:'assert',namespace:'taxi-shim'}));
            build.onResolve({filter:/^node:crypto$/},()=>({path:'crypto',namespace:'taxi-crypto'}));
            build.onLoad({filter:/.*/,namespace:'taxi-crypto'},()=>({contents:'module.exports={webcrypto:globalThis.crypto};'}));
            build.onResolve({filter:/build_amoeba_flag|cloomc_compiler\.js|^fs$|^path$|^crypto$/},
                args=>({path:args.path,namespace:'taxi-offline'}));
            build.onLoad({filter:/.*/,namespace:'taxi-offline'},()=>({
                contents:'module.exports=new Proxy(function(){throw Error("Offline-only dependency");},{get(){throw Error("Offline-only dependency");}});'
            }));
            build.onLoad({filter:/.*/,namespace:'taxi-shim'},()=>({contents:`
function assert(v,m){if(!v)throw Error(m||'Native taxi invariant failed');}
assert.equal=(a,b,m)=>assert(a===b,m||'Native taxi equality invariant failed');
module.exports=assert;`}));
        }}]
    });
    console.log(JSON.stringify(manifest,null,2));
    return manifest;
}
if(require.main===module)build().catch(e=>{console.error(e);process.exitCode=1;});
module.exports={build};
