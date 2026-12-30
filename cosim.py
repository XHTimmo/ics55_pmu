"""Iterate real RTL and ngspice change lists to consistent enables for each scenario."""
from pathlib import Path
import os
import subprocess
import sys
from analog_test import BUILD, circuit, profile, save

# The two front-end comparators (AVDD window and reference-good), core-empty
# detector and asynchronous level translators are ideal integration contracts.
# Stimulus shorthand: time in us, voltage in V, reset/enable logic active high.
MODES={0:'COLD',1:'BUFFER',2:'WATCH',3:'RAMP',4:'QUALIFY',5:'RUN',6:'DRAIN',
       7:'SLEEP',8:'STOP',9:'RESUME',10:'CUT',11:'STANDBY',12:'LOCK'}
SCENARIOS=('modes','nonmonotonic','loss','overload','brownout','prebias','reverse')


def scenario(name,v):
    av=[(0,0),(10,v)]
    if name=='nonmonotonic': av=[(0,0),(10,v),(65,v),(68,2.2),(95,2.2),(105,v)]
    if name=='loss': av+=[(350,v),(352,0),(425,0),(435,v)]
    if name=='brownout': av+=[(350,v),(355,2.55),(380,2.55),(390,v)]
    stop=1100 if name=='modes' else 880
    return av,stop


def interp(points,t):
    for (x,a),(y,b) in zip(points,points[1:]):
        if t<=y: return a+(b-a)*(t-x)/(y-x)
    return points[-1][1]


def request(name,t):
    mode=ack=wake=clear=0
    if name=='modes':
        for begin,end,req in [(320,365,1),(410,495,2),(600,695,3)]:
            if begin<=t<end: mode=req
            if begin+3<=t<begin+10: ack=1
            if end-2<=t<end+3: wake=1
    if name in ('overload','reverse','prebias') and 520<=t<525: clear=1
    return mode,ack,wake,clear


def monitors(name,av,stop,observed=None):
    # The initial pass provides timing guesses only. No guessed health signals
    # are accepted on subsequent iterations or in the final edge replay.
    if observed is None:
        data=[]
        for i in range(1,stop*100+1):
            t=i*.01; a=interp(av,t)
            healthy=t>210 and a>=3
            if name=='nonmonotonic' and t<310: healthy=False
            if name in ('loss','brownout') and 355<t<640: healthy=False
            if name=='modes' and 609<=t<910: healthy=False
            if name in ('prebias','overload','reverse') and 360<t<730: healthy=False
            prebias=name=='prebias' and 3<=t<455
            data.append((t,a,1.2,1.2,a,1.2,1.2 if healthy or prebias else 0,a if healthy else 0,
                         1.2 if healthy else 0,0,a if healthy else 0))
    else: data=observed
    signals={}
    uv_events={}
    last_uv=False
    for t,a,bg,ref,pvd,raw,core,pg,por,current,guard in data:
        if t<.6: continue
        ready=1.14<=ref<=1.26 and 1.14<=bg<=1.26
        bits=[a>=2.999,ready,pvd>.6*a and a>2,pg>.6*a and a>2,core>1.05 and por>.7*core,core<.1,
              False,name=='reverse' and 350<=t<430]
        ns=round(t*1000)
        signals[ns]=sum(int(x)<<(12-i) for i,x in enumerate(bits))
        # Digitize the transistor guard output; allow another 10 ns for
        # its AON level receiver. Actual implementation must meet this budget.
        uv=a>2 and guard>.5*a
        if uv!=last_uv and ns+10<stop*1000:
            uv_events[ns+10]=int(uv)<<13
            last_uv=uv
    for ns in uv_events: signals.setdefault(ns,None)
    for i in range(1,stop+1):
        if i*1000 not in signals: signals[i*1000]=None
    events=[]; analog=0; uv=0
    for ns in sorted(signals):
        uv=uv_events.get(ns,uv)
        if signals[ns] is not None: analog=signals[ns]
        mode,ack,wake,clear=request(name,ns/1000)
        val=uv|analog|(mode<<3)|(ack<<2)|(wake<<1)|clear
        if not events or events[-1][1]!=val: events.append((ns,val))
    events.append((stop*1000,events[-1][1]))
    return events


def rtl(folder,events):
    folder.mkdir(parents=True,exist_ok=True)
    (folder/'events.txt').write_text(''.join(f'{t} {val:014b}\n' for t,val in events))
    with (folder/'rtl.log').open('w') as f:
        subprocess.run([os.getenv('VVP','vvp'),BUILD/'trace.vvp'],cwd=folder,stdout=f,stderr=subprocess.STDOUT,check=True,timeout=30)
    points={}
    for line in (folder/'control.txt').read_text().splitlines():
        t,s=line.split();points[int(t)]=int(s,16)
    trace=list(points.items())
    drives=[]
    for t,word in trace:
        analog=(word>>6)&63
        if not drives or drives[-1][1]!=analog: drives.append((t,analog))
    return trace,drives


