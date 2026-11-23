"""Software-only two-cycle composition for the disposable closed image."""
import re
import json
import subprocess

from hardware.native_reuse_delivery import sources


def instruction_map(source, base):
    """Compiler source locations for observation only, never hardware inputs."""
    script = """const C=require('./simulator/cloomc_compiler');
const B=require('./simulator/lump_builder');
const c=new C().compile(JSON.parse(require('fs').readFileSync(0,'utf8')),[]);
if(c.errors.length)throw Error(JSON.stringify(c.errors));
const b=B.buildLump(c), out={};
c.manifest.forEach((m,i)=>m.mapping.forEach(x=>{
out[4*(b.words[1+i]+x.addr)]=x.desc;
}));
console.log(JSON.stringify(out));"""
    values = json.loads(subprocess.check_output(
        ["node", "-e", script], input=json.dumps(source), text=True))
    return {base + int(at): desc for at, desc in values.items()}


def two_cycles(first_words, second_words, namespace, *, base, capacity):
    first, install, spec = sources(
        first_words, namespace, base=base, capacity=capacity, ticket=43)
    second, install_second, next_spec = sources(
        second_words, namespace, base=base, capacity=capacity, ticket=44,
        slot=27, name="test.Second")
    # Distinct source labels/methods, not a second hardware implementation.
    def rename(text):
        return re.sub(r"\b(replacement_\w+|retirement_retained|system_bad|delivery_bad)\b",
                      lambda m: "second_" + m[0], text)
    second = rename(second)
    install_second = rename(install_second).replace(
        "method InstallReplacement()", "method InstallSecond()")
    second = second.replace("CALL CR11, #1", "CALL CR11, #2")
    start = second.index(" LOAD CR11, CR6, #1")
    stop = second.rindex("\n}\n}")
    second_body = second[start:stop]
    # Clear both cached and saved homes explicitly; never carry the old target
    # or an allocator maintenance grant into the next retirement inspection.
    advance = """ LOAD CR11, CR6, #3
 IADD DR6, DR0, #64
 DWRITE DR6, CR11, #0
"""
    advance += "".join(f" LOAD CR{i}, NULL\n" for i in (1, 2, 3, 4, 5, 7, 8, 9, 10, 11))
    advance += """ LOAD CR10, CR6, #2
 LOAD CR5, CR6, #2
 IADD DR2, DR0, #1
 DWRITE DR2, CR10, #63
 LOAD CR10, NULL
"""
    # The first result must be observed in native code before advancing.
    advance = (" MCMP DR2, #88\n BRANCHNE system_bad\n" + advance + second_body)
    marker = " IADD DR15, DR2, #100\n BRANCH replacement_done"
    assert first.count(marker) == 1
    first = first.replace(marker, advance)
    return first, install + install_second, [spec, next_spec]
