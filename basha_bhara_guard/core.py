# SPDX-License-Identifier: MIT
"""Offline Bangladesh tenancy (basha bhara) ledger audit.

Audits a landlord/tenant CSV sheet for the disputes that actually recur:
advance taken above a configurable cap, rent paid without a receipt,
late/partial/unpaid rent, rent increases inside a configurable minimum
interval, short notice, and move-out advance refunds that are due,
overdue, or deducted without an itemised note.

This is bookkeeping, not legal advice. Every threshold (advance cap,
increase interval, notice days, refund days) is supplied by the user;
defaults are starting points to check against the agreement and local
rules, never a statement of what the law requires in a given case.
"""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Dict, List, Optional

BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
TRUTHY = {"yes", "y", "true", "1", "হ্যাঁ", "ha", "hmm"}
FALSY = {"no", "n", "false", "0", "না", "na", ""}


def parse_money(value: object) -> float:
    if value is None:
        return 0.0
    text = str(value).translate(BANGLA_DIGITS).strip()
    text = re.sub(r"(?i)\b(tk|bdt|taka)\b|৳|,", "", text).strip()
    if not text:
        return 0.0
    try:
        return float(text)
    except ValueError:
        return 0.0


def parse_date(value: object) -> Optional[date]:
    if value is None:
        return None
    text = str(value).translate(BANGLA_DIGITS).strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def parse_bool(value: object) -> Optional[bool]:
    text = str(value or "").strip().lower()
    if text in TRUTHY:
        return True
    if text in FALSY:
        return False
    return None


def mask_phone(value: object) -> str:
    digits = re.sub(r"\D", "", str(value or "").translate(BANGLA_DIGITS))
    if len(digits) < 7:
        return "***" if digits else ""
    return digits[:4] + "***" + digits[-2:]


def months_between(start: date, end: date) -> float:
    return (end.year - start.year) * 12 + (end.month - start.month) + (end.day - start.day) / 30.44


@dataclass
class Policy:
    advance_cap_months: float = 1.0
    min_increase_months: float = 24.0
    notice_days: int = 60
    refund_days: int = 30
    max_increase_pct: Optional[float] = None


@dataclass
class UnitResult:
    unit_id: str
    tenant: str
    phone_masked: str
    monthly_rent: float
    total_due_this_month: float
    paid_this_month: float
    balance_this_month: float
    advance_paid: float
    advance_excess: float
    refund_due: float
    flags: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)

    @property
    def verdict(self) -> str:
        return "OK" if not self.flags else self.flags[0]


