"""One-time script to create an initial admin account in campusquery.db.

Usage:
    cd backend
    python create_admin.py

Safe:
    - Connects to the existing SQLite file; never recreates tables.
    - Uses the existing hash_password function (PBKDF2-HMAC-SHA256, 100k iter).
    - Password entered via getpass — never echoed, never printed.
    - Rolls back on any error; commits only on success.
"""

import getpass
import sys
from pathlib import Path

# Ensure the app package is importable when run from backend/
BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

from app.database import SessionLocal, engine  # noqa: E402
from app.models import Admin  # noqa: E402
from app.services.auth_service import hash_password  # noqa: E402


def main() -> None:
    username = input("Admin username: ").strip()
    if not username:
        print("Username must not be empty.")
        sys.exit(1)

    password = getpass.getpass("Admin password: ")
    if len(password) < 1:
        print("Password must not be empty.")
        sys.exit(1)

    confirm = getpass.getpass("Confirm password: ")
    if password != confirm:
        print("Passwords do not match. Aborted — no record created.")
        sys.exit(1)

    db = SessionLocal()
    try:
        existing = db.query(Admin).filter(Admin.username == username).first()
        if existing:
            print(f"Admin username '{username}' already exists. Aborted.")
            sys.exit(1)

        admin = Admin(
            username=username,
            hashed_password=hash_password(password),
            is_active=True,
        )
        db.add(admin)
        db.commit()
        db.refresh(admin)
        print(f"Admin account '{username}' (id={admin.id}) created successfully.")
    except Exception as exc:
        db.rollback()
        print(f"Failed to create admin: {exc}")
        sys.exit(1)
    finally:
        db.close()


if __name__ == "__main__":
    main()
