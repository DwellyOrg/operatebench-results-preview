"""Offline, pinned-source static publisher. Python 3.11+, standard library only."""
import argparse
from datetime import date
import json
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP, ROUND_FLOOR, ROUND_CEILING, localcontext
from fractions import Fraction
from hashlib import sha256
from html import escape
import os
from pathlib import Path
import re
import stat

ROOT = Path(__file__).resolve().parents[1]
SHA = '963c6b265c71a632d9b333b01e0edcb21685d9e3'
DIGEST = 'e0774775be2e2897f7cbaefc8a0acd24ecf4900e1114c2513ae2e66f04c2141f'
UPSTREAM = 'https://github.com/DwellyOrg/OperateBench'
DOC = f'{UPSTREAM}/blob/{SHA}/docs/MODEL_RESULTS.md'
SERIES = {
    f'[Baseline original campaign]({UPSTREAM}/commit/58b36826894c4306aa3ab)': ('baseline', 'Baseline original campaign', f'{UPSTREAM}/commit/58b36826894c4306aa3ab'),
    'Additive Sol6.1 run': ('sol', 'Additive Sol6.1 run', DOC),
    f'[Additive Meta Standard]({UPSTREAM}/commit/c6fb49bf2a3714c094c4)': ('meta', 'Additive Meta Standard', f'{UPSTREAM}/commit/c6fb49bf2a3714c094c4'),
}
TITLE = '# Model results — descriptive observations: 44 related synthetic cases per model, one trial per case; separate sources/settings; no independent human review yet; not a general-capability ranking'
HEADER = '| Model | Series (distinct runs/settings) | Scored / assigned | Unscored (excluded / aborted) | Goal achieved | All quality checks | Estimated cost (USD, not invoice) |'
SEPARATOR = '| --- | --- | --- | --- | --- | --- | --- |'

@dataclass(frozen=True)
class Row:
    model: str
    cohort: str
    scored: str
    unscored: str
    goal: str
    quality: str
    cost: str


def parse(data: bytes):
    lines = data.decode('utf-8').splitlines()
    if len(lines) != 23 or lines[:4] != [TITLE, '', HEADER, SEPARATOR]:
        raise ValueError('Unexpected source structure or headings')
    rows = []
    for line in lines[4:]:
        cells = line.split('|')
        if len(cells) != 9 or cells[0] or cells[-1]:
            raise ValueError('Unexpected columns')
        model, series, scored, unscored, goal, quality, cost = [c.strip() for c in cells[1:-1]]
        if not re.fullmatch(r'`[A-Za-z0-9][A-Za-z0-9./-]*`', model):
            raise ValueError('Unsafe model ID')
        if series not in SERIES:
            raise ValueError('Unknown series or source URL')
        match = re.fullmatch(r'(\d+)/44', scored)
        if not match or not 0 < int(match[1]) <= 44:
            raise ValueError('Invalid scored denominator')
        n = int(match[1])
        missing = 0
        if unscored != '—':
            match = re.fullmatch(r'([1-9]\d*) (excluded|aborted)', unscored)
            if not match:
                raise ValueError('Invalid unscored disposition')
            missing = int(match[1])
        if n + missing != 44:
            raise ValueError('Unscored cases must be separate from scored cases')
        counts = []
        for value in (goal, quality):
            match = re.fullmatch(r'(\d+)/(\d+) \((\d+\.\d)%\)', value)
            if not match:
                raise ValueError('Invalid metric')
            num, den = int(match[1]), int(match[2])
            if den != n or not 0 <= num <= den:
                raise ValueError('Invalid metric denominator')
            percent = (Decimal(num) * 100 / den).quantize(Decimal('.1'), rounding=ROUND_HALF_UP)
            if percent != Decimal(match[3]):
                raise ValueError('Invalid percentage arithmetic')
            counts.append(num)
        if counts[1] > counts[0] or not re.fullmatch(r'\$[1-9]\d*', cost):
            raise ValueError('Invalid quality subset or estimated cost')
        rows.append(Row(model[1:-1], SERIES[series][0], scored, unscored, goal, quality, cost))
    if len({r.model for r in rows}) != 19 or Counter(r.cohort for r in rows) != {'baseline': 16, 'sol': 1, 'meta': 2}:
        raise ValueError('Unexpected model census')
    # Pin all figures, IDs, row order, costs and source bytes, beyond structural checks.
    if sha256(data).hexdigest() != DIGEST:
        raise ValueError('Pinned source SHA snapshot drift')
    return rows


GEMINI = {
    "series": "Gemini v3 owner-run campaign",
    "mapping": "historical v3; original-source replay only",
    "date": "2026-10-16",
    "models": [
        {"model": "gemini-4-argon", "assigned": 44, "scored": 44, "excluded": 0, "aborted": 0,
         "goal": "44/44 (100.0%)", "quality": "42/44 (95.5%)", "cost_usd": None},
        {"model": "gemini-3.8-flash", "assigned": 44, "scored": 43, "excluded": 1, "aborted": 0,
         "goal": "43/43 (100.0%)", "quality": "20/43 (46.5%)", "cost_usd": None},
    ],
}


def parse_gemini(data):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('Duplicate JSON key')
            result[key] = value
        return result
    value = json.loads(data, object_pairs_hook=unique)
    # Exact approved schema, types and values: reject extra fields or any drift.
    if json.dumps(value, sort_keys=True) != json.dumps(GEMINI, sort_keys=True):
        raise ValueError('Approved Gemini aggregate schema or figures drift')
    raw = data.encode() if isinstance(data, str) else data
    if sha256(raw).hexdigest() != '9f0e424c631886690902f9286b33390cd20832129ac3f92f0578edbeab2e2aae':
        raise ValueError('Approved Gemini bytes drift')
    return [Row(m['model'], 'gemini', f"{m['scored']}/44",
                '—' if not m['excluded'] else f"{m['excluded']} excluded",
                m['goal'], m['quality'], 'not reported') for m in value['models']]


REPEAT_DIGEST = 'da3a70a54311b3ecba3b9361c9539322bea071d656c16672cd6026905363fc74'
REPEAT_CONDITIONS = 'Core includes the public payment-history and approval-checkpoint corrections. Provider compatibility adapters differ from earlier series. Historical grades were not regraded.'


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON key')
        result[key] = value
    return result


def percent(value):
    return str((Decimal(value.numerator) * 100 / value.denominator).quantize(Decimal('.1'), rounding=ROUND_HALF_UP)) + '%'


def parse_repeat(data):
    value = json.loads(data, object_pairs_hook=unique_fields)
    if (type(value) is not dict or set(value) != {'schema_version', 'series', 'date', 'conditions', 'models'}
            or type(value['schema_version']) is not int or value['schema_version'] != 1
            or value['series'] != '2026-10-24 owner-run repeat'
            or value['date'] != '2026-10-24' or value['conditions'] != REPEAT_CONDITIONS
            or type(value['models']) is not list):
        raise ValueError('Unapproved repeat schema or conditions')
    rows = []
    for m in value['models']:
        if type(m) is not dict or set(m) != {'model', 'assigned', 'scored', 'excluded', 'aborted', 'goal_completed', 'reliable', 'cost_usd'}:
            raise ValueError('Unapproved repeat fields')
        if type(m['model']) is not str:
            raise ValueError('Invalid repeat model ID')
        if any(type(m[k]) is not int for k in ('assigned', 'scored', 'excluded', 'aborted', 'goal_completed', 'reliable')):
            raise ValueError('Repeat counts must be integers')
        if (m['assigned'] != 44 or not 0 <= m['reliable'] <= m['goal_completed'] <= m['scored'] <= 44
                or m['scored'] == 0 or min(m['excluded'], m['aborted']) < 0
                or m['assigned'] != m['scored'] + m['excluded'] + m['aborted'] or m['cost_usd'] is not None):
            raise ValueError('Invalid repeat counts or cost')
        metrics = [f"{m[k]}/{m['scored']} ({percent(Fraction(m[k], m['scored']))})" for k in ('goal_completed', 'reliable')]
        unscored = ', '.join(f"{m[k]} {k}" for k in ('excluded', 'aborted') if m[k]) or '—'
        rows.append(Row(m['model'], 'repeat', f"{m['scored']}/44", unscored, *metrics, 'not reported'))
    if len(rows) != 21 or {r.model for r in rows} != {r.model for r in all_rows()}:
        raise ValueError('Repeat model census drift')
    raw = data.encode() if isinstance(data, str) else data
    if sha256(raw).hexdigest() != REPEAT_DIGEST:
        raise ValueError('Approved repeat bytes drift')
    return sorted(rows, key=quality_order)


SELECTED_SIX_DIGEST = 'a5032145578776f88e32d6235849dfb2243afefc4992827c4344bcc34817e432'
SELECTED_SIX_FILE = 'SELECTED_SIX_20261029.json'
SELECTED_SIX_SERIES = '2026-10-29 owner-run selected six'
# Routes qualified for the accepted actual observations.
SELECTED_SIX_ROUTES = {
    'gpt-6.1-terra': ('openai', 'responses'),
    'claude-haiku-5-5': ('anthropic', 'messages'),
    'mistral-large-4': ('mistral', 'native-chat'),
    'grok-4.7': ('xai', 'responses'),
    'GLM-5.3': ('river', 'http'),
    'moonshotai/Kimi-K3': ('river', 'http'),
}


ORIGINAL_SOURCE = 'f3bd45fb0d219929c9415b734dfeb9ef0cb6a5b8'
CORRECTION_SOURCE = '989c22d9c8342df26eb78eb77f798c9b245abf6e'