def audit_row(row: Dict[str, str], as_of: date, policy: Policy) -> UnitResult:
    get = lambda k: row.get(k, "")  # noqa: E731
    rent = parse_money(get("monthly_rent"))
    service = parse_money(get("service_charge"))
    utilities = parse_money(get("utilities_due"))
    paid = parse_money(get("current_month_paid"))
    advance = parse_money(get("advance_paid"))
    total_due = rent + service + utilities
    balance = round(total_due - paid, 2)
    due_day_raw = parse_money(get("due_day"))
    due_day = int(due_day_raw) if 1 <= due_day_raw <= 31 else 10
    paid_on = parse_date(get("paid_on"))
    receipt = parse_bool(get("receipt_given"))
    agreement_start = parse_date(get("agreement_start"))
    last_increase = parse_date(get("last_increase_date"))
    prev_increase = parse_date(get("previous_increase_date")) or agreement_start
    previous_rent = parse_money(get("previous_rent"))
    notice = parse_date(get("notice_date"))
    move_out = parse_date(get("move_out_date"))
    damage = parse_money(get("damage_deduction"))
    unpaid_bills = parse_money(get("unpaid_bills_at_moveout"))
    refunded = parse_money(get("advance_refunded"))
    deduction_note = str(get("deduction_note") or "").strip()

    flags: List[str] = []
    notes: List[str] = []

    cap_amount = policy.advance_cap_months * rent if rent else 0.0
    advance_excess = round(max(0.0, advance - cap_amount), 2) if rent else 0.0
    if rent and advance_excess > 0:
        flags.append("ADVANCE_OVER_CAP")
        notes.append(
            f"advance Tk {advance:,.0f} is Tk {advance_excess:,.0f} above the "
            f"{policy.advance_cap_months:g}-month cap (Tk {cap_amount:,.0f})"
        )

    moved_out = bool(move_out and move_out <= as_of)
    if moved_out:
        total_due = 0.0
        balance = round(total_due - paid, 2)
    if not moved_out:
        if paid <= 0 and total_due > 0:
            flags.append("RENT_UNPAID" if as_of.day > due_day else "RENT_NOT_YET_DUE")
            notes.append(f"Tk {total_due:,.0f} due by day {due_day}, nothing recorded as paid")
        elif 0 < paid < total_due:
            flags.append("RENT_PARTIAL")
            notes.append(f"paid Tk {paid:,.0f} of Tk {total_due:,.0f}; balance Tk {balance:,.0f}")
        if paid > 0 and paid_on and paid_on.day > due_day and paid_on.month == as_of.month:
            flags.append("RENT_LATE")
            notes.append(f"paid on day {paid_on.day}, due day {due_day}")
        if paid > total_due > 0:
            flags.append("OVERPAID_THIS_MONTH")
            notes.append(f"paid Tk {paid:,.0f} against Tk {total_due:,.0f} due")

    if paid > 0 and receipt is False:
        flags.append("RECEIPT_MISSING")
        notes.append("rent recorded as paid but no receipt given")

    if last_increase and prev_increase and previous_rent and rent > previous_rent:
        gap = months_between(prev_increase, last_increase)
        if gap < policy.min_increase_months:
            flags.append("INCREASE_TOO_SOON")
            notes.append(
                f"rent rose Tk {previous_rent:,.0f} -> Tk {rent:,.0f} only "
                f"{gap:.1f} months after the previous point "
                f"(policy minimum {policy.min_increase_months:g})"
            )
        if policy.max_increase_pct is not None:
            pct = (rent - previous_rent) / previous_rent * 100
            if pct > policy.max_increase_pct:
                flags.append("INCREASE_OVER_PCT")
                notes.append(f"increase is {pct:.1f}%, above the {policy.max_increase_pct:g}% policy cap")

    if notice and move_out:
        given = (move_out - notice).days
        if given < policy.notice_days:
            flags.append("NOTICE_SHORT")
            notes.append(f"notice was {given} days, policy expects {policy.notice_days}")

    refund_due = 0.0
    if moved_out:
        refundable = max(0.0, advance - damage - unpaid_bills)
        refund_due = round(max(0.0, refundable - refunded), 2)
        if damage > 0 and not deduction_note:
            flags.append("DEDUCTION_UNITEMISED")
            notes.append(f"Tk {damage:,.0f} damage deducted with no itemised note")
        if refund_due > 0:
            overdue = (as_of - move_out).days > policy.refund_days
            flags.append("ADVANCE_REFUND_OVERDUE" if overdue else "ADVANCE_REFUND_DUE")
            notes.append(
                f"refundable Tk {refundable:,.0f} (advance Tk {advance:,.0f} - damage "
                f"Tk {damage:,.0f} - unpaid bills Tk {unpaid_bills:,.0f}), "
                f"refunded Tk {refunded:,.0f}, still due Tk {refund_due:,.0f}"
            )
        elif advance > 0 and refunded == 0 and refundable == 0:
            notes.append("advance fully absorbed by recorded deductions")

    return UnitResult(
        unit_id=str(get("unit_id") or "").strip() or "(no id)",
        tenant=str(get("tenant") or "").strip(),
        phone_masked=mask_phone(get("phone")),
        monthly_rent=rent,
        total_due_this_month=round(total_due, 2),
        paid_this_month=paid,
        balance_this_month=balance,
        advance_paid=advance,
        advance_excess=advance_excess,
        refund_due=refund_due,
        flags=flags,
        notes=notes,
    )


def audit(rows: List[Dict[str, str]], as_of: date, policy: Policy) -> Dict[str, object]:
    results = [audit_row(r, as_of, policy) for r in rows if any(str(v).strip() for v in r.values())]
    flag_counts: Dict[str, int] = {}
    for r in results:
        for f in r.flags:
            flag_counts[f] = flag_counts.get(f, 0) + 1
    return {
        "as_of": as_of.isoformat(),
        "units": len(results),
        "flagged_units": sum(1 for r in results if r.flags),
        "flag_counts": dict(sorted(flag_counts.items())),
        "totals": {
            "due_this_month": round(sum(r.total_due_this_month for r in results), 2),
            "paid_this_month": round(sum(r.paid_this_month for r in results), 2),
            "balance_this_month": round(sum(max(0.0, r.balance_this_month) for r in results), 2),
            "advance_held": round(sum(r.advance_paid for r in results), 2),
            "advance_excess_over_cap": round(sum(r.advance_excess for r in results), 2),
            "advance_refund_due": round(sum(r.refund_due for r in results), 2),
        },
        "results": results,
    }


def read_csv(text: str) -> List[Dict[str, str]]:
    reader = csv.DictReader(io.StringIO(text))
    rows = []
    for raw in reader:
        rows.append({(k or "").strip().lower(): (v or "").strip() for k, v in raw.items() if k})
    return rows


