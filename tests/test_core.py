# SPDX-License-Identifier: MIT
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from basha_bhara_guard.core import (  # noqa: E402
    Policy, audit, audit_row, draft_message, mask_phone, parse_date, parse_money, read_csv,
)

AS_OF = date(2026, 12, 25)
ROOT = Path(__file__).resolve().parents[1]


def row(**kw):
    base = {"unit_id": "A-1", "tenant": "Fictional", "phone": "01700000001",
            "monthly_rent": "20000", "service_charge": "2000", "utilities_due": "0",
            "advance_paid": "20000", "agreement_start": "2024-01-01",
            "current_month_paid": "22000", "receipt_given": "yes",
            "paid_on": "2026-12-05", "due_day": "10"}
    base.update(kw)
    return base


def test_clean_unit_ok():
    r = audit_row(row(), AS_OF, Policy())
    assert r.flags == [] and r.verdict == "OK"


def test_advance_over_cap():
    r = audit_row(row(advance_paid="60000"), AS_OF, Policy())
    assert "ADVANCE_OVER_CAP" in r.flags and r.advance_excess == 40000


def test_advance_cap_configurable():
    r = audit_row(row(advance_paid="60000"), AS_OF, Policy(advance_cap_months=3))
    assert "ADVANCE_OVER_CAP" not in r.flags


def test_receipt_missing():
    r = audit_row(row(receipt_given="no"), AS_OF, Policy())
    assert "RECEIPT_MISSING" in r.flags


def test_receipt_bangla_yes():
    r = audit_row(row(receipt_given="হ্যাঁ"), AS_OF, Policy())
    assert "RECEIPT_MISSING" not in r.flags


def test_partial_and_late():
    r = audit_row(row(current_month_paid="10000", paid_on="2026-12-15"), AS_OF, Policy())
    assert "RENT_PARTIAL" in r.flags and "RENT_LATE" in r.flags
    assert r.balance_this_month == 12000


def test_unpaid_after_due_day():
    r = audit_row(row(current_month_paid="0", paid_on=""), AS_OF, Policy())
    assert "RENT_UNPAID" in r.flags


def test_not_yet_due_early_month():
    r = audit_row(row(current_month_paid="0", paid_on=""), date(2026, 12, 5), Policy())
    assert "RENT_NOT_YET_DUE" in r.flags and "RENT_UNPAID" not in r.flags


def test_overpaid():
    r = audit_row(row(current_month_paid="25000"), AS_OF, Policy())
    assert "OVERPAID_THIS_MONTH" in r.flags


def test_increase_too_soon():
    r = audit_row(row(previous_rent="18000", previous_increase_date="2025-01-01",
                      last_increase_date="2026-07-01"), AS_OF, Policy())
    assert "INCREASE_TOO_SOON" in r.flags


def test_increase_after_two_years_ok():
    r = audit_row(row(previous_rent="18000", previous_increase_date="2024-01-01",
                      last_increase_date="2026-07-01"), AS_OF, Policy())
    assert "INCREASE_TOO_SOON" not in r.flags


def test_increase_pct_cap():
    r = audit_row(row(previous_rent="10000", previous_increase_date="2023-01-01",
                      last_increase_date="2026-07-01"),
                  AS_OF, Policy(max_increase_pct=10))
    assert "INCREASE_OVER_PCT" in r.flags


def test_notice_short():
    r = audit_row(row(notice_date="2026-10-20", move_out_date="2026-11-15",
                      current_month_paid="0", paid_on=""), AS_OF, Policy())
    assert "NOTICE_SHORT" in r.flags


def test_refund_overdue_and_unitemised():
    r = audit_row(row(advance_paid="50000", monthly_rent="25000",
                      notice_date="2026-09-01", move_out_date="2026-11-15",
                      damage_deduction="5000", deduction_note="",
                      unpaid_bills_at_moveout="1200", advance_refunded="0",
                      current_month_paid="0", paid_on=""), AS_OF, Policy())
    assert "ADVANCE_REFUND_OVERDUE" in r.flags
    assert "DEDUCTION_UNITEMISED" in r.flags
    assert r.refund_due == 43800


def test_refund_settled():
    r = audit_row(row(notice_date="2026-09-01", move_out_date="2026-11-15",
                      damage_deduction="0", unpaid_bills_at_moveout="0",
                      advance_refunded="20000", current_month_paid="0", paid_on=""),
                  AS_OF, Policy())
    assert r.refund_due == 0 and "ADVANCE_REFUND_OVERDUE" not in r.flags


def test_bangla_digits_and_money():
    assert parse_money("৳২০,০০০") == 20000
    assert parse_date("০৫/১২/২০২৬") == date(2026, 12, 5)


def test_mask_phone():
    assert mask_phone("01700000001") == "0170***01"
    assert mask_phone("") == ""


def test_audit_totals_and_drafts():
    report = audit([row(), row(unit_id="A-2", advance_paid="60000", receipt_given="no")],
                   AS_OF, Policy())
    assert report["units"] == 2 and report["flagged_units"] == 1
    assert report["totals"]["advance_excess_over_cap"] == 40000
    flagged = report["results"][1]
    assert "receipt" in draft_message(flagged, "en").lower() or "advance" in draft_message(flagged, "en").lower()
    assert draft_message(flagged, "bn")


def test_example_csv_and_cli_json():
    text = (ROOT / "examples" / "units.csv").read_text(encoding="utf-8")
    report = audit(read_csv(text), AS_OF, Policy())
    assert report["units"] == 4 and report["flagged_units"] == 3
    proc = subprocess.run(
        [sys.executable, "-m", "basha_bhara_guard", "examples/units.csv",
         "--as-of", "2026-12-25", "--format", "json"],
        cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["totals"]["advance_refund_due"] == 43800


def test_cli_strict_exit():
    proc = subprocess.run(
        [sys.executable, "-m", "basha_bhara_guard", "examples/units.csv",
         "--as-of", "2026-12-25", "--strict"],
        cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 1
    assert "ADVANCE_OVER_CAP" in proc.stdout