def validate_recovery_provenance(packet):
    """Closed aggregate-only contract; counts refer to distinct original cells."""
    p = packet['provenance']
    def fields(value, keys):
        if type(value) is not dict or set(value) != set(keys.split()):
            raise ValueError('Invalid recovery provenance fields')
    def counts(value, keys):
        if any(type(value[k]) is not int or value[k] < 0 for k in keys.split()):
            raise ValueError('Invalid recovery counts')
    fields(p, 'original_source_revision correction_source_revision models')
    if (p['original_source_revision'] != ORIGINAL_SOURCE
            or p['correction_source_revision'] != CORRECTION_SOURCE
            or packet['source_revision'] != CORRECTION_SOURCE
            or type(p['models']) is not list or len(p['models']) != 6):
        raise ValueError('Invalid recovery sources or census')
    effective = {m['model']: m for m in packet['models']}
    seen = set()
    original_counts = {
        'gpt-6.1-terra': (44, 0, 0), 'claude-haiku-5-5': (13, 31, 0),
        'mistral-large-4': (24, 20, 0), 'grok-4.7': (15, 29, 0),
        'GLM-5.3': (28, 12, 4), 'moonshotai/Kimi-K3': (38, 6, 0)}
    original_grades = {'gpt-6.1-terra': (44,38), 'claude-haiku-5-5': (0,0),
        'mistral-large-4': (0,0), 'grok-4.7': (15,5),
        'GLM-5.3': (25,5), 'moonshotai/Kimi-K3': (16,0)}
    selected = 0
    for m in p['models']:
        fields(m, 'model original_scored original_excluded original_aborted technical_selected distinct_attempted total_attempts terminal_attempts effective_original effective_corrected effective_unresolved attempt_groups')
        name = m['model']
        if type(name) is not str or name not in effective or name in seen:
            raise ValueError('Invalid recovery model census')
        seen.add(name)
        counts(m, 'original_scored original_excluded original_aborted technical_selected distinct_attempted total_attempts terminal_attempts effective_original effective_corrected effective_unresolved')
        if tuple(m[k] for k in ('original_scored', 'original_excluded', 'original_aborted')) != original_counts[name]:
            raise ValueError('Immutable original counts drift')
        technical = m['original_excluded'] + m['original_aborted']
        if (m['original_scored'] + technical != 44
                or m['technical_selected'] != technical
                or m['distinct_attempted'] != technical
                or not 0 <= m['effective_corrected'] <= m['distinct_attempted']
                or m['total_attempts'] != m['terminal_attempts']
                or m['terminal_attempts'] < m['distinct_attempted']
                or m['effective_original'] != m['original_scored']
                or m['effective_unresolved'] != technical - m['effective_corrected']
                or effective[name]['scored'] != m['effective_original'] + m['effective_corrected']
                or effective[name]['excluded'] + effective[name]['aborted'] != m['effective_unresolved']):
            raise ValueError('Recovery reconciliation failed')
        goal, reliable = original_grades[name]
        if not (goal <= effective[name]['goal_completed'] <= goal + m['effective_corrected']
                and reliable <= effective[name]['reliable'] <= reliable + m['effective_corrected']
                and effective[name]['reliable'] - reliable <= effective[name]['goal_completed'] - goal):
            raise ValueError('Immutable original grades drift')
        selected += technical
        if type(m['attempt_groups']) is not list:
            raise ValueError('Invalid attempt-contract groups')
        groups = set()
        totals = {'original': 0, 'correction': 0}
        for g in m['attempt_groups']:
            fields(g, 'phase source_revision basis registry_mapping_sha256 count')
            phase = g['phase']
            if (type(phase) is not str or phase not in totals
                    or g['source_revision'] not in ((ORIGINAL_SOURCE,) if phase == 'original' else (ORIGINAL_SOURCE, CORRECTION_SOURCE))
                    or g['basis'] != 'admitted-attempt-contract'
                    or type(g['registry_mapping_sha256']) is not str
                    or not re.fullmatch(r'[0-9a-f]{64}', g['registry_mapping_sha256'])
                    or type(g['count']) is not int or g['count'] <= 0):
                raise ValueError('Invalid attempt-contract group')
            key = (phase, g['source_revision'], g['registry_mapping_sha256'])
            if key in groups:
                raise ValueError('Duplicate attempt-contract group')
            groups.add(key)
            totals[phase] += g['count']
        if totals != {'original': 44, 'correction': m['terminal_attempts']}:
            raise ValueError('Attempt-contract counts do not reconcile')
    if selected != 102 or sum(m['original_scored'] for m in p['models']) != 162:
        raise ValueError('Recovery scope must cover all 102 technical originals')


def parse_selected_six(data, digest):
    if type(digest) is not str or not re.fullmatch(r'[0-9a-f]{64}', digest):
        raise ValueError('Selected six requires an approved byte pin')
    raw = data.encode() if isinstance(data, str) else data
    if sha256(raw).hexdigest() != digest:
        raise ValueError('Selected six bytes drift')
    value = json.loads(data, object_pairs_hook=unique_fields)
    def token(v):
        return type(v) is str and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.-]{0,79}', v)
    if (type(value) is not dict or set(value) != ({'schema_version', 'series', 'date',
            'conditions', 'source_revision', 'evaluator', 'models'} |
            ({'provenance'} if value.get('schema_version') == 2 else set()))
            or type(value['schema_version']) is not int or value['schema_version'] not in (1, 2)
            or value['series'] != SELECTED_SIX_SERIES
            or type(value['date']) is not str or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value['date'])
            or type(value['conditions']) is not str
            or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 ,;().-]{0,299}', value['conditions'])
            or type(value['source_revision']) is not str
            or not re.fullmatch(r'[0-9a-f]{40}', value['source_revision'])
            or not token(value['evaluator']) or type(value['models']) is not list):
        raise ValueError('Invalid selected six metadata')
    date.fromisoformat(value['date'])
    seen = set()
    for m in value['models']:
        if (type(m) is not dict or set(m) != {'model', 'assigned', 'scored', 'excluded',
                'aborted', 'goal_completed', 'reliable', 'observation_count', 'provider',
                'endpoint', 'wire_model', 'reasoning', 'cost_usd'}
                or type(m['model']) is not str or m['model'] not in SELECTED_SIX_ROUTES
                or m['model'] in seen):
            raise ValueError('Invalid selected six model fields or census')
        seen.add(m['model'])
        provider, endpoint = SELECTED_SIX_ROUTES[m['model']]
        if (any(type(m[k]) is not int for k in ('assigned', 'scored', 'excluded', 'aborted',
                'goal_completed', 'reliable', 'observation_count'))
                or m['assigned'] != 44 or m['observation_count'] != 1
                or not 0 <= m['reliable'] <= m['goal_completed'] <= m['scored'] <= 44
                or m['scored'] == 0 or min(m['excluded'], m['aborted']) < 0
                or m['scored'] + m['excluded'] + m['aborted'] != 44
                or m['cost_usd'] is not None or m['wire_model'] != m['model']
                or m['provider'] != provider or not token(m['endpoint'])
                or m['endpoint'] != endpoint
                or not token(m['reasoning'])):
            raise ValueError('Invalid selected six counts, route or cost')
    if seen != set(SELECTED_SIX_ROUTES) or len(value['models']) != 6:
        raise ValueError('Selected six census drift')
    if value['schema_version'] == 2:
        validate_recovery_provenance(value)
    return value


def load_selected_six():
    path = ROOT / 'source' / SELECTED_SIX_FILE
    if not path.exists() and SELECTED_SIX_DIGEST is None:
        return None
    if not path.exists():
        raise ValueError('Approved selected six packet missing')
    return parse_selected_six(path.read_bytes(), SELECTED_SIX_DIGEST)


GROK47_MODEL = 'grok-4.7'
GROK47_FILE = 'GROK_4_7_RECOVERY_20261213.json'
GROK47_DIGEST = 'b22a51404f8d6394a967e80af2575c0fae5aeb8c7404c2aaf3435cbede59463a'
GROK47_BASELINE = 'a5032145578776f88e32d6235849dfb2243afefc4992827c4344bcc34817e432'
GROK47_METHOD = ('Grok 4.7 uses one corrected Same44 observation: 43 of 44 cases scored; '
                 'one technical exclusion is not counted as a quality failure.')
GROK47_COST = ('Grok 4.7 shows only the provider-reported subtotal for the latest technical recovery, '
               'rounded down to cents. One request has no reported charge. '
               'The corrected full-run estimate remains unavailable. '
               'The archived October cost packet predates this recovery. ')


def parse_grok47_recovery(raw, digest):
    if (type(digest) is not str or not re.fullmatch(r'[0-9a-f]{64}', digest)
            or not 0 < len(raw) <= 4096 or sha256(raw).hexdigest() != digest):
        raise ValueError('Grok 4.7 recovery requires exact approved bytes')
    value = json.loads(raw, object_pairs_hook=unique_fields)
    literals = dict(schema_version=1, model=GROK47_MODEL, provider='xai', endpoint='responses',
                    reasoning='low', date='2026-12-13', effective_run_cost_usd=None,
                    baseline_sha256=GROK47_BASELINE,
                    public_base_revision='29cc46573cd7668dc6c7eb601750f2056c907b8c',
                    source_variant='provider_adapter_overlay')
    periods = ('earlier_recovery', 'latest_recovery', 'effective')
    if (type(value) is not dict or set(value) != set(literals).union(periods, {'latest_recovery_cost'})
            or any(type(value[k]) is not type(v) or value[k] != v for k, v in literals.items())):
        raise ValueError('Invalid Grok 4.7 recovery provenance')
    core = {'assigned', 'scored', 'goal_completed', 'reliable'}
    for period, assigned in zip(periods, (29, 7, 44), strict=True):
        row = value[period]
        fields = core if period == 'earlier_recovery' else core | {'excluded', 'aborted'}
        if (type(row) is not dict or set(row) != fields
                or any(type(n) is not int or n < 0 for n in row.values())
                or row['assigned'] != assigned
                or not 0 <= row['reliable'] <= row['goal_completed'] <= row['scored'] <= assigned
                or (period != 'earlier_recovery' and row['scored'] + row['excluded'] + row['aborted'] != assigned)):
            raise ValueError('Invalid Grok 4.7 recovery counts')
    if value['latest_recovery']['assigned'] != 29 - value['earlier_recovery']['scored']:
        raise ValueError('Grok 4.7 recovery must cover the outstanding technical cases')
    cost = value['latest_recovery_cost']
    if (type(cost) is not dict or set(cost) != {'scope', 'currency', 'reported_subtotal_usd', 'unpriced_requests'}
            or cost['scope'] != 'latest_technical_recovery' or cost['currency'] != 'USD'
            or type(cost['reported_subtotal_usd']) is not str
            or not re.fullmatch(r'(?:0|[1-9][0-9]{0,8})(?:\.[0-9]{1,10})?', cost['reported_subtotal_usd'])
            or type(cost['unpriced_requests']) is not int or cost['unpriced_requests'] != 1):
        raise ValueError('Invalid partial Grok 4.7 recovery cost')
    return value


def load_grok47_recovery(baseline):
    path = ROOT / 'source' / GROK47_FILE
    if GROK47_DIGEST is None:
        if os.path.lexists(path):
            raise ValueError('Grok 4.7 recovery packet is not approved')
        return None
    raw = read_regular_packet(path, 4096, 'Grok 4.7 recovery')
    value = parse_grok47_recovery(raw, GROK47_DIGEST)
    if SELECTED_SIX_DIGEST != value['baseline_sha256']:
        raise ValueError('Grok 4.7 recovery baseline differs')
    original, = (m for m in baseline['models'] if m['model'] == GROK47_MODEL)
    earlier, latest, current = (value[x] for x in ('earlier_recovery', 'latest_recovery', 'effective'))
    if (original['excluded'] != earlier['assigned'] or original['aborted'] != 0
            or (original['provider'], original['endpoint'], original['reasoning']) !=
               (value['provider'], value['endpoint'], value['reasoning'])
            or any(current[k] != original[k] + earlier[k] + latest[k]
                   for k in ('scored', 'goal_completed', 'reliable'))
            or any(current[k] != latest[k] for k in ('excluded', 'aborted'))):
        raise ValueError('Grok 4.7 corrected counts do not reconcile with the original')
    return value, raw


