'use strict';
// Offline specialization only: these bindings become ordinary native code and
// portable C-list imports. This module never dispatches a running service.
const PROFILE = 'amoeba-local-named-instances-v1';
const SCHEMA = 701;
const CAPACITY = 4;
const WORDS = 64;
const CC = 5;
const WORK = {revision:1, meta0:2, meta1:3};
const DEFAULT_CONTEXTS = [
    {thread:'ide.ThreadA', instances:['Work', 'Events']},
    {thread:'ide.ThreadB', instances:['Work', 'Events']},
    {thread:'ide.ThreadC', instances:['Work', 'Events']},
];
function bindings(contexts = DEFAULT_CONTEXTS) {
    if (!Array.isArray(contexts) || !contexts.length) throw Error('No contexts');
    const seen = new Set(), rows = [{name:'SELF', rights:'E'}], entries = [], roots=[];
    for (const context of contexts) {
        if (!/^ide\.[A-Za-z]\w*$/.test(context.thread) || seen.has(context.thread))
            throw Error('Invalid or duplicate Thread binding');
        seen.add(context.thread);
        if (!Array.isArray(context.instances) || !context.instances.length ||
            new Set(context.instances).size !== context.instances.length ||
            context.instances.some(n=> !/^[A-Za-z]\w*$/.test(n)))
            throw Error('Invalid or duplicate compile-time instance names');
        const threadRow = rows.length;
        rows.push({name:context.thread, rights:''});
        const entryRow=rows.length;
        rows.push({name:context.thread+'_Entry',rights:'E'});
        roots.push({thread:context.thread,threadRow,entryRow});
        for (const [selector, name] of context.instances.entries()) {
            const stem = `${context.thread}_${name}`;
            const dataRow = rows.length;
            rows.push({name:stem+'Data', rights:'RW'}, {name:stem+'Caps', rights:'LS'});
            entries.push({thread:context.thread, name, selector, threadRow, dataRow,
                capRow:dataRow+1, words:WORDS, schema:SCHEMA, capacity:CAPACITY});
        }
    }
    const supervisorRow=rows.length;
    rows.push({name:'Boot.Thread',rights:''});
    if (rows.length > 255) throw Error('Amoeba C-list exceeds native row capacity');
    return {rows, entries, contexts, roots, supervisorRow};
}
function resolveName(binding,thread,name){
    const row=binding.entries.find(e=>e.thread===thread&&e.name===name);
    if(!row)throw Error(`Undeclared instance name ${thread}/${name}`);
    return row.selector;
}
module.exports = {PROFILE, SCHEMA, CAPACITY, WORDS, CC, WORK, DEFAULT_CONTEXTS, bindings, resolveName};
