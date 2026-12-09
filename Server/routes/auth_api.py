"""Routes d'authentification multi-pharmacie : login (auto-provisioning), me, logout, change-password, verify-admin."""
from flask import Blueprint, g, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash
from database import get_master_cursor
from core.master_schema import write_audit
from core.pharmacy_context import load_pharmacy_by_id
from core.pharmacy_provisioning import PharmacyProvisioningError, PharmacyProvisioningService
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


def _format_pharmacy_public(ph: dict | None) -> dict | None:
    if not ph:
        return None
    return {
        "id_pharmacy": int(ph["id_pharmacy"]),
        "code": ph.get("code"),
        "nom": ph.get("nom"),
        "ville": ph.get("ville"),
        "status": ph.get("status"),
        "provisioning_status": ph.get("provisioning_status"),
        "is_legacy": bool(ph.get("is_legacy")),
    }


@auth_api_bp.route("/login", methods=["POST"])
def login():
    payload = request.get_json(silent=True) or {}
    username = (payload.get("username") or "").strip().lower()
    password = payload.get("password") or payload.get("mot_de_passe")

    if not username or not password:
        return jsonify({"success": False, "error": "username et password requis"}), 400

    with get_master_cursor() as (cursor, conn):
        cursor.execute(
            """
            SELECT id_user, pharmacy_id, legacy_user_id, nom, username, email,
                   mot_de_passe, role, actif, must_change_password
            FROM master_users
            WHERE LOWER(username) = LOWER(%s)
              AND COALESCE(actif, 1) = 1
            LIMIT 1
            """,
            (username,),
        )
        u = cursor.fetchone()

    if not u or not verify_password(u.get("mot_de_passe"), password):  # type: ignore
        return jsonify({"success": False, "error": "Identifiants invalides"}), 401

    pharmacy = None
    if u.get("role") != "SuperAdmin":
        pid = u.get("pharmacy_id")
        if not pid:
            return jsonify({"success": False, "error": "Aucune pharmacie associée à ce compte."}), 403
        pharmacy = load_pharmacy_by_id(int(pid))
        if not pharmacy or pharmacy.get("deleted_at") is not None or pharmacy.get("status") == "ARCHIVED":
            return jsonify({"success": False, "error": "Cette pharmacie est archivée. Contactez le SuperAdmin."}), 403
        if pharmacy.get("status") == "SUSPENDED":
            return jsonify({"success": False, "error": "Cette pharmacie est suspendue. Contactez le SuperAdmin."}), 403

        # Cycle de vie inspiré de KelasiPlus : auto-provisionnement à la 1ère connexion de l'Admin
        if pharmacy.get("provisioning_status") == "PENDING":
            if u.get("role") == "Admin":
                try:
                    pharmacy = PharmacyProvisioningService.provision(int(pid), actor=u, mark_ready=False)
                except PharmacyProvisioningError as exc:
                    return jsonify({"success": False, "error": str(exc)}), 500
                # Recharger `legacy_user_id` après synchronisation
                with get_master_cursor() as (c2, _):
                    c2.execute("SELECT legacy_user_id FROM master_users WHERE id_user=%s", (u["id_user"],))
                    r2 = c2.fetchone()
                    if r2:
                        u["legacy_user_id"] = r2["legacy_user_id"]
            else:
                return jsonify({
                    "success": False,
                    "error": "La pharmacie n'a pas encore été initialisée par son administrateur.",
                }), 403
        elif pharmacy.get("provisioning_status") not in ("CONFIGURING", "READY"):
            return jsonify({
                "success": False,
                "error": f"Base pharmacie indisponible (statut : {pharmacy.get('provisioning_status')}).",
            }), 503

    user_info = {
        "id_user": int(u["id_user"]),
        "id_utilisateur": int(u["legacy_user_id"] or u["id_user"]),
        "pharmacy_id": int(u["pharmacy_id"]) if u.get("pharmacy_id") else None,
        "nom": u.get("nom"),
        "username": u.get("username"),
        "role": u.get("role"),
        "email": u.get("email"),
        "must_change_password": bool(u.get("must_change_password")),
    }
    token = issue_token(user_info)
    write_audit(user_info, "USER_LOGIN", f"Connexion réussie ({user_info['role']})", user_info["pharmacy_id"])

    return jsonify({
        "success": True,
        "token": token,
        "user": user_info,
        "pharmacy": _format_pharmacy_public(pharmacy),
    })


@auth_api_bp.route("/me", methods=["GET"])
def me():
    user = get_current_user()
    if not user:
        return jsonify({"success": False, "error": "Authentification requise."}), 401
    ph = getattr(g, "pharmacy", None)
    return jsonify({
        "success": True,
        "user": user,
        "pharmacy": _format_pharmacy_public(ph),
    })


