"""Local-only ICS55 9T SVT synthesis, Liberty function export and ideal-clock STA."""
import csv
import json
import os
from pathlib import Path
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor

ROOT=Path(__file__).resolve().parents[1]
BUILD=ROOT/'build'
LIB=Path(os.environ['PDK'])/'IP/STD_cell/ICsprout55_SC9T_BASIC_SVT/liberty'
libs=sorted(LIB.glob('*_basic_nldm.lib'))
tt,=[p for p in libs if '_tt_v1p2_25c_' in p.name]
BUILD.mkdir(exist_ok=True)


def yosys(name,cmd):
    (BUILD/(name+'.ys')).write_text(cmd+'\n')
    subprocess.run([os.environ.get('YOSYS_MAP','yosys'),'-q','-l',BUILD/(name+'.log'),BUILD/(name+'.ys')],cwd=ROOT,check=True)


yosys('map',f'''read_verilog -sv ../ics55_por/rtl/por_sync.v rtl/ics55_pmu.sv rtl/pmu_island.sv
synth -top pmu_island -flatten -noabc
dfflibmap -liberty {tt}
abc -liberty {tt}
clean
stat -liberty {tt}
write_verilog -noattr -noexpr -nohex build/9t.v
write_json build/9t.json''')
cell_types=[c['type'] for c in json.loads((BUILD/'9t.json').read_text())['modules']['pmu_island']['cells'].values() if c['type']!='$scopeinfo']
if not cell_types or not all(k.endswith('_9TSVT') for k in cell_types): raise ValueError('unmapped logic')
models=' '.join(sorted(set(cell_types)))
yosys('functions',f'''read_liberty -ignore_miss_func -ignore_miss_dir -ignore_buses {tt}
select {models}
write_verilog -selected -noattr build/9t-models.v''')
print(len(cell_types),'9T cells;',sum(c.startswith('DFF') for c in cell_types),'registers')


def corner(lib):
    name=lib.stem.removeprefix('ICsprout55_9TSVT_').removesuffix('_basic_nldm')
    path=BUILD/(name+'.tcl')
    path.write_text(f'''read_liberty {lib}
read_verilog 9t.v
link_design pmu_island
create_clock -name lsi -period 16666.66 [get_ports osc]
set_clock_transition 0.1 [get_clocks lsi]
set_load 0.01 [all_outputs]
report_checks -from [all_registers -clock lsi -output_pins] -to [all_registers -clock lsi -data_pins] -path_delay min_max -digits 5
exit
''')
    result=subprocess.run([os.environ.get('STA','sta'),'-no_init','-no_splash',path.name],cwd=BUILD,
                          capture_output=True,text=True,check=True)
    log=result.stdout+'\n'+result.stderr
    (BUILD/(name+'.sta')).write_text(log)
    # OpenSTA can report separate recovery/removal and data path groups.
    paths=re.findall(r'Path Type: (min|max)\s.*?([-0-9.]+)\s+slack \((?:MET|VIOLATED)\)',log,re.S)
    if {mode for mode,_ in paths}!={'min','max'} or 'Error:' in log: raise ValueError(log[-1200:])
    return [name,*(min(float(slack) for mode,slack in paths if mode==kind) for kind in ('min','max'))]


with ThreadPoolExecutor(3) as pool: rows=list(pool.map(corner,libs))
(BUILD/'reports').mkdir(exist_ok=True)
with (BUILD/'reports/island_timing.csv').open('w',newline='') as f:
    writer=csv.writer(f,lineterminator='\n');writer.writerow(['corner','min_path_slack_ns','max_path_slack_ns']);writer.writerows(rows)
print('Ideal clock register paths',len(rows),'corners. Min hold / setup:',min(r[1] for r in rows),min(r[2] for r in rows))
if any(min(r[1:])<0 for r in rows): raise SystemExit(1)
