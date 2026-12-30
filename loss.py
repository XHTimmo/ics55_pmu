"""Measure positive current into the external AVDD source during forced power loss."""
from itertools import product
import sys
from analog_test import BUILD,load,ports,profile,save
from bench import run


def loss(case):
    cr,v,t,fall,protected=case
    path=f'loss_check/{cr}_{fall}_{protected}'
    supply=profile('av',[(0,0),(10,v),(350,v),(350+fall,0),(500,0)])
    # Independent supply supervisor crosses 3.0 V. Include 50 ns latency,
    # then discharge gates over 50 ns. Output levels track their local domain.
    trip=350+fall*(v-3.0)/v+.05
    body=[ports(cr),supply,'Vlow low 0 0','Vdump dump 0 0']
    for name,on,rise in [('buf',123,2),('watch',148,1),('en',168,1),('link',168,1)]:
        body.extend([profile('ctrl'+name,[(0,0),(on,0),(on+rise,1),(trip,1),(trip+.05,0)]),
                     f'B{name} {name} 0 v=v(av)*v(ctrl{name})'])
    if not protected:
        body[0]=body[0].replace('Resr store cap','Resr raw cap')
    rows=run(str(BUILD/path),load(),'\n'.join(body),'tran .05u 500u 0 .15u',
             'v(av) v(core) v(raw) v(cap) i(Vav)',cr,t,extra=[cr+'_bjt',cr+'_mom'])
    if rows[-1][0]<499.99e-6: raise ValueError(path)
    off=[r for r in rows if r[0]>=350e-6]
    pre=[r[2] for r in rows if 330e-6<=r[0]<350e-6]
    peak=max(r[5] for r in off)*1000
    charge=sum(max(0,a[5]+b[5])*.5*(b[0]-a[0])*1e9 for a,b in zip(off,off[1:]))
    back=max(0,max(r[5] for r in off if r[0]>(350+fall+10)*1e-6)*1e6)
    checks=dict(operating=min(pre)>1.164 and max(pre)<1.236,charge=charge<1,steady=back<1,raw=abs(off[-1][3])<.1)
    return [dict(corner=cr,vdd=v,temp_C=t,fall_us=fall,protected=protected,peak_mA=peak,
                 back_nC=charge,late_uA=back,raw_end_V=off[-1][3],stored_end_V=off[-1][4],
                 failures=' '.join(k for k,ok in checks.items() if not ok))]


if __name__=='__main__':
    if sys.argv[1:] == ['--negative']:
        try: save('unprotected',loss,[('tt',3.3,27,f,0) for f in (.1,2,50)])
        except SystemExit:
            import csv
            with (BUILD/'reports/unprotected.csv').open() as f: rows=list(csv.DictReader(f))
            if len(rows)!=3 or any('charge' not in r['failures'] for r in rows): raise
            print('PASS negative control: capacitor bypass caused reverse charge in all cases')
        else: raise SystemExit('unprotected fixture did not fail')
    else:
        save('loss',loss,[(*pt,f,1) for pt,f in product([('tt',3.3,27),('ss',3,-40),('ff',3.6,125)],[.1,2,50])])
