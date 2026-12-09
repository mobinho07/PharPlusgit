"""Console API SuperAdmin multi-pharmacie (inspirée de KelasiPlus)."""
import re
from flask import Blueprint, jsonify, request
from werkzeug.security import generate_password_hash
from config import Config
from database import get_master_cursor
from core.master_schema import write_audit
from core.pharmacy_provisioning import PharmacyProvisioningError, PharmacyProvisioningService
from security import get_current_user

superadmin_bp = Blueprint("superadmin", __name__)

CODE_RE = re.compile(r"^[A-Za-z0-9_]{2,28}$")


@superadmin_bp.route("/overview", methods=["GET"])
def overview():
    with get_master_cursor() as (cursor, conn):
        cursor.execute("""
            SELECT
                COUNT(*) AS total_pharmacies,
                SUM(CASE WHEN deleted_at IS NULL AND status='ACTIVE' AND provisioning_status='READY' THEN 1 ELSE 0 END) AS ready_count,
                SUM(CASE WHEN deleted_at IS NULL AND status='ACTIVE' AND provisioning_status IN ('PENDING','PROVISIONING','CONFIGURING') THEN 1 ELSE 0 END) AS pending_count,
                SUM(CASE WHEN deleted_at IS NULL AND status='SUSPENDED' THEN 1 ELSE 0 END) AS suspended_count,
                SUM(CASE WHEN deleted_at IS NOT NULL OR status='ARCHIVED' THEN 1 ELSE 0 END) AS archived_count
            FROM pharmacies
        """)
        ph_stats = cursor.fetchone() or {}

        cursor.execute("""
            SELECT
                SUM(CASE WHEN role='Admin' AND actif=1 THEN 1 ELSE 0 END) AS active_admins,
                SUM(CASE WHEN role='Vendeur' AND actif=1 THEN 1 ELSE 0 END) AS active_vendeurs,
                COUNT(*) AS total_users
            FROM master_users
        """)
        u_stats = cursor.fetchone() or {}

    return jsonify({
        "success": True,
        "data": {
            "total_pharmacies": int(ph_stats.get("total_pharmacies") or 0),
            "ready_count": int(ph_stats.get("ready_count") or 0),
            "pending_count": int(ph_stats.get("pending_count") or 0),
            "suspended_count": int(ph_stats.get("suspended_count") or 0),
            "archived_count": int(ph_stats.get("archived_count") or 0),
            "active_admins": int(u_stats.get("active_admins") or 0),
            "active_vendeurs": int(u_stats.get("active_vendeurs") or 0),
            "total_users": int(u_stats.get("total_users") or 0),
        },
    })


@superadmin_bp.route("/pharmacies", methods=["GET"])
def list_pharmacies():
    include_archived = request.args.get("include_archived", "0") in ("1", "true", "yes")
    q = (request.args.get("q") or "").strip()

    sql = """
        SELECT
            p.id_pharmacy, p.code, p.nom, p.ville, p.adresse, p.telephone, p.email,
            p.database_name, p.is_legacy, p.status, p.provisioning_status,
            p.provisioning_error, p.provisioned_at, p.deleted_at, p.created_at,
            SUM(CASE WHEN u.role='Admin' THEN 1 ELSE 0 END) AS nb_admins,
            SUM(CASE WHEN u.role='Vendeur' THEN 1 ELSE 0 END) AS nb_vendeurs
        FROM pharmacies p
        LEFT JOIN master_users u ON u.pharmacy_id = p.id_pharmacy
        WHERE 1=1
    """
    params = []
    if not include_archived:
        sql += " AND p.deleted_at IS NULL AND p.status <> 'ARCHIVED'"
    if q:
        sql += " AND (p.nom LIKE %s OR p.code LIKE %s OR p.ville LIKE %s)"
        like = f"%{q}%"
        params.extend([like, like, like])

    sql += " GROUP BY p.id_pharmacy ORDER BY p.is_legacy DESC, p.id_pharmacy DESC"

    with get_master_cursor() as (cursor, conn):
        cursor.execute(sql, tuple(params))
        rows = cursor.fetchall()

    return jsonify({"success": True, "data": rows})


