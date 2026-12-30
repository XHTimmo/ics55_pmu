"""Fingerprint PMU sources, model-bearing decks and raw traces without copying them."""
from pathlib import Path
import hashlib
import json
from live_check import cases,case_id

ROOT=Path(__file__).resolve().parents[1]


def hashes():
    sources=['analog/ics55_core_guard.sp','analog/ics55_pmu.sp','rtl/ics55_pmu.sv','rtl/pmu_island.sv',
             'hardware/pmu_top.sv','hardware/island.sp','hardware/fixture.sp','hardware/bridge.sp',
             'hardware/live.cpp','hardware/map.py','hardware/dependencies.txt','assembly.py','live.py','live_check.py']
    return {name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in sources}


def trace_manifest():
    entries={}
    for group,plan in [('island',cases()+cases(True)),('mapped',cases())]:
        for c in plan:
            key=group+'/'+case_id(c)
            folder=ROOT/'build'/key
            entries[key]={name:hashlib.sha256((folder/name).read_bytes()).hexdigest()
                          for name in ('live.cir','trace.csv','log')}
    return entries


if __name__=='__main__':
    dest=ROOT/'build/reports'
    data={'sources':hashes(),'runs':trace_manifest()}
    (dest/'island_sources.json').write_text(json.dumps(data,indent=2,sort_keys=True)+'\n')
    print(len(data['runs']),'local evidence sets fingerprinted')
