"""Read only the pin/signal CSV, independently of the ngspice execution process."""
import csv
from itertools import product
import math
from pathlib import Path

ROOT=Path(__file__).resolve().parent
BUILD=ROOT/'build'
RC=('typ','cbest','cworst','rcbest','rcworst')
POINTS=[('ss',3,-40),('ff',3.6,125),('tt',3.3,27)]
STOP={'boot':1150,'nonmono':1480,'modes':3800,'dip':2600,'loss':2600,'overload':2800,
      'prebias':2800,'takeover':2800,'load':1350}


def cases(pex=False):
    if pex: return [('boot','tt',3.3,27,10,rc) for rc in RC]
    return [('boot',*pt,ramp,'') for pt,ramp in product(POINTS,[.1,10,100])]+[
        (name,'tt',3.3,27,10,'') for name in STOP if name!='boot']


def case_id(case): return '_'.join(map(str,case))


def csv_out(path,rows):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n');w.writeheader();w.writerows(rows)


def encode(name,r):
    t=r['us'];threshold=max(.15,r['aon']*.5)
    # Mirror only the translation and external requests, never the feedback logic.
    pins=[r[k]>threshold for k in ('clk','rst','valid','refok','pvdok','pgok','porlv','uvok','emptylv')]
    mode=ack=wake=0
    if name=='modes':
        for j in range(3):
            delta=t-1150-560*j
            if 0<=delta<300: mode=j+1
            if 60<=delta<180: ack=1
            if 260<=delta<390: wake=1
    pins.extend((name=='takeover' and 1150<=t<1350,0,1500<=t<1620,ack,wake))
    word=mode
    for j,b in enumerate(reversed(pins),2): word|=int(b)<<j
    state=[int(r[k]) for k in ('buf_en','watch_en','ldo_en','lp_cmd','link_cmd','dump_cmd','release','core_clk','iso','fault','mode_valid')]
    outputs=sum(bit<<j for j,bit in enumerate(reversed(state)))
    return word,(outputs<<10)|(int(r['mode'])<<8)|(int(r['phase'])<<4)|int(r['reason'])


def read_trace(path):
    with path.open() as f:
        for raw in csv.DictReader(f):
            row={k:float(v) for k,v in raw.items()}
            if len(row)!=42 or not all(map(math.isfinite,row.values())):raise ValueError('bad sample '+str(path))
            yield row