@superadmin_bp.route("/pharmacies", methods=["POST"])
def create_pharmacy():
    """Crée une nouvelle pharmacie et son premier compte Admin dans une transaction Master."""
    actor = get_current_user()
    data = request.get_json(silent=True) or {}

    code = (data.get("code") or "").strip().upper()
    nom = (data.get("nom") or "").strip()
    ville = (data.get("ville") or "").strip() or None
    adresse = (data.get("adresse") or "").strip() or None
    telephone = (data.get("telephone") or "").strip() or None
    email = (data.get("email") or "").strip() or None

    admin_nom = (data.get("admin_nom") or "").strip()
    admin_username = (data.get("admin_username") or "").strip().lower()
    admin_email = (data.get("admin_email") or "").strip() or None
    admin_password = (data.get("admin_password") or "").strip()
    provision_now = bool(data.get("provision_now", False))

    if not code or not CODE_RE.fullmatch(code):
        return jsonify({"success": False, "error": "Code pharmacie invalide (2 à 28 caractères alphanumériques ou _)."}), 400
    if code == "LEGACY":
        return jsonify({"success": False, "error": "Le code LEGACY est réservé."}), 400
    if not nom:
        return jsonify({"success": False, "error": "Le nom de la pharmacie est requis."}), 400
    if not admin_nom or not admin_username or not admin_password:
        return jsonify({"success": False, "error": "admin_nom, admin_username et admin_password sont requis."}), 400
    if len(admin_password) < 8:
        return jsonify({"success": False, "error": "Le mot de passe initial de l'Admin doit contenir au moins 8 caractères."}), 400

    db_name = f"{Config.MYSQL_PHARMACY_DB_PREFIX}{code.lower()}"
    if len(db_name) > 64:
        return jsonify({"success": False, "error": "Nom de base généré trop long (max 64 caractères)."}), 400

    try:
        with get_master_cursor() as (cursor, conn):
            cursor.execute("SELECT id_pharmacy FROM pharmacies WHERE UPPER(code)=%s OR database_name=%s LIMIT 1", (code, db_name))
            if cursor.fetchone():
                return jsonify({"success": False, "error": "Une pharmacie avec ce code existe déjà."}), 409

            cursor.execute("SELECT id_user FROM master_users WHERE LOWER(username)=LOWER(%s) LIMIT 1", (admin_username,))
            if cursor.fetchone():
                return jsonify({"success": False, "error": "Ce nom d'utilisateur Admin existe déjà."}), 409

            cursor.execute(
                """
                INSERT INTO pharmacies (
                    code, nom, ville, adresse, telephone, email,
                    database_name, is_legacy, status, provisioning_status
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, 0, 'ACTIVE', 'PENDING')
                """,
                (code, nom, ville, adresse, telephone, email, db_name),
            )
            pharmacy_id = int(cursor.lastrowid)

            cursor.execute(
                """
                INSERT INTO master_users (
                    pharmacy_id, nom, username, email, mot_de_passe,
                    role, actif, must_change_password
                )
                VALUES (%s, %s, %s, %s, %s, 'Admin', 1, 1)
                """,
                (pharmacy_id, admin_nom, admin_username, admin_email, generate_password_hash(admin_password)),
            )
            admin_user_id = int(cursor.lastrowid)
            conn.commit()
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500

    write_audit(
        actor,
        "PHARMACY_CREATED",
        f"Pharmacie {code} ({nom}) + Admin '{admin_username}' créés (db={db_name})",
        pharmacy_id,
    )

    provisioning_status = "PENDING"
    if provision_now:
        try:
            ph = PharmacyProvisioningService.provision(pharmacy_id, actor=actor, mark_ready=False)
            provisioning_status = ph.get("provisioning_status", "CONFIGURING")
        except PharmacyProvisioningError as exc:
            return jsonify({
                "success": False,
                "error": f"Pharmacie créée mais provisionnement échoué : {exc}",
                "id_pharmacy": pharmacy_id,
            }), 500

    return jsonify({
        "success": True,
        "message": "Pharmacie et compte Admin créés avec succès.",
        "data": {
            "id_pharmacy": pharmacy_id,
            "code": code,
            "nom": nom,
            "database_name": db_name,
            "provisioning_status": provisioning_status,
            "admin_user_id": admin_user_id,
            "admin_username": admin_username,
        },
    })


