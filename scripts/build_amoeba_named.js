#!/usr/bin/env node
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const Compiler = require('../simulator/cloomc_compiler');
const Builder = require('../simulator/lump_builder');
const Ownership = require('../simulator/capability_tokens');
const C = require('./amoeba_named_contract');
const {amoebaSource} = require('./amoeba_named_source');
const ROOT = path.resolve(__dirname,'..');
const sha = bytes=>crypto.createHash('sha256').update(bytes).digest('hex');
const bytesOf = words=>{
    const b=Buffer.alloc(words.length*4);
    words.forEach((w,i)=>b.writeUInt32BE(w>>>0,i*4));
    return b;
};
function compile(source) {
    // Diagnostic ID is an ordinary register write before the existing trap,
    // not a new fault opcode or a returned status. Native faults are untouched.
    source=source.replace(/^(\s*)HARDFAULT "((?:AMOEBA|QUEUE)_(\d+)[^"]*)"/gm,
        (_,space,text,id)=>`${space}IADD DR1, DR0, #${id}\n    HARDFAULT "${text}"`);
    const compiled=new Compiler().compile(source,[]);
    if(compiled.errors.length) throw Error(JSON.stringify(compiled.errors));
    const hierarchy=JSON.parse(fs.readFileSync(path.join(ROOT,'server/ide-hierarchy.json')));
    for(const cap of compiled.capabilities) {
        const check=Ownership.checkLeafOwnership(cap,hierarchy);
        if(check.error) throw Error(check.error);
        if(check.canonical) cap.canonical_leaf=check.canonical;
    }
    const packed=Builder.buildLump(compiled);
    const api=Builder.buildApiDefinition(compiled,packed.words);
    api.profile=C.PROFILE;
    api.returnConvention={register:'DR1',success:0,empty:1,full:2,hardFault:'separate'};
    api.workingTuple={register:'CR5',offsets:C.WORK};
    api.gtTransport='Native SAVE/LOAD; Outform retrieval HardFaults AMOEBA_107 before external resolution; no M-assisted transport';
    for(const m of api.methods) {
        m.inputs=['Start','Run'].includes(m.name)?[]:[{name:'instanceName',register:'DR2',kind:'value'}];
        if(['Save','Enqueue'].includes(m.name))
            m.inputs.push({name:'message',register:'DR3',kind:'value'},
                {name:'payload',register:'CR1',kind:'capability',rights:[]});
        if(['Retrieve','Save'].includes(m.name))
            m.inputs.push({name:'operation',register:'DR4',kind:'value'},
                {name:'cell',register:'DR5',kind:'value'});
        m.returns={name:'status',register:'DR1'};
        if(['Retrieve','Dequeue','Peek'].includes(m.name))
            m.outputs=[{name:'message',register:'DR3',kind:'value'},
                {name:'payload',register:'CR1',kind:'capability',rights:[]}];
        if(m.name==='GetInfo') m.outputs=[{name:'count',register:'DR2',kind:'value'},
            {name:'capacity',register:'DR3',kind:'value'}];
    }
    const words=Builder.embedSelfDefinition(packed.words,api,source,2,'cloomc');
    if(words.slice(-packed.cc).some(Boolean)) throw Error('Materialized portable authority');
    return {compiled,words,api,source,cw:packed.cw,cc:packed.cc,bytes:bytesOf(words)};
}
function build(contexts) {
    const binding=C.bindings(contexts);
    const amoeba=compile(amoebaSource(binding));
    const queue=compile(fs.readFileSync(path.join(ROOT,'simulator/cloomc/queue_named_instances.cloomc'),'utf8'));
    const built={binding,amoeba,queue};
    built.rtc=require('./amoeba_named_rtc').verifyServices(built);
    return built;
}
function demonstration(binding,thread=binding.contexts[0].thread) {
    const context=binding.contexts.find(c=>c.thread===thread);
    if(!context)throw Error('Unknown demo Thread');
    const statements=context.instances.map((name,i)=>`
    ; ${thread}/${name} resolved at build time, not searched at runtime.
    IADD DR2, DR0, #${C.resolveName(binding,thread,name)}
    IADD DR3, DR0, #${100+i}
    LOAD CR1, NULL
    CALL CR6[ide.Queue], #0
    MCMP DR1, #0
    BRANCHNE demo_failed`).join('\n');
    return compile(`abstraction ide.NamedDemo {
capabilities { SELF E, ide.Queue E }
method Run() {
${statements}
    IADD DR1, DR0, #0
    RETURNAL #0
demo_failed:
    HARDFAULT "QUEUE_202 demonstration enqueue failed"
}
}`);
}
function template() {
    const words=Array(C.WORDS).fill(0);
    words[0]=(0xf8000000|C.CC)>>>0;
    words[3]=C.SCHEMA; words[4]=C.CAPACITY;
    return words;
}
function exportArtifacts(out=path.join(ROOT,'generated-artifacts/amoeba-named')) {
    const built=build();
    fs.mkdirSync(out,{recursive:true});
    const manifest={profile:C.PROFILE,status:'portable-unbound-candidate',
        installed:false,binding:built.binding,rtc:built.rtc,artifacts:[]};
    const demo=demonstration(built.binding);
    for(const a of [built.amoeba,built.queue,demo]) {
        const name=a.api.name, token=sha(Buffer.concat([Buffer.from(name),a.bytes])).slice(0,8);
        const filename=`${name}.1.${token}.lump`;
        fs.writeFileSync(path.join(out,filename),a.bytes);
        fs.writeFileSync(path.join(out,name+'.cloomc'),a.source);
        fs.writeFileSync(path.join(out,name+'.api.json'),JSON.stringify(a.api,null,2)+'\n');
        manifest.artifacts.push({name,filename,token,sha256:sha(a.bytes),
            source_sha256:sha(a.source),words:a.words.length,cw:a.cw,cc:a.cc});
    }
    fs.writeFileSync(path.join(out,'instance-template.bin'),bytesOf(template()));
    fs.writeFileSync(path.join(out,'manifest.json'),JSON.stringify(manifest,null,2)+'\n');
    fs.copyFileSync(path.join(ROOT,'docs/amoeba-named-native.md'),path.join(out,'README.md'));
    return {out,manifest};
}
if(require.main===module) console.log(JSON.stringify(exportArtifacts(),null,2));
module.exports={build,compile,template,exportArtifacts,bytesOf,demonstration};
