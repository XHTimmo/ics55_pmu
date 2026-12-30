"""Replay public digital events on both the RTL and generic synthesized netlist."""
import csv
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
BUILD=ROOT/'build'
REPORTS=ROOT/'reports'


def read(path):
    points=[]
    for line in path.read_text().splitlines():
        t,s=line.split()
        row=int(t),int(s,16)
        if not points or row[1]!=points[-1][1]: points.append(row)
    return points


def check(name,points):
    if not points or points[0][0]>10 or any(a[0]>=b[0] for a,b in zip(points,points[1:])):
        raise ValueError('bad trace '+name)
    roles=[]; releases=[]; previously=False
    for t,word in points:
        state=word>>16
        buf,watch,ldo,low,link,dump,reset_n,iso,clock,valid,fault,quiet=[bool(word&(1<<n)) for n in range(11,-1,-1)]
        if watch and not buf or ldo and not watch or link!=ldo or link and dump:
            raise ValueError(f'{name} rail order at {t}')
        if reset_n and (not link or fault) or low and (not ldo or not iso or clock):
            raise ValueError(f'{name} unsafe controls at {t}')
        if reset_n and not previously: releases.append(t)
        if not reset_n and not iso and not clock: raise ValueError(f'{name} reset without isolation or clock')
        if valid: roles.append(state)
        previously=reset_n
    if not previously or not roles or roles[-1]!=5: raise ValueError('no final RUN')
    if name=='modes' and not {5,7,8,11}<=set(roles): raise ValueError('mode coverage')
    return releases


def replay(reports,export=False):
    with (reports/'cosim.csv').open() as f: rows=list(csv.DictReader(f))
    expected={'modes','nonmonotonic','loss','brownout','overload','prebias','reverse'}
    if {r['scenario'] for r in rows}!=expected or len(rows)!=len(expected): raise ValueError('scenario coverage')
    for r in rows:
        name=r['scenario']
        src=(BUILD/'closed'/name/r['passes']) if export else reports/'events'/name
        golden=read(src/'control.txt')
        releases=check(name,golden)
        if len(releases)!=int(r['boots']) or releases[0]/1000!=float(r['first_release_us']) or releases[-1]/1000!=float(r['last_release_us']):
            raise ValueError('release trace mismatch '+name)
        for level in ['trace','gate_trace']:
            work=BUILD/'replay'/level/name;work.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(src/'events.txt',work/'events.txt')
            subprocess.run([os.getenv('VVP','vvp'),BUILD/(level+'.vvp')],cwd=work,check=True,timeout=30)
            actual=read(work/'control.txt')
            if actual!=golden: raise ValueError(f'{name}: {level} trace mismatch')
        if export:
            dest=reports/'events'/name;dest.mkdir(parents=True,exist_ok=True)
            for file in ('events.txt','control.txt'): shutil.copyfile(src/file,dest/file)
    print('PASS seven measured monitor change lists: RTL and post-synthesis controls match')


if __name__=='__main__':
    export='--export' in sys.argv
    replay(BUILD/'reports' if export else REPORTS,export)
