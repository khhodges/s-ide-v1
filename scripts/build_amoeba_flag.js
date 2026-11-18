#!/usr/bin/env node
'use strict';
// Offline portable build only. Never imports server/app or writes server/lumps.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const Compiler = require('../simulator/cloomc_compiler');
const Builder = require('../simulator/lump_builder');
const Ownership = require('../simulator/capability_tokens');
const ROOT = path.resolve(__dirname, '..');
const sha = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const bytesOf = words => {
    const b = Buffer.alloc(words.length * 4);
    words.forEach((w, i) => b.writeUInt32BE(w >>> 0, i * 4));
    return b;
};
const value = (name, register) => ({name, register, kind:'value'});
const payload = {name:'payload', register:'CR1', kind:'capability', rights:[]};

function compileSource(source, contracts = false) {
    const compiled = new Compiler().compile(source, []);
    if (compiled.errors.length) throw Error(JSON.stringify(compiled.errors));
    // Release artifacts must satisfy the same trusted ownership policy as
    // /api/compile. Raw fixture compilation below is not release admission.
    if (contracts) {
        const hierarchy = JSON.parse(fs.readFileSync(path.join(ROOT, 'server/ide-hierarchy.json'), 'utf8'));
        const configuration = Ownership.validateHierarchyConfiguration(hierarchy);
        if (!configuration.ok) throw Error(configuration.error);
        for (const cap of compiled.capabilities) {
            const decision = Ownership.checkLeafOwnership(cap, hierarchy);
            if (decision.error) throw Error(decision.error);
            if (decision.canonical) cap.canonical_leaf = decision.canonical;
        }
    }
    const packed = Builder.buildLump(compiled);
    const api = Builder.buildApiDefinition(compiled, packed.words);
    if (contracts) {
        api.returnConvention = {register:'DR1', description:'0 success; nonzero ordinary failure; HardFault separate'};
        api.profile = 'amoeba-flag-two-thread-eight-entry-v1';
        api.workingTuple = {register:'CR5', reservedOffsets:[1, 2, 3], fields:['head', 'count', 'revision']};
        api.gtTransport = 'Existing ISA SAVE/LOAD semantics; SAVE clears B; LOAD may resolve or HardFault.';
        for (const m of api.methods) {
            m.inputs = m.name === 'Start' ? [] : [value('name', 'DR2')];
            m.returns = {name:'status', register:'DR1'};
            if (['Put', 'Save'].includes(m.name)) m.inputs.push(value('message', 'DR3'), payload);
            if (['Retrieve', 'Save'].includes(m.name)) m.inputs.push(value('operation', 'DR4'));
            if (m.name === 'Save') m.inputs.push(value('revision', 'DR8'));
            if (['Take','Peek','Retrieve'].includes(m.name))
                m.outputs = [value('message', 'DR3'), payload];
            if (m.name === 'Info') m.outputs = [value('count','DR2'), value('capacity','DR3')];
        }
    }
    const words = Builder.embedSelfDefinition(packed.words, api, source, 2, 'cloomc');
    // Portable artifacts contain no destination authority, including row zero.
    if (words.slice(words.length - packed.cc).some(w => w !== 0))
        throw Error('Portable artifact contains a materialized capability');
    return {compiled, api, words, source, bytes:bytesOf(words), cw:packed.cw, cc:packed.cc};
}

function buildArtifacts() {
    return ['amoeba_instances', 'flag_fifo'].map(file => {
        const source = fs.readFileSync(path.join(ROOT, 'simulator/cloomc', file + '.cloomc'), 'utf8');
        const artifact = compileSource(source, true);
        return {...artifact, sourceFile:`simulator/cloomc/${file}.cloomc`};
    });
}

function exportArtifacts(out = path.join(ROOT, 'generated-artifacts/amoeba-flag')) {
    fs.mkdirSync(out, {recursive:true});
    const manifest = {profile:'amoeba-flag-two-thread-eight-entry-v1',
        status:'portable-unbound-native-candidates', installed:false, artifacts:[]};
    for (const a of buildArtifacts()) {
        const name = a.api.name;
        // Canonical locator: first eight hex characters of SHA256(dot-name || bytes).
        const token = sha(Buffer.concat([Buffer.from(name), a.bytes])).slice(0,8);
        const filename = `${name}.1.${token}.lump`;
        fs.writeFileSync(path.join(out, filename), a.bytes);
        fs.writeFileSync(path.join(out, name + '.cloomc'), a.source);
        fs.writeFileSync(path.join(out, name + '.api.json'), JSON.stringify(a.api, null, 2) + '\n');
        manifest.artifacts.push({name, filename, issue:1, token, words:a.words.length,
            codeWords:a.cw, capabilityRows:a.cc, sha256:sha(a.bytes),
            source_sha256:sha(a.source), source:a.sourceFile});
    }
    // Runtime storage templates, NOT additional executable/catalog LUMPs.
    // Their private mutable runtime fields are not an immutable source frame.
    const words = Array(64).fill(0);
    words[0] = (0xF8000000 | 9) >>> 0;
    fs.writeFileSync(path.join(out, 'flag-instance-template.bin'), bytesOf(words));
    fs.writeFileSync(path.join(out, 'manifest.json'), JSON.stringify(manifest, null, 2) + '\n');
    fs.copyFileSync(path.join(ROOT, 'docs/amoeba-flag-native-build.md'), path.join(out, 'README.md'));
    return {out, manifest};
}
if (require.main === module) console.log(JSON.stringify(exportArtifacts(), null, 2));
module.exports = {compileSource, buildArtifacts, exportArtifacts, bytesOf};
