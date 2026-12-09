"""
Résolution stricte du contexte Pharmacie (inspirée de KelasiPlus/backend/core/school_context.py) :
- Un Admin ou Vendeur est strictement verrouillé sur son `pharmacy_id` authentifié.
- Aucun header client ne permet d'usurper une autre pharmacie.
- Seul le SuperAdmin peut sélectionner explicitement une pharmacie active (`X-Pharmacy-Id` ou `?pharmacy_id=`).
"""
from flask import g, request
from core.database_router import DatabaseRouter


def load_pharmacy_by_id(pharmacy_id: int) -> dict | None:
    conn = DatabaseRouter.get_master_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id_pharmacy, code, nom, ville, adresse, telephone, email,
                       database_name, is_legacy, status, provisioning_status, deleted_at
                FROM pharmacies
                WHERE id_pharmacy = %s
                LIMIT 1
                """,
                (int(pharmacy_id),),
            )
            return cur.fetchone()
    finally:
        conn.close()


def load_legacy_pharmacy() -> dict | None:
    conn = DatabaseRouter.get_master_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id_pharmacy, code, nom, ville, adresse, telephone, email,
                       database_name, is_legacy, status, provisioning_status, deleted_at
                FROM pharmacies
                WHERE is_legacy = 1 OR code = 'LEGACY'
                ORDER BY is_legacy DESC, id_pharmacy ASC
                LIMIT 1
                """
            )
            return cur.fetchone()
    finally:
        conn.close()


def resolve_pharmacy_for_user(user: dict) -> tuple[dict | None, str | None]:
    """
    Retourne `(pharmacy_dict, error_message)`.
    Pour SuperAdmin, `pharmacy_dict` peut être la pharmacie ciblée par `X-Pharmacy-Id` (ou LEGACY par défaut sur les routes métier).
    Pour Admin / Vendeur, le `pharmacy_id` authentifié fait strictement foi.
    """
    role = user.get("role")
    requested_raw = request.headers.get("X-Pharmacy-Id") or request.args.get("pharmacy_id")

    if role == "SuperAdmin":
        if requested_raw:
            try:
                pid = int(requested_raw)
            except (TypeError, ValueError):
                return None, "Identifiant de pharmacie invalide."
            ph = load_pharmacy_by_id(pid)
            if not ph or ph.get("deleted_at") is not None:
                return None, "Pharmacie demandée introuvable ou archivée."
            return ph, None
        return load_legacy_pharmacy(), None

    # Admin / Vendeur : isolation stricte
    user_pid = user.get("pharmacy_id")
    if not user_pid:
        return None, "Aucune pharmacie associée à ce compte."

    if requested_raw:
        try:
            if int(requested_raw) != int(user_pid):
                return None, "Accès refusé : impossible d'accéder à une autre pharmacie."
        except (TypeError, ValueError):
            return None, "Identifiant de pharmacie invalide."

    ph = load_pharmacy_by_id(int(user_pid))
    if not ph or ph.get("deleted_at") is not None or ph.get("status") == "ARCHIVED":
        return None, "Cette pharmacie est archivée. Contactez le SuperAdmin."
    if ph.get("status") == "SUSPENDED":
        return None, "Cette pharmacie est temporairement suspendue. Contactez le SuperAdmin."
    return ph, None


def get_current_pharmacy() -> dict | None:
    return getattr(g, "pharmacy", None)
