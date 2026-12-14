"""Exercise IC grouped-coverage rejection without performing remote reads."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from finalize_production import check_range, discover, reduce
from inventory_probe import identity


class CoverageTest(unittest.TestCase):
    def setUp(self):
        self.sample = 'sample'
        self.lfn = '/store/example.root'
        self.plan = {'shards': [{'index': 0, 'job_sha256': 'sealed', 'sample': self.sample}]}
        self.manifest = {'samples': {self.sample: {'lfns': [self.lfn]}}}
        self.row = dict(sample=self.sample, lfn=self.lfn, entry_start=0, entry_stop=7, file_entries=7,
                        identity=identity(self.sample, self.lfn))

    def test_reject_partial_and_duplicate_sources(self):
        existing = set()
        check_range(self.row, self.plan['shards'][0], self.manifest, existing)
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            check_range(self.row, self.plan['shards'][0], self.manifest, existing)
        for change in (dict(entry_start=1), dict(entry_stop=6), dict(identity='foreign')):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, 'incomplete'):
                check_range(dict(self.row, **change), self.plan['shards'][0], self.manifest, set())

    def test_reject_missing_duplicate_and_foreign_attempts(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaisesRegex(ValueError, 'lack atomic acceptance'):
                reduce(self.plan, root, root, root/'reduced')
            for name in ('first', 'retry'):
                dest = root/'attempts'/name/'accepted.json'
                dest.parent.mkdir(parents=True)
                dest.write_text(json.dumps(dict(plan_index=0, job_digest='sealed')))
            with self.assertRaisesRegex(ValueError, 'Duplicate'):
                discover(self.plan, root)
            dest.unlink()
            (root/'attempts/first/accepted.json').write_text(json.dumps(dict(plan_index=0, job_digest='foreign')))
            with self.assertRaisesRegex(ValueError, 'foreign'):
                discover(self.plan, root)
