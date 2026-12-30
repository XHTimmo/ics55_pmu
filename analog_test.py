"""PMU electrical tests. Replay monitor edges into RTL separately, no hidden CPU control."""
import csv
import hashlib
from pathlib import Path
import sys
from itertools import product
from bench import run
from sim import mom_adapter
from refbench import CODES

ROOT=Path(__file__).resolve().parent
BUILD=ROOT/'build'
RC=['typ','cbest','cworst','rcbest','rcworst']
POR_HASH='d8d3718cb265e34444047f933084f8146047eab5d4f8420573d364566135d6cf'


def load(rc=''):
    lines=[mom_adapter()]
    for block in ('bgr','vref','ldo','pvd','por'):
        root=ROOT.parent/('ics55_'+block)
        if rc: f=root/'build/physical'/(rc+'.reduced.spice')
        elif block=='por':
            f=root/'build/physical/core.spice'
            if hashlib.sha256(f.read_bytes()).hexdigest()!=POR_HASH:
                raise ValueError('Expected POR P2 core.spice; generate it from the pinned checkout')
        else: f=root/'views'/('ics55_'+block+'.sp')
        lines.append(f.read_text().replace('\\$','zz').replace('$','zz').replace('mom_3t','bgr_mom'))
    lines.append((ROOT/'analog/ics55_core_guard.sp').read_text())
    lines.append((ROOT/'analog/ics55_pmu.sp').read_text())
    return '\n'.join(lines)


def ports(cr):
    code=CODES['_'.join([cr]*3)]
    pins=' '.join('av' if code&(1<<i) else '0' for i in range(5))
    return f'''Xpm av 0 sense buf watch en low link dump bg ref raw store core pvd pg rst uv {pins} ics55_pmu_analog
Rdiv av sense 30k
Rfoot sense 0 10k
Cbg bg 0 1p
Cref ref 0 5p
Resr store cap 4.7
Cout cap 0 .47u
Ccpu core 0 100p
Rcpu core 0 1meg
Cpg pg 0 100f
Cpvd pvd 0 100f
Crst rst 0 50f
Cguard uv 0 30f'''


def circuit(path,rc,cr,t,body,stop,probes,method='gear'):
    rows=run(str(BUILD/path),load(rc),ports(cr)+'\n'+body,f'tran .15u {stop}u 0 .2u',probes,
             cr,t,method,[cr+'_bjt',cr+'_mom'])
    if abs(rows[-1][0]*1e6-stop)>.001: raise ValueError(path)
    return [(r[0]*1e6,*r[1:]) for r in rows]


def profile(name,points):
    return f'V{name} {name} 0 pwl('+' '.join(f'{tm}u {val}' for tm,val in points)+')'


def nominal(args):
    rc,cr,v,t=args
    name=f'{rc or "sch"}_{cr}'
    inputs=[profile('av',[(0,0),(10,v)]),profile('buf',[(0,0),(123,0),(125,v)]),
            profile('watch',[(0,0),(148,0),(149,v)]),profile('en',[(0,0),(168,0),(169,v),(680,v),(681,0)]),
            profile('link',[(0,0),(168,0),(169,v),(680,v),(680.1,0)]),
            profile('low',[(0,0),(480,0),(481,v),(575,v),(576,0)]),
            'Icpu core 0 pwl(0 0 320u 0 321u 9.99m 380u 9.99m 381u 0 500u 0 501u 90u 560u 90u 561u 0)',
            profile('dump',[(0,0),(10,v),(120,v),(121,0),(683,0),(684,v)])]
    rows=circuit('normal/'+name,rc,cr,t,'\n'.join(inputs),730,
                 'v(av) v(bg) v(ref) v(pvd) v(raw) v(core) v(pg) v(rst) i(Vav) v(uv)')
    def win(a,b): return [r for r in rows if a<=r[0]<=b]
    active=win(290,679)
    volts=[r[6] for r in active]
    pg_time=next((r[0] for r in rows if r[0]>168 and r[7]>.7*v),999)
    por_time=next((r[0] for r in rows if r[0]>168 and r[8]>.8 and r[6]>1.05),999)
    checks=dict(cold=all(r[6]<.1 for r in win(0,166)),bg=all(1.176<=r[2]<=1.224 for r in win(119,122)),
                ref=all(1.164<=r[3]<=1.236 for r in win(145,147)),pvd=all(r[4]>.7*v for r in win(165,679)),
                rail=min(volts)>=1.164 and max(volts)<=1.236,pg=all(r[7]>.7*v for r in active),
                por=all(r[8]>.7*r[6] for r in active),guard=all(r[10]>.7*v for r in active),fall=all(r[7]<.2*v for r in win(690,720)))
    return [dict(name=name,vdd=v,temp_C=t,pg_us=pg_time,por_us=por_time,core_min=min(volts),core_max=max(volts),
                 load_V=min(r[6] for r in win(340,375)),drop_mV=max(1000*(r[5]-r[6]) for r in win(340,375)),
                 run_uA=max(-r[9]*1e6 for r in win(435,470)),stop_uA=max(-r[9]*1e6 for r in win(565,570)),
                 failures=' '.join(k for k,val in checks.items() if not val))]


def reverse(args):
    cr,t,v=args
    body=f'''Vav av 0 {v}
Vbuf buf 0 0
Vwatch watch 0 0
Ven en 0 0
Vlink link 0 0
Vdump dump 0 0
Vlow low 0 0
Vpre core 0 pwl(0 0 10u 1.2 50u 1.32)'''
    rows=circuit(f'reverse/{cr}_{t}_{v}','',cr,t,body,100,'v(core) v(raw) i(Vav) i(Vpre)')
    hold=[r for r in rows if r[0]>=70]
    back=max(0,max(r[3]*1e6 for r in hold))
    raw=max(abs(r[2]) for r in hold)
    return [dict(corner=cr,temp_C=t,avdd=v,backfeed_uA=back,forced_uA=max(-r[4]*1e6 for r in hold),
                 raw_V=raw,failures='' if back<1 and raw<.1 else 'backfeed')]


def save(name,fn,points):
    from concurrent.futures import ThreadPoolExecutor
    import os
    dest=BUILD/'reports'/(name+'.csv');dest.parent.mkdir(exist_ok=True,parents=True);dest.unlink(missing_ok=True)
    with ThreadPoolExecutor(int(os.getenv('JOBS','6'))) as pool:
        data=[r for group in pool.map(fn,points) for r in group]
    with dest.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=data[0],lineterminator='\n');w.writeheader();w.writerows(data)
    failed=sum(bool(r['failures']) for r in data);print(name,len(data),'failed',failed,flush=True)
    if failed: raise SystemExit(1)


if __name__=='__main__':
    target=sys.argv[1]
    points=[('tt',3.3,27),('ss',3,-40),('ff',3.6,125)]
    if target=='reverse': save(target,reverse,product(['tt','ff','ss'],[-40,27,125],[0,3.3]))
    elif target in ('normal','pex'):
        save(target,nominal,[(rc,*pt) for rc in ([''] if target=='normal' else RC) for pt in points])
    else: raise ValueError(target)
