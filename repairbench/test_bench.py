"""Exercise the regular solver and an independent seven-slot score oracle."""
import itertools
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

from bench import JOBS, SKILLS, SLOTS, RESERVE, WAIT, best, valid, score


class Rota(unittest.TestCase):
    def test_all_64_closures_each_way(self):
        for bits in itertools.product([False, True], repeat=6):
            closed = set(itertools.compress(SLOTS, bits))
            regular = best(closed)
            self.assertTrue(valid(regular, closed))
            self.assertNotIn(RESERVE, regular)
            self.assertFalse(set(regular) & closed)
            for standby in [False, True]:
                simulated = list(regular)
                if standby and simulated[2] == WAIT:
                    simulated[2] = RESERVE
                choices = [
                    [WAIT] + [s for s in SLOTS + ((RESERVE,) if standby else ())
                              if s not in closed and s[1:] in item[2] and item[1] in SKILLS[s[0]]]
                    for item in JOBS.values()
                ]
                feasible = [p for p in itertools.product(*choices)
                            if len(set(p) - {WAIT}) == 6 - p.count(WAIT)]
                rank = lambda p: (*score(p), int(RESERVE in p))
                self.assertEqual(rank(simulated), min(map(rank, feasible)))

    def test_chain(self):
        self.assertEqual(best({'A1000'}), ('B1000','C1000','WAIT','A1030','B1030','C1030'))
        self.assertEqual(score(best({'A1000'})), (0, 1, 2))

    def test_exhausted(self):
        self.assertEqual(best(set(SLOTS)), (WAIT,)*6)

    def test_wrong_skill_or_overlap(self):
        self.assertFalse(valid(('C1000','B1000','A1000','A1030','B1030','C1030'), set()))
        self.assertFalse(valid(('B1000','B1000','C1000','A1030','B1030','C1030'), set()))
        self.assertFalse(valid(('B1000','C1000','D1100','A1030','B1030','C1030'), {'A1000'}))

    def test_no_release_cli(self):
        for attempt in [('verify','--reserve'),('release',),('recheck','--approved'),('plan','--reserve')]:
            result = self.invoke(*attempt)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, '')

    def test_forged_card(self):
        import bench
        record = bench.regular(['A1000'])
        for mutation in ('closures','slot'):
            data = json.loads(json.dumps(record))
            if mutation == 'closures':
                data['closed'] = []
            else:
                data['slots'][2] = RESERVE
            result = self.invoke('recheck', stdin=json.dumps(data))
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, '')

    def invoke(self,*args,stdin=''):
        return subprocess.run([sys.executable,'-IB',str(Path(__file__).with_name('bench.py')),*args],
                              text=True, capture_output=True, input=stdin,
                              env={**os.environ, 'LOBSTER_ARGS_JSON':'{"closed":["A1000"]}'})
