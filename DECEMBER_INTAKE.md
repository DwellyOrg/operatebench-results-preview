# Incremental December API results

Each admitted model has one aggregate packet under `source/`, one independently
reviewed SHA-256 pin in `DECEMBER_DIGESTS`, and an explicit file and actual
provider, endpoint and requested reasoning tuple in `DECEMBER_FILES` and
`DECEMBER_ROUTES` in `tools/build.py`. Only accepted packets are admitted; there
are no placeholder leaderboard rows. Additional accepted December models use
this same intake, independently of other models' readiness.

The closed schema reuses the site's one-observation aggregate format: schema
version 1, exact model and route, `currency: USD`,
model-specific `pricing_basis`, `case_set: same-44-cases`,
`date`, sanitized `cost_assumptions`, and one `observation-1` with assigned,
scored, excluded, aborted, goal_completed, reliable, estimated_cost_low_usd,
estimated_cost_high_usd and incomplete_usage. All count fields are integers;
assigned is 44, scored plus excluded plus aborted is 44, and strict passes
are a subset of goal passes among scored cases. Costs are canonical nonnegative
decimal strings; incomplete usage must be disclosed, never extrapolated.
The Anthropic packets retain `official_current_tariff_estimate`. For models in
`DECEMBER_CAPTURED_PRICING`, use the exact mapped basis. These estimates cover
only scored cases, exclude separate retry and technical costs, and are not invoices.

These packets use `source_variant: owner-held-execution-evidence` instead of a
`source_revision`. Executing code, replay receipts, case records and accounting
evidence remain owner-held, not downloadable from this site. No public exact
executing-source identity or independent human validation is claimed. The
packet date is the aggregate preparation date, not an execution timestamp.
The decoder checks structure and pinned bytes, not the truth or publication
suitability of the approved aggregate or its prose.

The accepted Opus 5.6 and Sonnet 5.6 packets each cover all 44 matched cases.
Their Messages API reasoning setting is adaptive thinking with low effort
requested (`adaptive-low`), not thinking disabled. Costs use complete reported
token usage at captured standard published Anthropic tariffs: USD 34.683624
and USD 20.002606. These are estimated full-observation amounts, not per-case
prices or invoices; additional fees and invoice totals are unknown. Existing
half-up cent rounding displays $34.68 and $20.00. Historical grades, packet
bytes, aggregation and cost conventions are unchanged.

## Add another accepted model

1. Establish matched coverage, unchanged grading, exact route and requested
   settings, zero-provider replay, all-attempt usage accounting and publication
   approval outside the public tree. Never pass private records to the builder.
2. Prepare only the model-level closed packet above. Keep private paths, source
   identities, run IDs, tapes, authority records and credentials out of every
   public file, including tests and commit messages.
3. Add that accepted model's file, route tuple and independently reviewed exact
   packet byte hash to the three explicit `DECEMBER_*` maps. A `None` pin with
   no file omits a model; unpinned present files, missing pinned files, duplicate
   keys, non-regular files, unknown fields and byte drift fail closed.
4. Extend focused accepted-value tests. Run:

   ```sh
   PYTHONPATH=.:tests python -m unittest discover -s tests -v
   python tools/build.py
   python tools/build.py --check
   git diff --check
   ```

5. Inspect visible rows, order, exact rates, cost notes, download links and
   `MODEL_AVERAGES.json`; compare all historical rows and legacy downloads with
   the reviewed base. Review the complete public diff for privacy.

No framework or deployment change is needed. The parent owns independent
verification and all remote writes. The existing `.github/workflows/pages.yml`
requires successful tests and generated-output checks; its GitHub Pages
publication occurs only on `main`, outside pull requests, with
`PAGES_PUBLICATION_APPROVED=true` and the `github-pages` environment. Production
hosting must separately serve the reviewed `site/` artifact; a successful Pages
job alone is not proof that the custom domain updated. After authorized
publication, verify the normal public page, aggregate and both downloadable
packet bytes.
