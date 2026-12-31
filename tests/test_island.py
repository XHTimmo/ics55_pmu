import csv
from pathlib import Path
import unittest
from live_check import cases,case_id,STOP


def rows(name):
    with Path('reports',name+'.csv').open() as f:return list(csv.DictReader(f))


class Island(unittest.TestCase):
    def test_matrix_and_rails(self):
        for pex,name in [(False,'island'),(True,'island_pex')]:
            data=rows(name)
            self.assertCountEqual([r['case'] for r in data],[case_id(c) for c in cases(pex)])
            for r in data:
                self.assertFalse(r['failures'],r)
                self.assertTrue(1.1<=float(r['min_active_V'])<=float(r['max_active_V'])<=1.3,r)
                self.assertLessEqual(float(r['aon_peak_V']),1.32)
                self.assertLess(float(r['overlap_peak_V']),.7)
                self.assertLess(float(r['early_gate_peak_V']),.7)
                self.assertLess(float(r['last_us']),STOP[r['scenario']])
                expected=2 if r['scenario'] in ('dip','loss','modes','overload','takeover') else 1
                self.assertEqual(int(r['boots']),expected)
        self.assertTrue(all(r['failures']=='bootstrap' and float(r['overlap_peak_V'])>2
                            for r in rows('history/early_overlap')))

    def test_events(self):
        files=list(Path('reports/island_events').glob('*.txt'))
        self.assertEqual(len(files),22)
        table={r['case']:r for r in rows('island')+rows('island_pex')}
        for p in files:
            r=table[p.stem];last_time=-1;release=False;boots=[];previous=None
            for line in p.read_text().splitlines():
                t,s,o=line.split();t=float(t);s=int(s,16);o=int(o,16)
                self.assertGreaterEqual(t,last_time);last_time=t
                self.assertNotEqual((s,o),previous);previous=(s,o)
                self.assertFalse(o&(1<<16) and o&(1<<15),'link/dump overlap')
                if o&(1<<14) and not release:boots.append(t)
                release=bool(o&(1<<14))
            self.assertEqual(len(boots),int(r['boots']))
            self.assertLess(abs(boots[0]-float(r['first_us'])),.02)
            self.assertTrue(release)

    def test_transistor_startup(self):
        import json
        r=json.loads(Path('reports/cdl_boot.json').read_text())
        self.assertFalse(r['failures'])
        self.assertEqual((r['logic_cells'],r['logic_mos'],r['samples']),(438,4528,12807))
        self.assertEqual(set(r['sha256']),{'mapped','deck','log','wave'})
        self.assertTrue(all(len(h)==64 for h in r['sha256'].values()))
        buf,watch,ldo=r['sequence_us'];release,=r['releases_us']
        self.assertTrue(110<buf<watch<ldo<r['first_clock_us']<release<r['stop_us'])
        self.assertGreaterEqual(r['clock_edges_at_release'],2)
        self.assertTrue(1.08<=r['minimum_aon_after_ready_V']<=r['peak_aon_V']<=1.32)
        self.assertGreaterEqual(r['minimum_active_V'],1.164)
        self.assertTrue(25<=r['lsi_kHz']<=60)
        tt,=[x for x in rows('island') if x['case']=='boot_tt_3.3_27_10_']
        self.assertLess(abs(release-float(tt['first_us'])),1)

    def test_mapped_loop(self):
        baseline={r['case']:r for r in rows('island')}
        mapped=rows('mapped')
        self.assertCountEqual([r['case'] for r in mapped],list(baseline))
        for r in mapped:
            self.assertFalse(r['failures'],r)
            before=baseline[r['case']]
            self.assertEqual(r['boots'],before['boots'])
            self.assertLess(abs(float(r['first_us'])-float(before['first_us'])),1)
            self.assertTrue(1.1<=float(r['min_active_V'])<=float(r['max_active_V'])<=1.3)

    def test_dut_and_fixture(self):
        import json
        from hardware.evidence import hashes
        meta=json.loads(Path('reports/island_sources.json').read_text())
        self.assertEqual(hashes(),meta['sources'])
        self.assertEqual(len(meta['runs']),39)
        for files in meta['runs'].values():
            self.assertEqual(set(files),{'trace.csv','log','live.cir'})

    def test_no_ideal_front_end(self):
        from assembly import front_lines
        front=front_lines(23)
        self.assertEqual(front['Xosc'],'Xosc av 0 ck33 ics55_lsi')
        self.assertIn('Xrelease drst rst cpu_reset core 0 pmu_isolate',front.values())
        self.assertIn('av av av 0 av ics55_pmu_analog',front['Xpm'])
        for f in ('hardware/island.sp','hardware/bridge.sp','../ics55_aon/views/boot.sp'):
            for line in Path(f).read_text().splitlines():
                if line.strip(): self.assertTrue(line[0] in '*.X+',line)

    def test_modes_and_timing(self):
        power=rows('island_power')
        self.assertCountEqual([int(r['phase']) for r in power],[5,7,8,11])
        for r in power: self.assertGreater(float(r['duration_us']),30)
        corners=rows('island_timing')
        self.assertEqual(len({r['corner'] for r in corners}),16)
        for r in corners:
            self.assertGreaterEqual(min(float(r[k]) for k in ('min_path_slack_ns','max_path_slack_ns')),0)