def grok47_observation(rows, costs, packet):
    if not packet:
        return rows, costs
    effective = packet['effective']
    row = Average(GROK47_MODEL, Fraction(effective['reliable'], effective['scored']),
                  Fraction(effective['goal_completed'], effective['scored']))
    return (sorted([row if x.model == GROK47_MODEL else x for x in rows], key=average_order),
            dict(costs, models=[x for x in costs['models'] if x['model'] != GROK47_MODEL]))


NOVEMBER_FILE = 'NOVEMBER_20261105.json'
NOVEMBER_DIGEST = 'a46e76a1a1bc12135bf38aa9bcc4b5a995c05bcc0fde2dd9462b9d5ded371af8'
NOVEMBER_MODEL = 'claude-sonnet-5-5'
NOVEMBER_COST_SCOPE = ('November costs average reported-usage estimates for one 44-case observation '
    'at official current tariffs; stand-alone diagnostics are excluded from costs and quality; missing usage is excluded. These are estimates, not invoices. ')


FABLE_FILE = 'ANTHROPIC_52_20261110.json'
FABLE_DIGEST = '63d2878395c0030cd20cb30d1de46e820c49509074638f70db7ebe775290b515'
FABLE_MODEL = 'claude-fable-5-2'
FABLE_COST_SCOPE = NOVEMBER_COST_SCOPE.replace('November costs average', 'Fable costs use the selected best-quality observation’s')


# Approved two-observation aggregate; preserve the original packet bytes.
CARBON_FILE = 'CARBON_20261111.json'
CARBON_DIGEST = '09aae295f8c20f2015354a422e3c3d7545a2d330299633def52f20290d91b936'
CARBON_MODEL = 'gemini-4-carbon'
CARBON_COST_SCOPE = NOVEMBER_COST_SCOPE.replace('November', 'Carbon')


# Approved sanitized same44 packets; each requires its exact byte pin.
OPENAI62_FILES = {model: model.upper().replace('.', '_').replace('-', '_') + '.json'
                  for model in ('gpt-6.2-astra', 'gpt-6.2-sol')}
OPENAI62_DIGESTS = {
    'gpt-6.2-astra': 'a520d96bcb0eb7cc1fd040b31277eba6b86fe4663ac55c1acdab12a6b25af0e8',
    'gpt-6.2-sol': 'b8c1bbd42241d29b0e9dc57f493107b0cdcedd2a11e97a4d8fd3c1e9e195f630',
}
OPENAI62_COST_SCOPE = ('OpenAI 6.2 costs estimate known recorded token usage at Standard and cache-TTL rates for one '
    '44-case observation with declared technical-recovery inclusion. Missing usage remains unknown; '
    'no extrapolation is applied. These are estimates, not invoices. ')


def parse_openai62(data, digest, model):
    if type(model) is not str or model not in OPENAI62_FILES:
        raise ValueError('Unexpected OpenAI 6.2 model')
    return _parse_observations(data, digest, model, 'low', label='OpenAI 6.2',
        ids={'observation-1'}, provider='openai', endpoint='responses',
        observation_count=1, cost_assumptions=True)


def load_openai62():
    packets = []
    for model, filename in OPENAI62_FILES.items():
        path = ROOT / 'source' / filename
        pin = OPENAI62_DIGESTS[model]
        if not path.exists() and pin is None:
            continue
        if not path.exists():
            raise ValueError('Approved OpenAI 6.2 packet missing')
        packets.append(parse_openai62(path.read_bytes(), pin, model))
    return packets


OPENAI_API_MODELS = frozenset(('gpt-6.2-sol', 'gpt-6.2-astra', 'gpt-6.1-sol', 'gpt-6.1-terra',
                            'gpt-6-astra', 'gpt-6-sol', 'gpt-6-luna'))


# Approved observation aggregate, without execution traces or invoice data.
ASTRA63_MODEL = 'gpt-6.3-astra'
ASTRA63_FILE = 'GPT_6_3_ASTRA.json'
ASTRA63_DIGEST = '79b252d17cfdd8bad31001feaf633c6cef9e908f4fefdd796f9718dcc42954c5'
ASTRA63_MAX_BYTES = 4096
ASTRA63_METHOD = f'{ASTRA63_MODEL} uses one scored Same44 API observation.'
ASTRA63_PRICE_BASIS = 'complete_reported_usage_at_applicable_tariff'
ASTRA63_PRICE_URL = 'https://developers.openai.com/api/docs/models/gpt-6.3-astra'


def parse_astra63(raw, digest):
    if type(digest) is not str or not re.fullmatch(r'[0-9a-f]{64}', digest):
        raise ValueError('Astra 6.3 requires an approved byte pin')
    if not 0 < len(raw) <= ASTRA63_MAX_BYTES or sha256(raw).hexdigest() != digest:
        raise ValueError('Astra 6.3 packet size or bytes drift')
    try:
        value = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_fields)
    except (ValueError, RecursionError):
        raise ValueError('Invalid Astra 6.3 JSON') from None

    def fields(obj, literals, extra):
        return (type(obj) is dict and obj.keys() == literals.keys() | set(extra)
                and all(type(obj[k]) is type(v) and obj[k] == v for k, v in literals.items()))

    if (not fields(value, dict(schema_version=1, model=ASTRA63_MODEL, provider='openai',
            access_mode='api', endpoint='responses', reasoning_requested='low',
            service_tier_requested='default', case_set='same-44-cases',
            source_variant='provider-adapter-overlay-on-public-base'),
            ('public_base_revision', 'date', 'observations', 'cost'))
            or type(value['public_base_revision']) is not str
            or not re.fullmatch(r'[0-9a-f]{40}', value['public_base_revision'])
            or value['public_base_revision'] == '0' * 40
            or type(value['date']) is not str
            or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', value['date'])
            or type(value['observations']) is not list or len(value['observations']) != 1):
        raise ValueError('Invalid Astra 6.3 identity or observation census')
    try:
        date.fromisoformat(value['date'])
    except ValueError:
        raise ValueError('Invalid Astra 6.3 date') from None
    obs = value['observations'][0]
    if (not fields(obs, dict(id='observation-1', assigned=44, scored=44, excluded=0, aborted=0),
                   ('goal_completed', 'reliable'))
            or any(type(obs[k]) is not int for k in ('goal_completed', 'reliable'))
            or not 0 <= obs['reliable'] <= obs['goal_completed'] <= 44):
        raise ValueError('Invalid Astra 6.3 counts or incomplete coverage')
    cost = value['cost']
    if cost is not None and (not fields(cost, dict(basis=ASTRA63_PRICE_BASIS, currency='USD',
                                                scope='all_run_attempts'), ('estimated_usd',))
            or type(cost['estimated_usd']) is not str
            or not re.fullmatch(r'(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{0,11}[1-9])?', cost['estimated_usd'])
            or cost['estimated_usd'] == '0'):
        raise ValueError('Astra 6.3 cost must be null or a supported complete USD estimate')
    return value


def read_regular_packet(path, limit, label):
    """Read one bounded regular file from a trusted local staging directory."""
    try:
        # Check the object actually opened, not just its name before open.
        # A nonblocking open cannot wait for a writer on a substituted FIFO.
        def open_packet(name, flags):
            return os.open(name, flags | getattr(os, 'O_NOFOLLOW', 0)
                           | getattr(os, 'O_NONBLOCK', 0))

        # Retain symlink rejection on systems without native no-follow flags.
        before = path.lstat()
        if not stat.S_ISREG(before.st_mode):
            raise ValueError(f'{label} packet must be a regular file')
        with open(path, 'rb', opener=open_packet) as stream:
            opened = os.fstat(stream.fileno())
            if not stat.S_ISREG(opened.st_mode) or not os.path.samestat(before, opened):
                raise ValueError(f'{label} packet must be the same regular file')
            return stream.read(limit + 1)
    except OSError:
        raise ValueError(f'{label} packet missing or unreadable') from None


def read_astra63(path, digest):
    if type(digest) is not str or not re.fullmatch(r'[0-9a-f]{64}', digest):
        raise ValueError('Astra 6.3 requires an approved byte pin')
    raw = read_regular_packet(path, ASTRA63_MAX_BYTES, 'Astra 6.3')
    return parse_astra63(raw, digest), raw


def load_astra63():
    path = ROOT / 'source' / ASTRA63_FILE
    if ASTRA63_DIGEST is None:
        try:
            path.lstat()
        except FileNotFoundError:
            return None
        raise ValueError('Astra 6.3 packet present without approval pin')
    return read_astra63(path, ASTRA63_DIGEST)


def add_astra63(rows, costs, packet):
    if any(row.model == ASTRA63_MODEL for row in rows) or any(
            cost['model'] == ASTRA63_MODEL for cost in costs['models']):
        raise ValueError('Duplicate Astra 6.3 result')
    rows = sorted(rows + [november_average(packet)], key=average_order)
    if packet['cost'] is not None:
        amount = packet['cost']['estimated_usd']
        costs = dict(costs, models=costs['models'] + [dict(model=ASTRA63_MODEL,
            pricing_basis=ASTRA63_PRICE_BASIS, incomplete_usage=False,
            mean_cost_low_usd=amount, mean_cost_high_usd=amount)])
    return rows, costs


def astra63_cost_note(packet):
    if packet['cost'] is None:
        return f'{ASTRA63_MODEL}: cost estimate unavailable. '
    return (f'{ASTRA63_MODEL}: one pre-tax USD estimate from complete reported usage at '
            'OpenAI Standard short-context token rates, including cache reads and TTL-based cache writes, '
            'for all run attempts including any technical recovery, excluding separate diagnostics. '
            'Additional fees are unknown; this is not an invoice. ')


