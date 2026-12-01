#!/usr/bin/env python3
"""Expose hashes of the entry bytes actually resident in one child process."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
child=subprocess.Popen([str(Path(__file__).resolve().parent/'physical-core')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
def request(line):
    child.stdin.write(line+'\n'); child.stdin.flush()
    answer=child.stdout.readline()
    if not answer:raise SystemExit(f'physical-core exited with {child.wait()}')
    return json.loads(answer)
try:
    models=request('READY')['models']
    by={}
    for item in models:
        machine=bytes.fromhex(item['code'])
        item['body_sha256']=hashlib.sha256(machine).hexdigest()
        item['bytes']=len(machine)
        by[item['word'],item['config']]=item
    for line in sys.stdin:
        line=line.strip()
        if line=='READY': result={'status':'READY','models':models}
        else:
            result=request(line)
            if line.startswith('TIME ') and 'error' not in result:
                item=by[result['word'],result['config']]
                assert (result['entry'],result['loop_entry'])==(item['entry'],item['loop_entry'])
                result.update(body_sha256=item['body_sha256'],bytes=item['bytes'])
        print(json.dumps(result),flush=True)
        if line=='QUIT':break
finally:
    child.stdin.close()
    if child.wait()!=0:raise SystemExit('physical-core did not exit cleanly')