@superadmin_bp.route("/pharmacies/<int:pharmacy_id>", methods=["PUT"])
def update_pharmacy(pharmacy_id: int):
    actor = get_current_user()
    data = request.get_json(silent=True) or {}

    with get_master_cursor() as (cursor, conn):
        cursor.execute("SELECT id_pharmacy, code, is_legacy, status FROM pharmacies WHERE id_pharmacy=%s LIMIT 1", (pharmacy_id,))
        ph = cursor.fetchone()
        if not ph:
            return jsonify({"success": False, "error": "Pharmacie introuvable."}), 404

        new_status = (data.get("status") or "").strip().upper()
        if new_status:
            if new_status not in ("ACTIVE", "SUSPENDED"):
                return jsonify({"success": False, "error": "Statut invalide (ACTIVE ou SUSPENDED)."}), 400
            if ph["is_legacy"] and new_status == "SUSPENDED":
                return jsonify({"success": False, "error": "La pharmacie LEGACY ne peut pas être suspendue."}), 400

        fields, params, summary_parts = [], [], []
        for col in ("nom", "ville", "adresse", "telephone", "email"):
            if col in data:
                val = (data.get(col) or "").strip() or None
                fields.append(f"{col}=%s")
                params.append(val)
                summary_parts.append(f"{col}={val or 'vide'}")
        if new_status:
            fields.append("status=%s")
            params.append(new_status)
            summary_parts.append(f"status={new_status}")

        if not fields:
            return jsonify({"success": False, "error": "Aucune modification fournie."}), 400

        params.append(pharmacy_id)
        cursor.execute(f"UPDATE pharmacies SET {', '.join(fields)} WHERE id_pharmacy=%s", tuple(params))
        conn.commit()

    write_audit(actor, "PHARMACY_UPDATED", f"Mise à jour pharmacie {ph['code']} ({', '.join(summary_parts)})", pharmacy_id)
    return jsonify({"success": True, "message": "Pharmacie mise à jour."})


@superadmin_bp.route("/pharmacies/<int:pharmacy_id>/provision", methods=["POST"])
def provision_pharmacy(pharmacy_id: int):
    actor = get_current_user()
    with get_master_cursor() as (cursor, conn):
        cursor.execute("SELECT provisioning_status FROM pharmacies WHERE id_pharmacy=%s AND deleted_at IS NULL", (pharmacy_id,))
        ph = cursor.fetchone()
        if not ph:
            return jsonify({"success": False, "error": "Pharmacie introuvable ou archivée."}), 404
        if ph["provisioning_status"] == "PROVISIONING_FAILED":
            cursor.execute("UPDATE pharmacies SET provisioning_status='PENDING', provisioning_error=NULL WHERE id_pharmacy=%s", (pharmacy_id,))
            conn.commit()

    try:
        res = PharmacyProvisioningService.provision(pharmacy_id, actor=actor, mark_ready=False)
        return jsonify({"success": True, "data": res})
    except PharmacyProvisioningError as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@superadmin_bp.route("/pharmacies/<int:pharmacy_id>", methods=["DELETE"])
def archive_pharmacy(pharmacy_id: int):
    """Suppression logique : archive la pharmacie et désactive ses utilisateurs."""
    actor = get_current_user()
    with get_master_cursor() as (cursor, conn):
        cursor.execute("SELECT id_pharmacy, code, is_legacy FROM pharmacies WHERE id_pharmacy=%s LIMIT 1", (pharmacy_id,))
        ph = cursor.fetchone()
        if not ph:
            return jsonify({"success": False, "error": "Pharmacie introuvable."}), 404
        if ph["is_legacy"]:
            return jsonify({"success": False, "error": "La pharmacie LEGACY ne peut pas être archivée."}), 400

        cursor.execute("UPDATE pharmacies SET status='ARCHIVED', deleted_at=NOW() WHERE id_pharmacy=%s", (pharmacy_id,))
        cursor.execute("UPDATE master_users SET actif=0 WHERE pharmacy_id=%s", (pharmacy_id,))
        conn.commit()

    write_audit(actor, "PHARMACY_ARCHIVED", f"Pharmacie {ph['code']} archivée et comptes désactivés", pharmacy_id)
    return jsonify({"success": True, "message": "Pharmacie archivée."})