# Approved packets require individual byte pins; other models remain inactive.
NEMOTRON_MODEL = 'nvidia/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-NVFP4'
NEMOTRON_VARIANT = 'provider-adapter-overlay-on-public-base'
FIVE_FILES = {
    'gemini-4-hydrogen': 'GEMINI_4_HYDROGEN.json',
    'gemini-4-neon': 'GEMINI_4_NEON.json',
    'muse-ember-1.0': 'MUSE_EMBER_1_0.json',
    'ricursiveAI/Ripple-65B-Preview-NVFP4': 'RICURSIVEAI_RIPPLE_65B_PREVIEW_NVFP4.json',
    'moonshotai/Kimi-K3.1-Pro': 'MOONSHOTAI_KIMI_K3_1_PRO.json',
    NEMOTRON_MODEL: 'NVIDIA_NEMOTRON_3_5_SUPER_VL_120B_A12B_NVFP4.json',
}
FIVE_DIGESTS = {
    'gemini-4-hydrogen': '6cc8dcbac6f9cfb993c8c9b25cacaf17fc80ec852618f00e029b2c0ce4d5ee73',
    'gemini-4-neon': 'd44eee5ef1a5b6d8aae10c3daae2c8409bfcb2c7621f816a246c9e0d25427435',
    'muse-ember-1.0': '1ad27648d23ca03e49e0b052b75c86f3faf78deae508cbc448fa2bffe3de45bc',
    'ricursiveAI/Ripple-65B-Preview-NVFP4': '80055ef647281808e7cd54f821e5144e856418593d5524e6fbfcba0c3ab66d4a',
    'moonshotai/Kimi-K3.1-Pro': 'feda7a97b812294a2706defd40e504ba9bffdccfcb9a5d1fce01c43b65c78b6f',
    NEMOTRON_MODEL: 'd664f20331b261271a635d84925570eb03c60ed6ba0deefe635ad8004292644f',
}


def parse_five(data, digest, model):
    if model not in FIVE_FILES:
        raise ValueError('Unexpected intake model')
    # These metadata identify the actual approved run, rather than guessing its route.
    value = json.loads(data, object_pairs_hook=unique_fields)
    if type(value) is not dict or any(type(value.get(k)) is not str or
            not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,79}', value[k])
            for k in ('provider', 'endpoint', 'reasoning')):
        raise ValueError('Invalid intake route metadata')
    is_overlay = model == NEMOTRON_MODEL
    if is_overlay and (value['provider'], value['endpoint'], value['reasoning']) != (
            'river', 'chat-completions', 'none-requested'):
        raise ValueError('Unexpected Nemotron route metadata')
    return _parse_observations(data, digest, model, value['reasoning'], label='Intake',
        ids={'observation-1'}, provider=value['provider'], endpoint=value['endpoint'],
        observation_count=1, cost_assumptions=True, additional_sources=not is_overlay,
        source_variant=NEMOTRON_VARIANT if is_overlay else None)


def load_five():
    packets = []
    for model, filename in FIVE_FILES.items():
        path, pin = ROOT / 'source' / filename, FIVE_DIGESTS[model]
        if not path.exists() and pin is None:
            continue
        if not path.exists():
            raise ValueError('Approved intake packet missing')
        packets.append(parse_five(path.read_bytes(), pin, model))
    return packets


def parse_carbon(data, digest):
    return _parse_observations(data, digest, CARBON_MODEL, 'low',
        label='Carbon', fixed_date='2026-11-11',
        ids={'observation-1', 'observation-2'}, provider='gemini', endpoint='generateContent')


def load_carbon():
    path = ROOT / 'source' / CARBON_FILE
    if not path.exists() and CARBON_DIGEST is None:
        return None
    if not path.exists():
        raise ValueError('Approved Carbon packet missing')
    return parse_carbon(path.read_bytes(), CARBON_DIGEST)


def parse_november(data, digest):
    return _parse_observations(data, digest, NOVEMBER_MODEL, 'between_tools-low')


def parse_fable(data, digest):
    return _parse_observations(data, digest, FABLE_MODEL, 'adaptive-low',
                               label='Fable', fixed_date='2026-11-10',
                               ids={'observation-1', 'observation-2'})


def _parse_observations(data, digest, model, reasoning, label='November', fixed_date=None, ids=None,
                        provider='anthropic', endpoint='messages', observation_count=2, cost_assumptions=False,
                        additional_sources=False, source_variant=None, public_source=True, december=False):
    if type(digest) is not str or not re.fullmatch(r'[0-9a-f]{64}', digest):
        raise ValueError(f'{label} requires an approved byte pin')
    raw = data.encode() if isinstance(data, str) else data
    if sha256(raw).hexdigest() != digest:
        raise ValueError(f'{label} bytes drift')
    value = json.loads(raw, object_pairs_hook=unique_fields)
    literals = dict(schema_version=1, model=model, provider=provider,
        endpoint=endpoint, reasoning=reasoning, currency='USD',
        pricing_basis='official_current_tariff_estimate', case_set='same-44-cases')
    if december and model in DECEMBER_CAPTURED_PRICING:
        literals['pricing_basis'] = DECEMBER_CAPTURED_PRICING[model]
    if source_variant is not None:
        literals['source_variant'] = source_variant
    if (type(value) is not dict or set(value) != set(literals) | {
            'date', 'observations'} | ({'source_revision'} if public_source else set())
            | ({'cost_assumptions'} if cost_assumptions else set())
            | ({'additional_source_revisions'} if additional_sources and 'additional_source_revisions' in value else set())
            or any(type(value[k]) is not type(v) or value[k] != v for k, v in literals.items())
            or (public_source and (type(value['source_revision']) is not str
                or not re.fullmatch(r'[0-9a-f]{40}', value['source_revision'])))
            or type(value['date']) is not str
            or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value['date'])
            or type(value['observations']) is not list or len(value['observations']) != observation_count):
        raise ValueError(f'Invalid {label} metadata or observation census')
    if additional_sources and 'additional_source_revisions' in value:
        revisions = value['additional_source_revisions']
        if (type(revisions) is not list or not revisions
                or any(type(r) is not str or not re.fullmatch(r'[0-9a-f]{40}', r) for r in revisions)
                or len(set(revisions)) != len(revisions) or value['source_revision'] in revisions):
            raise ValueError('Invalid additional source revisions')
    if cost_assumptions and (type(value['cost_assumptions']) is not str
            or not 1 <= len(value['cost_assumptions']) <= 2000
            or any(c in value['cost_assumptions'] for c in ('/', '\\', '<', '>', '\n', '\r'))):
        raise ValueError('Invalid sanitized cost assumptions')
    date.fromisoformat(value['date'])
    seen = set()
    counts = ('assigned', 'scored', 'excluded', 'aborted', 'goal_completed', 'reliable')
    for obs in value['observations']:
        if (type(obs) is not dict or set(obs) != set(counts) | {
                'id', 'estimated_cost_low_usd', 'estimated_cost_high_usd', 'incomplete_usage'}
                or type(obs['id']) is not str
                or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.-]{0,79}', obs['id'])
                or obs['id'] in seen or any(type(obs[k]) is not int for k in counts)
                or obs['assigned'] != 44 or not 0 < obs['scored'] <= 44
                or not 0 <= obs['reliable'] <= obs['goal_completed'] <= obs['scored']
                or min(obs['excluded'], obs['aborted']) < 0
                or obs['scored'] + obs['excluded'] + obs['aborted'] != 44
                or type(obs['incomplete_usage']) is not bool):
            raise ValueError(f'Invalid {label} observation or coverage')
        seen.add(obs['id'])
        for key in ('estimated_cost_low_usd', 'estimated_cost_high_usd'):
            if (type(obs[key]) is not str
                    or not re.fullmatch(r'(?:0|[1-9][0-9]*)(?:\.[0-9]*[1-9])?', obs[key])):
                raise ValueError(f'{label} cost must be a canonical nonnegative decimal string')
        if Decimal(obs['estimated_cost_low_usd']) > Decimal(obs['estimated_cost_high_usd']):
            raise ValueError(f'Reversed {label} cost range')
    if fixed_date is not None and value['date'] != fixed_date:
        raise ValueError(f'Invalid {label} date')
    if ids is not None and seen != ids:
        raise ValueError(f'Invalid {label} observation IDs')
    return value


def load_november():
    path = ROOT / 'source' / NOVEMBER_FILE
    if not path.exists() and NOVEMBER_DIGEST is None:
        return None
    if not path.exists():
        raise ValueError('Approved November packet missing')
    return parse_november(path.read_bytes(), NOVEMBER_DIGEST)


def load_fable():
    path = ROOT / 'source' / FABLE_FILE
    if not path.exists() and FABLE_DIGEST is None:
        return None
    if not path.exists():
        raise ValueError('Approved Fable packet missing')
    return parse_fable(path.read_bytes(), FABLE_DIGEST)


def select_fable_observation(packet):
    """Select one whole run by exact quality, then goal, then stable ID."""
    return min(packet['observations'], key=lambda o: (
        -Fraction(o['reliable'], o['scored']),
        -Fraction(o['goal_completed'], o['scored']), o['id']))


def fable_summary(packet):
    observation = select_fable_observation(packet)
    row = Average(packet['model'], Fraction(observation['reliable'], observation['scored']),
                  Fraction(observation['goal_completed'], observation['scored']))
    cost = dict(model=packet['model'], pricing_basis=packet['pricing_basis'],
        incomplete_usage=observation['incomplete_usage'],
        mean_cost_low_usd=observation['estimated_cost_low_usd'],
        mean_cost_high_usd=observation['estimated_cost_high_usd'])
    return row, cost


def november_average(packet):
    return Average(packet['model'], *[
        sum((Fraction(o[k], o['scored']) for o in packet['observations']), Fraction()) / len(packet['observations'])
        for k in ('reliable', 'goal_completed')])


def november_cost(packet):
    result = dict(model=packet['model'], pricing_basis=packet['pricing_basis'],
        incomplete_usage=any(o['incomplete_usage'] for o in packet['observations']))
    for bound in ('low', 'high'):
        values = [o[f'estimated_cost_{bound}_usd'] for o in packet['observations']]
        # Keep decimal means exact even beyond the ambient Decimal precision.
        with localcontext() as context:
            context.prec = sum(len(v) for v in values) + 4
            mean = sum(map(Decimal, values)) / len(values)
            text = format(mean, 'f')
            result[f'mean_cost_{bound}_usd'] = text.rstrip('0').rstrip('.') if '.' in text else text
    return result


def selected_averages(packet):
    return [Average(m['model'], Fraction(m['reliable'], m['scored']),
                    Fraction(m['goal_completed'], m['scored'])) for m in packet['models']]


def latest_rows():
    return parse_repeat((ROOT / 'source/REPEAT_20261024.json').read_bytes())


def metric_fraction(value, scored):
    """Read the exact scored-case fraction; display percentages never sort rows."""
    scored_match = re.fullmatch(r'(\d+)/44', scored)
    match = re.fullmatch(r'(\d+)/(\d+) \((\d+\.\d)%\)', value)
    if not scored_match or not match:
        raise ValueError('Invalid scored fraction or metric')
    num, den = int(match[1]), int(match[2])
    if not 0 < den <= 44 or den != int(scored_match[1]) or not 0 <= num <= den:
        raise ValueError('Invalid metric denominator or numerator')
    percent = (Decimal(num) * 100 / den).quantize(Decimal('.1'), rounding=ROUND_HALF_UP)
    if percent != Decimal(match[3]):
        raise ValueError('Invalid percentage arithmetic')
    return Fraction(num, den)


