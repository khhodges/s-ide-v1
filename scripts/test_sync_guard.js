#!/usr/bin/env node
'use strict';
/**
 * test_sync_guard.js
 *
 * Tests fail-closed behaviour when test-workflow-config.json is missing or
 * unparseable, validates script-only declarations, and confirms the happy-path
 * produces the expected OK output.
 *
 * Run:  node scripts/test_sync_guard.js
 */

const fs    = require('fs');
const path  = require('path');
const cp    = require('child_process');
const os    = require('os');

const ROOT        = path.resolve(__dirname, '..');
const CONFIG_PATH = path.join(__dirname, 'test-workflow-config.json');
const GUARD_SCRIPT = path.join(__dirname, 'check-run-all-tests-sync.js');
const BACKUP_PATH = CONFIG_PATH + '.bak_synctest';

let pass = 0;
let fail = 0;

function check(label, cond) {
    if (cond) {
        console.log(`PASS  ${label}`);
        pass++;
    } else {
        console.log(`FAIL  ${label}`);
        fail++;
    }
}

function runGuard() {
    return cp.spawnSync(process.execPath, [GUARD_SCRIPT], {
        cwd: ROOT,
        encoding: 'utf8',
    });
}

function withConfig(tempContent, fn) {
    const had = fs.existsSync(CONFIG_PATH);
    const original = had ? fs.readFileSync(CONFIG_PATH, 'utf8') : null;

    if (tempContent === null) {
        if (had) fs.renameSync(CONFIG_PATH, BACKUP_PATH);
    } else {
        fs.writeFileSync(CONFIG_PATH, tempContent, 'utf8');
    }

    try {
        return fn();
    } finally {
        if (tempContent === null) {
            if (had) fs.renameSync(BACKUP_PATH, CONFIG_PATH);
        } else {
            if (original !== null) {
                fs.writeFileSync(CONFIG_PATH, original, 'utf8');
            } else {
                fs.unlinkSync(CONFIG_PATH);
            }
        }
        if (fs.existsSync(BACKUP_PATH)) fs.unlinkSync(BACKUP_PATH);
    }
}

function configWithScriptOnlySuites(scriptOnlySuites) {
    const config = JSON.parse(fs.readFileSync(CONFIG_PATH, 'utf8'));
    config.scriptOnlySuites = scriptOnlySuites;
    return JSON.stringify(config);
}

// ---------------------------------------------------------------------------
// T1 — missing config file: exits 1 with a clear configuration error
// ---------------------------------------------------------------------------
{
    const result = withConfig(null, () => runGuard());

    check('T1: missing config — exit code 1',
        result.status === 1);

    check('T1: missing config — clear error on stderr',
        (result.stderr || '').includes('SYNC CONFIG ERROR') &&
        (result.stderr || '').includes('not found'));
}

// ---------------------------------------------------------------------------
// T2 — corrupt JSON: exits 1 with a clear configuration error
// ---------------------------------------------------------------------------
{
    const result = withConfig('{ this is not valid JSON !!!', () => runGuard());

    check('T2: corrupt JSON — exit code 1',
        result.status === 1);

    check('T2: corrupt JSON — clear error on stderr',
        (result.stderr || '').includes('SYNC CONFIG ERROR') &&
        (result.stderr || '').includes('could not parse'));
}

// ---------------------------------------------------------------------------
// T3 — corrupt schema: exits 1 with a clear configuration error
// ---------------------------------------------------------------------------
{
    const result = withConfig(JSON.stringify({
        infrastructureWorkflows: [],
        scriptOnlySuites: 'not-an-array',
    }), () => runGuard());

    check('T3: corrupt schema — exit code 1',
        result.status === 1);

    check('T3: corrupt schema — clear error on stderr',
        (result.stderr || '').includes('SYNC CONFIG ERROR') &&
        (result.stderr || '').includes('infrastructureWorkflows'));
}

// ---------------------------------------------------------------------------
// T4 — stale script-only declaration: exits 1 and reports the declaration
// ---------------------------------------------------------------------------
{
    const config = configWithScriptOnlySuites(['suite-that-no-longer-exists']);
    const result = withConfig(config, () => runGuard());
    const output = `${result.stdout || ''}\n${result.stderr || ''}`;

    check('T4: stale script-only declaration — exit code 1',
        result.status === 1);

    check('T4: stale script-only declaration — reports missing script registration',
        output.includes('script-only declarations are not') &&
        output.includes('suite-that-no-longer-exists'));
}

// ---------------------------------------------------------------------------
// T5 — script-only declaration with a dedicated workflow: exits 1 and reports it
// ---------------------------------------------------------------------------
{
    const config = configWithScriptOnlySuites(['assembler-tests']);
    const result = withConfig(config, () => runGuard());
    const output = `${result.stdout || ''}\n${result.stderr || ''}`;

    check('T5: script-only declaration with workflow — exit code 1',
        result.status === 1);

    check('T5: script-only declaration with workflow — reports dedicated workflow',
        output.includes('also have') &&
        output.includes('a dedicated workflow in .replit') &&
        output.includes('assembler-tests'));
}

// ---------------------------------------------------------------------------
// T6 — duplicate script-only declaration: exits 1 with a config error
// ---------------------------------------------------------------------------
{
    const config = configWithScriptOnlySuites([
        'sha32-vectors',
        'lambda-exec-tests',
        'sha32-vectors',
        'lambda-exec-tests',
    ]);
    const result = withConfig(config, () => runGuard());
    const output = `${result.stdout || ''}\n${result.stderr || ''}`;

    check('T6: duplicate script-only declaration — exit code 1',
        result.status === 1);

    check('T6: duplicate script-only declaration — clear config error',
        output.includes('SYNC CONFIG ERROR') &&
        output.includes('"scriptOnlySuites" contains duplicate entries') &&
        output.includes('sha32-vectors') &&
        output.includes('lambda-exec-tests'));
}

