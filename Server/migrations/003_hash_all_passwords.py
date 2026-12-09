"""Migre de manière idempotente tous les mots de passe en clair de `utilisateurs` vers un hash Werkzeug."""
import os
import sys
from werkzeug.security import generate_password_hash

SERVER_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if SERVER_DIR not in sys.path:
    sys.path.insert(0, SERVER_DIR)

from database import get_db_cursor  # noqa: E402


def is_werkzeug_hash(stored: str) -> bool:
    if not isinstance(stored, str) or ":" not in stored:
        return False
    scheme = stored.split(":", 1)[0]
    return scheme in ("pbkdf2", "scrypt")


def run():
    migrated = 0
    with get_db_cursor() as (cursor, conn):
        cursor.execute("SELECT id_utilisateur, username, mot_de_passe FROM utilisateurs")
        rows = cursor.fetchall()
        for row in rows:
            raw = row.get("mot_de_passe") or ""
            if raw and not is_werkzeug_hash(raw):
                hashed = generate_password_hash(raw)
                cursor.execute(
                    "UPDATE utilisateurs SET mot_de_passe = %s WHERE id_utilisateur = %s",
                    (hashed, row["id_utilisateur"]),
                )
                migrated += 1
                print(f"[OK] Mot de passe hashé pour '{row['username']}' (ID={row['id_utilisateur']})")
        conn.commit()
    print(f"[DONE] Migration mots de passe terminée : {migrated} compte(s) migré(s).")


if __name__ == "__main__":
    run()
