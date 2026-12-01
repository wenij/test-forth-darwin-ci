#!/usr/bin/env python3
"""Build and verify a standalone cost model from a separately obtained Darwin v13 receipt."""
import argparse
import hashlib
import json
import platform
import struct
import subprocess
from pathlib import Path
import model_oracle
import model_rules

HERE=Path(__file__).resolve().parent
KEYS={"bubble":("bubble","1f17408ac746c7251277ce80503fa83c531e8edc9ca07e5d0ea7e0b13f82de45",0x1000020e000,0x2d4,0x3dc,0x268),
      "sieve":("do-sieve","709dac216da359814cb5fa741d06198d29a7c7f0a784fa0e549cce0b9701fa24",0x10000302000,0x3a4,0x4c4,0x3a0)}
EVENTS=model_rules.bind_events(json.loads((HERE/'events.json').read_text()))
BITS={'four':0,'moves':1,'arithmetic':2}
LEVELS=dict(zip(model_rules.RULES,(0,1,3,7)))
STATIC=['common']+[a+'_'+b for b in ('nop','compact') for a in LEVELS]

def words32(data):
    return [v[0] for v in struct.iter_unpack('<I',data)]
def extend(x,n):return x-(1<<n) if x>>(n-1)&1 else x
def mov64(reg,value):
    return [f'movz {reg}, #{value&65535}']+[f'movk {reg}, #{(value>>i)&65535}, lsl #{i}' for i in (16,32,48) if (value>>i)&65535]
