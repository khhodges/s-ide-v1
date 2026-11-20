'use strict';
const {fixture}=require('./taxi_fixture');
const artifacts=require('../generated-artifacts/taxi-demo/programs.json');
// The UI receives neither simulator memory nor writable descriptors. Reads return
// detached values. Only device-input delivery and bounded CPU advancement escape.
window.TaxiDemo=Object.freeze({
    create(){
        throw Error('Taxi demonstration is not qualified: native cleanup testing found CR5 reads/writes reaching the protected Thread stack. Implementation is paused pending the boundary decision.');
        /* Retain the draft controller for the resumed implementation.
        const f=fixture({artifacts});
        return Object.freeze({
            advance(count=2500){
                if(!Number.isInteger(count)||count<1||count>30000)throw Error('Invalid step budget');
                f.run(count);
                // Diagnostic prose/history is not architectural task state.
                f.s.output='';
                return f.snapshot();
            },
            event:(id,value)=>f.event(id,value),
            snapshot:()=>f.snapshot()
        });
        */
    }
});
