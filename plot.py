"""Render power-mode and protection plots using the last simulated TT iteration."""
import csv
from pathlib import Path

base=Path('build')
reports=base/'reports'
with (reports/'cosim.csv').open() as stream:
    indices={r['scenario']:int(r['passes'])-1 for r in csv.DictReader(stream)}
svg=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1050 540">',
     '<rect width="1050" height="540" rx="18" fill="#102139"/>',
     '<g font-family="sans-serif" font-size="14" fill="#e4f2ff">',
     '<text x="52" y="42" font-size="21" font-weight="bold">ICS55 PMU   /   TT   ·   3.3 V   ·   27 °C</text>']
core='#48d3c9';reset='#f6be63';uv='#fc8f92'
for x,caption,color in [(565,'VCORE',core),(710,'RESET_N',reset),(875,'UV_N',uv)]:
    svg.append(f'<path d="M{x} 35h30" stroke="{color}" stroke-width="3"/><text x="{x+40}" y="40">{caption}</text>')
for scenario,x0,x1,ystart,y0,y1,caption in [('modes',0,1100,102,0,1.3,'Cold start · RUN · SLEEP · STOP · STANDBY · restart   /   µs'),
                                          ('overload',349.98,350.20,338,.9,1.25,'10 Ω overload · time from fault onset   /   ns')]:
    traces=base/'closed'/scenario
    data=[list(map(float,r.split())) for r in (traces/str(indices[scenario])/'data').read_text().splitlines()]
    events=[(int(t)/1000,1 if int(w,16)&32 else 0) for t,w in (r.split() for r in (traces/str(indices[scenario]+1)/'control.txt').read_text().splitlines())]
    def px(t): return 85+910*(t-x0)/(x1-x0)
    def py(y): return ystart+145*(1-(max(y0,min(y1,y))-y0)/(y1-y0))
    def line(series,color,width=2):
        points=' '.join(f'{px(t):.2f},{py(v):.2f}' for t,v in series)
        svg.append(f'<polyline points="{points}" stroke="{color}" stroke-width="{width}" fill="none"/>')
    svg.append(f'<text x="85" y="{ystart-18}" font-size="16">{caption}</text>')
    for v in ([0,.4,.8,1.2] if x0==0 else [.9,1,1.1,1.2]):
        svg.append(f'<path d="M85 {py(v)}h910" stroke="#3b526b"/><text x="72" y="{py(v)+5}" text-anchor="end">{v} V</text>')
    for n in range(12):
        label=n*100 if x0==0 else n*20-20
        svg.append(f'<text x="{px(x0+(x1-x0)*n/11)}" y="{ystart+168}" text-anchor="middle">{label}</text>')
    shown=[r for r in data if x0<=r[0]*1e6<=x1]
    line([(r[0]*1e6,r[6]) for r in shown],core,2.5)
    lo=y0+.10*(y1-y0);hi=y0+.65*(y1-y0)
    def logical(value):return hi if value else lo
    current=next((x for t,x in reversed(events) if t<=x0),0)
    digital=[(x0,logical(current))]
    for t,x in events:
        if t<x0 or t>x1 or x==current:continue
        digital.extend([(t,logical(current)),(t,logical(x))]);current=x
    line([*digital,(x1,logical(current))],reset)
    if x0: line([(r[0]*1e6,logical(r[10]>1.65)+.02) for r in shown],uv,1.5)
svg.append('<text x="525" y="531" text-anchor="middle">Digital signals offset for clarity · voltage axis applies to VCORE</text></g></svg>')
(reports/'summary.svg').write_text('\n'.join(svg)+'\n')