def quality_order(row):
    return (-metric_fraction(row.quality, row.scored),
            -metric_fraction(row.goal, row.scored), row.model.casefold(), row.model)


def all_rows():
    rows = parse((ROOT / 'source/MODEL_RESULTS.md').read_bytes()) + parse_gemini(
        (ROOT / 'source/GEMINI_AGGREGATES.json').read_bytes())
    if len(rows) != 21 or len({r.model for r in rows}) != 21:
        raise ValueError('Duplicate or missing model')
    return sorted(rows, key=quality_order)


@dataclass(frozen=True)
class Average:
    model: str
    quality: Fraction
    goal: Fraction

    @property
    def label(self):
        return self.model


def average_order(row):
    return (-row.quality, -row.goal, row.label.casefold(), row.label)


def average_rows(rows=None):
    old = {r.model: r for r in all_rows()}
    rows = list(latest_rows() if rows is None else rows)
    if (len(rows) != 21 or {r.model for r in rows} != set(old)
            or any(r.cohort != 'repeat' for r in rows)):
        raise ValueError('Average view requires exact repeat model census')
    return sorted([Average(r.model, *[
        (metric_fraction(getattr(old[r.model], metric), old[r.model].scored)
         + metric_fraction(getattr(r, metric), r.scored)) / 2
        for metric in ('quality', 'goal')]) for r in rows], key=average_order)


COST_DIGEST = '90b263298ced3f9ef23ed073c3d63814902616c39806b6bf9c86c47b7a6cd1f9'
COST_METHOD = 'arithmetic_mean_per_model'


SELECTED_COST_FILE = 'SELECTED_SIX_COSTS_20261030.json'
SELECTED_COST_DIGEST = '3a04d7ff6caf0edec3c6c71f37119b6f6bb9b1dd07b3a4ed029de47cc15683f9'


def parse_costs(data, models, digest, *, selected=False):
    if type(digest) is not str or not re.fullmatch(r'[0-9a-f]{64}', digest):
        raise ValueError('Cost source has no valid approved byte pin')
    raw = data.encode() if isinstance(data, str) else data
    if sha256(raw).hexdigest() != digest:
        raise ValueError('Approved cost bytes drift')
    value = json.loads(data, object_pairs_hook=unique_fields)
    if (type(value) is not dict or set(value) != {'schema_version', 'currency',
            'assigned_cases_per_run', 'average_rule', 'assumptions', 'models'}
            or type(value['schema_version']) is not int or value['schema_version'] != 1
            or value['currency'] != 'USD' or type(value['assigned_cases_per_run']) is not int
            or value['assigned_cases_per_run'] != 44 or value['average_rule'] != COST_METHOD
            or type(value['assumptions']) is not str or not value['assumptions'].strip()
            or type(value['models']) is not list):
        raise ValueError('Invalid average cost schema')
    seen = set()
    for row in value['models']:
        if (type(row) is not dict or set(row) != {'model', 'mean_cost_low_usd',
                'mean_cost_high_usd', 'incomplete_usage', 'pricing_basis'}
                or type(row['model']) is not str or row['model'] in seen
                or type(row['incomplete_usage']) is not bool
                or row['pricing_basis'] not in (('official_current_tariff_estimate',) if selected else
                    ('retained_tariff_estimate', 'river_owner_cache_scenarios'))):
            raise ValueError('Invalid or duplicate average cost model')
        seen.add(row['model'])
        for key in ('mean_cost_low_usd', 'mean_cost_high_usd'):
            if type(row[key]) is not str or not re.fullmatch(r'(?:0|[1-9][0-9]*)(?:\.[0-9]*[1-9])?', row[key]):
                raise ValueError('Cost must be a canonical nonnegative decimal string')
        if Decimal(row['mean_cost_low_usd']) > Decimal(row['mean_cost_high_usd']):
            raise ValueError('Reversed cost range')
    if (len(value['models']) != (6 if selected else 21) or seen != set(models)
            or (selected and seen != set(SELECTED_SIX_ROUTES))):
        raise ValueError('Average cost census drift')
    return value


def load_costs(models):
    path = ROOT / 'source/AVERAGE_COSTS.json'
    if not path.exists():
        raise ValueError('Pinned cost source missing')
    return parse_costs(path.read_bytes(), models, COST_DIGEST)


def load_selected_costs():
    path = ROOT / 'source' / SELECTED_COST_FILE
    if not path.exists():
        raise ValueError('Pinned selected cost source missing')
    return parse_costs(path.read_bytes(), SELECTED_SIX_ROUTES, SELECTED_COST_DIGEST, selected=True)


def combined_costs(costs):
    added = load_selected_costs()
    return dict(costs, models=costs['models'] + added['models'])


def money(row):
    """Show a single upper estimate; source JSON retains complete ranges."""
    if row is None:
        raise ValueError('Average cost required')
    high = Decimal(row['mean_cost_high_usd'])
    low = Decimal(row['mean_cost_low_usd'])
    if low == high and not row['incomplete_usage']:
        value = high.quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
    else:
        value = high.quantize(Decimal('.01'), rounding=ROUND_FLOOR if row['incomplete_usage'] else ROUND_CEILING)
    return f'${value:.2f}'


def render_chart(rows, costs, packet=None, fable=None, five=(), grok47=None):
    # Goal achievement includes strict-quality cases: overlay, never add the rates.
    by_model = {r['model']: r for r in costs['models']}
    bars = []
    incomplete_five = {p['model'] for p in five if any(
        o['incomplete_usage'] for o in p['observations'])}
    for rank, row in enumerate(rows, 1):
        quality = Decimal(row.quality.numerator) * 100 / row.quality.denominator
        goal = Decimal(row.goal.numerator) * 100 / row.goal.denominator
        label = '<code>' + escape(row.label) + '</code>'
        if packet:
            label = '<span>' + label + '</span>'
        cost_label = '<span class="metric-label">Est. run cost</span>'
        if grok47 and row.model == GROK47_MODEL:
            subtotal = Decimal(grok47['latest_recovery_cost']['reported_subtotal_usd'])
            cost = f'${subtotal.quantize(Decimal(".01"), rounding=ROUND_FLOOR):.2f}'
            cost_label = ''
        else:
            cost = ('Unavailable' if row.model == ASTRA63_MODEL and row.model not in by_model
                    else escape(money(by_model[row.model])))
        scored_cost = row.model in DECEMBER_CAPTURED_PRICING
        if scored_cost:
            cost_label = '<span class="metric-label">Est. scored cost</span>'
        if row.model in incomplete_five or (scored_cost and by_model[row.model]['incomplete_usage']):
            low = Decimal(by_model[row.model]['mean_cost_low_usd'])
            cost = f'${low.quantize(Decimal(".01"), rounding=ROUND_FLOOR):.2f}'
        bars.append('<li class="chart-row"><div class="chart-model">'
            f'<span class="chart-rank" aria-hidden="true">{rank:02d}</span>'
            + label + '</div>'
            '<span class="bar" aria-hidden="true"><svg viewBox="0 0 100 16" preserveAspectRatio="none">'
            f'<rect class="goal-fill" width="{goal:.10f}" height="16"/>'
            f'<rect class="quality-fill" width="{quality:.10f}" height="16"/>'
            f'<line class="goal-marker" x1="{goal:.10f}" x2="{goal:.10f}" y1="0" y2="16" '
            'vector-effect="non-scaling-stroke"/></svg></span>'
            '<span class="chart-stat quality-stat"><span class="metric-label">Strict quality</span>'
            '<strong>' + percent(row.quality) + '</strong></span>'
            '<span class="chart-stat goal-stat"><span class="metric-label">Tasks solved</span>'
            '<strong>' + percent(row.goal) + '</strong></span>'
            '<span class="chart-stat chart-cost">' + cost_label +
            '<strong>' + cost + '</strong></span></li>')
    if fable:
        rate_note = 'Percentages follow the per-model methodology in Methodology &amp; sources below.'
    elif packet:
        rate_note = 'Both are average percentages across one or two observations.'
    else:
        rate_note = 'Both are average percentages across two observations.'
    cost_header = 'Cost' if grok47 else 'Est. run cost'
    chart = ('<figure class="leaderboard" aria-labelledby="chart-title" aria-describedby="chart-note method">'
            '<figcaption id="chart-title">Quality, tasks solved &amp; cost</figcaption>'
            '<div class="chart-key"><span><i class="quality-key" aria-hidden="true"></i>Strict quality</span>'
            '<span><i class="goal-key" aria-hidden="true"></i>Tasks solved</span>'
            f'<span class="chart-sort">{len(rows)} models · sorted by quality</span></div>'
            '<p id="chart-note">Mint shows cases passing all quality checks. The blue endpoint shows tasks solved '
            f'(goal achieved), including those passing all checks. {rate_note}</p>'
            '<div class="chart-header" aria-hidden="true"><span>Model</span>'
            '<span class="chart-axis"><span>0%</span><span>50%</span><span>100%</span></span>'
            f'<span>Quality ↓</span><span>Tasks solved</span><span>{cost_header}</span></div>'
            '<ol class="chart">' + ''.join(bars) + '</ol></figure>')

    return chart


SELECTED_COST_SCOPE = ('The original 21 retain historical campaign tariffs and River owner scenarios, '
                       'including known retries. Some estimates have incomplete recorded usage. '
                       'The six additional estimates use official current API rates as of 2026-10-30; '
                       'gpt-6.1-terra covers complete recorded usage. '
                       'claude-haiku-5-5, mistral-large-4, grok-4.7, GLM-5.3, '
                       'moonshotai/Kimi-K3 cover retained recorded usage only; missing usage is excluded. '
                       'All costs are estimates, not invoices. For the original 21 only: ')


def selected_cost_scope(grok47):
    if not grok47:
        return SELECTED_COST_SCOPE
    return GROK47_COST + SELECTED_COST_SCOPE.replace(
        'The six additional estimates use official current API rates as of 2026-10-30;',
        'The five displayed October-cohort estimates use API rates as of 2026-10-30;'
    ).replace('mistral-large-4, grok-4.7, GLM-5.3', 'mistral-large-4, GLM-5.3')


def five_cost_scope(packets):
    groups = {}
    for packet in packets:
        groups.setdefault(packet['cost_assumptions'], []).append(packet['model'])
    low = [p['model'] for p in packets if p['model'] in ('gemini-4-hydrogen', 'gemini-4-neon')]
    note = ('For ' + ', '.join(low) + ', low thinking was requested; the served setting is not independently attested. ') if low else ''
    return note + ''.join(', '.join(models) + ': ' + assumption + ' ' for assumption, models in groups.items())


