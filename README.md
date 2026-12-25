<p align="center"><img src="assets/banner.svg" alt="basha-bhara-guard banner" width="100%"></p>

# basha-bhara-guard

**Offline Bangladesh tenancy (basha bhara) ledger audit — advance over cap, missing rent receipts, late/partial rent, too-soon increases, short notice, and advance refunds still due, from one CSV.**

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![CI](https://github.com/abusamet/basha-bhara-guard/actions/workflows/ci.yml/badge.svg)](https://github.com/abusamet/basha-bhara-guard/actions/workflows/ci.yml)
[![Version](https://img.shields.io/badge/version-0.1.0-blue.svg)](CHANGELOG.md)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue.svg)](pyproject.toml)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)

## Why This Exists

Most house-rent disputes in Bangladesh come down to the same ledger questions:
how much advance was taken and when it comes back, whether a receipt was given
for rent already paid, whether the rent rose again too soon, how much notice
was given, and what exactly was deducted from the advance at move-out.
December 2026 tenant/landlord guides keep returning to those same points —
advance limits, compulsory receipts, increase intervals, and itemised
move-out settlements — yet the record usually lives in a notebook or a sheet
nobody reconciles.

basha-bhara-guard reconciles that sheet. You export one CSV row per unit, set
your own policy thresholds, and get flagged units with the taka arithmetic
spelled out plus polite English/Bangla draft messages you approve before
sending. It is bookkeeping, not legal advice: every threshold is your input,
to check against your agreement and local rules.

## Key Features

- **Advance-over-cap** — flags advance held above a configurable number of
  months of rent, with the exact excess in taka.
- **Receipt-missing** — rent recorded as paid with no receipt given.
- **Rent timing** — unpaid, not-yet-due, partial, late, and overpaid states
  against rent + service charge + utilities, with balances.
- **Increase guard** — flags a rent rise sooner than a configurable minimum
  interval after the previous point, plus an optional maximum-percent cap.
- **Notice check** — flags notice shorter than your expected days.
- **Move-out settlement** — refundable advance (advance − damage − unpaid
  bills), refund due/overdue, and deductions with no itemised note.
- **EN/BN drafts** — polite, factual message drafts per flag; nothing is
  ever auto-sent.
- **Privacy by default** — phone numbers masked in every output; fully
  offline; zero dependencies; Bangla digits accepted in amounts and dates.
- **Machine-readable** — text, JSON, and CSV output; `--strict` exit code
  for schedulers and CI.

## Architecture

<p align="center"><img src="assets/architecture.svg" alt="basha-bhara-guard architecture" width="100%"></p>

Flow: tenancy CSV + your policy thresholds → audit engine (flags + taka
arithmetic per unit) → text/JSON/CSV report with EN/BN drafts → a human
reviews and sends. No network, no database, no credentials.

## Quick Start

Requires Python 3.9+. No installation or dependencies needed:

```bash
git clone https://github.com/abusamet/basha-bhara-guard.git
cd basha-bhara-guard
python3 -m basha_bhara_guard examples/units.csv --as-of 2026-12-25
```

Verified output on the bundled fictional example:

```text
Basha Bhara Guard — tenancy ledger audit as of 2026-12-25
Units: 4  Flagged: 3

Due this month Tk 59,100 | Paid Tk 51,800 | Balance Tk 7,300
Advance held Tk 143,000 | Over cap Tk 65,000 | Refund due Tk 43,800

[ADVANCE_OVER_CAP] A-1 — Fictional Tenant One (0170***01)
  flags: ADVANCE_OVER_CAP, RECEIPT_MISSING, INCREASE_TOO_SOON
  - advance Tk 60,000 is Tk 40,000 above the 1-month cap (Tk 20,000)
  - rent recorded as paid but no receipt given
  - rent rose Tk 18,000 -> Tk 20,000 only 18.0 months after the previous point (policy minimum 24)
```

More options:

```bash
# Bangla drafts, your own thresholds
python3 -m basha_bhara_guard units.csv --lang bn \
  --advance-cap-months 1 --min-increase-months 24 --max-increase-pct 10 \
  --notice-days 60 --refund-days 30

# JSON for automation; exit 1 if anything is flagged
python3 -m basha_bhara_guard units.csv --format json --strict
```

### CSV columns

One row per unit. Only `unit_id` and `monthly_rent` are essential; empty
cells are treated as zero/unknown.

| Column | Meaning |
|---|---|
| `unit_id`, `tenant`, `phone` | Unit label, tenant name, phone (masked in reports) |
| `monthly_rent`, `service_charge`, `utilities_due` | This month's charges in taka |
| `advance_paid` | Advance/security held |
| `agreement_start` | Agreement start date (`YYYY-MM-DD` or `DD/MM/YYYY`) |
| `previous_rent`, `previous_increase_date`, `last_increase_date` | Rent-increase history |
| `current_month_paid`, `receipt_given`, `paid_on`, `due_day` | This month's payment |
| `notice_date`, `move_out_date` | Notice and vacating dates |
| `damage_deduction`, `deduction_note`, `unpaid_bills_at_moveout`, `advance_refunded` | Move-out settlement |

See [`examples/units.csv`](examples/units.csv) for a complete fictional sheet.

## Agentic Prompts & Automation

- [`prompts/system_agent.md`](prompts/system_agent.md) — a ready-to-use
  system prompt for an AI agent that runs the audit, quotes only report
  figures, keeps phones masked, and never gives legal advice or auto-sends.
- [`prompts/automation_workflow.md`](prompts/automation_workflow.md) — the
  monthly reconciliation, rent-increase, and move-out workflows with
  human approval at every send.

## Limitations

- Bookkeeping aid only — not legal advice, and not a statement of what any
  law or guideline requires in a specific case. Defaults (1-month advance
  cap, 24-month increase interval, 60-day notice, 30-day refund) are
  starting points; set them from your agreement and local rules.
- One row per unit with the current month's payment; it is not a full
  multi-month payment history or accounting system.
- It audits what the sheet says. Wrong or missing sheet data produces
  wrong or missing flags.

## Roadmap

- Multi-month payment-history rows with arrears aging.
- Receipt counterfoil export (printable EN/BN receipt text per payment).
- Agreement-clause checklist (advance refund terms, bill split, notice).
- Optional MCP wrapper so agents can call the audit as a tool.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Sample data must stay obviously
fictional — never commit real tenant records.

## License

MIT © 2026 Abu Samet Ibna Haque. See [LICENSE](LICENSE).
