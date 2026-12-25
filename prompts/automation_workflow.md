# Automation Workflow — Monthly Rent Reconciliation

A repeatable, human-approved loop around basha-bhara-guard.

## Monthly (by the due day + 1)
1. Export/update the tenancy sheet with this month's `current_month_paid`,
   `paid_on`, and `receipt_given` per unit.
2. Run: `python -m basha_bhara_guard units.csv --lang bn`
3. For `RECEIPT_MISSING`, send the receipt (landlord) or the draft request
   (tenant) after human approval.
4. For `RENT_PARTIAL` / `RENT_UNPAID`, review the balance, then approve or
   edit the draft before sending. Never auto-send.
5. Archive the JSON report: `--format json > reports/YYYY-MM.json`.

## On a rent increase
1. Record `previous_rent`, `previous_increase_date`, `last_increase_date`.
2. Run with your policy, e.g. `--min-increase-months 24 --max-increase-pct 10`.
3. Resolve any `INCREASE_TOO_SOON` / `INCREASE_OVER_PCT` flag in writing
   before the new rent takes effect.

## On move-out
1. Record `notice_date`, `move_out_date`, itemised `damage_deduction` with
   `deduction_note`, `unpaid_bills_at_moveout`, and `advance_refunded`.
2. Run weekly until no `ADVANCE_REFUND_DUE` / `ADVANCE_REFUND_OVERDUE`
   flags remain; keep the settlement arithmetic with the final receipt.

## Guardrails
- `--strict` in CI/scheduler so a flagged ledger fails loudly, not silently.
- Sample/fictional data only in shared files; real sheets stay private.
- Thresholds are policy inputs, not legal conclusions.