# Admit only individually reviewed model-level packets, never campaign records.
DECEMBER_FILES = {
    'claude-opus-5-6': 'CLAUDE_OPUS_5_6.json',
    'claude-sonnet-5-6': 'CLAUDE_SONNET_5_6.json',
    'gemini-helium': 'GEMINI_HELIUM.json',
    'mistral-5-flash': 'MISTRAL_5_FLASH.json',
    'mistral-5-nano': 'MISTRAL_5_NANO.json',
    'muse-ember-1.1': 'MUSE_EMBER_1_1.json',
    'zai-glm-5-4': 'ZAI_GLM_5_4.json',
    'deepseek-ai/DeepSeek-V4.1-Flash-1214': 'DEEPSEEK_V4_1_FLASH_1214.json',
}
DECEMBER_DIGESTS = {
    'claude-opus-5-6': '1389c16d9eee392cff7cb90253357e08559c771e2921d8051bec63192faeda48',
    'claude-sonnet-5-6': '9a862d8869e2179c0aab61346a0ce4ba4c7fce5fa2b52b87fc5ec1b66ac8e286',
    'gemini-helium': 'e4b4f2b5411c59e5ec28793535e0e03d421e1ff461aa96d7bfcda31e17728614',
    'mistral-5-flash': '227879c53ba72f8e84ffe330b5477360172f71122e0f19285f334e39722aa392',
    'mistral-5-nano': '67f13e4d6f6c88c93d09927fa8cbd54dfac9f805af782b5d343d85d860b2b3dc',
    'muse-ember-1.1': 'aef87aa9e6bb609e79b4b1e726d08d5ded1cc66369bd84b7dbe69fb43cbaf69d',
    'zai-glm-5-4': 'd177f67870d3d19ad47e70e5dc0fe2403643819e0c482eac85fb6819908f803b',
    'deepseek-ai/DeepSeek-V4.1-Flash-1214': '8112b593ff5d8e3bc72afa4d4b61e50710dec3f4bfe7842b4c9d128535047bdd',
}
DECEMBER_ROUTES = {
    'claude-opus-5-6': ('anthropic', 'messages', 'adaptive-low'),
    'claude-sonnet-5-6': ('anthropic', 'messages', 'adaptive-low'),
    'gemini-helium': ('gemini', 'generateContent', 'MINIMAL'),
    'mistral-5-flash': ('mistral', 'chat.completions', 'low'),
    'mistral-5-nano': ('mistral', 'chat.completions', 'low'),
    'muse-ember-1.1': ('meta', 'responses', 'minimal'),
    'zai-glm-5-4': ('mistral', 'chat.completions', 'low'),
    'deepseek-ai/DeepSeek-V4.1-Flash-1214': ('river', 'chat.completions', 'none'),
}
# These estimates cover the scored cohort only, not retry or recovery spending.
DECEMBER_CAPTURED_PRICING = {
    'gemini-helium': 'captured_conservative_tariff_estimate',
    'mistral-5-flash': 'captured_standard_tariff_estimate',
    'mistral-5-nano': 'captured_standard_tariff_estimate',
    'muse-ember-1.1': 'captured_standard_tariff_estimate',
    'zai-glm-5-4': 'captured_standard_tariff_estimate',
    'deepseek-ai/DeepSeek-V4.1-Flash-1214': 'captured_standard_tariff_estimate',
}
DECEMBER_METHOD = ('December intake models each use one observation of the same 44 cases; '
                   'historical observations and grades are unchanged.')


def parse_december(raw, digest, model):
    if model not in DECEMBER_FILES or not 0 < len(raw) <= 8192:
        raise ValueError('Unexpected December model or packet size')
    provider, endpoint, reasoning = DECEMBER_ROUTES[model]
    return _parse_observations(raw, digest, model, reasoning, label='December intake',
        ids={'observation-1'}, provider=provider, endpoint=endpoint, observation_count=1,
        cost_assumptions=True, source_variant='owner-held-execution-evidence', public_source=False,
        december=True)


def load_december():
    packets = []
    for model, filename in DECEMBER_FILES.items():
        path, pin = ROOT / 'source' / filename, DECEMBER_DIGESTS[model]
        if pin is None and not os.path.lexists(path):
            continue
        raw = read_regular_packet(path, 8192, 'December intake')
        packets.append((parse_december(raw, pin, model), raw))
    return packets


def add_december(rows, costs, snapshots):
    for packet, _ in snapshots:
        if any(row.model == packet['model'] for row in rows):
            raise ValueError('Duplicate December result')
        rows = sorted(rows + [november_average(packet)], key=average_order)
        costs = dict(costs, models=costs['models'] + [november_cost(packet)])
    return rows, costs


def december_coverage(snapshots):
    notes = []
    for packet, _ in snapshots:
        obs = packet['observations'][0]
        if obs['scored'] < obs['assigned']:
            notes.append(f"{packet['model']}: {obs['scored']} of {obs['assigned']} cases scored "
                         f"({obs['excluded']} excluded, {obs['aborted']} aborted).")
    if notes:
        notes.append('Both rates use only scored cases. Ungraded cases are not model failures.')
    return ' '.join(notes)


def december_usage_note(snapshots):
    scored = [p for p, _ in snapshots if p['model'] in DECEMBER_CAPTURED_PRICING]
    if not scored:
        return ''
    models = ', '.join(p['model'] for p in scored)
    notes = [f'Cost estimates for {models} cover scored cases only; separate technical and retry costs are unknown.']
    for p in scored:
        if p['observations'][0]['incomplete_usage']:
            notes.append(f"{p['model']}: incomplete usage; the chart shows a lower bound rounded down to cents.")
    return ' '.join(notes)


def render(rows=None):
    intake = load_astra63()
    return _render(rows, intake[0] if intake else None)


