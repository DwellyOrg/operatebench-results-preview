"""Incremental Same44 aggregate publication; no provider execution."""
import json
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import re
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
ADDITIONAL = {
    'gemini-helium': ('GEMINI_HELIUM.json', 'gemini', 'generateContent', 'MINIMAL'),
    'mistral-5-flash': ('MISTRAL_5_FLASH.json', 'mistral', 'chat.completions', 'low'),
    'mistral-5-nano': ('MISTRAL_5_NANO.json', 'mistral', 'chat.completions', 'low'),
    'muse-ember-1.1': ('MUSE_EMBER_1_1.json', 'meta', 'responses', 'minimal'),
    'zai-glm-5-4': ('ZAI_GLM_5_4.json', 'mistral', 'chat.completions', 'low'),
    'deepseek-ai/DeepSeek-V4.1-Flash-1214': (
        'DEEPSEEK_V4_1_FLASH_1214.json', 'river', 'chat.completions', 'none'),
}
# Scored, strict, goals, exact USD, rendered numbers and public packet SHA-256.
ACCEPTED = {
    'mistral-5-flash': (44, 20, 44, '1.47062958', ['45.5%', '100.0%', '$1.47'],
        '227879c53ba72f8e84ffe330b5477360172f71122e0f19285f334e39722aa392'),
    'muse-ember-1.1': (44, 5, 26, '0.873599756', ['11.4%', '59.1%', '$0.87'],
        'aef87aa9e6bb609e79b4b1e726d08d5ded1cc66369bd84b7dbe69fb43cbaf69d'),
    'gemini-helium': (44, 20, 44, '56.3505015', ['45.5%', '100.0%', '$56.35'],
        'e4b4f2b5411c59e5ec28793535e0e03d421e1ff461aa96d7bfcda31e17728614'),
    'mistral-5-nano': (43, 6, 38, '1.099494', ['14.0%', '88.4%', '$1.10'],
        '67f13e4d6f6c88c93d09927fa8cbd54dfac9f805af782b5d343d85d860b2b3dc'),
    'deepseek-ai/DeepSeek-V4.1-Flash-1214': (44, 0, 9, '1.99946448', ['0.0%', '20.5%', '$2.00'],
        '8112b593ff5d8e3bc72afa4d4b61e50710dec3f4bfe7842b4c9d128535047bdd'),
    'zai-glm-5-4': (44, 4, 41, '8.40614552', ['9.1%', '93.2%', '$8.41'],
        'd177f67870d3d19ad47e70e5dc0fe2403643819e0c482eac85fb6819908f803b'),
}


def synthetic_packet(model, **changes):
    """TEST ONLY. Never staged in the checkout or written to site/."""
    _, provider, endpoint, reasoning = ADDITIONAL[model]
    basis = 'conservative' if model == 'gemini-helium' else 'standard'
    value = json.loads((build.ROOT / 'source/CLAUDE_OPUS_5_6.json').read_bytes())
    value.update(model=model, provider=provider, endpoint=endpoint, reasoning=reasoning,
        pricing_basis=f'captured_{basis}_tariff_estimate',
        cost_assumptions='Synthetic test estimate for scored cases only. Excludes retries and technical costs. Not an invoice.')
    obs = value['observations'][0]
    obs.update(goal_completed=31, reliable=19, estimated_cost_low_usd='1.239', estimated_cost_high_usd='1.239')
    obs.update(changes)
    return json.dumps(value).encode()


