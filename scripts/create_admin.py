"""
Bootstrap script: grant admin-panel access to a Firebase Authentication user.

There's no self-service signup for the admin panel (by design -- see
app/models/admin.py), so the first admin has to be created out-of-band:

  1. Create the user in Firebase Console -> Authentication -> Users -> Add user
     (or via `firebase_admin.auth.create_user(email=..., password=...)`).
  2. Run this script with that user's email to add them to the `admins`
     Firestore allow-list.

Usage:
    python -m scripts.create_admin admin@example.com --name "Store Owner"

Requires the same .env / Firebase credentials as the main app.
"""

import argparse
import sys
from pathlib import Path

# Allow running as `python -m scripts.create_admin` from the project root.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from firebase_admin import auth as firebase_auth  # noqa: E402

from app.firebase.firebase_config import FirebaseNotConfiguredError, init_firebase  # noqa: E402
from app.services.admin_service import create_admin_record  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Grant admin-panel access to a Firebase Auth user.")
    parser.add_argument("email", help="Email of an EXISTING Firebase Authentication user")
    parser.add_argument("--name", default="", help="Display name shown in the admin sidebar")
    args = parser.parse_args()

    init_firebase()

    try:
        user = firebase_auth.get_user_by_email(args.email)
    except firebase_auth.UserNotFoundError:
        print(
            f"No Firebase Authentication user found for '{args.email}'.\n"
            "Create the user first: Firebase Console -> Authentication -> Users -> Add user\n"
            "(or via firebase_admin.auth.create_user(email=..., password=...))."
        )
        sys.exit(1)
    except FirebaseNotConfiguredError as exc:
        print(f"Firebase is not configured: {exc}")
        sys.exit(1)

    admin = create_admin_record(uid=user.uid, email=user.email, display_name=args.name)
    print(f"Granted admin access to {admin.email} (uid={admin.uid}).")
    print("They can now sign in at /admin/login with their Firebase Auth password.")


if __name__ == "__main__":
    main()
