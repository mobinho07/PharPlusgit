"""Nettoie de manière idempotente les chaînes UTF-8 corrompues (mojibake CP850/CP437/latin1 et '??')."""
import os
import sys

SERVER_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if SERVER_DIR not in sys.path:
    sys.path.insert(0, SERVER_DIR)

from database import get_db_cursor  # noqa: E402

EXACT_FIXES = {
    "antipyr??tique": "antipyrétique",
    "Compl??ment": "Complément",
    "Ibuprof??ne": "Ibuprofène",
    "Dexam??thasone": "Dexaméthasone",
    "m??thyl??ne": "méthylène",
    "Caissi??re": "Caissière",
    "suite ?? hausse": "suite à hausse",
    "co??t": "coût",
}


def repair_text(val: str) -> str:
    if not isinstance(val, str) or not val:
        return val
    out = val
    # 1. Réparer UTF-8 lu comme CP850 / CP437 / latin1 (ex: "Montr├®al" -> "Montréal")
    for enc in ("cp437", "cp850", "latin1"):
        if any(ch in out for ch in ("├", "┬", "Ã", "â", "Ô")):
            try:
                candidate = out.encode(enc).decode("utf-8")
                if candidate != out:
                    out = candidate
                    break
            except (UnicodeEncodeError, UnicodeDecodeError):
                pass
    # 2. Réparer les '??' issus d'un ancien dump cp850
    for bad, good in EXACT_FIXES.items():
        if bad in out:
            out = out.replace(bad, good)
    return out


def run():
    targets = [
        ("produits", "id_produit", ["nom", "description", "category"]),
        ("fournisseurs", "id_fournisseur", ["nom", "contact"]),
        ("utilisateurs", "id_utilisateur", ["nom"]),
        ("historique_prix", "id_historique", ["motif"]),
    ]

    total_updates = 0
    with get_db_cursor() as (cursor, conn):
        for table, pk, cols in targets:
            col_sql = ", ".join([pk] + cols)
            cursor.execute(f"SELECT {col_sql} FROM {table}")
            rows = cursor.fetchall()
            for row in rows:
                changes = {}
                for col in cols:
                    old_val = row.get(col)
                    if isinstance(old_val, str):
                        new_val = repair_text(old_val)
                        if new_val != old_val:
                            changes[col] = new_val
                if changes:
                    set_clause = ", ".join(f"{c} = %s" for c in changes)
                    params = list(changes.values()) + [row[pk]]
                    cursor.execute(f"UPDATE {table} SET {set_clause} WHERE {pk} = %s", params)
                    total_updates += 1
        conn.commit()
    print(f"[OK] Encodage UTF-8 nettoyé : {total_updates} ligne(s) mise(s) à jour.")


if __name__ == "__main__":
    run()
