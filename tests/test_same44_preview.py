"""Regression cases for the public Same44 presentation and export."""
import json
import re
import unittest
from fractions import Fraction
from unittest.mock import patch

from tools import build
from test_astra63 import fixture as astra_fixture
from test_carbon import fixture as carbon_fixture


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
        self.assertIn('Complete', chart_row(html, 'gpt-6.3-astra'))
        self.assertEqual(rows['gpt-6.3-astra']['cost_summary']['status'], 'complete')
        self.assertEqual(rows['grok-4.7']['cost_summary']['source']['packet'], 'SELECTED_SIX_COSTS_20261030.json')
        self.assertEqual(rows['grok-4.7']['cost_summary']['estimate_scope'], 'retained_usage')
        self.assertEqual(rows['ricursiveAI/Ripple-65B-Preview-NVFP4']['cost_summary']['estimate_scope'],
                         'conditional_reported_usage_lower_bound')
        self.assertNotIn('≥', html)
        with patch.object(build, 'load_astra63', return_value=(astra_fixture(), b'')):
            html, rows = outputs()
        row = rows['gpt-6.3-astra']
        self.assertIn('Unavailable', chart_row(html, 'gpt-6.3-astra'))
        self.assertIsNone(row['average_full_run_estimate'])
        self.assertEqual(row['cost_summary']['status'], 'unknown')
        self.assertEqual(row['cost_summary']['observation_ids'], [])

    def test_primary_mean_and_separate_fable_selection(self):
        html, rows = outputs()
        row = rows['claude-fable-5-2']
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

    def test_exact_tie_deterministic_without_ordinals(self):
        html, rows = outputs()
        sol, astra = (rows[m] for m in ('gpt-6.2-sol', 'gpt-6.3-astra'))
        for key in ('quality_rate', 'goal_rate'):
            self.assertEqual(Fraction(**sol[key]), Fraction(43, 44))
            self.assertEqual(sol[key], astra[key])
        self.assertLess(html.index('<code>gpt-6.2-sol</code>'), html.index('<code>gpt-6.3-astra</code>'))
        self.assertNotIn('chart-rank', html)
        self.assertIn('not a controlled ranking', html)