def analyze(case,root=BUILD/'island',events=None):
    name,cr,v,t,ramp,rc=case
    directory=root/case_id(case)
    log=(directory/'log').read_text(errors='replace').lower()
    if 'failed=0' not in log or 'error:' in log or 'aborted' in log:raise ValueError(directory/'log')
    prev=None;control=None;prev_reset=False;max_aon=overlap=early=back=0
    min_active=100;max_active=0;times=[];falls=[];states=[];causes=set();issues=set()
    power={}; transitions=[]; sequence=[]; clocks=[]; clock_count=0; last_clk=False
    for r in read_trace(directory/'trace.csv'):
        us=r['us']; phase=int(r['phase']);active=r['cpu_reset']>.8
        if prev is None:
            if us!=0:raise ValueError('missing startup')
        else:
            dt=us-prev['us']
            if not 0<=dt<.20001: raise ValueError('time gap or reversal')
            if name=='loss' and 1150<=us<=1350: back+=max(0,r['iav']+prev['iav'])*dt*500
        if phase not in range(13): issues.add('state')
        if not states or states[-1]!=phase: states.append(phase)
        if phase==12: causes.add(int(r['reason']))
        word,expected=encode(name,r)
        if control!=(word,expected):
            transitions.append((us,word,expected));control=word,expected
        if not r['rst']>.5*r['aon'] or r['aon']<1.0: clock_count=0
        clk=r['cpu_clk']>.8
        if clk and not last_clk:clock_count+=1
        last_clk=clk
        if phase==5 and r['clk']>.6 and prev and prev['clk']<=.6:clocks.append(us)
        if active and not prev_reset:
            times.append(us)
            if clock_count<2 or phase!=5 or r['core']<1.164 or r['core']>1.236: issues.add('early_release')
            if min(r[k] for k in ('pgok','porlv','uvok','refok','pvdok','valid'))<.75:issues.add('health')
        if prev_reset and not active:falls.append(us)
        if active:
            min_active=min(min_active,r['core']);max_active=max(max_active,r['core'])
            if not (1.1<=r['core']<=1.3 and 1.08<=r['aon']<=1.32):issues.add('active_rails')
        max_aon=max(max_aon,r['aon']);overlap=max(overlap,min(r['swt'],r['dump']))
        if not sequence and r['buf_en']: sequence.append(us)
        if len(sequence)==1 and r['watch_en']:sequence.append(us)
        if len(sequence)==2 and r['ldo_en']: sequence.append(us)
        if len(sequence)<3:early=max(early,r['swt'],r['en'])
        if r['link_cmd'] and r['dump_cmd']:issues.add('overlap_cmd')
        if name=='modes':
            for phase_id,a,b in [(5,900,1050),(7,1300,1380),(8,1900,1950),(11,2500,2540)]:
                if a<=us<=b:
                    if phase!=phase_id: issues.add('wrong_mode')
                    if phase_id in (7,8) and (not active or clk): issues.add('retention')
                    if phase_id==8 and (r['low']<.8*v or r['isocore']>.2):issues.add('stop_isolation')
                    if phase_id==11 and max(r['core'],r['en'],r['swt'],r['buf'])>.15:issues.add('standby')
                    if prev and prev['us']>=a:
                        record=power.setdefault(phase_id,[0,0]);record[0]+=dt;record[1]-=dt*(prev['iav']+r['iav'])*5e5
        if name in ('takeover','prebias') and 1180<us<1280:
            if active or r['swt']>.25 or r['core']<1.1: issues.add('backfeed_interlock')
        if name in ('loss','dip') and 1170<us<1330 and (active or r['swt']>.25):issues.add('supply_loss')
        if name=='overload' and 1160<us<1240 and (active or r['swt']>.25 or r['core']>.25):issues.add('short')
        if name=='load' and 1090<us<1145 and not 1.164<=r['core']<=1.236: issues.add('full_load')
        prev_reset=active;prev=r
    if not prev or abs(prev['us']-STOP[name])>.001:raise ValueError('incomplete trajectory')
    if max_aon>1.32 or overlap>.7 or early>.7:issues.add('bootstrap')
    if len(sequence)!=3 or sequence[0]<ramp+100 or sequence[1]-sequence[0]<25 or sequence[2]-sequence[1]<20:issues.add('sequence')
    count=2 if name in ('modes','loss','dip','overload','takeover') else 1
    if not active or phase!=5 or len(times)!=count or len(falls)!=count-1: issues.add('boot_count')
    if causes!={'takeover':{6},'prebias':{7},'overload':{4}}.get(name,set()):issues.add('fault_class')
    if name=='nonmono' and any(x<330 for x in times):issues.add('early_restart')
    if name=='overload' and not (falls and 1150<falls[0]<1150.10):issues.add('slow_trip')
    if name=='loss' and back>=1:issues.add('charge')
    periods=[b-a for a,b in zip(clocks,clocks[1:]) if b-a<50]
    if not periods or min(periods)<1000/60 or max(periods)>40:issues.add('oscillator')
    if events is not None:
        path=events/(case_id(case)+'.txt');path.parent.mkdir(exist_ok=True,parents=True)
        path.write_text(''.join(f'{us:.9f} {pins:04x} {result:06x}\n' for us,pins,result in transitions))
    if power:
        csv_out(BUILD/'reports'/(root.name+'_power.csv'),[dict(phase=p,duration_us=d,current_uA=total/d)
                for p,(d,total) in power.items()])
    return dict(case=case_id(case),scenario=name,corner=cr,vdd=v,temp_C=t,ramp_us=ramp,rc=rc or 'schematic',
                boots=len(times),first_us=times[0] if times else 0,last_us=times[-1] if times else 0,
                reset_assert_us=falls[0] if falls else '',min_active_V=min_active,max_active_V=max_active,
                aon_peak_V=max_aon,early_gate_peak_V=early,overlap_peak_V=overlap,loss_charge_nC=back if name=='loss' else '',
                failures=' '.join(sorted(issues)))


def summarize(pex,mapped=False):
    group='mapped' if mapped else 'island'
    target=BUILD/'reports'/('island_pex.csv' if pex else group+'.csv')
    target.unlink(missing_ok=True)
    rows=[analyze(c,root=BUILD/group,events=BUILD/'reports'/(group+'_events')) for c in cases(pex)]
    csv_out(target,rows)
    failures=[(x['case'],x['failures']) for x in rows if x['failures']]
    print(target.name,len(rows),'cases, failures:',failures)
    if failures: raise SystemExit(1)


if __name__=='__main__':
    summarize(False);summarize(True)
