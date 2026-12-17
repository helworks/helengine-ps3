"""Offline adversarial controls for the development benchmark."""
from copy import deepcopy
import unittest

from replay import compare


def fixture():
    """Construct two minimal, deterministic HUD and image traces."""
    rows = []
    for i,variant in enumerate('ABAAB'):
        gain = 3 if variant=='A' else 5
        samples = {key:dict(png=key) for key in ('1','125','159')}
        for frame,tick in (('193',32),('260',99)):
            samples[frame] = dict(gain=gain,tick=tick,result=tick*gain+1,elapsedRaw=frame,png=variant)
        rows.append(dict(launch=str(i),variant=variant,code=dict(gain=gain),samples=samples))
    return rows


class Controls(unittest.TestCase):
    """A matching result alone cannot demonstrate execution of an edit."""

    def test_repeat(self):
        """Require the rollback and independent unchanged builds."""
        rows = fixture()
        compare(rows)
        with self.assertRaises(ValueError):
            compare(rows[:3])
        rows[-1]['launch'] = rows[1]['launch']
        with self.assertRaises(ValueError):
            compare(rows)

    def test_mutations(self):
        """Reject consistent but wrong results, progression, images or pre-edit controls."""
        for key,value in [('tick',33), ('result',162), ('elapsedRaw','bad'), ('png','A'), ('gain',3)]:
            rows = fixture()
            for row in rows[1],rows[4]:
                row['samples']['193'][key] = value
            with self.assertRaises(ValueError):
                compare(rows)
        rows = fixture()
        rows[4]['samples']['159'] = rows[1]['samples']['159'] = dict(png='bad')
        with self.assertRaises(ValueError):
            compare(rows)

    def test_changed_control(self):
        """Reject a single inconsistent observation on the final independent launch."""
        rows = deepcopy(fixture())
        rows[4]['samples']['260']['png'] = 'drift'
        with self.assertRaises(ValueError):
            compare(rows)


if __name__=='__main__':
    unittest.main()
