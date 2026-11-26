'use strict';
// Explicit simulator-only preparation. No dispatch or access control at runtime.
(function(root) {
    const sessions = new WeakMap();
    const same = (a,b) => JSON.stringify(a) === JSON.stringify(b);
    function assertIdle(sim) {
        const controlPlane = root._canPrepareSavedArtifactWhileIdle;
        if (typeof window !== 'undefined' && typeof controlPlane !== 'function')
            throw new Error('Wait for the IDE execution controls before preparing tuples. No bytes changed.');
        if (sim.running || sim.walkActive || sim._bootPrefetchPromise ||
                sim.awaitingLump || sim._pendingResolves?.size ||
                (typeof _simRunActive !== 'undefined' && _simRunActive) ||
                (typeof walkRunning !== 'undefined' && walkRunning) ||
                (typeof bootAnimating !== 'undefined' && bootAnimating) ||
                (typeof _idx1AdmissionInFlight !== 'undefined' && _idx1AdmissionInFlight) ||
                (typeof controlPlane === 'function' && !controlPlane()) ||
                root.SimulationPreparation?.isBusy?.() ||
                root.DesignSimulation?.isBusy?.())
            throw new Error('Stop Run or Walk and wait for boot/preparation to finish before preparing tuples. No bytes changed.');
    }
    function snapshot(sim, plan) {
        const t = plan.target;
        const thread = sim.readNSEntry(t.slot), ns = sim.readNSEntry(0);
        if (!thread || !ns || thread.gtSeq !== t.sequence || ns.gtSeq !== t.namespaceSequence ||
                (thread.label && thread.label !== t.name) || (ns.label && ns.label !== t.namespaceName))
            throw new Error('Simulator Thread/Namespace binding changed; load a matching disposable context. No bytes changed.');
        const base = thread.word0_location, header = sim.memory[base] >>> 0;
        if ((header >>> 27) !== 31 || ((header >>> 8) & 3) !== 2 ||
                (64 << ((header >>> 23) & 15)) !== plan.sizeWords ||
                ((header >>> 10) & 8191) !== plan.stackWords ||
                (thread.word1_limit & 0x1fffff) + 1 < plan.sizeWords ||
                base + plan.sizeWords > sim.NS_TABLE_BASE)
            throw new Error('Simulator Thread geometry differs from the approved reservation. No bytes changed.');
        if (!Array.isArray(plan.words) || !Array.isArray(plan.canonicalWords) ||
                plan.words.length !== plan.canonicalWords.length)
            throw new Error('Invalid private executable plan.');
        for (const w of plan.writes)
            if (!Number.isInteger(w.offset) || w.offset < 0 || w.offset >= plan.heapWords ||
                    !Number.isInteger(w.value) || w.value < 0 || w.value > 0xffffffff)
                throw new Error('Tuple initialization exceeds approved heap geometry.');
        // Native data writes may set F / invalidate content seals. Those are
        // runtime values, not a new Thread generation or geometry.
        return {threadBase:base, descriptor:[thread.word0_location,thread.word1_limit & 0x1fffff,thread.gtSeq],
            namespace:[ns.word0_location,ns.word1_limit & 0x1fffff,ns.gtSeq], epoch:sim._tuplePreparationEpoch || 0};
    }
    function freeSlot(sim) {
        for (let slot = sim.MAX_NS_ENTRIES - 1; slot >= 11; slot--)
            if (!sim.readNSEntry(slot) && !sim.symbolicEntryAt(slot)) return slot;
        throw new Error('No empty simulator Namespace slot for a private executable copy.');
    }
    function codePlacement(sim, size) {
        const spans = [];
        for (let slot = 0; slot < sim.MAX_NS_ENTRIES; slot++) {
            const e = sim.readNSEntry(slot);
            // Namespace enclosure is not a separately allocated data body.
            if (e && slot !== 0 && e.word0_location < sim.NS_TABLE_BASE)
                spans.push([e.word0_location, e.word0_location + (e.word1_limit & 0x1fffff) + 1]);
        }
        for (let base = size; base + size <= sim.NS_TABLE_BASE; base += size) {
            if (spans.some(([lo,hi]) => base < hi && base + size > lo)) continue;
            if (sim.memory.subarray(base,base+size).some(w => w !== 0)) continue;
            return base;
        }
        throw new Error('No disjoint empty simulator memory range fits the private executable.');
    }
    function review(sim, plan) {
        assertIdle(sim);
        const context = snapshot(sim,plan);
        let session = sessions.get(sim);
        if (!session || session.memory !== sim.memory || session.epoch !== context.epoch)
            session = {memory:sim.memory, epoch:context.epoch, records:[]};
        const previous = session.records.find(r => r.targetSlot === plan.target.slot && r.instance === plan.instance);
        if (previous) {
            if (previous.bindingHash !== plan.bindingHash || !same(previous.context,context) ||
                    previous.codeSlot !== plan.codeSlot || !same(previous.words,plan.words))
                throw new Error('Existing instance binding is stale or incompatible; preparation will not reset it.');
            const e = sim.readNSEntry(previous.codeSlot);
            if (!e || e.gtSeq !== plan.codeSequence || e.word0_location !== previous.codeBase ||
                    !same(Array.from(sim.memory.slice(previous.codeBase,previous.codeBase+plan.words.length)),plan.words))
                throw new Error('Prepared executable changed; no tuple was repaired or reinitialized.');
            return {plan, context, session, previous, changes:[], codeBase:previous.codeBase};
        }
        if (sim.readNSEntry(plan.codeSlot) || sim.symbolicEntryAt(plan.codeSlot))
            throw new Error('Choose an empty simulator slot for this explicit private executable copy.');
        const changes = plan.writes.map(w => ({address:context.threadBase+plan.heapStart+w.offset,
            before:sim.memory[context.threadBase+plan.heapStart+w.offset] >>> 0, after:w.value}));
        for (const c of changes) {
            if (c.before !== 0) throw new Error('Reservation contains untracked runtime data; preparation will not overwrite it.');
            if (session.records.some(r => r.addresses.includes(c.address)))
                throw new Error('Reservation overlaps an already prepared local instance.');
        }
        const codeBase = codePlacement(sim,plan.words.length);
        return {plan, context, session, changes, codeBase};
    }
    function prepare(sim, reviewed) {
        // Recompute all preconditions after human review. No async work between
        // this comparison and publication, and no partial heap writes on error.
        const fresh = review(sim,reviewed.plan);
        if (!same(fresh.context,reviewed.context) || fresh.codeBase !== reviewed.codeBase ||
                !same(fresh.changes,reviewed.changes))
            throw new Error('Simulator changed during review; review again. Nothing was initialized.');
        if (fresh.previous) return {initialized:false, changedWords:0, codeSlot:fresh.plan.codeSlot};
        const {plan,context,session,codeBase,changes} = fresh;
        assertIdle(sim);
        sim.withNamespaceWrite('explicit reviewed local tuple preparation', () => {
            sim.writeNSEntry(plan.codeSlot, codeBase, plan.words.length-1,
                0, 0, 1, plan.codeSequence, 0,
                sim.createGT(plan.codeSequence,plan.codeSlot,{E:1},1) >>> 0);
        });
        sim.memory.set(plan.words,codeBase);
        const compiler = typeof module !== 'undefined' && module.exports
            ? require('./cloomc_compiler') : (typeof CLOOMCCompiler !== 'undefined' ? CLOOMCCompiler : null);
        const guard = typeof module !== 'undefined' && module.exports
            ? require('./symbolic-lump-guard') : root.SymbolicLumpGuard;
        const contract = guard && guard.embedded(plan.canonicalWords);
        if (compiler && contract && contract.tuples &&
                compiler.rememberTupleDerivative(plan.canonicalWords,plan.words,contract.tuples.accesses))
            sim.registerNativeFaultDiagnostics(plan.words.slice(1,1+((plan.words[0]>>>10)&8191)),codeBase+1,true);
        changes.forEach(c => { sim.memory[c.address] = c.after; });
        sim.nsLabels[plan.codeSlot] = plan.instance;
        session.records.push({instance:plan.instance,targetSlot:plan.target.slot,
            bindingHash:plan.bindingHash,context,codeSlot:plan.codeSlot,codeBase,
            words:plan.words.slice(),addresses:changes.map(c => c.address)});
        sessions.set(sim,session);
        return {initialized:true,changedWords:changes.filter(c=>c.before!==c.after).length,
            reservedWords:changes.length,codeSlot:plan.codeSlot,codeBase,
            entryGT:sim.createGT(plan.codeSequence,plan.codeSlot,{E:1},1) >>> 0};
    }
    function existingSlot(sim, target, instance) {
        const s = sessions.get(sim);
        if (!s || s.epoch !== (sim._tuplePreparationEpoch || 0) || s.memory !== sim.memory) return null;
        const r = s.records.find(r=>r.targetSlot===target.slot && r.instance===instance);
        return r ? r.codeSlot : null;
    }
    const api = {assertIdle,review,prepare,freeSlot,existingSlot};
    if (typeof module !== 'undefined' && module.exports) module.exports = api;
    else root.TuplePreparation = api;
})(typeof globalThis !== 'undefined' ? globalThis : this);