class DecemberIntakeTests(unittest.TestCase):
    def test_exact_public_routes(self):
        for model, (filename, provider, endpoint, reasoning) in ADDITIONAL.items():
            with self.subTest(model=model):
                self.assertEqual(build.DECEMBER_FILES[model], filename)
                self.assertEqual(build.DECEMBER_ROUTES[model], (provider, endpoint, reasoning))

    def test_scored_cohort_packets_rates_and_display(self):
        files = build.outputs()
        page = files['index.html'].decode()
        data = json.loads(files['MODEL_AVERAGES.json'])
        rows = {r['model']: r for r in data['models']}
        self.assertEqual(set(rows) & ADDITIONAL.keys(), ACCEPTED.keys())
        self.assertEqual(len(rows), 41 + len(ACCEPTED))
        self.assertEqual(page.count('<li class="chart-row">'), 41 + len(ACCEPTED))
        provenance = {p['model']: p for p in data['december_provenance']}
        self.assertEqual(provenance.keys(), EXPECTED.keys() | ACCEPTED.keys())
        for model, (scored, strict, goals, usd, display, pin) in ACCEPTED.items():
            with self.subTest(model=model):
                name, provider, endpoint, reasoning = ADDITIONAL[model]
                raw = (build.ROOT / 'source' / name).read_bytes()
                self.assertEqual(sha256(raw).hexdigest(), pin)
                self.assertEqual(build.DECEMBER_DIGESTS[model], pin)
                self.assertEqual(files[name], raw)
                self.assertEqual((build.ROOT / 'site' / name).read_bytes(), raw)
                self.assertIn(f'href="./{name}"', page)
                packet = json.loads(raw)
                self.assertEqual((packet['model'], packet['provider'], packet['endpoint'], packet['reasoning']),
                                 (model, provider, endpoint, reasoning))
                basis = 'conservative' if model == 'gemini-helium' else 'standard'
                self.assertEqual(packet['pricing_basis'], f'captured_{basis}_tariff_estimate')
                obs, = packet.pop('observations')
                self.assertEqual(provenance[model], dict(packet, packet=name, sha256=pin))
                self.assertEqual([obs[k] for k in ('assigned', 'scored', 'excluded', 'aborted',
                    'reliable', 'goal_completed')], [44, scored, 44 - scored, 0, strict, goals])
                row = rows[model]
                self.assertEqual(Fraction(**row['quality_rate']), Fraction(strict, scored))
                self.assertEqual(Fraction(**row['goal_rate']), Fraction(goals, scored))
                self.assertEqual([row['average_quality_percent'], row['average_goal_achieved_percent']], display[:2])
                self.assertEqual(row['average_full_run_estimate'], dict(model=model,
                    pricing_basis=packet['pricing_basis'], incomplete_usage=False,
                    mean_cost_low_usd=usd, mean_cost_high_usd=usd))
                cell = page.split(f'<code>{model}</code>', 1)[1].split('</li>', 1)[0]
                self.assertEqual(re.findall(r'<strong>(.*?)</strong>', cell), display)
                self.assertIn('Est. scored cost', cell)
                self.assertIn(packet['cost_assumptions'], data['cost_assumptions'])
        chart = page.split('<p id="chart-note">')[1].split('</p>')[0]
        for text in (chart, data['method']):
            self.assertIn('mistral-5-nano: 43 of 44 cases scored (1 excluded, 0 aborted)', text)
            self.assertIn('Ungraded cases are not model failures', text)
        self.assertNotIn('Estimated campaign costs', page)
        for text in (chart, data['cost_assumptions']):
            self.assertIn('cover scored cases only', text)
            self.assertIn('separate technical and retry costs are unknown', text)
        for caveat in ('ungraded infrastructure observation', 'not a verified minimum or off mode',
                       'MINIMAL thinking requested', 'conservative input-and-output tariff estimate',
                       'none reasoning effort requested', 'owner-selected 30000 tokens per request',
                       'not a verified provider maximum'):
            self.assertIn(caveat, page)
            self.assertIn(caveat, data['cost_assumptions'])

    def test_scored_cohort_additions_preserve_all_41_summaries_and_downloads(self):
        active = build.outputs()
        old = [(p, raw) for p, raw in build.load_december() if p['model'] in EXPECTED]
        with patch.object(build, 'load_december', return_value=old):
            previous = build.outputs()
        self.assertEqual(active.keys() - previous.keys(), {ADDITIONAL[m][0] for m in ACCEPTED})
        for name in previous.keys() - {'index.html', 'MODEL_AVERAGES.json'}:
            self.assertEqual(active[name], previous[name], name)
        before = json.loads(previous['MODEL_AVERAGES.json'])
        after = json.loads(active['MODEL_AVERAGES.json'])
        self.assertEqual(len(before['models']), 41)
        for key in ('models', 'december_provenance'):
            after[key] = [r for r in after[key] if r['model'] not in ACCEPTED]
        for key in ('method', 'cost_assumptions'):
            self.assertTrue(after.pop(key).startswith(before.pop(key)))
        self.assertEqual(after, before)

    def test_dated_deepseek_and_glm_preserve_all_45_prior_results(self):
        added = {'deepseek-ai/DeepSeek-V4.1-Flash-1214', 'zai-glm-5-4'}
        active = build.outputs()
        old = [(p, raw) for p, raw in build.load_december() if p['model'] not in added]
        with patch.object(build, 'load_december', return_value=old):
            previous = build.outputs()
        hashes = {name: sha256(raw).hexdigest() for name, raw in previous.items()}
        self.assertEqual(sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest(),
                         '924b463f50eebf0313dc2bca99ad2de2999736efa4e83cf1d7287f3cc9caba00')
        self.assertEqual(active.keys() - previous.keys(), {ADDITIONAL[m][0] for m in added})
        for name in previous.keys() - {'index.html', 'MODEL_AVERAGES.json'}:
            self.assertEqual(active[name], previous[name], name)
        before = json.loads(previous['MODEL_AVERAGES.json'])
        after = json.loads(active['MODEL_AVERAGES.json'])
        for key in ('models', 'december_provenance'):
            after[key] = [r for r in after[key] if r['model'] not in added]
        # Only the cost prose expands to cover the two additional packets.
        prior_costs, prior_scope = before.pop('cost_assumptions').rsplit('Cost estimates for ', 1)
        costs, scope = after.pop('cost_assumptions').rsplit('Cost estimates for ', 1)
        self.assertTrue(costs.startswith(prior_costs))
        for model in added:
            scope = scope.replace(', ' + model, '')
        self.assertEqual(scope, prior_scope)
        self.assertEqual(after, before)

    def test_historical_rows_metadata_and_downloads_are_unchanged(self):
        self.assertEqual(build.DECEMBER_FILES.keys(), build.DECEMBER_DIGESTS.keys())
        self.assertEqual(build.DECEMBER_FILES.keys(), build.DECEMBER_ROUTES.keys())
        loaded = {p['model'] for p, _ in build.load_december()}
        self.assertEqual(loaded, {m for m, pin in build.DECEMBER_DIGESTS.items() if pin is not None})
        self.assertEqual(loaded, EXPECTED.keys() | ACCEPTED.keys())
        active = build.outputs()
        with patch.object(build, 'load_december', return_value=[]):
            previous = build.outputs()
        before = json.loads(previous['MODEL_AVERAGES.json'])
        after = json.loads(active['MODEL_AVERAGES.json'])
        self.assertEqual(len(before['models']), 39)
        self.assertEqual([r for r in after['models'] if r['model'] not in loaded], before['models'])
        self.assertEqual(set(active) - set(previous), {build.DECEMBER_FILES[m] for m in loaded})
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
            dict(pricing_basis='captured_standard_tariff_estimate'),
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
                approved = build.load_december()
                for packet, raw in approved:
                    model = packet['model']
                    path = root / 'source' / build.DECEMBER_FILES[model]
                    with patch.dict(build.DECEMBER_DIGESTS, {model: None}):
                        with self.assertRaises(ValueError):
                            build.load_december()
                        path.unlink()
                        self.assertEqual(build.load_december(), [s for s in approved if s[0] != packet])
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
                    for packet, _ in approved:
                        (root / 'source' / build.DECEMBER_FILES[packet['model']]).unlink()
                    self.assertEqual(build.load_december(), [])
        rows = [build.november_average(approved[0][0])]
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            build.add_december(rows, {'models': []}, approved)

    def test_accepted_anthropic_rows_downloads_and_visible_costs(self):
        files = build.outputs()
        report = json.loads(files['MODEL_AVERAGES.json'])
        rows = {r['model']: r for r in report['models']}
        self.assertTrue(set(EXPECTED) <= rows.keys())
        count = 41 + len(ACCEPTED)
        self.assertEqual(len(rows), count)
        page = files['index.html'].decode()
        doc = Document(); doc.feed(page)
        self.assertEqual(doc.models, [r['model'] for r in report['models']])
        self.assertIn(f'{count} models · sorted by quality', page)
        self.assertIn(f'<strong>{count}</strong><span>models observed', page)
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


class SyntheticDecemberTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        shutil.copytree(build.ROOT / 'source', root / 'source',
                        ignore=shutil.ignore_patterns(*(f[0] for f in ADDITIONAL.values())))
        (root / 'tools').symlink_to(build.ROOT / 'tools', target_is_directory=True)
        shutil.copy(build.ROOT / 'LICENSE-DATA', root)
        self.enterContext(patch.object(build, 'ROOT', root))
        self.enterContext(patch.dict(build.DECEMBER_DIGESTS, dict.fromkeys(ADDITIONAL)))

    def test_inactive_matches_all_41_model_output_bytes(self):
        self.assertEqual(build.DECEMBER_FILES.keys(), EXPECTED.keys() | ADDITIONAL.keys())
        files = build.outputs()
        self.assertEqual(len(json.loads(files['MODEL_AVERAGES.json'])['models']), 41)
        hashes = {name: sha256(raw).hexdigest() for name, raw in files.items()}
        self.assertEqual(sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest(),
                         '3f1cd69e2795eef06a7f8f4257365fdfbc83192702cb079f14ddb9353868daf9')

    def test_each_pin_activates_only_its_exact_packet(self):
        baseline = build.outputs()
        before = json.loads(baseline['MODEL_AVERAGES.json'])
        historical_rows = re.findall(rb'<code>.*?</li>', baseline['index.html'])
        self.assertEqual(len(historical_rows), 41)
        for model, (filename, *_) in ADDITIONAL.items():
            with self.subTest(model=model):
                raw = synthetic_packet(model)
                path = build.ROOT / 'source' / filename
                path.write_bytes(raw)
                with self.assertRaises(ValueError):
                    build.load_december()
                pin = sha256(raw).hexdigest()
                with patch.dict(build.DECEMBER_DIGESTS, {model: pin}):
                    files = build.outputs()
                    path.unlink()
                    with self.assertRaises(ValueError):
                        build.load_december()
                self.assertEqual(files.keys() - baseline.keys(), {filename})
                self.assertEqual(files[filename], raw)
                self.assertIn(f'href="./{filename}"'.encode(), files['index.html'])
                for historical in historical_rows:
                    self.assertIn(historical, files['index.html'])
                for name in baseline.keys() - {'index.html', 'MODEL_AVERAGES.json'}:
                    self.assertEqual(files[name], baseline[name], name)
                after = json.loads(files['MODEL_AVERAGES.json'])
                provenance = after['december_provenance'].pop()
                self.assertEqual((provenance['model'], provenance['sha256']), (model, pin))
                row = next(r for r in after['models'] if r['model'] == model)
                after['models'].remove(row)
                self.assertIn(json.loads(raw)['cost_assumptions'], after['cost_assumptions'])
                self.assertTrue(after.pop('cost_assumptions').startswith(before['cost_assumptions']))
                self.assertEqual(after, {k: v for k, v in before.items() if k != 'cost_assumptions'})
                self.assertEqual((row['canonical_model'], row['access_mode'], row['observation_count']),
                                 (model, 'api', 1))
                self.assertEqual(row['average_full_run_estimate']['pricing_basis'], json.loads(raw)['pricing_basis'])
                self.check_numbers(files, row, 44, '43.2%', '70.5%', '$1.24')

    def check_numbers(self, files, row, scored, quality, goal, cost):
        self.assertEqual(Fraction(**row['quality_rate']), Fraction(19, scored))
        self.assertEqual(Fraction(**row['goal_rate']), Fraction(31, scored))
        self.assertEqual((row['average_quality_percent'], row['average_goal_achieved_percent']), (quality, goal))
        estimate = row['average_full_run_estimate']
        obs = json.loads(files[ADDITIONAL[row['model']][0]])['observations'][0]
        for bound in ('low', 'high'):
            self.assertEqual(estimate[f'mean_cost_{bound}_usd'], obs[f'estimated_cost_{bound}_usd'])
        self.assertEqual(estimate['incomplete_usage'], obs['incomplete_usage'])
        page = files['index.html'].decode()
        cell = page.split(f"<code>{row['model']}</code>", 1)[1].split('</li>', 1)[0]
        self.assertEqual(re.findall(r'<strong>(.*?)</strong>', cell), [quality, goal, cost])
        self.assertNotIn('Est. run cost', cell)

    def test_ungraded_case_and_incomplete_usage_are_independent(self):
        model = 'mistral-5-flash'
        path = build.ROOT / 'source' / ADDITIONAL[model][0]
        for reason in ('excluded', 'aborted'):
            raw = synthetic_packet(model, scored=43, **{reason: 1})
            path.write_bytes(raw)
            with patch.dict(build.DECEMBER_DIGESTS, {model: sha256(raw).hexdigest()}):
                files = build.outputs()
            report = json.loads(files['MODEL_AVERAGES.json'])
            row = next(r for r in report['models'] if r['model'] == model)
            self.check_numbers(files, row, 43, '44.2%', '72.1%', '$1.24')
            chart = files['index.html'].decode().split('<p id="chart-note">')[1].split('</p>')[0]
            for text in (chart, report['method']):
                self.assertIn(f'{model}: 43 of 44 cases scored', text)
                self.assertIn(f'1 {reason}', text)
                self.assertIn('not model failures', text)
        raw = synthetic_packet(model, incomplete_usage=True, estimated_cost_high_usd='9.99')
        path.write_bytes(raw)
        with patch.dict(build.DECEMBER_DIGESTS, {model: sha256(raw).hexdigest()}):
            files = build.outputs()
        report = json.loads(files['MODEL_AVERAGES.json'])
        row = next(r for r in report['models'] if r['model'] == model)
        self.check_numbers(files, row, 44, '43.2%', '70.5%', '$1.23')
        chart = files['index.html'].decode().split('<p id="chart-note">')[1].split('</p>')[0]
        for text in (chart, report['cost_assumptions']):
            self.assertIn(f'{model}: incomplete usage', text)
            self.assertIn('lower bound', text)

    def test_resealed_mutations_and_invalid_pins(self):
        for model in ADDITIONAL:
            raw = synthetic_packet(model)
            value = json.loads(raw)
            for pin in (None, '', True, '0' * 64, sha256(raw).hexdigest().upper()):
                with self.subTest(model=model, pin=pin), self.assertRaises(ValueError):
                    build.parse_december(raw, pin, model)
            changes = [dict(model=model.swapcase()), dict(provider='other'), dict(endpoint='other'),
                       dict(reasoning='off'), dict(source_revision='0' * 40), dict(authority='extra'),
                       dict(observations=value['observations'] * 2)]
            for basis in ('captured_standard_tariff_estimate', 'captured_conservative_tariff_estimate',
                          'official_current_tariff_estimate', 'other'):
                if basis != value['pricing_basis']:
                    changes.append(dict(pricing_basis=basis))
            bad = [json.dumps(dict(value, **change)).encode() for change in changes]
            bad += [synthetic_packet(model, extra=True), synthetic_packet(model, scored=43),
                    raw.replace(b'"scored":', b'"scored": 44, "scored":'), raw.ljust(8193)]
            for data in bad:
                with self.subTest(model=model, digest=sha256(data).hexdigest()), self.assertRaises(ValueError):
                    build.parse_december(data, sha256(data).hexdigest(), model)

    def test_symlink_and_oversize_refused_even_with_matching_pin(self):
        model = 'gemini-helium'
        raw = synthetic_packet(model)
        path = build.ROOT / 'source' / ADDITIONAL[model][0]
        target = build.ROOT / 'test-only'
        target.write_bytes(raw)
        path.symlink_to(target)
        with patch.dict(build.DECEMBER_DIGESTS, {model: sha256(raw).hexdigest()}), self.assertRaises(ValueError):
            build.load_december()
        path.unlink()
        raw = raw.ljust(8193)
        path.write_bytes(raw)
        with patch.dict(build.DECEMBER_DIGESTS, {model: sha256(raw).hexdigest()}), self.assertRaises(ValueError):
            build.load_december()


if __name__ == '__main__':
    unittest.main()
