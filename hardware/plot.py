"""Draw the observed voltages at the hardware pins (not the logic commands)."""
from pathlib import Path
import csv

root=Path(__file__).resolve().parents[1]/'build'
svg=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1040 580">',
     '<rect width="1040" height="580" rx="16" fill="#102235"/>',
     '<g font-family="sans-serif" font-size="14" fill="#e7f3ff">',
     '<text x="48" y="42" font-size="22" font-weight="bold">ICS55 PMU   /   self-timed startup</text>',
     '<text x="987" y="42" text-anchor="end">TT · 3.3 V · 27 °C · 470 nF + 4.7 Ω</text>']


def samples(case):
    with (root/f'island/{case}_tt_3.3_27_10_/trace.csv').open() as f:
        return [{k:float(r[k]) for k in ('us','aon','ref','core','cpu_reset','cpu_clk')} for r in csv.DictReader(f)]


def pane(top,title,data,start,end,series,xticks):
    def x(t):return 86+(t-start)*898/(end-start)
    def y(v):return top+165-v*120
    svg.append(f'<text x="52" y="{top-26}" font-size="16">{title}</text>')
    for v in (0,.4,.8,1.2):
        svg.append(f'<path d="M86 {y(v)}h898" stroke="#34495e"/><text x="74" y="{y(v)+5}" text-anchor="end">{v} V</text>')
    for t in xticks:
        svg.append(f'<path d="M{x(t)} {top}v165" stroke="#34495e"/><text x="{x(t)}" y="{top+190}" text-anchor="middle">{t}</text>')
    for j,(signal,color) in enumerate(series):
        # Keep min and max per horizontal pixel, in time order, including narrow events.
        bins={}
        for r in data:
            if not start<=r['us']<=end:continue
            pair=(x(r['us']),y(r[signal]))
            bins.setdefault(int(pair[0]),[]).append(pair)
        pts=[]
        for b in bins.values():
            pts.extend(sorted({b[0],b[-1],min(b,key=lambda p:p[1]),max(b,key=lambda p:p[1])}))
        text=' '.join(f'{a:.2f},{b:.2f}' for a,b in pts)
        svg.append(f'<text x="{660+115*j}" y="{top-26}" fill="{color}">{signal}</text>')
        svg.append(f'<polyline points="{text}" fill="none" stroke="{color}" stroke-width="1.75"/>')


pane(112,'AON rail, VREF and VCORE (µs)',samples('boot'),0,850,
     [('aon','#fdc965'),('ref','#55c7ff'),('core','#57d7a1')],[0,100,200,300,400,500,600,700,800])
pane(365,'CPU clock and active-low reset · sleep to standby (µs)',samples('modes'),950,3550,
     [('cpu_clk','#55c7ff'),('cpu_reset','#fdc965')],[1000,1400,1800,2200,2600,3000,3400])
svg.append('</g></svg>')
(root/'reports/island.svg').write_text('\n'.join(svg)+'\n')
