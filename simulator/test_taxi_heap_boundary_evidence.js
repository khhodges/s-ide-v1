'use strict';
// Native regression for the formerly reproducible saved-frame escape.
const assert=require('node:assert/strict');
const {fixture,BASE}=require('./taxi_fixture');
function probe(instructions){
    const f=fixture({transform:{task:source=>source.replace(
        'method Run() {',`method Run() {\n${instructions}\n HALT`)}});
    f.run(3000);
    return f;
}
function evidence(){
    for(const offset of [354,478]){
        for(const op of ['DREAD','DWRITE']){
            const f=probe(` IADD DR2, DR0, #731\n ${op} DR2, CR5, #${offset}`);
            assert(f.fault,`${op} offset ${offset} must fault`);
            assert.equal(f.fault.type,'RANGE',`${op} offset ${offset}: ${f.fault.type} ${f.fault.message}`);
            assert.equal(f.s.memory[BASE.thread0+496],f.installed.root0.gt,
                'saved caller identity must remain intact');
            assert.equal(f.s.dr[2],731,'denied read must not change its destination');
            assert.equal(f.s.mElevation,false);
        }
    }
    for(const offset of [0,353]){
        const f=probe(` IADD DR2, DR0, #731\n DWRITE DR2, CR5, #${offset}\n DREAD DR3, CR5, #${offset}`);
        assert.equal(f.fault,null);
        assert(f.s.halted);
        assert.equal(f.s.dr[3],731);
    }
    return {status:'PASS: heap endpoints allowed; stack and saved-frame reads/writes denied'};
}
if(require.main===module)console.log(JSON.stringify(evidence(),null,2));
module.exports={evidence};