@superadmin_bp.route("/pharmacies/<int:pharmacy_id>/restore", methods=["POST"])
def restore_pharmacy(pharmacy_id: int):
    actor = get_current_user()
    with get_master_cursor() as (cursor, conn):
        cursor.execute("SELECT id_pharmacy, code FROM pharmacies WHERE id_pharmacy=%s LIMIT 1", (pharmacy_id,))
        ph = cursor.fetchone()
        if not ph:
            return jsonify({"success": False, "error": "Pharmacie introuvable."}), 404

        cursor.execute("UPDATE pharmacies SET status='ACTIVE', deleted_at=NULL WHERE id_pharmacy=%s", (pharmacy_id,))
        cursor.execute("UPDATE master_users SET actif=1 WHERE pharmacy_id=%s AND role='Admin'", (pharmacy_id,))
        conn.commit()

    write_audit(actor, "PHARMACY_RESTORED", f"Pharmacie {ph['code']} restaurée (Admins réactivés)", pharmacy_id)
    return jsonify({"success": True, "message": "Pharmacie restaurée."})


@superadmin_bp.route("/pharmacies/<int:pharmacy_id>/admins", methods=["GET"])
def list_pharmacy_users(pharmacy_id: int):
    with get_master_cursor() as (cursor, conn):
        cursor.execute(
            """
            SELECT id_user, pharmacy_id, nom, username, email, role, actif, must_change_password, created_at
            FROM master_users
            WHERE pharmacy_id = %s
            ORDER BY FIELD(role, 'Admin', 'Vendeur'), id_user DESC
            """,
            (pharmacy_id,),
        )
        rows = cursor.fetchall()
    return jsonify({"success": True, "data": rows})


@superadmin_bp.route("/pharmacies/<int:pharmacy_id>/admins", methods=["POST"])
def create_pharmacy_admin(pharmacy_id: int):
    actor = get_current_user()
    data = request.get_json(silent=True) or {}
    nom = (data.get("nom") or "").strip()
    username = (data.get("username") or "").strip().lower()
    email = (data.get("email") or "").strip() or None
    password = (data.get("password") or "").strip()

    if not nom or not username or not password:
        return jsonify({"success": False, "error": "nom, username et password requis."}), 400
    if len(password) < 8:
        return jsonify({"success": False, "error": "Mot de passe initial trop court (min 8 caractères)."}), 400

    with get_master_cursor() as (cursor, conn):
        cursor.execute("SELECT id_pharmacy, code, database_name, provisioning_status FROM pharmacies WHERE id_pharmacy=%s AND deleted_at IS NULL", (pharmacy_id,))
        ph = cursor.fetchone()
        if not ph:
            return jsonify({"success": False, "error": "Pharmacie introuvable ou archivée."}), 404

        cursor.execute("SELECT id_user FROM master_users WHERE LOWER(username)=LOWER(%s) LIMIT 1", (username,))
        if cursor.fetchone():
            return jsonify({"success": False, "error": "Ce nom d'utilisateur existe déjà."}), 409

        pwd_hash = generate_password_hash(password)
        cursor.execute(
            """
            INSERT INTO master_users (pharmacy_id, nom, username, email, mot_de_passe, role, actif, must_change_password)
            VALUES (%s, %s, %s, %s, %s, 'Admin', 1, 1)
            """,
            (pharmacy_id, nom, username, email, pwd_hash),
        )
        new_id = int(cursor.lastrowid)

        if ph["provisioning_status"] in ("CONFIGURING", "READY"):
            local_id = PharmacyProvisioningService.sync_user_to_pharmacy_db(
                ph["database_name"],
                {"nom": nom, "username": username, "email": email, "mot_de_passe": pwd_hash, "role": "Admin", "actif": 1},
            )
            cursor.execute("UPDATE master_users SET legacy_user_id=%s WHERE id_user=%s", (local_id, new_id))

        conn.commit()

    write_audit(actor, "ADMIN_CREATED", f"Compte Admin '{username}' créé pour {ph['code']}", pharmacy_id)
    return jsonify({"success": True, "id_user": new_id})


@superadmin_bp.route("/audit", methods=["GET"])
def list_audit():
    limit = max(1, min(int(request.args.get("limit") or 50), 200))
    with get_master_cursor() as (cursor, conn):
        cursor.execute(
            """
            SELECT a.id_audit, a.actor_username, a.actor_role, a.pharmacy_id,
                   p.code AS pharmacy_code, a.action, a.details,
                   DATE_FORMAT(a.created_at, '%%Y-%%m-%%d %%H:%%i:%%s') AS created_at
            FROM audit_logs a
            LEFT JOIN pharmacies p ON p.id_pharmacy = a.pharmacy_id
            ORDER BY a.id_audit DESC
            LIMIT %s
            """,
            (limit,),
        )
        rows = cursor.fetchall()
    return jsonify({"success": True, "data": rows})