def _render(rows, astra63, grok47_snapshot=None, december=None):
    rows = average_rows(rows)
    costs = load_costs(r.model for r in rows)
    packet = load_selected_six()
    if grok47_snapshot is None:
        grok47_snapshot = load_grok47_recovery(packet) if packet else None
    grok47 = grok47_snapshot[0] if grok47_snapshot else None
    if packet:
        costs = combined_costs(costs)
        rows = sorted(rows + selected_averages(packet), key=average_order)
        rows, costs = grok47_observation(rows, costs, grok47)
    november = load_november()
    if november:
        rows = sorted(rows + [november_average(november)], key=average_order)
        costs = dict(costs, models=costs['models'] + [november_cost(november)])
    carbon = load_carbon()
    if carbon:
        rows = sorted(rows + [november_average(carbon)], key=average_order)
        costs = dict(costs, models=costs['models'] + [november_cost(carbon)])
    fable = load_fable()
    if fable:
        row, cost = fable_summary(fable)
        rows = sorted(rows + [row], key=average_order)
        costs = dict(costs, models=costs['models'] + [cost])
    openai62 = load_openai62()
    for new in openai62:
        rows = sorted(rows + [november_average(new)], key=average_order)
        costs = dict(costs, models=costs['models'] + [november_cost(new)])
    five = load_five()
    for new in five:
        rows = sorted(rows + [november_average(new)], key=average_order)
        costs = dict(costs, models=costs['models'] + [november_cost(new)])
    note = ('Known 44-case campaign estimates including known retries, not invoices. Some estimates have incomplete recorded usage. '
            + costs['assumptions'])
    if astra63:
        rows, costs = add_astra63(rows, costs, astra63)
    template = (ROOT / 'tools/template.html').read_text()
    december = load_december() if december is None else december
    usage_note = december_usage_note(december)
    rows, costs = add_december(rows, costs, december)
    if packet:
        note = selected_cost_scope(grok47) + costs['assumptions']
        template = re.sub(r'(?<![\d.])\b21 models\b', f'{len(rows)} models', template).replace('<strong>21</strong>', f'<strong>{len(rows)}</strong>')
        template = template.replace('two original per-observation rates', 'one or two original per-observation rates')
        template = template.replace('with heterogeneous settings:', 'with heterogeneous runtime/evaluator versions and provider settings:')
        template = template.replace('descriptive, not a controlled ranking.',
            'descriptive, not a controlled ranking. For the original 21, two-rate means are retained; '
            'the six additional models have one observation each. Rates are conditional on scored coverage; '
            'technical exclusions and interrupted aborts are not quality failures. '
            'Compliance 0.3.0 applies to the additional observations; historical grades remain frozen.')
        if packet['schema_version'] == 2:
            template = template.replace('Compliance 0.3.0 applies',
                'Corrected technical attempts replace only excluded or aborted original cells within the same observation; source revisions and admission registry mappings differ across original and correction attempts. Compliance 0.3.0 applies')
        template = template.replace('cost aggregates</a>,', 'cost aggregates</a> and <a href="./' + SELECTED_SIX_FILE + '">additional model aggregates</a>,')
    if packet:
        template = template.replace('additional model aggregates</a>,', 'additional model aggregates</a> and <a href="./' + SELECTED_COST_FILE + '">current cost aggregates and assumptions</a>,')
    if november:
        note = NOVEMBER_COST_SCOPE + note
        template = re.sub(r'(?<![\d.])\b21 models\b', f'{len(rows)} models', template).replace('<strong>21</strong>', f'<strong>{len(rows)}</strong>')
        template = template.replace('<footer>', '<footer><p><a href="./' + NOVEMBER_FILE + '">November observation aggregates</a></p>')
    if fable:
        note = FABLE_COST_SCOPE + note
        template = template.replace('Unweighted average of one or two original per-observation rates,',
            'Fable 5.2 uses the best-quality of two runs (one whole observation); other models retain averages,')
        template = template.replace('Unweighted average of two original per-observation rates,',
            'Fable 5.2 uses the best-quality of two runs (one whole observation); other models retain averages,')
        template = template.replace('Download model averages (JSON)', 'Download model summaries (JSON)')
        template = template.replace('/ Model averages', '/ Model summaries')
        template = re.sub(r'(?<![\d.])\b\d+ models\b', f'{len(rows)} models', template)
        template = re.sub(r'<strong>\d+</strong>', f'<strong>{len(rows)}</strong>', template, count=1)
        template = template.replace('<footer>', '<footer><p><a href="./' + FABLE_FILE + '">Fable observation aggregates</a></p>')
    if carbon:
        note = CARBON_COST_SCOPE + note
        template = re.sub(r'(?<![\d.])\b\d+ models\b', f'{len(rows)} models', template)
        template = re.sub(r'<strong>\d+</strong>', f'<strong>{len(rows)}</strong>', template, count=1)
        template = template.replace('<footer>', '<footer><p><a href="./' + CARBON_FILE + '">Carbon observation aggregates</a></p>')
    if openai62:
        note = OPENAI62_COST_SCOPE + ' '.join(p['cost_assumptions'] for p in openai62) + ' ' + note
        template = re.sub(r'(?<![\d.])\b\d+ models\b', f'{len(rows)} models', template)
        template = re.sub(r'<strong>\d+</strong>', f'<strong>{len(rows)}</strong>', template, count=1)
        if not packet:
            template = template.replace('two original per-observation rates', 'one or two original per-observation rates')
            template = template.replace('descriptive, not a controlled ranking.',
                'descriptive, not a controlled ranking. OpenAI 6.2 models have one observation each.')
        template = template.replace('other models retain averages,', 'other models retain their existing aggregation,')
        if fable and not packet:
            template = template.replace('other models retain their existing aggregation,',
                'other models use one or two observations as applicable,')
        template = template.replace('the six additional models have one observation each.',
            'the six additional models and both OpenAI 6.2 models have one observation each.')
        for new in openai62:
            template = template.replace('<footer>', '<footer><p><a href="./' + OPENAI62_FILES[new['model']] + '">' + escape(new['model']) + ' observation aggregates</a> · <a href="' + UPSTREAM + '/tree/' + new['source_revision'] + '">actual source revision</a></p>')
    if five:
        note = five_cost_scope(five) + note
        template = re.sub(r'(?<![\d.])\b\d+ models\b', f'{len(rows)} models', template)
        template = re.sub(r'<strong>\d+</strong>', f'<strong>{len(rows)}</strong>', template, count=1)
        template = template.replace('two original per-observation rates', 'one or two original per-observation rates')
        template = template.replace('other models retain averages,', 'other models retain their existing aggregation,')
        template = template.replace('descriptive, not a controlled ranking.',
            'descriptive, not a controlled ranking. Additional intake models use one observation each.')
        for new in five:
            refs = ''.join(' · <a href="' + UPSTREAM + '/tree/' + revision + '">additional technical source ' + revision + ' for ' + escape(new['model']) + '</a>'
                           for revision in new.get('additional_source_revisions', []))
            source = 'primary actual source revision'
            if new.get('source_variant') == NEMOTRON_VARIANT:
                source = 'public base revision'
                refs += ' · evaluated with a separate provider adapter overlay'
            template = template.replace('<footer>', '<footer><p><a href="./' + FIVE_FILES[new['model']] + '">' + escape(new['model']) + ' observation aggregates (JSON)</a> · <a href="' + UPSTREAM + '/tree/' + new['source_revision'] + '">' + source + ' for ' + escape(new['model']) + '</a>' + refs + '</p>')
    if astra63:
        note = astra63_cost_note(astra63) + note
        template = re.sub(r'(?<![\d.])\b\d+ models\b', f'{len(rows)} models', template)
        template = re.sub(r'<strong>\d+</strong>', f'<strong>{len(rows)}</strong>', template, count=1)
        template = template.replace('Unweighted average of two original per-observation rates',
                                    'Unweighted average of one or two original per-observation rates')
        template = template.replace('descriptive, not a controlled ranking.',
            'descriptive, not a controlled ranking. ' + ASTRA63_METHOD)
        pricing_link = (f' · <a href="{ASTRA63_PRICE_URL}">OpenAI model pricing</a>'
                        if astra63['cost'] is not None else '')
        template = template.replace('<footer>', '<footer><p><a href="./' + ASTRA63_FILE + '">' + ASTRA63_MODEL
            + ' observation aggregate (JSON)</a> · <a href="' + UPSTREAM + '/tree/' + astra63['public_base_revision']
            + '">public base revision for ' + ASTRA63_MODEL + '</a> · evaluated with a separate provider adapter overlay'
            + ' · Responses API; low reasoning and default service tier requested.' + pricing_link + '</p>', 1)
    if grok47:
        template = template.replace('current cost aggregates and assumptions</a>',
                                    'historical October cost aggregates and assumptions</a>', 1)
        template = template.replace('<footer>', '<footer><p><a href="./' + GROK47_FILE
            + '">Grok 4.7 technical recovery aggregates (JSON)</a> · <a href="' + UPSTREAM
            + '/tree/' + grok47['public_base_revision']
            + '">public base revision for the latest recovery</a> · separate provider adapter overlay</p>', 1)
    if december:
        note += ' ' + five_cost_scope([p for p, _ in december]) + usage_note
        if usage_note:
            template = template.replace('Run cost estimate</strong><p>Estimated campaign costs—not production pricing or invoices.',
                                        'Cost</strong><p>Cost coverage varies by model. Estimates are not invoices.')
        template = re.sub(r'(?<![\d.])\b\d+ models\b', f'{len(rows)} models', template)
        template = re.sub(r'<strong>\d+</strong>', f'<strong>{len(rows)}</strong>', template, count=1)
        template = template.replace('descriptive, not a controlled ranking.',
            'descriptive, not a controlled ranking. ' + DECEMBER_METHOD)
        for new, _ in december:
            template = template.replace('<footer>', '<footer><p><a href="./' + DECEMBER_FILES[new['model']]
                + '">' + escape(new['model']) + ' observation aggregate (JSON)</a> · '
                + escape(new['reasoning']) + ' requested; execution evidence is owner-held.</p>', 1)
    chart = render_chart(rows, costs, packet, fable, five, grok47)
    disclosures = ' '.join(filter(None, (december_coverage(december), usage_note)))
    if disclosures:
        chart = chart.replace('</p><div class="chart-header"', ' ' + escape(disclosures)
                              + '</p><div class="chart-header"', 1)
    if openai62:
        for text in ('Percentages follow the per-model methodology in Methodology &amp; sources below.',
                     'Both are average percentages across one or two observations.',
                     'Both are average percentages across two observations.'):
            chart = chart.replace(text,
                'OpenAI 6.2 percentages use one observation; other percentages follow the per-model methodology in Methodology &amp; sources below.')
    if five:
        for text in ('Percentages follow the per-model methodology in Methodology &amp; sources below.',
                     'Both are average percentages across one or two observations.',
                     'Both are average percentages across two observations.',
                     'OpenAI 6.2 percentages use one observation; other percentages follow the per-model methodology in Methodology &amp; sources below.'):
            chart = chart.replace(text, 'Percentages follow the per-model methodology in Methodology &amp; sources below; additional intake models use one observation each.')
    if astra63:
        chart = chart.replace('Both are average percentages across two observations.',
            'Percentages follow the per-model methodology in Methodology &amp; sources below.')
        chart = chart.replace('</p><div class="chart-header"', ' ' + ASTRA63_METHOD + '</p><div class="chart-header"', 1)
    if grok47:
        chart = chart.replace('</p><div class="chart-header"', ' ' + GROK47_METHOD
            + ' The recovery subtotal excludes one unpriced request and is not a full-run estimate.'
            + '</p><div class="chart-header"', 1)
    for key, value in {'DOC': DOC, 'SHA': SHA, 'UPSTREAM': UPSTREAM,
                       'STYLE_VERSION': sha256((ROOT / 'tools/style.css').read_bytes()).hexdigest()[:12],
                       'RESULTS': chart, 'COST_NOTE': escape(note)}.items():
        template = template.replace('{{' + key + '}}', value)
    # Keep the full audit material together, closed by default, below the chart.
    method = re.search(r'<p id="method">(.*?)</p>', template).group(1)
    template = template.replace('<p id="method">' + method + '</p>',
        '<p id="method">Exploratory results from synthetic cases, not a controlled ranking. '
        'Run settings and coverage vary; costs are estimates, not invoices.</p>', 1)
    footer = re.search(r'<footer>(.*?)</footer>', template).group(1)
    brand = re.search(r'<div class="brand">.*?</div>', footer).group(0)
    provenance = footer.replace(brand, '', 1)
    template = template.replace('<footer>' + footer + '</footer>', '<footer>' + brand +
        '<p>Results © Prospire Technologies Ltd · <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a> '
        '(<a href="./LICENSE-DATA">license</a>) · Site code <a href="https://github.com/DwellyOrg/OperateBench/blob/' + SHA + '/LICENSE">Apache-2.0</a> · '
        '<a href="' + UPSTREAM + '">Project</a></p></footer>', 1)
    template = template.replace('<p id="cost-note">', '<details class="methodology"><summary>Methodology &amp; sources</summary>' +
        '<p>' + method + '</p><p id="cost-note">', 1)
    template = template.replace('</p></section>\n<section class="about"', '</p>' + provenance + '</details></section>\n<section class="about"', 1)
    return template


def summary_row(row, cost) -> dict:
    return dict(model=row.model, average_quality_percent=percent(row.quality),
        average_goal_achieved_percent=percent(row.goal),
        quality_rate={'numerator': row.quality.numerator, 'denominator': row.quality.denominator},
        goal_rate={'numerator': row.goal.numerator, 'denominator': row.goal.denominator},
        average_full_run_estimate=cost)


