# OperateBench model results

A static, offline results preview with 39 API entries for 39 exact model IDs across all represented providers (38 without the optional GPT-6.3 Astra aggregate). Each row shows strict quality, tasks solved (goal achievement), and a run cost estimate where available. A single horizontal bar overlays strict quality in mint and goal achievement in blue on a common 0–100% scale. Goal achievement includes strict-quality cases; the rates are not added.

For every entry, each score is the unweighted arithmetic mean of one or two per-observation rates, calculated with exact rational arithmetic. It is not a pooled rate. Rows sort by exact quality rate descending, exact goal achievement rate descending, case-insensitive row label ascending, then exact row label ascending. Display percentages round to one decimal place. There are no ordinal ranks. The original 21 models retain their two-rate means; the six earlier additional models and both OpenAI 6.2 API entries have one observation each. Heterogeneous runtime, evaluator versions, provider settings and scored subsets make these descriptive observations, not a controlled ranking. No paired contrasts are inferred from the aggregate data.

The [pinned observation study](https://github.com/DwellyOrg/OperateBench/blob/3672fdeb6153e6677f5d36d6e6628f50f2efb1d5/docs/studies/2026-10-observations.md) explains the original grades and known correction. Original snapshots and reported grades remain unchanged. Expand each row’s observation label for the coverage used for scoring, including admitted technical corrections where applicable, rather than a pooled count. `MODEL_AVERAGES.json` (schema version 2) lists these counts in `observations` (`null` means unavailable, not zero). The row disclosure and `observations[].original_coverage` give pre-correction counts where available from the [selected-six provenance](source/SELECTED_SIX_20261029.json). For example, Haiku 5.5 uses 44 scored and none excluded after correction, versus 13 scored and 31 excluded before correction. Grok 4.7 remains at 15 of 44 scored, with 29 excluded, 100.0% tasks solved and 33.3% strict. `metric_aggregation` and `cost_summary` identify their rule, IDs and observation count. Observation IDs are local to a model. Original packet endpoints remain unchanged.

The six additional estimates use official current API tariffs checked on 2026-10-30 and retained usage, including technical-correction attempts. Five are incomplete recorded-usage-only estimates; missing usage and reservation bounds are not charges. See `SELECTED_SIX_COSTS_20261030.json` for assumptions and official sources. Original 21 prices retain historical campaign tariffs and River owner scenarios; all costs are estimates, not invoices. Their rates are conditional on scored coverage, with technical exclusions and interrupted aborts excluded from quality denominators. Compliance 0.3.0 applies to the new observations; historical grades remain frozen. This is not an official release or independent human validation.

The original 21 estimates describe 44-case campaigns including known retries. In the cost column, Complete means a complete reported-usage estimate, Partial means missing usage, and Unavailable means no estimate. River owner tariff scenarios are marked Scenario (or Scenario · Partial if usage is incomplete). The headline is the no-cache scenario; expand for both the all-cached and no-cache amounts. These hypothetical scenarios are not bounds on charges. In JSON, the legacy `average_full_run_estimate` field can hold a partial estimate or scenario range: check `cost_summary.status`, scope and source. For `status: "scenario"`, `usage_status` separately describes whether the usage inputs were complete or partial. Missing usage, fees and invoices are not estimated as zero. Missing or changed pinned costs stop the build. Approved cost aggregates must pass a strict schema, exact model census, duplicate checks and a byte pin before use. Displayed upper estimates round up to cents for complete ranges, down for incomplete usage, and half-up for complete single amounts. The all-cached scenario rounds half-up when complete and down when partial.

The [GPT-6.3 Astra aggregate](source/GPT_6_3_ASTRA.json) records one direct OpenAI Responses API observation on the same 44 cases: 43/44 strict and 43/44 goals, with all 44 scored. Low reasoning and the default service tier were requested. The run used a separate provider adapter overlay on the [public base](https://github.com/DwellyOrg/OperateBench/tree/6c8efddd7145b3b07e66634ab0bd8527a0a0072d); that link is not the exact executing revision. The **$35.48 pre-tax estimate** applies [OpenAI Standard short-context token rates](https://developers.openai.com/api/docs/models/gpt-6.3-astra), including cache reads and TTL-based cache writes, to complete reported usage for all run attempts, excluding separate diagnostics. Additional fees are unknown; this is not an invoice. The aggregate is licensed CC BY 4.0.

## Local validation

Python 3.11+ and the standard library are sufficient. No dependencies, JavaScript, external fonts or network calls are needed.

```sh
python -m unittest discover -s tests -v
PYTHONPATH=.:tests python tests/test_build.py
PYTHONPATH=.:tests python tests/test_repeat.py
PYTHONPATH=.:tests python tests/test_averages.py
PYTHONPATH=. python tests/test_workflow.py
python tools/build.py
python tools/build.py --check
```

The builder validates original denominators, dispositions, arithmetic, source pins and the full model census internally. Tests cover independently expected means, exact ordering, escaping, unified chart metrics and costs, source drift, cost semantics and the publication gate. `--check` rejects modified, missing or extra generated files. A normal build also refuses unexpected files or dangling symlinks in `site/`; obsolete downloads require explicit cleanup before rebuilding. The existing workflow publishes only from main with explicit repository approval; this refresh does not change that gate.

## Attribution and licenses

Original OperateBench results are owned by Prospire Technologies Ltd. The pinned public table provides 19 historical rows; two Gemini rows are owner-authorized sanitized aggregates. Gemini audit evidence is owner-held/non-public. Approved repeat aggregates provide the second observation for the original 21 models. The exact approved `SELECTED_SIX_20261029.json` provides one observation for each of six additional models, and the approved `NOVEMBER_20261105.json` supplies two Sonnet observations; `ANTHROPIC_52_20261110.json` supplies two Fable observations, and `CARBON_20261111.json` supplies two Carbon observations, and approved `GPT_6_2_ASTRA.json` and `GPT_6_2_SOL.json` supply one observation each. Approved Hydrogen, Neon, Ember, Ripple and Kimi K3.1 Pro packets each supply one observation, alongside Nemotron and GPT-6.3 Astra, for 39 models total. These results and site content are **CC BY 4.0**, with the actual license text in [LICENSE-DATA](LICENSE-DATA). Site code is **Apache-2.0**; see [LICENSE](LICENSE) and [NOTICE](NOTICE). No independent authorship of the source results is claimed.

[Public project](https://github.com/DwellyOrg/OperateBench/tree/963c6b265c71a632d9b333b01e0edcb21685d9e3)

The approved NOVEMBER_20261105.json preserves both claude-sonnet-5-5 observations
from public source revision 213d672ddaa8ec296c6b0bbe7b9c8e01785e020e
(https://github.com/DwellyOrg/OperateBench/tree/213d672ddaa8ec296c6b0bbe7b9c8e01785e020e).
With GPT-6.3 Astra published, the preview comprises 24 two-observation means and fifteen single-observation rates.
Sonnet means are strict quality 39/88, goal achievement 81/88 and USD 20.309033
per 44-case observation, using complete reported usage at official current tariffs.
Stand-alone diagnostics are excluded from row costs and quality. These are
estimates, not invoices; no independent human validation is claimed.

The approved ANTHROPIC_52_20261110.json preserves two claude-fable-5-2 observations
from evaluated source revision 1c1cc3b005eaf7928400a0b50a1583826ea381c8.
Fable’s primary two-run mean is 61/88 (69.3%) strict quality, 100.0% goal achievement, and USD 72.846368 ($72.85) in complete reported usage at official tariffs. Its historical best-quality observation, retained separately, is observation-1: 31/44 (70.5%) strict, 100.0% goal achievement, and USD 73.005296 ($73.01) for the same selected run.
Separate protocol and SDK canaries are excluded. Costs are estimates, not invoices.

The approved CARBON_20261111.json preserves both gemini-4-carbon observations
from evaluated public source revision 19aaf4397e4e8752d62984617a2e41f19dcc2aa2.
Carbon uses their mean: strict quality 85/88 (96.6%), goal achievement 100.0%,
and estimated USD 95.343778 ($95.34) per 44-case observation. Complete reported
usage uses official current tariffs; separate protocol and canary costs are excluded.
Costs are estimates, not invoices. Carbon uses the ordinary mean methodology.

The approved [OpenAI 6.2 Astra aggregate](source/GPT_6_2_ASTRA.json) and
[OpenAI 6.2 Sol aggregate](source/GPT_6_2_SOL.json) each describe one observation
of the existing 44 cases, evaluated with the [actual source version](https://github.com/DwellyOrg/OperateBench/tree/89bb9f6342c5f23c1fd031b84f56d805195dbe28).
Astra achieved strict quality 42/44 (95.5%) and goal 43/44 (97.7%); Sol achieved
43/44 (97.7%) for both. The respective recorded-usage estimates are USD
38.5159988 ($38.52) and USD 9.5845606 ($9.58), including known technical
attempt overhead of USD 1.7911276 and USD 0.4501136. They use Standard and
cache-TTL pricing on complete reported token usage; additional fees are unknown.
These estimates are not invoices. The results have no independent human or
official benchmark validation.

The eight OpenAI API rows use their canonical model IDs as display labels. In
`MODEL_AVERAGES.json`, `model` is the row label; these entries also include
`canonical_model` and `access_mode`. API cost objects, original aggregate
downloads and observations retain their canonical model IDs and original values.

The approved `GEMINI_4_HYDROGEN.json` and `GEMINI_4_NEON.json` each record
one observation of the same 44 cases using public evaluated source revision
https://github.com/DwellyOrg/OperateBench/tree/1fdb4a470231088cb05adf3daa4fb867e228d02a.
Hydrogen achieved strict quality 10/44 and Neon 39/44; both achieved 44/44
goals. Their respective pre-tax reported-usage API cost estimates are USD
56.285823 and USD 109.913439, including all attempts; additional fees are
unknown and these are not invoices. Low thinking was requested; the served
setting is not independently attested. These results are owned by Prospire
Technologies Ltd and licensed CC BY 4.0.

The approved `MUSE_EMBER_1_0.json` records one observation of the same 44
cases, with strict quality 9/44 and goal achievement 22/44. Its primary
[public source revision](https://github.com/DwellyOrg/OperateBench/tree/1fdb4a470231088cb05adf3daa4fb867e228d02a)
and [additional technical correction revision](https://github.com/DwellyOrg/OperateBench/tree/9e7464c1924432787c8ba8582cde42aa5d058d20)
share the Core, instructions, evaluator and cases. The conditional pre-tax
reported-usage estimate is USD 1.329589588 at published Standard tariffs,
including all 45 attempts and 52 responses from a retained unscored technical
attempt. The default service tier echo does not independently attest account
billing mode; additional fees and invoice totals are unknown. The result is
owned by Prospire Technologies Ltd and licensed CC BY 4.0.

The approved [Ripple packet](source/RICURSIVEAI_RIPPLE_65B_PREVIEW_NVFP4.json) records one observation of 44 cases, with strict quality 4/44 and goal achievement 32/44. Its [primary public source revision](https://github.com/DwellyOrg/OperateBench/tree/5964fccc610c807c94809eb5c05ac02bc449b6c6) and [additional technical source revision](https://github.com/DwellyOrg/OperateBench/tree/1fdb4a470231088cb05adf3daa4fb867e228d02a) are disclosed. The displayed partial estimate of $50.04 is a lower bound on a conditional conservative reported-usage estimate, not actual charges; interrupted and excluded attempts have unknown usage and liability, and full cost, fees and invoice remain unknown. See the packet for all assumptions.

The [Nemotron packet](source/NVIDIA_NEMOTRON_3_5_SUPER_VL_120B_A12B_NVFP4.json) records 44/44 scored cases, strict quality 0/44 and goal achievement 5/44. The estimate is USD 1.26171867 (complete recorded token usage), not an invoice. This run used a separate HTTP provider adapter overlay on the linked public base; the link is not the exact executing tree.
