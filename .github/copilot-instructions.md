# Furry Convention Auction

- Use Python 3 and Django for the application.
- Keep auction rules configurable and use timezone-aware datetimes.
- Bid placement and winner selection must be transaction-safe.
- Protect bidder privacy and never expose bidder identities on public pages.
- Use Decimal for money and validate important invariants in models and database constraints.
- Add focused tests for every auction rule and permission boundary.
- Keep templates semantic, keyboard accessible, responsive, and easy to scan.
- Run `python3 manage.py check` and `python3 manage.py test` before finishing changes.
