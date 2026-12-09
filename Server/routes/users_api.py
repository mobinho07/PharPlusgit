"""Gestion des utilisateurs de la pharmacie courante (synchronisée Master <-> Base Pharmacie)."""
from flask import Blueprint, g, jsonify, request
from werkzeug.security import generate_password_hash
from database import get_master_cursor
from core.master_schema import write_audit
from core.pharmacy_provisioning import PharmacyProvisioningService
from security import get_current_user

users_api_bp = Blueprint("users_api", __name__)

ALLOWED_ROLES = ("Admin", "Vendeur")


def _normalize_role(raw_role: str):
    r = (raw_role or "").strip().lower()
    if r == "admin":
        return "Admin"
    if r in ("vendeur", "caissier"):
        return "Vendeur"
    return None


@users_api_bp.route("/list", methods=["GET"])
def list_users():
    ph = getattr(g, "pharmacy", None)
    if not ph:
        return jsonify({"success": False, "error": "Contexte pharmacie requis."}), 400

    q = (request.args.get("q") or "").strip()
    role = (request.args.get("role") or "").strip()
    actif = request.args.get("actif")

    sql = """
        SELECT id_user AS id_utilisateur, id_user, pharmacy_id, nom, username, email,
               role, actif, must_change_password, created_at AS date_creation, updated_at AS date_modification
        FROM master_users
        WHERE pharmacy_id = %s
    """
    params = [int(ph["id_pharmacy"])]

    if q:
        sql += " AND (nom LIKE %s OR username LIKE %s)"
        like = f"%{q}%"
        params.extend([like, like])

    if role:
        norm_role = _normalize_role(role) or role
        sql += " AND role = %s"
        params.append(norm_role)

    if actif in ("0", "1"):
        sql += " AND actif = %s"
        params.append(int(actif))

    sql += " ORDER BY id_user DESC"

    with get_master_cursor() as (cursor, conn):
        try:
            cursor.execute(sql, tuple(params))
            rows = cursor.fetchall()
        except Exception as e:
            return jsonify({"success": False, "error": f"Erreur SQL: {str(e)}"}), 500
    return jsonify({"success": True, "data": rows})


@users_api_bp.route("/create", methods=["POST"])
def create_user():
    actor = get_current_user() or {}
    ph = getattr(g, "pharmacy", None)
    if not ph:
        return jsonify({"success": False, "error": "Contexte pharmacie requis."}), 400

    payload = request.get_json(silent=True) or {}
    nom = (payload.get("nom") or "").strip()
    username = (payload.get("username") or "").strip().lower()
    role = _normalize_role(payload.get("role") or "Vendeur")
    password = (payload.get("password") or "").strip()
    email = (payload.get("email") or "").strip() or None

    if not nom or not username or not password:
        return jsonify({"success": False, "error": "nom, username et password requis"}), 400
    if len(password) < 8:
        return jsonify({"success": False, "error": "Le mot de passe initial doit contenir au moins 8 caractères."}), 400
    if role not in ALLOWED_ROLES:
        return jsonify({"success": False, "error": f"role invalide (attendus: {', '.join(ALLOWED_ROLES)})"}), 400

    # Règle structurante inspirée de KelasiPlus : seul SuperAdmin crée des Admins
    if role == "Admin" and actor.get("role") != "SuperAdmin":
        return jsonify({"success": False, "error": "Seul le SuperAdmin peut créer un compte Admin."}), 403

    pwd_hash = generate_password_hash(password)

    try:
        with get_master_cursor() as (cursor, conn):
            cursor.execute("SELECT id_user FROM master_users WHERE LOWER(username)=LOWER(%s) LIMIT 1", (username,))
            if cursor.fetchone():
                return jsonify({"success": False, "error": "Ce nom d'utilisateur existe déjà"}), 409

            cursor.execute(
                """
                INSERT INTO master_users (pharmacy_id, nom, username, email, mot_de_passe, role, actif, must_change_password)
                VALUES (%s, %s, %s, %s, %s, %s, 1, 1)
                """,
                (int(ph["id_pharmacy"]), nom, username, email, pwd_hash, role),
            )
            new_id = int(cursor.lastrowid)

            local_id = PharmacyProvisioningService.sync_user_to_pharmacy_db(
                ph["database_name"],
                {"nom": nom, "username": username, "email": email, "mot_de_passe": pwd_hash, "role": role, "actif": 1},
            )
            cursor.execute("UPDATE master_users SET legacy_user_id=%s WHERE id_user=%s", (local_id, new_id))
            conn.commit()

        write_audit(actor, "USER_CREATED", f"Compte {role} '{username}' créé", int(ph["id_pharmacy"]))
        return jsonify({"success": True, "id_utilisateur": new_id, "id_user": new_id})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 400


