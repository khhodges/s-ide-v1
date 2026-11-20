"""Feed unchanged software output to the maintained RTL instruction decoder."""
import json
from pathlib import Path
import subprocess

from amaranth.sim import Simulator
from hardware.decoder import ChurchDecoder
from hardware.hw_types import ChurchOpcode


def test_all_switch_compiler_paths_decode_required_zero_target():
    root = Path(__file__).resolve().parents[2]
    # Assembly frontend, native CLOOMC, and IDX1 all delegate to the assembler.
    script = r"""
const assert = require('node:assert/strict');
const Assembler = require('./simulator/assembler');
const Compiler = require('./simulator/cloomc_compiler');
const rows = [];
for (const [text, source, index] of [
    ['SWITCH CR15, CR6, #1', 6, 0x10],
    ['SWITCH CR6, #1023', 6, 0x3ff0],
    ['SWITCH CR15, CR6[1]', 6, 0x10],
    ['SWITCH CR15, Peer', 6, 0x10],
    ['SWITCH CR15, Annotation, CR6, #1', 6, 0x10],
    ['SWITCH CR1, DR15-1023', 1, 0x7fff],
    ['SWITCH CR15, CR11, DR2+3', 11, 0x32],
]) {
    const asm = new Assembler();
    asm.setClistSlots({Peer: 1});
    const direct = asm.assemble(text);
    assert.deepEqual(direct.errors, [], text);
    const canonical = asm.disassemble(direct.words[0]);
    assert.equal(new Assembler().assemble(canonical).words[0], direct.words[0]);
    const idx = asm.assemble(text, {profile: 'IDX1', layout: {
        extents: [{startWord: 1, endWord: 2, kind: 'code'}],
        dispatch: [], fastEntry: 1,
    }});
    assert.deepEqual(idx.errors, [], text);
    const sourceText = 'abstraction test.Switch {\ncapabilities { SELF E, test.Peer }\nmethod Run {\n' +
        text.replace(/\bPeer\b/g, 'test.Peer') + '\nRETURN\n}\n}';
    const front = new Compiler().compile('; Language: Assembly\n' + sourceText, []);
    assert.equal(front.language, 'assembly');
    const native = new Compiler().compile(sourceText, []);
    for (const result of [front, native]) assert.deepEqual(result.errors, [], text);
    const words = [direct.words[0], idx.words[0],
        front.methods[0].code[0], native.methods[0].code[0]];
    for (const word of words) {
        assert.equal(word >>> 0, direct.words[0] >>> 0, text);
        rows.push({word: word >>> 0, source, index});
    }
}
console.log(JSON.stringify(rows));
"""
    rows = json.loads(subprocess.check_output(["node", "-e", script], cwd=root, text=True))
    dut = ChurchDecoder()

    async def bench(ctx):
        ctx.set(dut.instr_valid, 1)
        for row in rows:
            ctx.set(dut.instruction, row["word"])
            await ctx.delay(1e-9)
            assert ctx.get(dut.exec_enable)
            assert not ctx.get(dut.fault_valid)
            assert ctx.get(dut.church_op) == ChurchOpcode.SWITCH
            assert ctx.get(dut.cr_dst) == 0
            assert ctx.get(dut.cr_src) == row["source"]
            assert ctx.get(dut.immediate) == row["index"]

    sim = Simulator(dut)
    sim.add_testbench(bench)
    sim.run()
