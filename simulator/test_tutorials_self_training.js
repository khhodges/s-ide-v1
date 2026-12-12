'use strict';

const assert = require('assert');
const fs = require('fs');
const path = require('path');

const TutorialNav = require('./tutorial-nav.js');

// 1. Audit all 12 tutorial source files for stale teaching
const tutorialFiles = [
    'fpga_threads_tutorial.js',
    'sliderule_tutorial.js',
    'cloomc_tutorial.js',
    'security_tutorial.js',
    'thread_tutorial.js',
    'abstraction_tutorial.js',
    'namespace_tutorial.js',
    'secure_boot_tutorial.js',
    'english_loops_tutorial.js',
    'english_string_tutorial.js',
    'english_contact_tutorial.js',
    'tutorial.js'
];

for (const file of tutorialFiles) {
    const src = fs.readFileSync(path.join(__dirname, file), 'utf8');
    // Must not contain active assembly examples of ELOADCALL / XLOADCALL / XLOADLAMBDA
    assert(!/^\s*(ELOADCALL|XLOADCALL|XLOADLAMBDA)\b/m.test(src),
        `${file} still contains an active ELOADCALL/XLOADCALL/XLOADLAMBDA instruction line`);
    assert(!/CRC-16/i.test(src), `${file} still contains obsolete CRC-16 reference`);
    assert(!/Tang Nano/i.test(src), `${file} still contains obsolete Tang Nano reference`);
    assert(!/\bunforgeable\b/i.test(src), `${file} still contains prohibited "unforgeable" claim`);
    assert(!/\bimpossible\b/i.test(src), `${file} still contains prohibited "impossible" claim`);
    assert(!/\bguaranteed\b/i.test(src), `${file} still contains prohibited "guaranteed" claim`);
}

// 2. Verify TutorialNav curriculum and step-linking behavior
assert.strictEqual(TutorialNav.CURRICULUM.length, 11, 'Expected 11 lessons in self-training curriculum');
assert.strictEqual(TutorialNav.CURRICULUM[0].id, 'fpgathreads', 'First lesson must be fpgathreads');

// Minimal DOM mock for TutorialNav.attach + enhance + stepForward/stepBack
function makeNode(tag) {
    return {
        tagName: tag,
        className: '',
        id: '',
        innerHTML: '',
        style: { cssText: '', display: '' },
        dataset: {},
        children: [],
        appendChild(c) { this.children.push(c); return c; },
        remove() {},
        querySelector(sel) {
            if (sel === '.sr-wrapper') return this._wrapper || null;
            if (sel === '.sr-header') return this._header || null;
            if (sel === '.sr-body') return this._body || null;
            if (sel === '.tut-step-pills') return this.children.find(c => c.className === 'tut-step-pills') || null;
            if (sel === '.tut-selftrain-footer') return this.children.find(c => c.className === 'tut-selftrain-footer') || null;
            return null;
        }
    };
}

const headerNode = makeNode('div');
const bodyNode = makeNode('div');
const wrapperNode = makeNode('div');
wrapperNode._header = headerNode;
wrapperNode._body = bodyNode;
const viewNode = makeNode('div');
viewNode._wrapper = wrapperNode;

const selectedTutorials = [];
const switchedViews = [];
global.document = {
    body: makeNode('body'),
    getElementById: (id) => (id === 'tutorialView' ? viewNode : null),
    createElement: (tag) => makeNode(tag)
};
global.window = global;
global.selectTutorial = (id) => selectedTutorials.push(id);
global.switchView = (v) => switchedViews.push(v);
global.switchMathMode = () => {};

const fakeTut = {
    currentStep: -1,
    steps: [{ title: 'Step One — Intro' }, { title: 'Step Two — Finish' }],
    render() {
        headerNode.children = [];
        bodyNode.children = [];
    }
};

TutorialNav.attach(fakeTut, 'sliderule');
assert.strictEqual(fakeTut.currentStep, 0, 'attach() must auto-start at step 0 instead of -1');

fakeTut.render('tutorialView');
const pills = headerNode.children.find(c => c.className === 'tut-step-pills');
const footer = bodyNode.children.find(c => c.className === 'tut-selftrain-footer');
assert(pills && pills.innerHTML.includes('1. Step One') && pills.innerHTML.includes('2. Step Two'),
    'TutorialNav must inject clickable step pills');
assert(footer && footer.children.some(c => c.innerHTML.includes('Practice in IDE')),
    'TutorialNav must inject Practice in IDE action bar');

// Stepping forward past last step advances to next curriculum lesson ('cloomc')
TutorialNav.goToStep('sliderule', 1);
assert.strictEqual(fakeTut.currentStep, 1);
TutorialNav.stepForward('sliderule');
assert.deepStrictEqual(selectedTutorials, ['cloomc'], 'Advancing past final step should open next lesson');

// Stepping back from step 0 returns to previous curriculum lesson ('fpgathreads')
TutorialNav.goToStep('sliderule', 0);
TutorialNav.stepBack('sliderule');
assert.deepStrictEqual(selectedTutorials, ['cloomc', 'fpgathreads'], 'Stepping back from step 0 should open previous lesson');

// Launching an IDE action switches view and shows return pill
TutorialNav.launchIdeAction('sliderule', 0);
assert.strictEqual(switchedViews[0], 'editor', 'First Slide Rule IDE action should open Code Editor');
assert(global.document.body.children.some(c => c.id === 'tutorialReturnPill'),
    'Launching an IDE action must show floating Return to Tutorial pill');

console.log('test_tutorials_self_training: ALL PASSED');
