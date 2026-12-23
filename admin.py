"""Local operator command. No HTTP client can grant itself admin."""
import os
import sqlite3
import sys

if __name__=="__main__":
    if len(sys.argv)!=2:
        raise SystemExit("Usage: python admin.py registered-email")
    with sqlite3.connect(os.getenv("DB_PATH","live.db")) as db:
        result = db.execute("UPDATE users SET role='admin' WHERE email=?",(sys.argv[1].lower(),))
        if not result.rowcount:
            raise SystemExit("Register your own account first.")
        db.execute("DELETE FROM sessions WHERE uid IN (SELECT id FROM users WHERE email=?)",(sys.argv[1].lower(),))
        print("Promoted. Sign in again.")