def aggregate_data(rows, costs, packet=None, november=None, fable=None, carbon=None, openai62=(), five=(), astra63=None, grok47=None, december=()):
    by_model = {r['model']: r for r in costs['models']}
    value = {'schema_version': 1,
        'method': 'Unweighted mean of two original per-observation rates; exact rational arithmetic.',
        'cost_assumptions': costs['assumptions'],
        'models': [summary_row(r, by_model.get(r.model) if r.model == ASTRA63_MODEL
                   or (grok47 and r.model == GROK47_MODEL) else by_model[r.model]) for r in rows]}
    if packet:
        value['cost_assumptions'] = selected_cost_scope(grok47) + costs['assumptions']
        value['method'] = 'Unweighted mean of one or two original per-observation rates; exact rational arithmetic.'
        if packet['schema_version'] == 2:
            value['method'] = ('Unweighted mean of one or two per-observation rates; '
                'technical corrections replace original technical cells; exact rational arithmetic.')
        value['selected_six_cost_provenance'] = dict(packet=SELECTED_COST_FILE, sha256=SELECTED_COST_DIGEST)
        value['selected_six_provenance'] = dict(packet=SELECTED_SIX_FILE, sha256=SELECTED_SIX_DIGEST,
            **{k: v for k, v in packet.items() if k != 'models'})
        for row in value['models']:
            row['observation_count'] = 1 if row['model'] in SELECTED_SIX_ROUTES else 2
    if november:
        value['cost_assumptions'] = NOVEMBER_COST_SCOPE + value['cost_assumptions']
        value['november_provenance'] = dict(packet=NOVEMBER_FILE, sha256=NOVEMBER_DIGEST,
            **{k: v for k, v in november.items() if k != 'observations'})
        for row in value['models']:
            if row['model'] == NOVEMBER_MODEL:
                row['observation_count'] = 2
    if fable:
        value['method'] += ' Fable 5.2 instead uses one whole best-quality observation of two, ordered by exact quality rate, goal rate, then observation ID.'
        value['cost_assumptions'] = FABLE_COST_SCOPE + value['cost_assumptions']
        value['fable_provenance'] = dict(packet=FABLE_FILE, sha256=FABLE_DIGEST,
            **{k: v for k, v in fable.items() if k != 'observations'})
        for row in value['models']:
            if row['model'] == FABLE_MODEL:
                row.update(aggregation_method='best_quality_observation',
                    selected_observation_id=select_fable_observation(fable)['id'],
                    available_observation_count=len(fable['observations']), observation_count=1)
    if carbon:
        value['cost_assumptions'] = CARBON_COST_SCOPE + value['cost_assumptions']
        value['carbon_provenance'] = dict(packet=CARBON_FILE, sha256=CARBON_DIGEST,
            **{k: v for k, v in carbon.items() if k != 'observations'})
        for row in value['models']:
            if row['model'] == CARBON_MODEL:
                row['observation_count'] = 2
    if openai62:
        if not packet:
            value['method'] = value['method'].replace('mean of two original per-observation rates',
                                                       'mean of one or two original per-observation rates')
        value['method'] += ' Each OpenAI 6.2 model uses one observation.'
        value['cost_assumptions'] = OPENAI62_COST_SCOPE + ' '.join(p['cost_assumptions'] for p in openai62) + ' ' + value['cost_assumptions']
        value['openai62_provenance'] = [dict(packet=OPENAI62_FILES[p['model']],
            sha256=OPENAI62_DIGESTS[p['model']], source_url=f"{UPSTREAM}/tree/{p['source_revision']}", **{k:v for k,v in p.items() if k != 'observations'}) for p in openai62]
        for row in value['models']:
            if row['model'] in OPENAI62_FILES:
                row['observation_count'] = 1
    if five:
        if not packet:
            value['method'] = value['method'].replace('mean of two original per-observation rates',
                                                       'mean of one or two original per-observation rates')
        value['method'] += ' Each additional intake model uses one observation.'
        value['cost_assumptions'] = five_cost_scope(five) + value['cost_assumptions']
        value['five_provenance'] = [dict(packet=FIVE_FILES[p['model']],
            sha256=FIVE_DIGESTS[p['model']], source_url=f"{UPSTREAM}/tree/{p['source_revision']}",
            source_urls=[f"{UPSTREAM}/tree/{revision}" for revision in [p['source_revision']] + p.get('additional_source_revisions', [])],
            **{k: v for k, v in p.items() if k != 'observations'}) for p in five]
        for row in value['models']:
            if row['model'] in FIVE_FILES:
                row['observation_count'] = 1
    if astra63:
        value['method'] = value['method'].replace('mean of two original per-observation rates',
            'mean of one or two original per-observation rates') + ' ' + ASTRA63_METHOD
        value['cost_assumptions'] = astra63_cost_note(astra63) + value['cost_assumptions']
        value['astra63_provenance'] = dict(packet=ASTRA63_FILE, sha256=ASTRA63_DIGEST,
            public_base_url=f"{UPSTREAM}/tree/{astra63['public_base_revision']}",
            **{k: v for k, v in astra63.items() if k not in ('observations', 'cost')})
    if grok47:
        value['method'] += ' ' + GROK47_METHOD
        value['grok47_recovery_provenance'] = dict(packet=GROK47_FILE,
            sha256=GROK47_DIGEST, public_base_url=f"{UPSTREAM}/tree/{grok47['public_base_revision']}",
            source_variant=grok47['source_variant'])
    if december:
        value['method'] += ' ' + DECEMBER_METHOD
        if coverage := december_coverage(december):
            value['method'] += ' ' + coverage
        value['cost_assumptions'] += ' ' + five_cost_scope([p for p, _ in december]) + december_usage_note(december)
        value['december_provenance'] = [dict(packet=DECEMBER_FILES[p['model']],
            sha256=sha256(raw).hexdigest(), **{k: v for k, v in p.items() if k != 'observations'})
            for p, raw in december]
        for row in value['models']:
            if row['model'] in {p['model'] for p, _ in december}:
                row.update(canonical_model=row['model'], access_mode='api', observation_count=1)
    summaries = {r['model']: r for r in value['models']}
    value['models'] = []
    for row in sorted(rows, key=average_order):
        summary = summaries[row.model]
        if row.model in OPENAI_API_MODELS:
            summary.update(model=row.label, canonical_model=row.model, access_mode='api')
        if astra63 and row.model == ASTRA63_MODEL:
            summary.update(canonical_model=row.model, access_mode='api', observation_count=1)
        if grok47 and row.model == GROK47_MODEL:
            summary['effective_coverage'] = {k: grok47['effective'][k]
                for k in ('assigned', 'scored', 'excluded', 'aborted')}
            summary['latest_recovery_cost'] = grok47['latest_recovery_cost']
        value['models'].append(summary)
    return (json.dumps(value, indent=2, ensure_ascii=False) + '\n').encode()


def outputs():
    intake = load_astra63()
    astra63 = intake[0] if intake else None
    rows = average_rows()
    costs = load_costs(r.model for r in rows)
    packet = load_selected_six()
    snapshot = load_grok47_recovery(packet) if packet else None
    grok47 = snapshot[0] if snapshot else None
    if packet:
        costs = combined_costs(costs)
        rows = sorted(rows + selected_averages(packet), key=average_order)
        rows, costs = grok47_observation(rows, costs, grok47)
    november = load_november()
    if november:
        rows = sorted(rows + [november_average(november)], key=average_order)
        costs = dict(costs, models=costs['models'] + [november_cost(november)])
    carbon = load_carbon()
    if carbon:
        rows = sorted(rows + [november_average(carbon)], key=average_order)
        costs = dict(costs, models=costs['models'] + [november_cost(carbon)])
    fable = load_fable()
    if fable:
        row, cost = fable_summary(fable)
        rows = sorted(rows + [row], key=average_order)
        costs = dict(costs, models=costs['models'] + [cost])
    openai62 = load_openai62()
    for new in openai62:
        rows = sorted(rows + [november_average(new)], key=average_order)
        costs = dict(costs, models=costs['models'] + [november_cost(new)])
    five = load_five()
    for new in five:
        rows = sorted(rows + [november_average(new)], key=average_order)
        costs = dict(costs, models=costs['models'] + [november_cost(new)])
    if astra63:
        rows, costs = add_astra63(rows, costs, astra63)
    december = load_december()
    rows, costs = add_december(rows, costs, december)
    files = {'index.html': _render(None, astra63, snapshot or (), december).encode(),
            'MODEL_AVERAGES.json': aggregate_data(rows, costs, packet, november, fable, carbon, openai62, five, astra63, grok47, december),
            'REPEAT_20261024.json': (ROOT / 'source/REPEAT_20261024.json').read_bytes(),
            'GEMINI_AGGREGATES.json': (ROOT / 'source/GEMINI_AGGREGATES.json').read_bytes(),
            'favicon.svg': (ROOT / 'tools/favicon.svg').read_bytes(),
            'style.css': (ROOT / 'tools/style.css').read_bytes(),
            'MODEL_RESULTS.md': (ROOT / 'source/MODEL_RESULTS.md').read_bytes(),
            'LICENSE-DATA': (ROOT / 'LICENSE-DATA').read_bytes(),
            '.nojekyll': b'',
            'AVERAGE_COSTS.json': (ROOT / 'source/AVERAGE_COSTS.json').read_bytes()}

    if packet:
        raw = (ROOT / 'source' / SELECTED_SIX_FILE).read_bytes()
        parse_selected_six(raw, SELECTED_SIX_DIGEST)
        files[SELECTED_SIX_FILE] = raw
        cost_raw = (ROOT / 'source' / SELECTED_COST_FILE).read_bytes()
        parse_costs(cost_raw, SELECTED_SIX_ROUTES, SELECTED_COST_DIGEST, selected=True)
        files[SELECTED_COST_FILE] = cost_raw
    if november:
        raw = (ROOT / 'source' / NOVEMBER_FILE).read_bytes()
        parse_november(raw, NOVEMBER_DIGEST)
        files[NOVEMBER_FILE] = raw
    if fable:
        raw = (ROOT / 'source' / FABLE_FILE).read_bytes()
        parse_fable(raw, FABLE_DIGEST)
        files[FABLE_FILE] = raw
    if carbon:
        raw = (ROOT / 'source' / CARBON_FILE).read_bytes()
        parse_carbon(raw, CARBON_DIGEST)
        files[CARBON_FILE] = raw
    for new in openai62:
        model = new['model']
        raw = (ROOT / 'source' / OPENAI62_FILES[model]).read_bytes()
        parse_openai62(raw, OPENAI62_DIGESTS[model], model)
        files[OPENAI62_FILES[model]] = raw
    for new in five:
        model = new['model']
        raw = (ROOT / 'source' / FIVE_FILES[model]).read_bytes()
        parse_five(raw, FIVE_DIGESTS[model], model)
        files[FIVE_FILES[model]] = raw
    if intake:
        files[ASTRA63_FILE] = intake[1]  # Same validated byte snapshot used for HTML and JSON.
    if snapshot:
        files[GROK47_FILE] = snapshot[1]
    for packet, raw in december:
        files[DECEMBER_FILES[packet['model']]] = raw
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true')
    mode.add_argument('--verify-astra63', nargs=2, metavar=('PACKET', 'APPROVED_SHA256'),
                      help='read-only check of the reviewed Astra 6.3 aggregate; does not activate it')
    args = parser.parse_args()
    if args.verify_astra63:
        path, digest = args.verify_astra63
        try:
            read_astra63(Path(path), digest)
        except ValueError as exc:
            parser.error(str(exc))
        print('OK: Astra 6.3 aggregate matches approved bytes and schema; not activated.')
        return
    files = outputs()
    site = ROOT / 'site'
    nonregular = []
    for name in files:
        try:
            mode = (site / name).lstat().st_mode
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(mode):
            nonregular.append(name)
    if nonregular:
        raise SystemExit('Remove non-regular generated entries before rebuilding: ' + ', '.join(sorted(nonregular)))
    actual = {str(p.relative_to(site)) for p in site.rglob('*') if p.is_file() or p.is_symlink()}
    stale = sorted(actual - set(files))
    if args.check:
        if actual != set(files) or any(not (site / name).exists() or (site / name).read_bytes() != data for name, data in files.items()):
            raise SystemExit('Generated site differs; run python3 tools/build.py')
        print(f'OK: pinned sources, model summaries and generated site match ({len(json.loads(files["MODEL_AVERAGES.json"])["models"])} entries).')
    else:
        if stale:
            raise SystemExit('Remove unexpected generated files before rebuilding: ' + ', '.join(stale))
        site.mkdir(exist_ok=True)
        for name, data in files.items():
            (site / name).write_bytes(data)
        print(f'Built site/ with {len(json.loads(files["MODEL_AVERAGES.json"])["models"])} model entries.')

if __name__ == '__main__':
    main()
