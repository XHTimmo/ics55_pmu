"""Self-timed PMU: Verilated control in a live ngspice transient, no external clocks."""
import sys,os,subprocess
from analog_test import ROOT,BUILD,CODES,load,profile
from assembly import fixture
from live_check import cases, case_id, summarize, STOP
from concurrent.futures import ThreadPoolExecutor
from sim import LIB


def net(ip,rc):
    p=ROOT.parent/('ics55_'+ip)
    f=p/'build/physical'/(rc+'.reduced.spice') if rc else p/'views'/('ics55_'+ip+'.sp')
    return f.read_text().replace('\\$','zz').replace('$','zz').replace('mom_3t','bgr_mom')


def generate(case,mapped=False):
    name,cr,v,t,ramp,rc=case
    folder=BUILD/('mapped' if mapped else 'island')/case_id(case)
    folder.mkdir(exist_ok=True,parents=True)
    stop=STOP[name]
    supply=[(0,0),(ramp,v)]
    ext=[]
    if name=='nonmono':
        supply.extend([(150,v),(155,2.3),(220,2.3),(230,v)])
    if name in ('loss','dip'):
        low=0 if name=='loss' else 2.55
        supply.extend([(1150,v),(1155,low),(1350,low),(1360,v)])
    if name=='overload':
        ext.extend(['Vfault fault 0 pwl(0 0 1150u 0 1150.5u 1 1250u 1 1251u 0)',
                    'Gfault core 0 value={v(fault)*v(core)/10}'])
    if name in ('takeover','prebias'):
        start=1160 if name=='takeover' else 0
        ext.extend([profile('external',[(0,0),(start+1,0),(start+2,1),(1299,1),(1300,0)]),
                    'Vforce drive 0 1.2','Gpre drive core value={v(external)*(v(drive)-v(core))/50}'])
    if name=='load':
        ext.extend(['Vwork work 0 pwl(0 0 1080u 0 1081u 1 1150u 1 1151u 0)',
                    'Gwork core 0 value={v(work)*v(core)/121}'])
    sections=[cr+'_mos',cr+'_res',cr+'_mom',cr+'_bjt']
    lines=['Autonomous PMU']+[f".lib '{LIB}' {s}" for s in sections]
    lines.extend([load(rc),net('aon',rc),net('lsi',rc),
        (ROOT.parent/'ics55_aon/views/boot.sp').read_text().replace('mom_3t','bgr_mom'),
        (ROOT/'hardware/bridge.sp').read_text(),fixture(CODES['_'.join([cr]*3)]).replace('mom_3t','bgr_mom'),
        profile('av',supply),*ext,f'.temp {t}', '.options method=gear reltol=2e-5 abstol=1e-13',
        '.save v(av) v(aon) v(clk) v(rst) v(valid) v(refok) v(pvdok) v(pgok) v(porlv) v(uvok) v(emptylv)',
        '+ v(bg) v(ref) v(raw) v(core) v(swt) v(cap) v(cpu_reset) v(cpu_clk) i(Vav) v(uv) v(ready) v(buf) v(en) v(low) v(dump) v(isocore)',
        f'.tran .1u {stop}u 0 .2u','.end'])
    (folder/'live.cir').write_text('\n'.join(lines)+'\n')
    return folder,stop


def simulate(case,mapped=False):
    folder,stop=generate(case,mapped)
    executable=BUILD/('mappedobj' if mapped else 'liveobj')/'Vpmu_island'
    with (folder/'trace.csv').open('w') as out,(folder/'log').open('w') as log:
        result=subprocess.run([executable,case[0],str(stop)],cwd=folder,
                              stdout=out,stderr=log,timeout=5400)
    if result.returncode: raise ValueError(folder/'log')
    return folder


if __name__=='__main__':
    if sys.argv[1:] not in (['live'],['live-pex'],['live-mapped']): raise SystemExit('use live, live-pex or live-mapped')
    pex=sys.argv[1]=='live-pex'
    mapped=sys.argv[1]=='live-mapped'
    name='mapped' if mapped else ('island_pex' if pex else 'island')
    (BUILD/'reports'/(name+'.csv')).unlink(missing_ok=True)
    os.environ['OMP_NUM_THREADS']='1'
    with ThreadPoolExecutor(int(os.getenv('JOBS','6'))) as pool:
        for result in pool.map(lambda c:simulate(c,mapped),cases(pex)): print(result.name,flush=True)
    summarize(pex,mapped)