@users_api_bp.route("/update/<int:user_id>", methods=["PUT"])
def update_user(user_id):
    actor = get_current_user() or {}
    ph = getattr(g, "pharmacy", None)
    if not ph:
        return jsonify({"success": False, "error": "Contexte pharmacie requis."}), 400

    payload = request.get_json(silent=True) or {}
    nom = (payload.get("nom") or "").strip()
    role = (payload.get("role") or "").strip()
    actif = payload.get("actif")

    with get_master_cursor() as (cursor, conn):
        cursor.execute(
            """
            SELECT id_user, pharmacy_id, nom, username, email, mot_de_passe, role, actif
            FROM master_users
            WHERE id_user = %s AND pharmacy_id = %s
            LIMIT 1
            """,
            (user_id, int(ph["id_pharmacy"])),
        )
        target = cursor.fetchone()
        if not target:
            return jsonify({"success": False, "error": "Utilisateur introuvable dans cette pharmacie."}), 404

        if target["role"] == "Admin" and actor.get("role") != "SuperAdmin" and int(actor.get("id_user", 0)) != user_id:
            return jsonify({"success": False, "error": "Seul le SuperAdmin peut modifier un autre compte Admin."}), 403

        fields, params = [], []
        if nom:
            fields.append("nom=%s")
            params.append(nom)
            target["nom"] = nom

        if role:
            norm_role = _normalize_role(role)
            if norm_role not in ALLOWED_ROLES:
                return jsonify({"success": False, "error": f"role invalide (attendus: {', '.join(ALLOWED_ROLES)})"}), 400
            if norm_role == "Admin" and actor.get("role") != "SuperAdmin":
                return jsonify({"success": False, "error": "Seul le SuperAdmin peut attribuer le rôle Admin."}), 403
            fields.append("role=%s")
            params.append(norm_role)
            target["role"] = norm_role

        if actif in (0, 1, True, False, "0", "1"):
            actif_val = int(str(actif) == "1" or actif is True)
            if actif_val == 0 and int(actor.get("id_user", 0)) == user_id:
                return jsonify({"success": False, "error": "Impossible de désactiver votre propre compte."}), 400
            fields.append("actif=%s")
            params.append(actif_val)
            target["actif"] = actif_val

        if not fields:
            return jsonify({"success": False, "error": "Aucune modification"}), 400

        params.append(user_id)
        cursor.execute(f"UPDATE master_users SET {', '.join(fields)} WHERE id_user=%s", tuple(params))
        PharmacyProvisioningService.sync_user_to_pharmacy_db(ph["database_name"], target)
        conn.commit()

    write_audit(actor, "USER_UPDATED", f"Compte '{target['username']}' modifié", int(ph["id_pharmacy"]))
    return jsonify({"success": True})


@users_api_bp.route("/reset_password/<int:user_id>", methods=["POST"])
def reset_password(user_id):
    actor = get_current_user() or {}
    ph = getattr(g, "pharmacy", None)
    if not ph:
        return jsonify({"success": False, "error": "Contexte pharmacie requis."}), 400

    payload = request.get_json(silent=True) or {}
    new_password = (payload.get("new_password") or "").strip()
    if not new_password or len(new_password) < 8:
        return jsonify({"success": False, "error": "new_password requis (minimum 8 caractères)."}), 400

    pwd_hash = generate_password_hash(new_password)

    with get_master_cursor() as (cursor, conn):
        cursor.execute(
            """
            SELECT id_user, pharmacy_id, nom, username, email, role, actif
            FROM master_users
            WHERE id_user = %s AND pharmacy_id = %s
            LIMIT 1
            """,
            (user_id, int(ph["id_pharmacy"])),
        )
        target = cursor.fetchone()
        if not target:
            return jsonify({"success": False, "error": "Utilisateur introuvable dans cette pharmacie."}), 404
        if target["role"] == "Admin" and actor.get("role") != "SuperAdmin" and int(actor.get("id_user", 0)) != user_id:
            return jsonify({"success": False, "error": "Seul le SuperAdmin peut réinitialiser un autre Admin."}), 403

        cursor.execute(
            "UPDATE master_users SET mot_de_passe=%s, must_change_password=1 WHERE id_user=%s",
            (pwd_hash, user_id),
        )
        target["mot_de_passe"] = pwd_hash
        PharmacyProvisioningService.sync_user_to_pharmacy_db(ph["database_name"], target)
        conn.commit()

    write_audit(actor, "USER_PASSWORD_RESET", f"MDP réinitialisé pour '{target['username']}' (changement forcé)", int(ph["id_pharmacy"]))
    return jsonify({"success": True})
