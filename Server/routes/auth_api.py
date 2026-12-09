# routes/auth_api.py
from flask import Blueprint, jsonify, request
from werkzeug.security import check_password_hash
from database import get_db_cursor
from security import (
    ADMIN_ROLES,
    extract_bearer_token,
    get_current_user,
    issue_token,
    revoke_token,
)

auth_api_bp = Blueprint("auth_api", __name__)


def verify_password(stored: str, provided: str) -> bool:
    """Vérifie strictement un mot de passe hashé (Werkzeug pbkdf2/scrypt). Aucun fallback en clair."""
    if not stored or provided is None:
        return False
    stored = str(stored)
    provided = str(provided)

    if ":" not in stored:
        return False
    scheme = stored.split(":", 1)[0]
    if scheme not in {"pbkdf2", "scrypt"}:
        return False

    return check_password_hash(stored, provided)


@auth_api_bp.route("/login", methods=["POST"])
def login():
    payload = request.get_json(silent=True) or {}
    username = (payload.get("username") or "").strip().lower()
    password = payload.get("password") or payload.get("mot_de_passe")

    if not username or not password:
        return jsonify({"success": False, "error": "username et password requis"}), 400

    with get_db_cursor() as (cursor, conn):
        cursor.execute("""
            SELECT id_utilisateur, nom, username, mot_de_passe, role, email
            FROM utilisateurs
            WHERE LOWER(username) = LOWER(%s)
              AND COALESCE(actif, 1) = 1
            LIMIT 1
        """, (username,))
        u = cursor.fetchone()

    if not u or not verify_password(u.get("mot_de_passe"), password):  # type: ignore
        return jsonify({"success": False, "error": "Identifiants invalides"}), 401

    user_info = {
        "id_utilisateur": int(u["id_utilisateur"]),
        "nom": u.get("nom"),
        "username": u.get("username"),
        "role": u.get("role"),
        "email": u.get("email"),
    }
    token = issue_token(user_info)

    return jsonify({
        "success": True,
        "token": token,
        "user": user_info,
    })


@auth_api_bp.route("/me", methods=["GET"])
def me():
    user = get_current_user()
    if not user:
        return jsonify({"success": False, "error": "Authentification requise."}), 401
    return jsonify({"success": True, "user": user})


@auth_api_bp.route("/logout", methods=["POST"])
def logout():
    token = extract_bearer_token()
    if token:
        revoke_token(token)
    return jsonify({"success": True, "message": "Déconnexion effectuée."})


@auth_api_bp.route("/verify-admin", methods=["POST"])
def verify_admin():
    """
    Vérifie les identifiants d'un administrateur côté serveur pour autoriser
    une action sensible en caisse POS (remise, suppression ou modification de quantité).
    Remplace l'ancien ADMIN_PIN codé en dur côté frontend.
    """
    payload = request.get_json(silent=True) or {}
    current = get_current_user() or {}
    username = (payload.get("username") or current.get("username") or "").strip().lower()
    password = payload.get("password") or ""

    if not username or not password:
        return jsonify({"success": False, "error": "Identifiant et mot de passe administrateur requis."}), 400

    with get_db_cursor() as (cursor, conn):
        cursor.execute("""
            SELECT id_utilisateur, nom, username, mot_de_passe, role
            FROM utilisateurs
            WHERE LOWER(username) = LOWER(%s)
              AND COALESCE(actif, 1) = 1
            LIMIT 1
        """, (username,))
        u = cursor.fetchone()

    if not u or u.get("role") not in ADMIN_ROLES or not verify_password(u.get("mot_de_passe"), password):  # type: ignore
        return jsonify({"success": False, "error": "Autorisation administrateur refusée."}), 403

    return jsonify({
        "success": True,
        "authorized_by": {
            "id_utilisateur": int(u["id_utilisateur"]),
            "username": u.get("username"),
            "nom": u.get("nom"),
            "role": u.get("role"),
        },
    })

