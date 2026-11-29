"""Give (or take away) the admin role for one account.

Run from the site/ folder, after `gcloud auth application-default login`:
    python -m scripts.make_admin someone@example.com
    python -m scripts.make_admin someone@example.com --revoke
The person must sign out and in again for the change to apply.
"""
import sys

from src.app.firebase_app import ensure_app


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[1].startswith("-"):
        print(__doc__)
        return 1
    email, revoke = argv[1].strip().lower(), "--revoke" in argv
    ensure_app()
    from firebase_admin import auth

    user = auth.get_user_by_email(email)
    role = "customer" if revoke else "admin"
    auth.set_custom_user_claims(user.uid, {"role": role})
    auth.revoke_refresh_tokens(user.uid)  # forces a fresh sign-in with the new role
    print(f"{email} is now: {role}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
