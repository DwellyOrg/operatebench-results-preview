"""Incremental Same44 aggregate publication; no provider execution."""
import json
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from tools import build
from test_build import Document

EXPECTED = {
    'claude-opus-5-6': (42, 44, '34.683624', '$34.68'),
    'claude-sonnet-5-6': (29, 36, '20.002606', '$20.00'),
}


class DecemberIntakeTests(unittest.TestCase):
    def test_historical_rows_metadata_and_downloads_are_unchanged(self):
        active = build.outputs()
        with patch.object(build, 'load_december', return_value=[]):
            previous = build.outputs()
        before = json.loads(previous['MODEL_AVERAGES.json'])
        after = json.loads(active['MODEL_AVERAGES.json'])
        self.assertEqual(len(before['models']), 39)
        self.assertEqual([r for r in after['models'] if r['model'] not in EXPECTED], before['models'])
        self.assertEqual(set(active) - set(previous), set(build.DECEMBER_FILES.values()))
        for name in previous.keys() - {'index.html', 'MODEL_AVERAGES.json'}:
            self.assertEqual(active[name], previous[name], name)
        for key in before.keys() - {'models', 'method', 'cost_assumptions'}:
            self.assertEqual(before[key], after[key], key)
        for key in ('method', 'cost_assumptions'):
            self.assertTrue(after[key].startswith(before[key]))
        self.assertEqual(after['models'], sorted(after['models'], key=lambda r: (
            -Fraction(**r['quality_rate']), -Fraction(**r['goal_rate']), r['model'].casefold(), r['model'])))

    def test_closed_schema_pin_and_resealed_mutations(self):
        model = next(iter(EXPECTED))
        raw = (build.ROOT / 'source' / build.DECEMBER_FILES[model]).read_bytes()
        value = json.loads(raw)
        self.assertEqual(build.parse_december(raw, sha256(raw).hexdigest(), model), value)
        for pin in (None, '', True, sha256(raw + b' ').hexdigest()):
            with self.subTest(pin=pin), self.assertRaises(ValueError):
                build.parse_december(raw, pin, model)
        mutations = [dict(schema_version=True), dict(model='another-model'), dict(provider='other'),
            dict(endpoint='other'), dict(reasoning='off'), dict(source_revision='not-public'),
            dict(source_variant='public-execution'), dict(case_set='other44'), dict(date='2026-02-30'),
            dict(cost_assumptions='unsafe/path'), dict(authority='not-public'), dict(observations=[])]
        for changes in (dict(assigned=True), dict(scored=43), dict(reliable=45), dict(goal_completed=False),
                        dict(excluded=1), dict(incomplete_usage=0), dict(estimated_cost_high_usd='0'),
                        dict(estimated_cost_low_usd='1e2'), dict(record='not-public')):
            mutations.append(dict(observations=[dict(value['observations'][0], **changes)]))
        for change in mutations:
            bad = json.dumps(dict(value, **change)).encode()
            with self.subTest(change=change), self.assertRaises(ValueError):
                build.parse_december(bad, sha256(bad).hexdigest(), model)
        for bad in (raw.replace(b'"schema_version": 1', b'"schema_version": 1, "schema_version": 1'),
                    raw + b' ' * 8192):
            with self.assertRaises(ValueError):
                build.parse_december(bad, sha256(bad).hexdigest(), model)

    def test_independent_activation_missing_unpinned_drift_and_symlink_refusal(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            shutil.copytree(build.ROOT / 'source', root / 'source')
            with patch.object(build, 'ROOT', root):
                both = build.load_december()
                self.assertEqual(len(both), 2)
                for model, filename in build.DECEMBER_FILES.items():
                    path = root / 'source' / filename
                    raw = path.read_bytes()
                    with patch.dict(build.DECEMBER_DIGESTS, {model: None}):
                        with self.assertRaises(ValueError):
                            build.load_december()
                        path.unlink()
                        one = build.load_december()
                        self.assertEqual(len(one), 1)
                        self.assertNotEqual(one[0][0]['model'], model)
                    with self.assertRaises(ValueError):
                        build.load_december()
                    path.write_bytes(raw + b' ')
                    with self.assertRaises(ValueError):
                        build.load_december()
                    path.unlink()
                    path.symlink_to(root / 'missing')
                    with self.assertRaises(ValueError):
                        build.load_december()
                    path.unlink()
                    path.write_bytes(raw)
                with patch.object(build, 'DECEMBER_DIGESTS', dict.fromkeys(build.DECEMBER_FILES)):
                    for filename in build.DECEMBER_FILES.values():
                        (root / 'source' / filename).unlink()
                    self.assertEqual(build.load_december(), [])
        rows = [build.november_average(both[0][0])]
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            build.add_december(rows, {'models': []}, both)

    def test_accepted_anthropic_rows_downloads_and_visible_costs(self):
        files = build.outputs()
        report = json.loads(files['MODEL_AVERAGES.json'])
        rows = {r['model']: r for r in report['models']}
        self.assertTrue(set(EXPECTED) <= rows.keys())
        self.assertEqual(len(rows), 41)
        page = files['index.html'].decode()
        doc = Document(); doc.feed(page)
        self.assertEqual(doc.models, [r['model'] for r in report['models']])
        self.assertIn('41 models · sorted by quality', page)
        self.assertIn('<strong>41</strong><span>models observed', page)
        for model, (quality, goal, amount, display) in EXPECTED.items():
            with self.subTest(model=model):
                row = rows[model]
                self.assertEqual(Fraction(**row['quality_rate']), Fraction(quality, 44))
                self.assertEqual(Fraction(**row['goal_rate']), Fraction(goal, 44))
                self.assertEqual(row['observation_count'], 1)
                self.assertEqual(row['average_full_run_estimate']['mean_cost_low_usd'], amount)
                self.assertEqual(row['average_full_run_estimate']['mean_cost_high_usd'], amount)
                self.assertFalse(row['average_full_run_estimate']['incomplete_usage'])
                html_row = page.split(f'<code>{model}</code>', 1)[1].split('</li>', 1)[0]
                self.assertIn(f'<strong>{display}</strong>', html_row)
                filename = model.upper().replace('-', '_') + '.json'
                self.assertIn(f'href="./{filename}"', page)
                packet = json.loads(files[filename])
                self.assertEqual(packet['reasoning'], 'adaptive-low')
                self.assertEqual(packet['case_set'], 'same-44-cases')
                self.assertEqual(packet['observations'][0]['scored'], 44)
                self.assertNotIn('source_revision', packet)
                for text in ('adaptive thinking with low effort requested', 'complete reported token usage',
                             'not an invoice'):
                    self.assertIn(text, packet['cost_assumptions'])
                    self.assertIn(text, page)
                    self.assertIn(text, report['cost_assumptions'])

    def test_next_accepted_model_uses_the_same_closed_intake(self):
        model = 'synthetic-december-model'
        template = json.loads((build.ROOT / 'source' / 'CLAUDE_OPUS_5_6.json').read_bytes())
        template.update(model=model, provider='synthetic', endpoint='chat', reasoning='none',
                        cost_assumptions='Synthetic usage estimate, not an invoice.')
        template['observations'][0].update(scored=43, excluded=1, goal_completed=30, reliable=20,
            estimated_cost_low_usd='1.234', estimated_cost_high_usd='1.234')
        raw = json.dumps(template).encode()
        with patch.dict(build.DECEMBER_FILES, {model: 'SYNTHETIC.json'}), \
             patch.dict(build.DECEMBER_ROUTES, {model: ('synthetic', 'chat', 'none')}):
            packet = build.parse_december(raw, sha256(raw).hexdigest(), model)
            rows, costs = build.add_december([], {'models': []}, [(packet, raw)])
        self.assertEqual(rows[0].quality, Fraction(20, 43))
        self.assertEqual(rows[0].goal, Fraction(30, 43))
        self.assertEqual(build.money(costs['models'][0]), '$1.23')


if __name__ == '__main__':
    unittest.main()