def drive_lines(drives):
    sources=[]
    for index,name in enumerate(['buf','watch','en','low','link','dump']):
        prev=0;pts=[(0,0)]
        for ns,bits in drives:
            val=(bits>>(5-index))&1
            if val==prev: continue
            delay=.05 if not val else (2 if index==0 else .5)
            # Model a finite output interface delay. Quantize the driver launch
            # to a 20 ns grid so solver time-step jitter cannot feed itself.
            start=max((ns+19)//20*.02+.05,pts[-1][0]+.001)
            pts.extend([(start,prev),(start+delay,val)])
            prev=val
        if len(pts)==1: pts.append((1,0))
        sources.extend([profile('cmd'+name,pts),f'B{name} {name} 0 v=v(av)*v(cmd{name})'])
    return sources


def stimulus(name,av,drives):
    sources=[profile('av',av),*drive_lines(drives)]
    if name=='overload':
        sources.extend(['Vfault fault 0 pwl(0 0 350u 0 350.5u 1 410u 1 411u 0)',
                        'Gfault core 0 value={v(fault)*v(core)/10}'])
    if name in ('prebias','reverse'):
        start=0 if name=='prebias' else 355
        sources.extend([profile('external',[(0,0),(start+1,0),(start+2,1.2),(421,1.2),(422,0)]),
                        'Vforce drive 0 1.2','Gpre drive core value={v(external)*(v(drive)-v(core))/50}'])
    if name=='modes':
        sources.append('Gwork core 0 value={v(core)*v(work)/121}')
        sources.append('Vwork work 0 pwl(0 0 300u 0 301u 1 316u 1 317u 0 530u 0 531u 1 595u 1 596u 0)')
    return '\n'.join(sources)


def check(name,rows,trace,iterations):
    runs=[ns/1e3 for ns,word in trace if word>>16==5 and word&32]
    states={word>>16 for _,word in trace}
    resets=[];prev=0
    for ns,word in trace:
        if (word&32) and not prev: resets.append(ns/1000)
        prev=word&32
    faults=[t/1e3 for t,w in trace if w&2]
    expected=2 if name in ('modes','loss','brownout','overload','reverse') else 1
    health=[];active=[];index=0
    for r in rows:
        while index+1<len(trace) and trace[index+1][0]<=r[0]*1000: index+=1
        w=trace[index][1]
        if w&32:
            active.append(r[6]); health.append(r[1]>=2.99 and 1.14<=r[3]<=1.26 and r[4]>.55*r[1] and r[7]>.55*r[1] and r[8]>.65*r[6])
    failed=[]
    if len(resets)!=expected or not runs or trace[-1][1]>>16!=5: failed.append('boot_count')
    if not active or not all(health) or min(active)<1.10 or max(active)>1.30: failed.append('unsafe_release')
    if name=='modes' and not {7,8,9,11}<=states: failed.append('modes')
    if name in ('overload','prebias','reverse') and 12 not in states: failed.append('no_lock')
    if name in ('loss','brownout','nonmonotonic') and 12 in states: failed.append('unexpected_lock')
    if name=='nonmonotonic' and any(t<360 for t in resets): failed.append('early_release')
    if name=='overload' and (not faults or not 350<=faults[0]<=360): failed.append('short_response')
    if name in ('reverse','prebias') and any((w>>7)&1 for ns,w in trace if 351000<=ns<=420000): failed.append('reverse')
    if name=='prebias' and any(w&128 for ns,w in trace if ns<520000): failed.append('prebias_connect')
    if name=='modes' and not all(any(a<=ns/1000<=b and w>>16==state for ns,w in trace)
                                for a,b,state in [(320,365,7),(410,495,8),(600,695,11)]): failed.append('mode_order')
    return [dict(scenario=name,passes=iterations,boots=len(resets),first_release_us=resets[0] if resets else 0,
                 last_release_us=resets[-1] if resets else 0,first_fault_us=faults[0] if faults else 0,
                 min_active_V=min(active,default=0),max_active_V=max(active,default=0),
                 peak_supply_mA=max(-r[9]*1e3 for r in rows),failures=' '.join(failed))]


def cosim(name):
    av,stop=scenario(name,3.3)
    base=BUILD/'closed'/name
    events=monitors(name,av,stop)
    prev=None
    for it in range(8):
        trace,drives=rtl(base/str(it),events)
        if drive_lines(drives)==prev:
            return check(name,rows,trace,it)
        prev=drive_lines(drives)
        rows=circuit(f'closed/{name}/{it}','', 'tt',27,stimulus(name,av,drives),stop,
                     'v(av) v(bg) v(ref) v(pvd) v(raw) v(core) v(pg) v(rst) i(Vav) v(uv)')
        events=monitors(name,av,stop,rows)
    raise RuntimeError(f'{name}: enables did not converge')


if __name__=='__main__': save('cosim',cosim,sys.argv[1:] or SCENARIOS)
