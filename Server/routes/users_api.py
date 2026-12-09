from flask import Blueprint, request, jsonify
from werkzeug.security import generate_password_hash
from database import get_db_cursor
from security import current_user_id

users_api_bp = Blueprint("users_api", __name__)

# Modèle de rôles actuel (prêt pour extension SuperAdmin / Admin / Vendeur)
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
    q = (request.args.get("q") or "").strip()
    role = (request.args.get("role") or "").strip()
    actif = request.args.get("actif")  # "1" / "0" / None

    sql = """
        SELECT id_utilisateur, nom, username, role, actif, date_creation, date_modification
        FROM utilisateurs
        WHERE 1=1
    """
    params = []

    if q:
        sql += " AND (nom LIKE %s OR username LIKE %s)"
        like = f"%{q}%"
        params += [like, like]

    if role:
        norm_role = _normalize_role(role) or role
        sql += " AND role = %s"
        params.append(norm_role)

    if actif in ("0", "1"):
        sql += " AND actif = %s"
        params.append(int(actif))

    sql += " ORDER BY id_utilisateur DESC"

    with get_db_cursor() as (cursor, conn):
        try:
            cursor.execute(sql, params)
            rows = cursor.fetchall()
        except Exception as e:
            return jsonify({"success": False, "error": f"Erreur SQL: {str(e)}"}), 500
    return jsonify({"success": True, "data": rows})

@users_api_bp.route("/create", methods=["POST"]) 
def create_user():
    payload = request.get_json(silent=True) or {}
    nom = (payload.get("nom") or "").strip()
    username = (payload.get("username") or "").strip().lower()
    role = _normalize_role(payload.get("role") or "Vendeur")
    password = (payload.get("password") or "").strip()

    if not nom or not username or not password:
        return jsonify({"success": False, "error": "nom, username et password requis"}), 400

    if role not in ALLOWED_ROLES:
        return jsonify({"success": False, "error": f"role invalide (attendus: {', '.join(ALLOWED_ROLES)})"}), 400

    pwd_hash = generate_password_hash(password)

    try:
        with get_db_cursor() as (cursor, conn):
            cursor.execute("SELECT id_utilisateur FROM utilisateurs WHERE LOWER(username)=LOWER(%s) LIMIT 1", (username,))
            if cursor.fetchone():
                return jsonify({"success": False, "error": "Ce nom d'utilisateur existe déjà"}), 409

            cursor.execute("""
                INSERT INTO utilisateurs(nom, username, mot_de_passe, role, actif)
                VALUES(%s,%s,%s,%s,1)
            """, (nom, username, pwd_hash, role))
            conn.commit()
            new_id = cursor.lastrowid
        return jsonify({"success": True, "id_utilisateur": new_id})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 400

@users_api_bp.route("/update/<int:user_id>", methods=["PUT"]) 
def update_user(user_id):
    payload = request.get_json(silent=True) or {}
    nom = (payload.get("nom") or "").strip()
    role = (payload.get("role") or "").strip()
    actif = payload.get("actif")

    fields = []
    params = []

    if nom:
        fields.append("nom=%s")
        params.append(nom)

    if role:
        norm_role = _normalize_role(role)
        if norm_role not in ALLOWED_ROLES:
            return jsonify({"success": False, "error": f"role invalide (attendus: {', '.join(ALLOWED_ROLES)})"}), 400
        fields.append("role=%s")
        params.append(norm_role)

    if actif in (0, 1, True, False, "0", "1"):
        actif_val = int(str(actif) == "1" or actif is True)
        if actif_val == 0 and current_user_id() == user_id:
            return jsonify({"success": False, "error": "Impossible de désactiver votre propre compte."}), 400
        fields.append("actif=%s")
        params.append(actif_val)

    if not fields:
        return jsonify({"success": False, "error": "Aucune modification"}), 400

    params.append(user_id)

    with get_db_cursor() as (cursor, conn):
        cursor.execute(f"""
            UPDATE utilisateurs SET {", ".join(fields)}
            WHERE id_utilisateur=%s
        """, params)
        conn.commit()

    return jsonify({"success": True})

@users_api_bp.route("/reset_password/<int:user_id>", methods=["POST"]) 
def reset_password(user_id):
    payload = request.get_json(silent=True) or {}
    new_password = (payload.get("new_password") or "").strip()

    if not new_password:
        return jsonify({"success": False, "error": "new_password requis"}), 400

    pwd_hash = generate_password_hash(new_password)

    with get_db_cursor() as (cursor, conn):
        cursor.execute("""
            UPDATE utilisateurs SET mot_de_passe=%s
            WHERE id_utilisateur=%s
        """, (pwd_hash, user_id))
        conn.commit()

    return jsonify({"success": True})
