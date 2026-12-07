'use strict';
// Inert software build only. Never imports the server, writes a library row,
// changes a Namespace, creates approval evidence or contacts hardware.
const fs=require('node:fs');
const path=require('node:path');
const crypto=require('node:crypto');
const Compiler=require('../simulator/cloomc_compiler');
const Builder=require('../simulator/lump_builder');
const {buildSource}=require('./pocket_native_source');
const sha=data=>crypto.createHash('sha256').update(data).digest('hex');
function build({output=null}={}) {
    const sources=[
        ['pocket',buildSource(),4096],
        ['example',fs.readFileSync(path.join(__dirname,'../simulator/cloomc/pocket_v1_named_values.cloomc'),'utf8'),512],
    ];
    const report={format:'church-pocket-build-report/v1',
        status:'blocked',imageReady:false,savedLibraryChanged:false,
        namespaceBindingsChanged:false,hardwareChanged:false,candidates:[],blockers:[]};
    const files=[];
    for(const [key,source,ceiling] of sources) {
        const compiled=new Compiler().compile(source,[]);
        if(compiled.errors.length)throw new Error(JSON.stringify(compiled.errors));
        const lump=Builder.buildLump(compiled),api=Builder.buildApiDefinition(compiled,lump.words);
        const json=JSON.stringify(api);
        const entry={name:compiled.abstractionName,sourceSha256:sha(source),
            apiSha256:sha(json),sourceBytes:Buffer.byteLength(source),apiBytes:Buffer.byteLength(json),
            executableWords:lump.cw,executableCeiling:ceiling,
            namedHeapWords:compiled.tupleRequirements.reduce((s,t)=>s+t.fields.length,0),
            relocationSites:api.symbolic_binding.tuples.accesses.length,
            packagedWords:null,packagingError:null};
        if(lump.cw>ceiling)throw new Error(`${key} executable ceiling exceeded`);
        try {
            const words=Builder.embedSelfDefinition(lump.words,api,'',0);
            entry.packagedWords=words.length;
            // Still unbound portable words, not an installed executable.
            const bytes=Buffer.alloc(words.length*4);
            words.forEach((w,i)=>bytes.writeUInt32LE(w>>>0,i*4));
            entry.portableSha256=sha(bytes);
            files.push([`${key}.portable.lump`,bytes]);
        }catch(error){
            entry.packagingError=error.message;
            report.blockers.push({stage:'portable-content-frame',name:entry.name,
                reason:error.message,requiredBytes:entry.apiBytes,maximumBytes:65535});
        }
        files.push([`${key}.cloomc`,source],[`${key}.api.json`,json+'\n']);
        report.candidates.push(entry);
    }
    // Successful framing alone would not certify saving, binding or an image.
    if(!report.blockers.length)report.status='portable-framing-only';
    if(output) {
        const root=path.resolve(__dirname,'..','generated-artifacts');
        const dest=path.resolve(output);
        if(!dest.startsWith(root+path.sep))throw new Error('Use a dedicated generated-artifacts subdirectory.');
        fs.mkdirSync(dest,{recursive:true});
        // Remove only stale outputs belonging to this builder, never user data.
        for(const key of ['pocket','example'])
            fs.rmSync(path.join(dest,`${key}.portable.lump`),{force:true});
        for(const [name,data] of files)fs.writeFileSync(path.join(dest,name),data);
        fs.writeFileSync(path.join(dest,'build-report.json'),JSON.stringify(report,null,2)+'\n');
    }
    return report;
}
if(require.main===module) {
    const report=build({output:path.resolve(__dirname,'../generated-artifacts/pocket-v1-review')});
    console.log(JSON.stringify(report,null,2));
    if(report.blockers.length)process.exitCode=2;
}
module.exports={build};
