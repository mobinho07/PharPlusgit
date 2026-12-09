"""Applique de façon idempotente les migrations métier MySQL sur la base pharmaplus."""
import os
import sys

SERVER_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if SERVER_DIR not in sys.path:
    sys.path.insert(0, SERVER_DIR)

from database import get_db_cursor  # noqa: E402


def _column_exists(cursor, table: str, column: str) -> bool:
    cursor.execute(
        """
        SELECT COUNT(*) AS n
        FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = %s
          AND COLUMN_NAME = %s
        """,
        (table, column),
    )
    return int(cursor.fetchone()["n"]) > 0


def _index_exists(cursor, table: str, index_name: str) -> bool:
    cursor.execute(
        """
        SELECT COUNT(*) AS n
        FROM information_schema.STATISTICS
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = %s
          AND INDEX_NAME = %s
        """,
        (table, index_name),
    )
    return int(cursor.fetchone()["n"]) > 0


def apply_all():
    sql_path = os.path.join(os.path.dirname(__file__), "001_fix_business_views_and_schema.sql")
    with open(sql_path, "r", encoding="utf-8") as f:
        raw_sql = f.read()

    # Nettoyer les commentaires SQL ligne par ligne et séparer par ';'
    lines = [ln for ln in raw_sql.splitlines() if not ln.strip().startswith("--")]
    statements = [s.strip() for s in "\n".join(lines).split(";") if s.strip()]

    with get_db_cursor() as (cursor, conn):
        # 1. Colonnes de réapprovisionnement sur produits (si absentes d'un ancien dump)
        reapprov_cols = [
            ("stock_minimum", "INT DEFAULT 10"),
            ("stock_maximum", "INT DEFAULT 200"),
            ("delai_livraison_jours", "INT DEFAULT 7"),
            ("stock_securite_jours", "INT DEFAULT 14"),
        ]
        for col, definition in reapprov_cols:
            if not _column_exists(cursor, "produits", col):
                cursor.execute(f"ALTER TABLE produits ADD COLUMN {col} {definition}")
                print(f"[OK] Colonne ajoutée : produits.{col}")

        # 2. Contrainte UNIQUE sur utilisateurs.username (si absente et sans doublon)
        if not _index_exists(cursor, "utilisateurs", "uq_utilisateurs_username"):
            cursor.execute(
                """
                SELECT LOWER(username) AS u, COUNT(*) AS n
                FROM utilisateurs
                GROUP BY LOWER(username)
                HAVING n > 1
                """
            )
            dups = cursor.fetchall()
            if dups:
                print(f"[WARN] Doublons username détectés ({dups}) — index UNIQUE non ajouté.")
            else:
                cursor.execute("ALTER TABLE utilisateurs ADD UNIQUE KEY uq_utilisateurs_username (username)")
                print("[OK] Index UNIQUE ajouté : utilisateurs.username")

        # 3. Exécution des instructions SQL de la migration 001
        for stmt in statements:
            cursor.execute(stmt)

        conn.commit()
        print(f"[OK] Migration 001 appliquée avec succès ({len(statements)} instructions).")


if __name__ == "__main__":
    apply_all()
