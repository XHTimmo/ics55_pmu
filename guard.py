"""Dynamic fast guard measurement including input ramp, update at digital half rail."""
from analog_test import ROOT,BUILD,save
from bench import run
from itertools import product


def screen(arg):
    cr,t,v=arg
    subckt=(ROOT/'analog/ics55_core_guard.sp').read_text()
    body=f'''Vdd av 0 {v}
Vref ref 0 1.2
Vcore core 0 pwl(0 0.9 1u 0.9 5u 1.2 6u 1.2 6.2u 1 7u 1 7.2u 1.2)
Xd av 0 ref core guard ics55_core_guard
Cload guard 0 30f'''
    rows=run(str(BUILD/f'guard/{cr}_{v}_{t}'),subckt,body,'tran .001u 8u 0 .001u','v(core) v(guard) i(Vdd)',cr,t)
    edges=[r for q,r in zip(rows,rows[1:]) if (q[2]>v/2)!=(r[2]>v/2)]
    rise,fall=(edges[0][1],edges[1][1]) if len(edges)==3 else (0,0)
    return [dict(corner=cr,temp_C=t,vdd=v,edges=len(edges),rise_V=rise,fall_V=fall,
                 iq_uA=-rows[-1][3]*1e6,failures='' if 1.1<fall<1.18 and 1.13<rise<1.18 else 'guard')]


if __name__=='__main__': save('guard',screen,product(['tt','ss','ff','snfp','fnsp'],[-40,27,125],[3,3.3,3.6]))
