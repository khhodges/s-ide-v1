'use strict';
// Compare unchanged-boundary test outcomes with the checked-in engine.
// Load baseline source in an isolated child module; never edit/checkout files,
// import the server, or touch saved library/hardware state.
const {spawnSync}=require('node:child_process');
const path=require('node:path');
const tests=[
    'simulator/test_return_keep_mask.js',
    'tests/simulator/sim_return_cr6_l_perm.js',
    'tests/simulator/sim_return_fetch_lump.js',
    'simulator/test_return_cr14_trace.js',
    'simulator/test_alice_thread_methods.js',
    'simulator/test_fault_recovery.js',
    'simulator/test_lazy_resolve_pending.js',
    'simulator/test_return_protected_validation.js',
];
const bootstrap=`
const Module=require('node:module'),cp=require('node:child_process'),path=require('node:path');
const filename=path.resolve('simulator/simulator.js');
const source=cp.execFileSync('git',['show','HEAD:simulator/simulator.js'],{encoding:'utf8',maxBuffer:5000000});
const m=new Module(filename,module);m.filename=filename;m.paths=Module._nodeModulePaths(path.dirname(filename));
require.cache[filename]=m;m._compile(source,filename);require(path.resolve(process.argv[1]));
`;
function run(test,baseline) {
    const p=spawnSync(process.execPath,baseline?['-e',bootstrap,test]:[test],
        {encoding:'utf8',timeout:60000,maxBuffer:1000000});
    const output=(p.stdout||'')+(p.stderr||'');
    return {status:p.status,error:p.error?.code||null,
        // Capture assertion outcomes rather than stack line numbers, which
        // necessarily shift when production code changes.
        evidence:output.split('\n').filter(l=>/RESULTS:|passed,.*failed|^FAIL|^Error:|^AssertionError/.test(l))};
}
let changed=0;
for(const test of tests) {
    const baseline=run(test,true),current=run(test,false);
    const same=JSON.stringify(baseline)===JSON.stringify(current);
    if(!same)changed++;
    console.log(JSON.stringify({test,baseline,current,same}));
}
if(changed)process.exitCode=1;
