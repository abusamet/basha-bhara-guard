# Contributing

Thanks for helping improve basha-bhara-guard.

1. Fork the repository and create a feature branch.
2. Keep the tool offline and dependency-free (Python standard library only).
3. Add or update tests in `tests/` for every behaviour change.
4. Run `python -m pytest tests -q` and the example in the README before opening a PR.
5. Never commit real tenant names, phone numbers, addresses, or payment records —
   sample data must be obviously fictional.
6. Thresholds (advance cap, increase interval, notice/refund days) stay
   user-configurable; do not hard-code a legal conclusion.
