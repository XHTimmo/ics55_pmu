"""Bind local mapped cells to their authorized CDL, then assemble a source-only AVDD boot.
No PDK subcircuits or generated SPICE decks are part of the public repository.
"""
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
from live import net
from analog_test import ROOT,BUILD,load
from sim import LIB, NG

POWER={'VDD':'aon','VSS':'0','VNW':'aon','VPW':'0'}
PORTS={'osc':'clk','reset_n':'rst','av_ok':'valid','ref_ok':'refok','pvd':'pvdok','pg':'pgok',
       'por_n':'porlv','uv_n':'uvok','empty':'emptylv','buf_en':'dbuf','watch_en':'dwatch',
       'ldo_en':'dldo','link':'dldo','dump':'ddump','low':'dlow','cpu_reset_n':'drst',
       'core_clk':'dclk','isolate':'isolate'}


def bind():
    dut=json.loads((BUILD/'9t.json').read_text())['modules']['pmu_island']
    cells=[v for v in dut['cells'].values() if v['type']!='$scopeinfo']
    needed={v['type'] for v in cells}|{'CLKINVX0P5_9TSVT'}
    path=Path(os.environ['PDK'])/'IP/STD_cell/ICsprout55_SC9T_BASIC_SVT/cdl/ICsprout55_9TSVT_basic.cdl'
    definitions={k:v.splitlines() for k,v in re.findall(r'(?mis)^\.subckt (\S+) (.*?)^\.ends',path.read_text()) if k in needed}
    if definitions.keys()!=needed: raise ValueError('missing standard cells')
    # AVDD-only boot: no mode request or test-bench reset, no hidden logic sources.
    names={'1':'aon','0':'0'}
    for pin,info in dut['ports'].items():
        bits=info['bits']
        if info['direction']=='input' and pin not in PORTS:
            if pin not in ('takeover','external_short','clear_fault','idle_ack','wake','mode_req'):raise ValueError(pin)
            for bit in bits: names[bit]='0'
        elif pin in PORTS:
            bit,=bits
            if names.setdefault(bit,PORTS[pin])!=PORTS[pin]:raise ValueError(pin+' alias')
    lines=[]; total=0
    for type_,body in sorted(definitions.items()):
        lines.append(f'.subckt {type_} {body[0]}')
        for line in body[1:]:
            fields=line.split()
            if not fields[0].startswith('M') or fields[5] not in ('pm1p2_svt_lp','nm1p2_svt_lp'):
                raise ValueError(type_)
            lines.append('X'+line+' nf=1')
        lines.append('.ends '+type_)
    for i,cell in enumerate(cells):
        kind=cell['type'];nodes=dict(POWER)
        for p,bits in cell['connections'].items():
            b,=bits
            if isinstance(b,str) and b not in names:raise ValueError('unexpected constant '+b)
            nodes[p]=names.get(b,f'n_{b}')
        pins=definitions[kind][0].split()
        if set(pins)!=set(nodes):raise ValueError(kind)
        lines.append(' '.join([f'Xgate{i}',*(nodes[p] for p in pins),kind]))
        total+=len(definitions[kind])-1
    kind='CLKINVX0P5_9TSVT';nodes=dict(POWER,A='isolate',Y='diso')
    lines.append(' '.join(['Xiso_inv',*(nodes[p] for p in definitions[kind][0].split()),kind]))
    return lines,len(cells)+1,total+len(definitions[kind])-1


