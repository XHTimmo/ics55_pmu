import csv
import json
from pathlib import Path
import unittest
from summarize import fingerprints


def rows(name):
    with Path('reports',name+'.csv').open() as f: return list(csv.DictReader(f))


class Evidence(unittest.TestCase):
    def test_sources(self):
        self.assertEqual(fingerprints(),json.loads(Path('reports/sources.json').read_text()))
        analog=Path('analog/ics55_pmu.sp').read_text()
        self.assertIn('Xlink raw link core g nmod3p3_lp',analog)
        self.assertIn('Xcap raw link store g nmod3p3_lp',analog)
        self.assertIn('Xguard avdd g ref core uv_n',analog)

    def test_power_chain(self):
        for name,n in [('normal',3),('pex',15)]:
            data=rows(name)
            self.assertEqual(len(set(r['name'] for r in data)),n)
            self.assertEqual(len(data),n)
            for r in data:
                self.assertFalse(r['failures'])
                self.assertTrue(168<float(r['pg_us'])<280 and 168<float(r['por_us'])<280)
                self.assertTrue(1.164<=float(r['core_min'])<=float(r['core_max'])<=1.236)
                self.assertLess(float(r['drop_mV']),10)
        states={r['mode']:r for r in rows('power')}
        self.assertEqual(set(states),{'RUN','SLEEP','STOP','STANDBY'})
        self.assertLess(float(states['STANDBY']['max_core_V']),.1)
        for state in ['SLEEP','STOP']:
            self.assertGreater(float(states[state]['min_core_V']),1.164)
        self.assertLess(float(states['STOP']['analog_uA']),float(states['RUN']['analog_uA']))

    def test_protection(self):
        for name,n in [('guard',45),('loss',9),('reverse',18),('cosim',7)]:
            data=rows(name)
            self.assertEqual(len(data),n)
            self.assertFalse(any(r['failures'] for r in data))
        for r in rows('loss'):
            self.assertLess(float(r['late_uA']),1)
            self.assertLess(float(r['back_nC']),1)
        for r in rows('reverse'):
            self.assertLess(float(r['backfeed_uA']),1)
            self.assertLess(float(r['raw_V']),.1)
        for r in rows('cosim'): self.assertTrue(1.1<=float(r['min_active_V'])<=float(r['max_active_V'])<=1.3)
        for r in rows('guard'): self.assertTrue(1.10<float(r['fall_V'])<1.18)

    def test_negative_controls(self):
        data=rows('unprotected')
        self.assertEqual(len(data),3)
        self.assertTrue(all(float(r['back_nC'])>100 and 'charge' in r['failures'] for r in data))
        case,=[r for r in rows('history/no_fast_guard') if r['failures']]
        self.assertEqual(case['scenario'],'overload')
        self.assertLess(float(case['min_active_V']),1.1)
        fixed,=[r for r in rows('cosim') if r['scenario']=='overload']
        self.assertLess(float(fixed['first_fault_us'])-350,.1)
        self.assertGreater(float(fixed['min_active_V']),1.1)
