'use strict';
// Offline canonical compilation only. Never imports server/app, reads saved
// LUMPs, binds Namespace entries, publishes, or changes hardware.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const Compiler = require('../simulator/cloomc_compiler');
const Tokens = require('../simulator/capability_tokens');
const {buildLump,buildApiDefinition} = require('../simulator/lump_builder');
const ROOT = path.resolve(__dirname,'..');
const OUTPUT = path.join(ROOT,'generated-artifacts/next-bitstream-candidates');
const sources = [
    ['physical_memory_manager','simulator/cloomc/physical_memory_manager.cloomc',
        ['Allocate','Release','GetInfo','CanAllocate'],[]],
    ['consolidated_mint','simulator/cloomc/ide.consolidatedMint.cloomc',
        ['CREATE','DESTROY','InstallLump'],['MakeInform','MakeOutform']],
    ['security_regulator','simulator/cloomc/security_regulator.cloomc',
        ['LOADM','SAVEM','SWITCHM','MintM','SetB','IncrementVersion','SetNear','SetFar',
            'MakeInformM','InspectBindingM','InstallLumpM','RetireLumpM'],[]],
    ['tunnel','simulator/cloomc/Tunnel.cloomc',
        ['Register','Request','PollDelivery','ReleaseDelivery'],['Fetch','Call']],
    ['amoeba','simulator/examples/amoeba_loader.cloomc',
        ['Run','EnsureResident','UserStart','Retire','Collect','HandleDelivery'],[]],
    ['amoeba_readonly','simulator/examples/amoeba_readonly_lifecycle.cloomc',[],[]],
    ['amoeba_startup','simulator/cloomc/amoeba_startup.cloomc',['Start'],[]],
];
const sha = bytes => crypto.createHash('sha256').update(bytes).digest('hex');

function compileCandidates({write=false}={}) {
    const hierarchy = JSON.parse(fs.readFileSync(path.join(ROOT,'server/ide-hierarchy.json'),'utf8'));
    const hierarchyCheck = Tokens.validateHierarchyConfiguration(hierarchy);
    if (!hierarchyCheck.ok) throw new Error(hierarchyCheck.error);
    const report = {
        status:'offline-compilation-only', readyForBitstream:false,
        binaryFormat:'raw canonical builder words, little-endian; not a deployment/boot image',
        savedArtifactsModified:false, liveBindingsModified:false,
        candidates:[],
        remainingNativeEvidence:[
            'Outform ingress and original-context resumption under unchanged ISA/RTL',
            'Native completed-binding evidence and exact MakeInformM behavior',
            'Trusted framed REQUEST/DELIVER and borrowed-buffer ownership',
            'General executable installation and complete publication',
            'Retirement reference coverage and safe physical reuse',
            'Bound two-Namespace layout within the approved slot budget',
        ],
    };
    const outputs=[];
    for(const [key,relative,required,unsupported] of sources) {
        const source=fs.readFileSync(path.join(ROOT,relative),'utf8');
        const compiled=new Compiler().compile(source,[]);
        if(compiled.errors.length) {
            report.candidates.push({
                key,source:relative,sourceSha256:sha(source),
                compileErrors:compiled.errors,missingMethods:required,
                explicitlyUnsupported:unsupported,
            });
            continue;
        }
        const lump=buildLump(compiled);
        const bytes=Buffer.alloc(lump.words.length*4);
        lump.words.forEach((w,i)=>bytes.writeUInt32LE(w>>>0,i*4));
        const methods=compiled.methods.map((m,i)=>({
            ordinal:i,name:m.name,visibility:m.visibility,
            implementation:unsupported.includes(m.name)?'explicitly-unsupported':'candidate-unqualified',
        }));
        const names=new Set(methods.filter(m=>m.visibility!=='private').map(m=>m.name));
        const row={
            key,source:relative,abstraction:compiled.abstractionName,
            sourceSha256:sha(source),binarySha256:sha(bytes),
            words:lump.words.length,codeWords:lump.cw,bytes:bytes.length,
            methods,missingMethods:required.filter(n=>!names.has(n)),
            explicitlyUnsupported:unsupported,
            warningCount:compiled.warnings?.length||0,compileErrors:[],
            imports:compiled.capabilities.map(c=>c.name),
            idePermissionErrors:compiled.capabilities.map(c=>Tokens.checkLeafOwnership(c,hierarchy).error).filter(Boolean),
        };
        report.candidates.push(row);
        outputs.push([`${key}.candidate.words.bin`,bytes]);
        outputs.push([`${key}.api.json`,JSON.stringify(buildApiDefinition(compiled,lump.words),null,2)+'\n']);
    }
    report.cleanSourceCompilation=report.candidates.every(c=>!c.compileErrors.length);
    report.cleanCompilation=report.cleanSourceCompilation &&
        report.candidates.every(c=>!c.idePermissionErrors.length);
    if(write) {
        fs.mkdirSync(OUTPUT,{recursive:true});
        // Do not leave a previous binary next to a newly failed source report.
        for(const c of report.candidates.filter(c=>c.compileErrors.length))
            for(const suffix of ['candidate.words.bin','api.json'])
                fs.rmSync(path.join(OUTPUT,`${c.key}.${suffix}`),{force:true});
        for(const [name,bytes] of outputs) fs.writeFileSync(path.join(OUTPUT,name),bytes);
        fs.writeFileSync(path.join(OUTPUT,'build.json'),JSON.stringify(report,null,2)+'\n');
    }
    return report;
}
if(require.main===module) {
    const report=compileCandidates({write:true});
    console.log(JSON.stringify({
        status:report.status,cleanSourceCompilation:report.cleanSourceCompilation,
        cleanCompilation:report.cleanCompilation,
        readyForBitstream:report.readyForBitstream,
        output:path.relative(ROOT,OUTPUT),
        candidates:report.candidates.map(c=>({
            name:c.abstraction,words:c.words,missing:c.missingMethods,
            unsupported:c.explicitlyUnsupported,warnings:c.warningCount,
            compileErrors:c.compileErrors,
            idePermissionErrors:c.idePermissionErrors,
        })),
        remainingNativeEvidence:report.remainingNativeEvidence,
    },null,2));
    if(!report.cleanCompilation) process.exitCode=1;
    else if(process.argv.includes('--require-ready') && !report.readyForBitstream) process.exitCode=2;
}
module.exports={compileCandidates};
