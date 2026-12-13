'use strict';

const assert = require('assert');
const fs = require('fs');
const path = require('path');

const { FpgaThreadsTutorial } = require('./fpga_threads_tutorial.js');

// Minimal DOM stub
let renderedHtml = '';
const elements = {
    tutorialView: {
        set innerHTML(v) { renderedHtml = v; },
        get innerHTML() { return renderedHtml; }
    },
    fpgaTutLiveSessionBody: { innerHTML: '' },
    fpgaTutHardwareStatus: { innerHTML: '' },
    fpgaArchModal: { innerHTML: '', style: { display: 'none', borderColor: '' } }
};

global.document = {
    getElementById: (id) => elements[id] || null
};
global.window = {
    MathSessionBridge: {
        getSnapshot: () => ({
            activeThreadName: 'HP35.Session (Thread 1)',
            activeSession: 'hp35',
            changeCount: 3,
            hp35Heap: { x: '5' },
            replHeap: { ans: { text: '27' }, tax: { text: '1.08' } },
            lastChangeNote: 'Switched to HP35.Session'
        })
    },
    HP35PocketBridge: {
        fetchFpgaStatus: async () => ({
            connectionReady: true,
            bridgeConnected: true,
            deviceUid: '20250619ac5c01',
            genesisState: 'ready',
            imageCheck: { label: 'PocketFPGACompactCandidate', match: 'pocket' }
        })
    }
};

async function run() {
    const tut = new FpgaThreadsTutorial();
    assert.strictEqual(tut.steps.length, 8, 'Expected 8 tutorial steps');

    // Step through all 8 steps and verify rendering
    let allContent = '';
    for (let i = 0; i < tut.steps.length; i++) {
        tut.goToStep(i);
        assert.strictEqual(tut.currentStep, i);
        assert(renderedHtml.includes(`${i + 1} / 8`), `Progress indicator missing on step ${i + 1}`);
        allContent += '\n' + renderedHtml;
    }

    // Core topics present
    assert(allContent.includes('Boot.Thread'), 'Must explain Boot.Thread');
    assert(allContent.includes('HP35.Session'), 'Must explain HP35.Session');
    assert(allContent.includes('REPL.Session'), 'Must explain REPL.Session');
    assert(allContent.includes('calculator.Pocket'), 'Must explain shared calculator.Pocket');
    assert(allContent.includes('PocketFPGACompactCandidate'), 'Must explain PocketFPGACompactCandidate');
    assert(allContent.includes('ide.SecurityRegulator'), 'Must explain ide.SecurityRegulator');
    assert(allContent.includes('CR5'), 'Must explain CR5 Heap confinement');
    assert(allContent.includes('<svg'), 'Must include inline architecture SVG');

    // Security wording policy check (no unverified absolute claims)
    assert(!/\bunforgeable\b/i.test(allContent), 'Must not use prohibited absolute claim "unforgeable"');
    assert(!/\bimpossible\b/i.test(allContent), 'Must not use prohibited absolute claim "impossible"');
    assert(!/\bguaranteed\b/i.test(allContent), 'Must not use prohibited absolute claim "guaranteed"');

    // Mouseover modals for all 6 architecture diagram modules
    const expectedModules = [
        ['ui1', 'abstraction ui.HP35Keypad', 'HP35.Session E'],
        ['ui2', 'abstraction ui.PureMathConsole', 'REPL.Session E'],
        ['thread1', 'abstraction Boot.Thread', 'ide.SecurityRegulator E'],
        ['thread2', 'abstraction HP35.Session', 'calculator.Pocket E'],
        ['thread3', 'abstraction REPL.Session', 'calculator.Pocket E'],
        ['pocket', 'abstraction calculator.Pocket', 'capabilities { SELF E }']
    ];
    for (const [modId, abstrHeader, capText] of expectedModules) {
        assert(allContent.includes(`showArchModal('${modId}')`), `SVG must wire mouseover modal for ${modId}`);
        tut.showArchModal(modId);
        assert.strictEqual(elements.fpgaArchModal.style.display, 'block', `Modal should open for ${modId}`);
        assert(elements.fpgaArchModal.innerHTML.includes(abstrHeader), `${modId} modal must show ${abstrHeader}`);
        assert(elements.fpgaArchModal.innerHTML.includes(capText), `${modId} modal must show ${capText}`);
        assert(elements.fpgaArchModal.innerHTML.includes('Demo Namespace Abstraction'), `${modId} modal must include item-by-item breakdown`);
        assert(elements.fpgaArchModal.innerHTML.includes('Well-Formed CLOOMC Abstraction'), `${modId} modal must include well-formed CLOOMC`);
        assert(!/\b(unforgeable|impossible|guaranteed)\b/i.test(elements.fpgaArchModal.innerHTML), `${modId} modal must follow security wording policy`);
    }
    tut.hideArchModal(true);
    assert.strictEqual(elements.fpgaArchModal.style.display, 'none', 'Modal should hide cleanly');

    // Live status refresh populates both live boxes
    await tut.refreshLiveStatus();
    assert(elements.fpgaTutLiveSessionBody.innerHTML.includes('HP35.Session'), 'Live session box updated');
    assert(elements.fpgaTutHardwareStatus.innerHTML.includes('20250619ac5c01'), 'Live FPGA box updated');

    // Step forward wraps around cleanly; stepBack stops at 0
    tut.goToStep(7);
    tut.stepForward();
    assert.strictEqual(tut.currentStep, 0);
    tut.stepBack();
    assert.strictEqual(tut.currentStep, 0);

    // Wiring checks in index.html, app-shell.js, app-tools.js
    const indexHtml = fs.readFileSync(path.join(__dirname, 'index.html'), 'utf8');
    const appShell = fs.readFileSync(path.join(__dirname, 'app-shell.js'), 'utf8');
    const appTools = fs.readFileSync(path.join(__dirname, 'app-tools.js'), 'utf8');
    assert(indexHtml.includes('tutSelect-fpgathreads'), 'index.html selector button missing');
    assert(indexHtml.includes('fpga_threads_tutorial.js'), 'index.html script tag missing');
    assert(appShell.includes("let activeTutorial = 'fpgathreads';"), 'app-shell.js default tutorial must be fpgathreads');
    assert(appShell.includes("if (!startView) startView = 'tutorial';"), 'app-shell.js default startView must be tutorial');
    assert(appShell.includes("activeTutorial === 'fpgathreads'"), 'app-shell.js dispatch missing');
    assert(appTools.includes("which === 'fpgathreads'"), 'app-tools.js selectTutorial branch missing');

    console.log('test_fpga_threads_tutorial: ALL PASSED');
}

run().catch((err) => {
    console.error(err);
    process.exit(1);
});
