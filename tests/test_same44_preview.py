"""Regression cases for the public Same44 presentation and export."""
import json
import re
import unittest
from fractions import Fraction
from html import unescape
from unittest.mock import patch

from tools import build
from test_astra63 import digest as astra_digest, encode as astra_encode, fixture as astra_fixture
from test_carbon import fixture as carbon_fixture
from test_five_intake import intake_fixture


def parsed_astra_fixture(packet):
    raw = astra_encode(packet)
    return build.parse_astra63(raw, astra_digest(raw)), raw


def chart_row(html, model):
    return next(row for row in re.findall(r'<li class="chart-row">(.*?)</li>', html)
                if f'<code>{model}</code>' in row)


def outputs():
    files = build.outputs()
    return files['index.html'].decode(), {r['model']: r for r in json.loads(files['MODEL_AVERAGES.json'])['models']}


class Same44PreviewTests(unittest.TestCase):
    def test_partial_coverage_uses_original_grok_counts(self):
        html, rows = outputs()
        grok = chart_row(html, 'grok-4.7')
        self.assertIn('Partial coverage</summary>', grok)
        self.assertIn('15/44 scored; 29 excluded', grok)
        self.assertIn('<strong>33.3%</strong>', grok)
        self.assertIn('<strong>100.0%</strong>', grok)
        row = rows['grok-4.7']
        self.assertEqual(row['goal_rate'], {'numerator': 1, 'denominator': 1})
        obs, = row['observations']
        self.assertEqual([obs[k] for k in ('assigned', 'scored', 'excluded', 'aborted', 'goal_completed', 'reliable')],
                         [44, 15, 29, 0, 15, 5])

    def test_corrected_coverage_distinguishes_scoring_from_original_counts(self):
        html, rows = outputs()
        haiku = chart_row(html, 'claude-haiku-5-5')
        self.assertIn('Scoring coverage: 44/44 scored; 0 excluded; 0 aborted', haiku)
        self.assertIn('Pre-correction coverage: 13/44 scored; 31 excluded; 0 aborted', haiku)
        self.assertIn('href="./SELECTED_SIX_20261029.json">selected-six provenance', html)
        obs, = rows['claude-haiku-5-5']['observations']
        fields = ('assigned', 'scored', 'excluded', 'aborted')
        self.assertEqual(tuple(obs[k] for k in fields), (44, 44, 0, 0))
        self.assertEqual(obs['original_coverage'], dict(zip(fields, (44, 13, 31, 0))))
        self.assertNotIn('original_coverage', rows['claude-fable-5-2']['observations'][0])

    def test_unequal_denominators_are_not_pooled(self):
        with patch.object(build, 'load_carbon', return_value=carbon_fixture()):
            html, rows = outputs()
        row = rows['gemini-4-carbon']
        self.assertEqual(row['observation_count'], 2)
        self.assertEqual([o['scored'] for o in row['observations']], [43, 44])
        self.assertEqual(Fraction(**row['quality_rate']), (Fraction(20, 43) + Fraction(22, 44)) / 2)
        self.assertNotEqual(Fraction(**row['quality_rate']), Fraction(42, 87))
        carbon = chart_row(html, 'gemini-4-carbon')
        self.assertIn('2 observations', carbon)
        self.assertIn('43/44 scored; 1 excluded; 0 aborted', carbon)
        self.assertIn('44/44 scored; 0 excluded; 0 aborted', carbon)
        self.assertNotIn('87/88', carbon)

    def test_unavailable_disposition_is_not_zero(self):
        packet = carbon_fixture()
        del packet['observations'][0]['excluded']  # A projection fixture, not an approved source schema.
        with patch.object(build, 'load_carbon', return_value=packet):
            html, rows = outputs()
        first, second = rows['gemini-4-carbon']['observations']
        self.assertIsNone(first['excluded'])
        self.assertEqual(first['aborted'], 0)
        self.assertEqual(second['excluded'], 0)
        self.assertIn('43/44 scored; unknown excluded; 0 aborted', chart_row(html, 'gemini-4-carbon'))

    def test_cost_status_and_scope_in_generated_outputs(self):
        html, rows = outputs()
        for model, detail in (
            ('grok-4.7', '$77.66 on retained usage; full estimate unknown'),
            ('ricursiveAI/Ripple-65B-Preview-NVFP4', '$50.04 is a lower bound on the conditional reported-usage estimate, not the invoice'),
        ):
            item = chart_row(html, model)
            self.assertIn('Partial</summary>', item)
            self.assertIn(detail, item)
            self.assertEqual(rows[model]['cost_summary']['status'], 'partial')
            self.assertTrue(rows[model]['average_full_run_estimate']['incomplete_usage'])
        self.assertEqual(rows['grok-4.7']['cost_summary']['source']['packet'], 'SELECTED_SIX_COSTS_20261030.json')
        self.assertEqual(rows['grok-4.7']['cost_summary']['estimate_scope'], 'retained_usage')
        self.assertEqual(rows['ricursiveAI/Ripple-65B-Preview-NVFP4']['cost_summary']['estimate_scope'],
                         'conditional_reported_usage_lower_bound')
        self.assertNotIn('≥', html)

    def test_complete_astra_fixture_has_reported_usage_cost(self):
        packet = dict(astra_fixture(), cost=dict(basis='complete_reported_usage_at_applicable_tariff',
                      currency='USD', scope='all_run_attempts', estimated_usd='12.345'))
        with patch.object(build, 'load_astra63', return_value=parsed_astra_fixture(packet)):
            html, rows = outputs()
        item = chart_row(html, 'gpt-6.3-astra')
        self.assertIn('<strong>$12.35</strong><span class="cost-status">Complete</span>', item)
        summary = rows['gpt-6.3-astra']['cost_summary']
        self.assertEqual(summary['status'], 'complete')
        self.assertEqual(summary['estimate_scope'], 'complete_reported_usage')

    def test_unpriced_astra_fixture_has_unavailable_cost(self):
        with patch.object(build, 'load_astra63', return_value=parsed_astra_fixture(astra_fixture())):
            html, rows = outputs()
        row = rows['gpt-6.3-astra']
        self.assertIn('Unavailable', chart_row(html, 'gpt-6.3-astra'))
        self.assertIsNone(row['average_full_run_estimate'])
        self.assertEqual(row['cost_summary']['status'], 'unknown')
        self.assertEqual(row['cost_summary']['observation_ids'], [])

    def test_river_scenarios_disclose_endpoints_separately_from_usage_status(self):
        html, rows = outputs()
        for model, low, high, usage_status, label in (
            ('nvidia/GLM-5.2-NVFP4-262K', '$0.35', '$1.73', 'complete', 'Scenario'),
            ('Qwen/Qwen3.8-27B-FP8', '$0.29', '$2.52', 'partial', 'Scenario · Partial'),
        ):
            with self.subTest(model=model):
                item = chart_row(html, model)
                self.assertIn(f'<strong>{high}</strong>', item)
                self.assertIn(f'<summary>{label}</summary>', item)
                self.assertIn(f'{low} all-cached; {high} no-cache', item)
                self.assertIn('tariff scenarios, not bounds on charges', item)
                self.assertNotIn('>Complete<', item)
                summary = rows[model]['cost_summary']
                self.assertEqual(summary['status'], 'scenario')
                self.assertEqual(summary['estimate_scope'], 'retained_usage_tariff_scenarios')
                self.assertEqual(summary['usage_status'], usage_status)

    def test_primary_mean_and_separate_fable_selection(self):
        files = build.outputs()
        html = files['index.html'].decode()
        report = json.loads(files['MODEL_AVERAGES.json'])
        row = next(r for r in report['models'] if r['model'] == 'claude-fable-5-2')
        self.assertIn('<strong>69.3%</strong>', chart_row(html, 'claude-fable-5-2'))
        self.assertEqual(Fraction(**row['quality_rate']), Fraction(61, 88))
        self.assertEqual(row['average_full_run_estimate']['mean_cost_high_usd'], '72.846368')
        expected = dict(aggregation_method='unweighted_mean_of_observation_rates',
                        observation_ids=['observation-1', 'observation-2'], observation_count=2)
        self.assertEqual(row['metric_aggregation'], {'quality': expected, 'goal': expected})
        self.assertEqual(row['cost_summary']['observation_ids'], expected['observation_ids'])
        selected = row['best_quality_observation']
        self.assertEqual(selected['id'], 'observation-1')
        self.assertEqual(selected['reliable'], 31)
        self.assertEqual(selected['estimated_cost_high_usd'], '73.005296')
        note = unescape(html.split('<p id="cost-note">', 1)[1].split('</p>', 1)[0])
        for text in (note, report['cost_assumptions']):
            _, marker, tail = text.partition('Fable headline cost')
            self.assertTrue(marker)
            fable_note = tail.split('November costs', 1)[0]
            self.assertIn('arithmetic mean of the reported-usage cost estimates', fable_note)
            self.assertIn('two 44-case observations (observation-1 and observation-2)', fable_note)
            self.assertIn('per run', fable_note)
            self.assertNotIn('$73.01', fable_note)
        self.assertIn('70.5% strict, 100.0% tasks solved, $73.01 estimated cost', html)

    def test_exact_tie_deterministic_without_ordinals(self):
        astra_packet: dict = astra_fixture()
        astra_packet['observations'][0].update(reliable=43, goal_completed=43)
        ember_packet: dict = intake_fixture('muse-ember-1.0')
        ember_packet['observations'][0].update(scored=44, excluded=0, reliable=43, goal_completed=43)
        # Ember is loaded before Astra; the tie-break must override input order.
        with patch.object(build, 'load_astra63', return_value=parsed_astra_fixture(astra_packet)), \
                patch.object(build, 'load_five', return_value=[ember_packet]):
            html, rows = outputs()
        astra, ember = (rows[m] for m in ('gpt-6.3-astra', 'muse-ember-1.0'))
        for key in ('quality_rate', 'goal_rate'):
            self.assertEqual(Fraction(**astra[key]), Fraction(43, 44))
            self.assertEqual(astra[key], ember[key])
        self.assertLess(html.index('<code>gpt-6.3-astra</code>'), html.index('<code>muse-ember-1.0</code>'))
        self.assertNotIn('chart-rank', html)
        self.assertIn('not a controlled ranking', html)
