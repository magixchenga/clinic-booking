"""Mint a longer-lived demo token for an EXISTING account (so reviewers can skip login).

    SECRET_KEY='<same value as on Render>' python3 scripts/make_token.py patient 3 --days 14
    SECRET_KEY='<same value as on Render>' python3 scripts/make_token.py doctor 1 --days 14

Use a dedicated demo account with fake data. Tokens can't be revoked individually:
changing SECRET_KEY on Render invalidates every token at once.
"""
import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from app.security import make_token  # noqa: E402

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("role", choices=["patient", "doctor"])
ap.add_argument("id", type=int, help="the account's numeric id (from the user.id in a login response)")
ap.add_argument("--days", type=int, default=14, help="lifetime in days (1-30, default 14)")
args = ap.parse_args()
if not 1 <= args.days <= 30:
    sys.exit("--days must be between 1 and 30")
print(make_token(args.id, args.role, ttl=args.days * 86400))
