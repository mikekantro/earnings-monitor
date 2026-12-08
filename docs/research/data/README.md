# Earnings Intelligence data files

Written by `scripts/build_dashboards.py` at every refresh and copied to
`s3://strat-portal-web/site/insights/earnings-intelligence/data/`. Format follows the portal
team's handoff (schema 1). Ratios are fractions; index levels, point changes and
percentage-point changes are plain numbers; unknown is `null`.

Where the files differ from, or add to, the handoff spec:

- **Season names are full** (`"Q3 2026"`), including `pmi.scorecard.seasons`.
- **pmi.json** `companies[]` also carries `industry`, `scores`, `prevScores`, `confidence`,
  `date`, `sp500`. `sectors`/`industries` rows carry `matched` (companies behind `chg`).
  `industryHistory` mirrors `history` per industry. `summary.composite` is the mean over
  companies scored in all three scorecard seasons (`scorecardCompanies`).
- **Composite** is computed from the six sub-indexes (whole number); the model's own figure
  is kept in the score files as `composite_model`.
- **ai.json**: this season's adopters are claims dated in-season. Q2 2026 comes from a
  snapshot frozen at the Q3 changeover (`ai_highlights_2026q2.json`). Seasons through
  Q2 2026 are measured over the companies the sweep read at the time (`reported`).
  `firstTime` means no claim on a Q1 or Q2 2026 call. `sectorsPrev` is the Q2 table.
- **employment.json**: cohorts are the Q1 and Q2 2026 sweeps (frozen); the outcome is the
  Q3 vs Q2 change. `sectorSplit` is the employment level of this season's AI claimants
  minus non-claimants, sectors with at least 10 in each group.
- **refunds.json**: cumulative, one record per company (most recent disclosure), Q2 and Q3
  calls. `companies[].use` is a key of `useLabels`. `pricingTest` is the
  retention-vs-pricing table.
- **buildout.json**: cumulative 2026 sweeps, one record per company; `thisSeason` marks
  records from a Q3 call.
- **readthrough.json**: `correlation.seasons` lists the seasons behind `r`.