// ---------------------------------------------------------------------------
// T7 — normal case: exits 0, stdout contains "OK"
// ---------------------------------------------------------------------------
{
    const result = runGuard();

    check('T7: normal case — exit code 0',
        result.status === 0);

    check('T7: normal case — OK line printed',
        (result.stdout || '').includes('OK — all'));
}

// ---------------------------------------------------------------------------
// T8 — command parity, not only suite-name parity. This guard only inspects
// configuration; it must not execute the RETURN suite from inside sync tests.
// ---------------------------------------------------------------------------
{
    const result = cp.spawnSync('python3', [
        path.join(__dirname, 'test_return_trace_workflow_wiring.py'),
    ], { cwd: ROOT, encoding: 'utf8' });
    check('T8: RETURN workflow uses the complete isolated suite without recursion or duplicates',
        result.status === 0);
    if (result.status !== 0) {
        console.error(result.error || result.stderr || result.stdout);
    }
}

// ---------------------------------------------------------------------------
// T9 — hardware faults and frozen incidents must share the isolated runner.
// The wiring guard never launches the real suites (or recurses into sync tests).
// ---------------------------------------------------------------------------
{
    const result = cp.spawnSync('python3', [
        path.join(__dirname, 'test_wukong_hw_fault_workflow_wiring.py'),
    ], { cwd: ROOT, encoding: 'utf8' });
    check('T9: hardware-fault workflow includes frozen incidents without recursion or duplicates',
        result.status === 0);
    if (result.status !== 0) {
        console.error(result.error || result.stderr || result.stdout);
    }
}

// ---------------------------------------------------------------------------
// Summary
// ---------------------------------------------------------------------------
// These direct-run suites must remain registered and explicitly classified.
// Removing an exemption must fail closed, not silently drop its tests.
for (const suite of [
    'mandatory-call-admission-tests',
    'native-memory-queue-tests',
    'save-bind-run-browser-tests',
]) {
    const config = JSON.parse(fs.readFileSync(CONFIG_PATH, 'utf8'));
    check(`T10: ${suite} — explicitly script-only`,
        config.scriptOnlySuites.includes(suite));
    const result = withConfig(configWithScriptOnlySuites(
        config.scriptOnlySuites.filter(name => name !== suite)
    ), () => runGuard());
    check(`T10: ${suite} — missing declaration fails closed`,
        result.status === 1 &&
        (result.stderr || '').includes('have no matching workflow') &&
        (result.stderr || '').includes(suite));
}

// Minimal private registries exercise duplicate detection without modifying the
// checkout's workflows or runner, and never execute any registered command.
function runRegistryFixture(extraWorkflows = '', extraSuites = '') {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), 'sync-registry-'));
    try {
        const scripts = path.join(root, 'scripts');
        fs.mkdirSync(scripts);
        fs.copyFileSync(GUARD_SCRIPT, path.join(scripts, path.basename(GUARD_SCRIPT)));
        fs.writeFileSync(path.join(scripts, 'test-workflow-config.json'), JSON.stringify({
            infrastructureWorkflows: ['app'],
            scriptOnlySuites: ['direct-test'],
        }));
        fs.writeFileSync(path.join(root, '.replit'),
            '[[workflows.workflow]]\nname = "app"\n' +
            '[[workflows.workflow.tasks]]\ntask = "shell.exec"\nargs = "false"\n' +
            '[[workflows.workflow]]\nname = "unit-test"\n' + extraWorkflows);
        fs.writeFileSync(path.join(scripts, 'run-all-tests.sh'),
            'register_suite "unit-test" "false"\n' +
            'register_suite "direct-test" "false"\n' + extraSuites);
        return cp.spawnSync(process.execPath, [path.join(scripts, path.basename(GUARD_SCRIPT))],
            { cwd: root, encoding: 'utf8' });
    } finally {
        fs.rmSync(root, { recursive: true, force: true });
    }
}

{
    const result = runRegistryFixture('', [
        '# register_suite "unit-test" "ignored"',
        'register_suite "${suite}" "ignored"',
        'register_suite "${suite}" "ignored"',
        'launch_suite "unit-test"',
        'run_suite "unit-test"',
    ].join('\n'));
    check('isolated normal registry preserves exemptions, comments, dynamic and legacy calls',
        result.status === 0 && result.stdout.includes('OK — all 1 test workflow'));
}
for (const name of ['unit-test', 'app']) {
    const result = runRegistryFixture(`[[workflows.workflow]]\nname = "${name}"\n`);
    check(`duplicate workflow ${name} fails before classification`,
        result.status === 1 && result.stderr.includes('duplicate workflow names in .replit') &&
        result.stderr.includes(`• ${name}`) && !result.stdout.includes('OK'));
}
for (const name of ['unit-test', 'direct-test']) {
    const result = runRegistryFixture('', `register_suite "${name}" "false"\n`);
    check(`duplicate registration ${name} fails before classification`,
        result.status === 1 &&
        result.stderr.includes('duplicate literal register_suite names in scripts/run-all-tests.sh') &&
        result.stderr.includes(`• ${name}`) && !result.stdout.includes('OK'));
}
{
    const result = runRegistryFixture(
        '[[workflows.workflow]]\nname = "app"\n',
        'register_suite "direct-test" "false"\n');
    check('reports duplicate workflows and registrations together',
        result.status === 1 && result.stderr.includes('• app') &&
        result.stderr.includes('• direct-test'));
}

console.log('');
console.log(`sync-guard tests: ${pass} passed, ${fail} failed`);
if (fail > 0) process.exit(1);