def generate():
    d=BUILD/'transistor';d.mkdir(parents=True,exist_ok=True)
    digital,count,mos=bind()
    top=(ROOT/'hardware/island.sp').read_text().replace('mom_3t','bgr_mom')
    analog=['PMU transistor cold start']+[f".lib '{LIB}' tt_{model}" for model in ('mos','res','bjt','mom')]
    analog.extend([load(),net('aon',''),net('lsi',''),(ROOT.parent/'ics55_aon/views/boot.sp').read_text().replace('mom_3t','bgr_mom'),
                   (ROOT/'hardware/bridge.sp').read_text(),top])
    lines=analog+digital+['Xfront av 0 sense store aon core cpu_reset cpu_clk isocore bg ref',
         '+ av av av 0 av clk rst valid refok pvdok pgok porlv uvok emptylv',
         '+ dbuf dwatch dldo dlow dldo ddump drst dclk diso ics55_pmu_front',
         'Vav av 0 pwl(0 0 10u 3.3)','Rdiv av sense 30k','Rfoot sense 0 10k','Cbg bg 0 1p','Cref ref 0 5p',
         'Resr store cap 4.7','Cout cap 0 .47u','Ccpu core 0 100p','Rcpu core 0 1meg',
         'Caon aon 0 10p','Cclk cpu_clk 0 50f','Crst cpu_reset 0 50f',
         '.temp 27','.options method=gear reltol=1e-4 abstol=1e-12',
         '.control','set wr_singlescale','set numdgt=11','tran .1u 900u 0 .3u',
         'wrdata wave v(av) v(aon) v(clk) v(rst) v(dbuf) v(dwatch) v(dldo) v(core) v(cpu_reset) v(cpu_clk) i(Vav)',
         'quit','.endc','.end']
    (d/'boot.cir').write_text('\n'.join(lines)+'\n')
    (d/'.spiceinit').write_text('set ngbehavior=hsa\nset num_threads=1\n')
    print('Bound',count,'logic cells with',mos,'MOS instances',flush=True)
    return d


def assess(d):
    path=BUILD/'reports/cdl_boot.json'
    path.parent.mkdir(exist_ok=True,parents=True)
    path.unlink(missing_ok=True)
    log=(d/'log').read_text(errors='replace').lower()
    if any(k in log for k in ('error:', 'aborted', 'timestep too small')): raise ValueError('ngspice error')
    previous=None;active=False;releases=[];clock=False;cycles=0;sequence=[];min_v=2;peak=0;fail=set()
    with (d/'wave').open() as f:
        for line in f:
            row=tuple(map(float,line.split()))
            if len(row)!=12 or not all(map(math.isfinite,row)): raise ValueError('incomplete waveform')
            t,av,aon,lsi,rst,buf,pvd,en,core,reset,clk,iav=row
            if (previous is None and t!=0) or (previous is not None and not 0<t-previous<.301e-6):
                raise ValueError('incomplete time axis')
            peak=max(peak,aon);previous=t
            for i,signal in enumerate((buf,pvd,en)):
                if len(sequence)==i and signal>.8: sequence.append(t*1e6)
            if clk>.8 and not clock:cycles+=1
            clock=clk>.8
            if reset>.8 and not active:
                releases.append(t*1e6)
                if cycles<2 or len(sequence)!=3 or core<1.164 or rst<.8:fail.add('unqualified reset')
            active=reset>.8
            if active:
                min_v=min(min_v,core)
                if not (1.1<=core<=1.3 and 1.08<=aon<=1.32):fail.add('rail')
    if previous is None or abs(previous-900e-6)>1e-10:raise ValueError('truncated simulation')
    if not active or len(releases)!=1 or peak>1.32:fail.add('boot')
    if len(sequence)!=3 or sequence[0]<110 or sequence[1]-sequence[0]<25 or sequence[2]-sequence[1]<20:fail.add('order')
    result=dict(sequence_us=sequence,releases_us=releases,peak_aon_V=peak,minimum_active_V=min_v if releases else None,
                clock_edges=cycles,failures=sorted(fail))
    path.write_text(json.dumps(result,indent=2)+'\n');print(result)
    if fail: raise SystemExit(1)


if __name__=='__main__':
    if '--check' in sys.argv:
        assess(BUILD/'transistor');sys.exit(0)
    d=generate()
    if '--run' in sys.argv:
        (d/'wave').unlink(missing_ok=True)
        with (d/'log').open('w') as log:
            subprocess.run([NG,'-b','boot.cir'],cwd=d,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=14400)
        if not (d/'wave').is_file():raise ValueError(d/'log')
        assess(d)