def lower(word,config,trace,raw,mac):
    key,sha,xt,begin,end,finish=KEYS[word]
    common=config=='common'
    mask=0 if common else LEVELS[config.split('_')[0]]
    skip=config.endswith('_compact')
    tag=word+'_'+config+('_trace' if trace else '')
    stem=('_' if mac else '')+tag
    s=[]
    def emit(x):s.extend(x.strip().splitlines())
    def name(pc):return 'L'+tag+'_'+format(pc,'x')
    def label(suffix):return 'L'+tag+'_'+suffix
    def export(suffix):
        x=stem+suffix
        emit(f'.globl {x}\n{x}:')
    def addtrace(pc,ev):
        if not trace:return
        reg=ev['base'];off=ev['offset']
        ins='add' if off>=0 else 'sub'
        vals=[v if not v.startswith('w') else 'x'+v[1:] for v in ev['regs']]
        if len(vals)==1:vals.append('xzr')
        emit(f"mov x23, #{pc}\nstr x23,[x19],#8\n{ins} x23,{reg},#{abs(off)}\nstr x23,[x19],#8\nstp {vals[0]}, {vals[1]}, [x19],#16")
    emit('.p2align 12')
    export('')
    maskreg='x5' if word=='bubble' else 'x15'
    emit(f'''stp x19,x20,[sp,#-96]!
stp x21,x22,[sp,#16]
stp x23,x24,[sp,#32]
stp x25,x26,[sp,#48]
stp x27,x28,[sp,#64]
stp x29,x30,[sp,#80]
mov {maskreg},x4
mov x19,x3
mov x21,x0
mov x20,x2
mov x3,x1
add x4,x21,#384
add x28,x21,#256
add x27,x21,#128
add x22,x21,#288
mov x24,#0x55''')
    s.extend(mov64('x25',xt))
    if word=='bubble':
        emit('str x3,[x4,#32]')
        for pc in (0x2e0,0x2e4,0x2e8):emit(f'.long {raw[pc//4]}')
        emit('str x17,[x4,#88]')
    else:emit('mov x5,x3\nmov x6,#8190\nstr xzr,[x27]')
    emit(f"""{label('next')}:
add x26,x21,#320
mov x7,#0
mov x8,#0x8000000000000000
sub x8,x8,x20
b {name(begin)}
.space {begin} - (. - {stem})""")
    export('_loop')
    bypc={int(pc)+ev['delta']:(int(pc),ev) for pc,ev in EVENTS[word].items()}
    def branch(target):
        if begin<=target<=end:return name(target)
        if target==finish:return label('finish')
        return label('abort')
    for pc in range(begin,end+1,4):
        ins=raw[pc//4]; emit(name(pc)+':')
        if pc in bypc:
            opid,ev=bypc[pc]; bit=BITS.get(ev['kind'])
            if bit is not None:
                if common:emit(f'tbnz {maskreg},#{bit},{name(pc+4)}')
                elif mask&(1<<bit):
                    if not skip:emit('nop')
                    continue
            if not ev['load']:addtrace(opid,ev)
            if trace and word=='bubble' and opid==0x368:
                target=label('clean')
                emit(f'ldr x23,[x21,#480]\ncbz x23,{target}\nstr xzr,[x21,#480]\nmov x23,#41\nstr x23,[x1]\nmov x23,#73\nstr x23,[x2]\n{target}:')
        # Only PC-relative operations change. Every other A64 instruction comes from the v13 receipt.
        if ins&0x9f000000==0x10000000:
            imm=extend(((ins>>5&0x7ffff)<<2)|(ins>>29&3),21)+pc
            assert 0<=imm<4096 and (ins&31)==17
            emit(f'add x17,x25,#{imm}')
        elif ins&0xff000010==0x54000000:
            cond=('eq','ne','hs','lo','mi','pl','vs','vc','hi','ls','ge','lt','gt','le','al','nv')[ins&15]
            emit(f'b.{cond} {branch(pc+4*extend(ins>>5&0x7ffff,19))}')
        elif ins&0x7e000000==0x34000000:
            op='cbnz' if ins>>24&1 else 'cbz';reg='x' if ins>>31 else 'w'
            emit(f'{op} {reg}{ins&31},{branch(pc+4*extend(ins>>5&0x7ffff,19))}')
        elif ins&0xfc000000==0x14000000:
            emit(f'b {branch(pc+4*extend(ins&0x3ffffff,26))}')
        else:emit(f'.long 0x{ins:08x}')
        if pc in bypc and bypc[pc][1]['load']:addtrace(*bypc[pc])
    emit(label('finish')+':')
    if word=='bubble':emit(f'subs x20,x20,#1\nb.ne {label("next")}')
    emit(f"""str x19,[x21,#488]
mov x0,#0
b {label('return')}
{label('abort')}:
mov x0,#1
{label('return')}:
ldp x21,x22,[sp,#16]
ldp x23,x24,[sp,#32]
ldp x25,x26,[sp,#48]
ldp x27,x28,[sp,#64]
ldp x29,x30,[sp,#80]
ldp x19,x20,[sp],#96
ret""")
    export('_end')
    return '\n'.join(s)+'\n'

def generate(receipt,out,mac):
    packet=json.loads(receipt.read_text())['runtime']['fixed-safe']['words']
    asm=(".section __TEXT,__text,regular,pure_instructions\n" if mac else ".text\n")
    decl=[]; rows=[]
    for word,(key,signature,xt,*_) in KEYS.items():
        row=packet[key]; data=bytes.fromhex(row['code'])
        assert int(row['xt'])==xt and hashlib.sha256(data).hexdigest()==signature
        assert row.get('sha256',signature)==signature and row.get('end',xt+len(data))==xt+len(data)
        for config in STATIC:
            for trace in [False,True]:
                asm+=lower(word,config,trace,words32(data),mac)
                n=word+'_'+config+('_trace' if trace else '')
                decl.append(f'extern Work {n}; extern unsigned char {n}_loop[], {n}_end[];')
                rows.append(f'{{"{word}","{config}",{int(trace)},{n},{n}_loop,{n}_end}},')
    if not mac:asm+='.section .note.GNU-stack,"",%progbits\n'
    (out/'physical.S').write_text(asm)
    (out/'table.h').write_text('\n'.join(decl+['static const Item items[] = {',*rows,'};'])+'\n')
def verify(out):
    result={}
    for word,fixture in [('bubble',v) for v in ('desc','ordered','equal','mixed','changed')]+[('sieve','desc')]:
        measurements={}
        for layout in ('same','nop','compact'):
            for level,mask in LEVELS.items():
                cmd=[str(out/'physical-core'),'trace',level,layout,word,fixture]
                job=subprocess.run(cmd,capture_output=True,check=True)
                h=json.loads(job.stdout)
                it=struct.iter_unpack('<4Q',job.stderr)
                expected=model_oracle.oracle_bubble(fixture,h['ctx'],h['array']) if word=='bubble' else model_oracle.oracle_sieve(h['ctx'],h['array'])
                total=0
                first=[]
                for rec in expected:
                    pc=rec[0]; kind=EVENTS[word][str(pc)]['kind']
                    if kind in BITS and mask&(1<<BITS[kind]):continue
                    actual=next(it,None)
                    if actual!=rec:raise ValueError((word,fixture,level,layout,total,rec,actual))
                    total+=1
                    if word=='bubble' and fixture=='changed' and pc in [0x32c,0x338,0x368,0x378,0x38c,0x398] and len(first)<6:first.append([hex(pc),actual[1]-h['array'],actual[2]])
                assert total==h['count'] and next(it,None) is None
                observations={'events':total,'raw_sha256':hashlib.sha256(job.stderr).hexdigest(),'output_hash':h['hash']}
                if first:observations['first_external_events']=first
                measurements[level+'-'+layout]=observations
        result[word+'-'+fixture]=measurements
    (out/'verified.json').write_text(json.dumps(result,indent=2)+'\n')
def main():
    a=argparse.ArgumentParser();p=a.add_subparsers(dest='cmd',required=True)
    b=p.add_parser('build');b.add_argument('--receipt',type=Path,required=True);b.add_argument('--out',type=Path,required=True)
    v=p.add_parser('verify');v.add_argument('--out',type=Path,required=True)
    q=a.parse_args();out=q.out.resolve()
    if q.cmd=='verify':verify(out);return
    if platform.machine().lower() not in ('arm64','aarch64'):raise SystemExit('native ARM64 build required')
    out.mkdir(parents=True,exist_ok=False)
    generate(q.receipt,out,platform.system()=='Darwin')
    subprocess.run(['cc','-O2','-std=c11','-Wall','-Wextra','-Werror','-I'+str(out),str(out/'physical.S'),str(HERE/'model_driver.c'),'-o',str(out/'physical-core')],check=True)
    import shutil
    shutil.copyfile(HERE/'resident.py',out/'physical-model');(out/'physical-model').chmod(0o755)
if __name__=='__main__':main()
