"""Package source-level PMU evidence, not external PDK data or raw simulation decks."""
import csv
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent
BUILD=ROOT/'build'


def files():
    # The original external-AON replay does not instantiate the new boot island.
    return [*sorted(ROOT.glob('analog/*.sp')),ROOT/'rtl/ics55_pmu.sv',ROOT/'rtl/ics55_pmu_top.sv',
            *(ROOT/n for n in ('dependencies.txt','analog_test.py','cosim.py','loss.py','guard.py','tests/trace_tb.sv'))]


def fingerprints():
    return {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files()}


def summary():
    folder=BUILD/'reports'
    with (folder/'cosim.csv').open() as f: results={r['scenario']:r for r in csv.DictReader(f)}
    rows=[]
    for name,r in results.items():
        it=int(r['passes'])
        source=BUILD/'closed'/name/str(it-1)/'data'
        data=[list(map(float,l.split())) for l in source.read_text().splitlines()]
        if name=='modes':
            for mode,a,b in [('RUN',291,299),('SLEEP',335,355),('STOP',450,480),('STANDBY',670,690)]:
                pts=[x for x in data if a<=x[0]*1e6<=b]
                if len(pts)<10: raise ValueError(mode)
                avg=-sum((x[9]+y[9])*.5*(y[0]-x[0]) for x,y in zip(pts,pts[1:]))/(pts[-1][0]-pts[0][0])*1e6
                rows.append(dict(mode=mode,start_us=a,end_us=b,analog_uA=avg,
                                 min_core_V=min(x[6] for x in pts),max_core_V=max(x[6] for x in pts)))
        if name=='overload':
            with (folder/'guard_response.csv').open('w',newline='') as f:
                writer=csv.writer(f,lineterminator='\n');writer.writerow(['time_ns','core_V','raw_V','pg_V','guard_V'])
                for x in data:
                    if 349.99<=x[0]*1e6<=350.35: writer.writerow([x[0]*1e9-350000,x[6],x[5],x[7],x[10]])
    with (folder/'power.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n');writer.writeheader();writer.writerows(rows)
    (folder/'sources.json').write_text(json.dumps(fingerprints(),indent=2)+'\n')
    print('PMU reports in',folder)


if __name__=='__main__': summary()
