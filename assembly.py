"""Expose the exact devices of the deliverable analog top to the ngspice fixture."""
from pathlib import Path

HW=Path(__file__).resolve().parent/'hardware'


def front_lines(trim):
    if not 0<=trim<32: raise ValueError('trim code')
    binding={'g':'0',**{f't{i}':'av' if trim&(1<<i) else '0' for i in range(5)}}
    result={}
    for line in (HW/'island.sp').read_text().splitlines():
        if not line or line[0] in '*.+':continue
        words=line.split()
        if not words[0].startswith('X') or words[0] in result:
            raise ValueError('only unique physical instances are permitted: '+line)
        result[words[0]]=' '.join(binding.get(w,w) for w in words)
    return result


def fixture(trim):
    lines=front_lines(trim);names=list(lines)
    emitted=[];result=[]
    for line in (HW/'fixture.sp').read_text().splitlines():
        if line.startswith('* @front '):
            _,_,first,last=line.split()
            for name in names[names.index(first):names.index(last)+1]:
                emitted.append(name);result.append(lines[name])
        else:result.append(line)
    if emitted!=names:raise ValueError('front end devices missing or repeated in stimulus')
    return '\n'.join(result)


def check_system(modules):
    text=(HW/'island.sp').read_text().replace('\n+',' ')
    header,=[l.split() for l in text.splitlines() if l.startswith('.subckt')]
    if header[1]!='ics55_pmu_front' or header[2:]!=list(modules['ics55_pmu_front']['ports']):
        raise ValueError('SPICE and Verilog front end port order differ')
    top=modules['ics55_pmu_system']; cells=top['cells']
    front=cells['front']['connections'];ctrl=cells['controller']['connections']
    pairs={'clk':'osc','rst':'reset_n','valid':'av_ok','refok':'ref_ok','pvdok':'pvd','pgok':'pg',
           'porlv':'por_n','uvok':'uv_n','emptylv':'empty','dbuf':'buf_en','dwatch':'watch_en',
           'dldo':'ldo_en','dlow':'low','dlink':'link','ddump':'dump','drst':'cpu_reset_n','dclk':'core_clk'}
    for a,b in pairs.items():
        if front[a]!=ctrl[b] or not front[a]:raise ValueError('bad crossing: '+a)
    if not any(c['type']=='$_NOT_' and c['connections']['A']==ctrl['isolate'] and
               c['connections']['Y']==front['diso'] for c in cells.values()):
        raise ValueError('isolation must be inverted')
    for i,bit in enumerate(top['ports']['trim']['bits']):
        if front['t'+str(i)]!=[bit]:raise ValueError('trim order')
    for a,b in {'cpu_reset':'core_reset_n','cpu_clk':'boot_clock','isocore':'core_data_allowed',
                'av':'avdd','g':'g','core':'vcore','aon':'aon','sense':'sense','store':'store'}.items():
        if front[a]!=top['ports'][b]['bits']:raise ValueError('bad top port: '+b)
    fixture(23)
    print('PASS 34 SPICE ports, AON feedback and commands, isolation polarity and trim order')


if __name__=='__main__':
    import json
    check_system(json.loads(Path('build/system.json').read_text())['modules'])