@auth_api_bp.route("/logout", methods=["POST"])
def logout():
    token = extract_bearer_token()
    if token:
        revoke_token(token)
    return jsonify({"success": True, "message": "Déconnexion effectuée."})


@auth_api_bp.route("/change-password", methods=["POST"])
def change_password():
    """Permet de changer son propre mot de passe (et lève `must_change_password`, passant CONFIGURING -> READY)."""
    user = get_current_user()
    if not user:
        return jsonify({"success": False, "error": "Authentification requise."}), 401

    payload = request.get_json(silent=True) or {}
    current_pwd = payload.get("current_password") or ""
    new_pwd = (payload.get("new_password") or "").strip()

    if not current_pwd or not new_pwd:
        return jsonify({"success": False, "error": "Mot de passe actuel et nouveau mot de passe requis."}), 400
    if len(new_pwd) < 8:
        return jsonify({"success": False, "error": "Le nouveau mot de passe doit contenir au moins 8 caractères."}), 400
    if new_pwd == current_pwd:
        return jsonify({"success": False, "error": "Le nouveau mot de passe doit être différent de l'actuel."}), 400

    with get_master_cursor() as (cursor, conn):
        cursor.execute(
            """
            SELECT id_user, pharmacy_id, nom, username, email, mot_de_passe, role, actif
            FROM master_users
            WHERE id_user = %s
            LIMIT 1
            """,
            (user["id_user"],),
        )
        row = cursor.fetchone()
        if not row or not verify_password(row.get("mot_de_passe"), current_pwd):
            return jsonify({"success": False, "error": "Mot de passe actuel incorrect."}), 400

        new_hash = generate_password_hash(new_pwd)
        cursor.execute(
            """
            UPDATE master_users
            SET mot_de_passe = %s, must_change_password = 0
            WHERE id_user = %s
            """,
            (new_hash, user["id_user"]),
        )

        # Si Admin d'une pharmacie en CONFIGURING -> passe à READY après changement du MDP initial
        ph = getattr(g, "pharmacy", None)
        if ph and user["role"] == "Admin" and ph.get("provisioning_status") == "CONFIGURING":
            cursor.execute(
                "UPDATE pharmacies SET provisioning_status = 'READY' WHERE id_pharmacy = %s",
                (ph["id_pharmacy"],),
            )
            ph["provisioning_status"] = "READY"

        conn.commit()

    # Synchroniser le hash dans la table locale `utilisateurs` de la pharmacie si applicable
    ph = getattr(g, "pharmacy", None)
    if ph and ph.get("database_name") and ph.get("provisioning_status") in ("CONFIGURING", "READY"):
        updated_user = dict(row)
        updated_user["mot_de_passe"] = new_hash
        PharmacyProvisioningService.sync_user_to_pharmacy_db(ph["database_name"], updated_user)

    write_audit(user, "PASSWORD_CHANGED", "Changement de mot de passe effectué", user.get("pharmacy_id"))
    return jsonify({
        "success": True,
        "message": "Mot de passe mis à jour avec succès.",
        "pharmacy": _format_pharmacy_public(ph),
    })


@auth_api_bp.route("/verify-admin", methods=["POST"])
def verify_admin():
    """Vérifie côté serveur qu'un Admin (de la même pharmacie) ou SuperAdmin autorise une action POS sensible."""
    payload = request.get_json(silent=True) or {}
    current = get_current_user() or {}
    username = (payload.get("username") or current.get("username") or "").strip().lower()
    password = payload.get("password") or ""

    if not username or not password:
        return jsonify({"success": False, "error": "Identifiant et mot de passe administrateur requis."}), 400

    with get_master_cursor() as (cursor, conn):
        cursor.execute(
            """
            SELECT id_user, pharmacy_id, nom, username, mot_de_passe, role
            FROM master_users
            WHERE LOWER(username) = LOWER(%s)
              AND COALESCE(actif, 1) = 1
            LIMIT 1
            """,
            (username,),
        )
        u = cursor.fetchone()

    if not u or u.get("role") not in ADMIN_ROLES or not verify_password(u.get("mot_de_passe"), password):  # type: ignore
        return jsonify({"success": False, "error": "Autorisation administrateur refusée."}), 403

    # Isolation multi-pharmacie : un Admin d'une autre pharmacie ne peut pas autoriser ici
    cur_ph = getattr(g, "pharmacy", None)
    if u.get("role") == "Admin" and cur_ph and u.get("pharmacy_id") != cur_ph.get("id_pharmacy"):
        return jsonify({"success": False, "error": "Cet administrateur n'appartient pas à cette pharmacie."}), 403

    return jsonify({
        "success": True,
        "authorized_by": {
            "id_user": int(u["id_user"]),
            "username": u.get("username"),
            "nom": u.get("nom"),
            "role": u.get("role"),
        },
    })
