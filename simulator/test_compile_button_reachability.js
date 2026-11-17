'use strict';

// Offline regression: late source loading must not leave Compile inaccessible.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const Compiler = require('./cloomc_compiler');
const builder = require('./lump_builder');

const elements = {
    asmEditor: { value: '' },
    langSelector: { value: 'cloomc' },
    editorConsole: { textContent: '', scrollTop: 0 },
};
for (const id of ['btnHamCompile', 'btnToolbarCompile']) {
    elements[id] = {
        disabled: false, dataset: {}, textContent: 'Compile', attributes: {},
        setAttribute(key, value) { this.attributes[key] = value; },
        getAttribute(key) { return this.attributes[key] || ''; },
    };
}
let calls = 0;
let compiledSource;
const context = {
    document: {
        readyState: 'complete',
        getElementById: id => elements[id] || null,
        addEventListener() {},
    },
    window: {},
    smartCompile: async options => {
        calls++;
        compiledSource = options.source;
        assert.equal(options.candidateOnly, true);
        assert.equal(options.skipSavePlan, true);
        const compiled = new Compiler().compile(options.source, []);
        assert.deepEqual(compiled.errors, []);
        const lump = builder.buildLump(compiled);
        assert(lump.words.length > 0);
        return { ok: true };
    },
};
vm.createContext(context);
vm.runInContext(fs.readFileSync(__dirname + '/app-actions.js', 'utf8'), context);

(async () => {
    const actions = context.window.IDEActions;
    for (const id of ['btnHamCompile', 'btnToolbarCompile']) {
        assert.equal(elements[id].disabled, false, `${id} must remain reachable`);
        assert.equal(elements[id].attributes['aria-disabled'], 'false');
    }
    const empty = await actions.compile();
    assert.equal(empty.ok, false);
    assert.equal(calls, 0, 'empty source must not reach the compiler');
    assert.match(elements.editorConsole.textContent, /Enter source before compiling/);

    // Deliberately do NOT dispatch input or call refresh after assigning source.
    const source = fs.readFileSync(__dirname + '/cloomc/security_regulator.cloomc', 'utf8');
    elements.asmEditor.value = source;
    assert.equal(elements.btnToolbarCompile.disabled, false);
    assert.equal(elements.btnHamCompile.disabled, false);
    assert.equal((await actions.compile()).ok, true);
    assert.equal(calls, 1);
    assert.equal(compiledSource, source, 'compile the exact currently visible text');
    assert.equal(elements.asmEditor.value, source, 'never replace the editor draft');
    assert.equal(context.window.IDEActionState.get().saved, null);
    assert.equal(context.window.IDEActionState.get().installed, null);
    console.log('PASS Compile stays reachable after late source loading; native SR compiles without saving/installing');
})().catch(error => { console.error(error); process.exitCode = 1; });
