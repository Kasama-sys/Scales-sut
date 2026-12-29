"""Change (or create) an admin account's password in app.db.

    python set_password.py <username> <new password>

In Docker:
    docker exec scale-web python set_password.py Beam "new long password"

ADMIN_PASSWORD in .env is only used the first time the account is created,
so changing .env does not change an existing password: use this script.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app import db  # noqa: E402


def main() -> None:
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(1)
    username, password = sys.argv[1], sys.argv[2]
    if len(password) < 10:
        print("Use at least 10 characters (the web will be reachable from the internet).")
        sys.exit(1)
    db.init_db()
    with db.get_conn() as c:
        cur = c.execute("UPDATE users SET password_hash = ? WHERE username = ?",
                        (db.hash_password(password), username))
        if cur.rowcount == 0:
            c.execute("INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'admin')",
                      (username, db.hash_password(password)))
            print(f"Created admin '{username}'.")
        else:
            print(f"Password of '{username}' changed.")


if __name__ == "__main__":
    main()
