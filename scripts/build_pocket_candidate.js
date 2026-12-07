'use strict';
// Inert software build only. Never imports the server, writes a library row,
// changes a Namespace, creates approval evidence or contacts hardware.
const fs=require('node:fs');
const path=require('node:path');
const crypto=require('node:crypto');
const Compiler=require('../simulator/cloomc_compiler');
const Builder=require('../simulator/lump_builder');
const Codec=require('../simulator/lump-api-codec');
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
        const json=JSON.stringify(api),stored=JSON.stringify(Codec.packBindings(api));
        const entry={name:compiled.abstractionName,sourceSha256:sha(source),
            apiSha256:sha(json),sourceBytes:Buffer.byteLength(source),apiBytes:Buffer.byteLength(json),
            storedApiBytes:Buffer.byteLength(stored),storedApiSha256:sha(stored),
            executableWords:lump.cw,executableCeiling:ceiling,
            namedHeapWords:compiled.tupleRequirements.reduce((s,t)=>s+t.fields.length,0),
            relocationSites:api.symbolic_binding.tuples.accesses.length,
            packagedWords:null,packagingError:null,sourceProfiles:{}};
        if(lump.cw>ceiling)throw new Error(`${key} executable ceiling exceeded`);
        try {
            const words=Builder.embedSelfDefinition(lump.words,api,'',0);
            entry.packagedWords=words.length;
            // Still unbound portable words, not an installed executable.
            const bytes=Buffer.alloc(words.length*4);
            // Canonical library LUMPs are big-endian. Little-endian conversion
            // belongs to a later, explicit destination image/transport step.
            words.forEach((w,i)=>bytes.writeUInt32BE(w>>>0,i*4));
            entry.byteOrder='big-endian';
            entry.portableSha256=sha(bytes);
            files.push([`${key}.portable.lump`,bytes]);
        }catch(error){
            entry.packagingError=error.message;
            report.blockers.push({stage:'portable-content-frame',name:entry.name,
                reason:error.message,requiredBytes:entry.apiBytes,maximumBytes:65535});
        }
        files.push([`${key}.cloomc`,source],[`${key}.api.json`,json+'\n']);
        for(const [profile,tier] of [['compact',1],['full',2]]) {
            try {
                const companion=Builder.embedSelfDefinition(lump.words,api,source,tier);
                entry.sourceProfiles[profile]={words:companion.length,
                    flags:(companion[lump.cw+1]>>>16)&255};
            }catch(error){
                entry.sourceProfiles[profile]={error:error.message};
                report.blockers.push({stage:'source-retention-profile',name:entry.name,
                    profile,reason:error.message});
            }
        }
        report.candidates.push(entry);
    }
    // Successful framing alone would not certify saving, binding or an image.
    report.portablePackagingReady=report.candidates.every(c=>c.packagedWords!==null);
    report.sourceRetentionReady=report.candidates.every(c=>
        Object.values(c.sourceProfiles).every(p=>!p.error));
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
