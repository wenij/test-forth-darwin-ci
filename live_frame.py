"""Exercise the new image's real Darwin RETURN prefix and synchronous byte error."""
import argparse
import json
from pathlib import Path
import struct
import subprocess

from benchmark import Trial, prepare
from caller_probe import capture

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--runtime", type=Path, required=True)
p.add_argument("--out", type=Path, required=True)
a = p.parse_args()
a.out.mkdir()
t = Trial(a.runtime, a.out, "safe")
try:
    prepare(t, "safe")
    word = capture(t, False, words=("bubble",))["bubble"]
    ops = [x for x, in struct.iter_unpack("<I", bytes.fromhex(word["code"]))]
    start, = [i for i in range(len(ops)-3) if ops[i:i+3] == [0xa9fe279e,0xeb0003df,0xfa560120]]
    branch = ops[start+3]
    assert branch & 0xff00001f == 0x54000001
    def signed(value, bits):
        return (value ^ (1<<(bits-1))) - (1<<(bits-1))
    repair = start + 3 + signed((branch >> 5) & 0x7ffff, 19)
    assert ops[repair] == 0xa9005b80 and ops[start+4] == 0xaa1c03f6
    back = ops[repair+1]
    assert back >> 26 == 5 and repair+1+signed(back & 0x3ffffff,26) == start+4
    lines = [".text", ".p2align 2", ".globl _frame_pair_probe", "_frame_pair_probe:",
             "stp x22,x28,[sp,#-32]!", "str x30,[sp,#16]", "mov x28,x0", "mov x0,x1", "mov x22,x2"]
    for i in range(start,repair+2):
        lines.append("b Lreturn" if i==start+4 else f".long 0x{ops[i]:08x}")
    lines.extend(["Lreturn:", "mov x0,x28", "ldr x30,[sp,#16]", "ldp x22,x28,[sp],#32", "ret"])
    (a.out/"prefix.s").write_text("\n".join(lines)+"\n")
    subprocess.run(["make","-f","Makefile.frame","OUT="+str(a.out)],check=True)
    native = subprocess.check_output([a.out/"frame"],text=True)
    assert [x.split()[:2] for x in native.splitlines()] == [[str(i),str(int(i==0))] for i in range(4)]
    t.call("NEEDS -assemble")
    bound, = t.numbers("UP $2800 + @ .")
    restore = [0xd2800009 | (bound & 0xffff) << 5]
    for i in range(1,4):
        part = (bound >> (i*16)) & 0xffff
        if part:
            restore.append(0xf2800009 | i<<21 | part<<5)
    def write_bound(reg):
        return 0xf9000000 | (0x2800//8)<<10 | 23<<5 | reg
    for name, code in (("limit-data", [write_bound(27)]), ("restore-data", [*restore,write_bound(9)])):
        path = t.view/(name+".frt")
        path.write_text("\n".join(["SUBROUTINE "+name,*(f"${op:08X} IC," for op in code),"$D65F03C0 IC,","END-CODE"])+"\n")
        t.call("INCLUDE "+path.name)
    t.call("CREATE probe-cell 8 ALLOT VARIABLE prior-sp")
    t.call(": probe-byte SP@ prior-sp ! limit-data C@ 1 > ;")
    t.call(": caught-byte ['] probe-byte CATCH restore-data ;")
    command = "173 probe-cell C! probe-cell caught-byte prior-sp @ @ . . . DEPTH . FDEPTH ."
    seen = t.numbers(command)
    assert seen == [173,-3,173,0,0], seen
    t.session.bye(15)
    assert t.session.status == 0
    record = dict(status="PASS", runtime=t.info, caller=word, start=word["xt"]+start*4,
                  repair=word["xt"]+repair*4, frame=native.splitlines(), command=command, values=seen)
    (a.out/"summary.json").write_text(json.dumps(record,indent=2)+"\n")
finally:
    t.session.close()
