'use strict';
// Independent exact-rational reference is TEST ONLY, never served to the CM.
const assert=require('node:assert/strict');
const {execute}=require('./test_pocket_native');
const Codec=require('../../scripts/r1_value_codec');
const Values=require('../../simulator/pocket-values');
const pow=n=>10n**BigInt(n);
function reference(op,a,b) {
    let n,d=1n,q;
    const x=Codec.decode(Values.literal(a),1).value,y=Codec.decode(Values.literal(b),1).value;
    const am=x.mantissa*(x.negative?-1n:1n),bm=y.mantissa*(y.negative?-1n:1n);
    if(op==='Add'||op==='Subtract') {
        q=Math.min(x.exponent,y.exponent)-9;
        n=am*pow(x.exponent-9-q)+(op==='Add'?bm:-bm)*pow(y.exponent-9-q);
    } else if(op==='Multiply') { n=am*bm; q=x.exponent+y.exponent-18; }
    else { if(!bm)return {status:3}; n=am;d=bm;q=x.exponent-y.exponent; }
    if(d<0n){d=-d;n=-n;}
    const negative=n<0n;if(negative)n=-n;
    if(!n)return {status:0,words:Codec.encodeDecimal({mantissa:0n,exponent:0})};
    let exponent=n.toString().length-d.toString().length+q;
    const cmp=e=>q-e>=0?n*pow(q-e)>=d:n>=d*pow(e-q);
    while(!cmp(exponent))exponent--;
    while(cmp(exponent+1))exponent++;
    const scale=q+9-exponent;
    const numerator=n*(scale>=0?pow(scale):1n),denominator=d*(scale<0?pow(-scale):1n);
    let mantissa=numerator/denominator;const rem=numerator%denominator;
    if(rem*2n>denominator||(rem*2n===denominator&&mantissa%2n))mantissa++;
    if(mantissa===10000000000n){mantissa/=10n;exponent++;}
    if(exponent>99)return {status:4};if(exponent< -99)return {status:5};
    return {status:0,words:Codec.encodeDecimal({negative,mantissa,exponent})};
}
let seed=0x127fcafe;
function random(){seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed;}
function operand() {
    const m=1000000000n+BigInt(random())*3n%9000000000n;
    const e=Number(random()%199)-99;
    return `${random()%2?'-':''}${m}e${e-9}`;
}
let cases=0;
for(const op of ['Add','Subtract','Multiply','Divide']) {
    const inputs=Array.from({length:24},()=>[operand(),operand()]).concat([
        ['9.999999999e99','1e90'], ['1.000000001','1'],['1','1.000000001'],
        ['1','2000000000'],['1.000000001','2'],['0','1e-99'],['-1e-99','0'],
        ['9.999999999','9.999999999'], ['-9.999999999e-99','1e-99'],
    ]);
    for(const [a,b] of inputs) {
        if(process.env.POCKET_TEST_PROGRESS) console.log(`case ${cases+1}: ${op}(${a},${b})`);
        const expected=reference(op,a,b),{sim}=execute(op,a,b);
        assert.equal(sim.dr[1],expected.status,`${op}(${a},${b}) status`);
        if(!expected.status) assert.deepEqual(Array.from(sim.dr.slice(2,4)),expected.words,
            `${op}(${a},${b}) exact rational comparison`);
        cases++;
    }
}
console.log(`PASS ${cases} exact-rational differential native arithmetic cases`);