def draft_message(result: UnitResult, lang: str = "en") -> str:
    """A polite, factual draft for the first flag. Never sends anything."""
    flag = result.verdict
    if lang == "bn":
        templates = {
            "RECEIPT_MISSING": "আসসালামু আলাইকুম, এই মাসের ভাড়া পরিশোধের রসিদটি পেলে উপকৃত হতাম। অনুগ্রহ করে রসিদটি পাঠাবেন। ধন্যবাদ।",
            "ADVANCE_REFUND_DUE": "আসসালামু আলাইকুম, বাসা ছাড়ার পর অগ্রিম টাকার হিসাবটি জানতে চাই। কর্তনের বিবরণসহ ফেরতযোগ্য পরিমাণটি জানাবেন। ধন্যবাদ।",
            "ADVANCE_REFUND_OVERDUE": "আসসালামু আলাইকুম, বাসা ছাড়ার পর অগ্রিম টাকার ফেরত এখনো বাকি আছে। কর্তনের বিবরণসহ হিসাবটি পাঠালে উপকৃত হতাম। ধন্যবাদ।",
            "RENT_UNPAID": "আসসালামু আলাইকুম, এই মাসের ভাড়া এখনো বাকি আছে। কবে পরিশোধ করা হবে জানালে ভালো হয়। ধন্যবাদ।",
            "RENT_PARTIAL": "আসসালামু আলাইকুম, এই মাসের ভাড়ার একটি অংশ বাকি আছে। বাকি পরিমাণটি কবে দেওয়া হবে জানাবেন। ধন্যবাদ।",
            "ADVANCE_OVER_CAP": "আসসালামু আলাইকুম, অগ্রিম টাকার পরিমাণ ও তা ফেরত/সমন্বয়ের শর্তটি লিখিতভাবে জানালে উপকৃত হতাম। ধন্যবাদ।",
        }
        return templates.get(flag, "আসসালামু আলাইকুম, ভাড়ার হিসাবটি একবার মিলিয়ে নিতে চাই। ধন্যবাদ।")
    templates = {
        "RECEIPT_MISSING": "Hello, I have paid this month's rent and would appreciate the signed receipt for my records. Thank you.",
        "ADVANCE_REFUND_DUE": "Hello, please share the advance settlement for the unit I vacated, with each deduction itemised, and the refundable balance. Thank you.",
        "ADVANCE_REFUND_OVERDUE": "Hello, the advance refund for the unit I vacated is still outstanding. Please share the itemised settlement and refund date. Thank you.",
        "RENT_UNPAID": "Hello, this month's rent is still outstanding. Please let me know when it will be paid. Thank you.",
        "RENT_PARTIAL": "Hello, part of this month's rent is still outstanding. Please let me know when the balance will be paid. Thank you.",
        "ADVANCE_OVER_CAP": "Hello, please confirm in writing the advance amount held and how it will be refunded or adjusted. Thank you.",
    }
    return templates.get(flag, "Hello, I would like to reconcile the rent ledger for this unit. Thank you.")


def render_text(report: Dict[str, object], lang: str = "en") -> str:
    lines = [
        f"Basha Bhara Guard — tenancy ledger audit as of {report['as_of']}",
        f"Units: {report['units']}  Flagged: {report['flagged_units']}",
        "",
    ]
    totals = report["totals"]  # type: ignore[assignment]
    lines.append(
        "Due this month Tk {due_this_month:,.0f} | Paid Tk {paid_this_month:,.0f} | "
        "Balance Tk {balance_this_month:,.0f}".format(**totals)  # type: ignore[arg-type]
    )
    lines.append(
        "Advance held Tk {advance_held:,.0f} | Over cap Tk {advance_excess_over_cap:,.0f} | "
        "Refund due Tk {advance_refund_due:,.0f}".format(**totals)  # type: ignore[arg-type]
    )
    lines.append("")
    for r in report["results"]:  # type: ignore[union-attr]
        head = f"[{r.verdict}] {r.unit_id}"
        if r.tenant:
            head += f" — {r.tenant}"
        if r.phone_masked:
            head += f" ({r.phone_masked})"
        lines.append(head)
        if r.flags:
            lines.append("  flags: " + ", ".join(r.flags))
        for note in r.notes:
            lines.append("  - " + note)
        if r.flags:
            lines.append("  draft: " + draft_message(r, lang))
    lines.append("")
    lines.append("Bookkeeping aid only — not legal advice. Check thresholds against the agreement and local rules.")
    return "\n".join(lines)


def render_csv(report: Dict[str, object]) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["unit_id", "tenant", "phone_masked", "verdict", "flags",
                     "monthly_rent", "due_this_month", "paid_this_month",
                     "balance_this_month", "advance_paid", "advance_excess", "refund_due"])
    for r in report["results"]:  # type: ignore[union-attr]
        writer.writerow([r.unit_id, r.tenant, r.phone_masked, r.verdict, ";".join(r.flags),
                         r.monthly_rent, r.total_due_this_month, r.paid_this_month,
                         r.balance_this_month, r.advance_paid, r.advance_excess, r.refund_due])
    return out.getvalue()
