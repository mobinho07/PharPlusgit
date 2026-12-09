"""
Sécurité centralisée PharmaPlus (inspirée de KelasiPlus/backend/security.py) :
- Jetons signés avec expiration (itsdangerous URLSafeTimedSerializer)
- Révocation de jetons à la déconnexion (logout)
- Vérification systématique en base (utilisateur actif + rôle à jour)
- Middleware RBAC deny-by-default sur toutes les routes /api/*
- Préparé pour le futur modèle multi-pharmacie SuperAdmin / Admin / Vendeur
"""
import secrets
from flask import current_app, g, jsonify, request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from database import get_db_cursor

ALL_ROLES = frozenset({"SuperAdmin", "Admin", "Vendeur"})
ADMIN_ROLES = frozenset({"SuperAdmin", "Admin"})

TOKEN_SALT = "pharmaplus-auth-v1"
_REVOKED_JTIS = set()

# Routes publiques API (aucun jeton requis)
PUBLIC_API_ROUTES = {
    ("GET", "/api/health"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/logout"),
}


def _policy_rules():
    """
    Règles RBAC centralisées par préfixe/chemin et méthode HTTP.
    Toute route /api/* non déclarée ici est refusée par défaut (403).
    """
    return [
        # --- Authentification & identité ---
        ("GET", "/api/auth/me", ALL_ROLES),
        ("POST", "/api/auth/verify-admin", ALL_ROLES),

        # --- Caisse POS (accessible Vendeur + Admin) ---
        ("GET", "/api/master/list", ALL_ROLES),
        ("POST", "/api/saleMvt/vente", ALL_ROLES),
        ("GET", "/api/lots/for-sale", ALL_ROLES),
        ("GET", "/api/products2/ping", ALL_ROLES),
        ("GET", "/api/products2/by-barcode/", ALL_ROLES),
        ("POST", "/api/logs", ALL_ROLES),

        # --- Annulations & retours (Admin uniquement) ---
        ("POST", "/api/saleMvt/annuler", ADMIN_ROLES),
        ("POST", "/api/saleMvt/retour", ADMIN_ROLES),

        # --- Tableaux de bord, Reporting, Prévisions, Réapprov (Admin) ---
        ("*", "/api/dashboard/", ADMIN_ROLES),
        ("*", "/api/forecast/", ADMIN_ROLES),
        ("*", "/api/reporting/", ADMIN_ROLES),
        ("*", "/api/reapprov/", ADMIN_ROLES),

        # --- Catalogue Produits, Lots, Prix, Stock, Fournisseurs (Admin) ---
        ("*", "/api/products2", ADMIN_ROLES),
        ("*", "/api/lots", ADMIN_ROLES),
        ("*", "/api/price2/", ADMIN_ROLES),
        ("*", "/api/stock2/", ADMIN_ROLES),
        ("*", "/api/fournisseurs", ADMIN_ROLES),

        # --- Gestion des utilisateurs (Admin) ---
        ("*", "/api/users/", ADMIN_ROLES),
        ("*", "/api/users2", ADMIN_ROLES),

        # --- Maintenance système (Admin) ---
        ("*", "/api/system/", ADMIN_ROLES),

        # --- Endpoints legacy (Admin uniquement) ---
        ("*", "/api/products/", ADMIN_ROLES),
        ("*", "/api/productmgt/", ADMIN_ROLES),
        ("*", "/api/sales/", ADMIN_ROLES),
        ("*", "/api/stock/", ADMIN_ROLES),
        ("*", "/api/modStock/", ADMIN_ROLES),
        ("*", "/api/qteStockLot/", ADMIN_ROLES),
        ("*", "/api/produitVendu/", ADMIN_ROLES),
        ("*", "/api/expire/", ADMIN_ROLES),
    ]


def _get_serializer() -> URLSafeTimedSerializer:
    secret = current_app.config.get("SECRET_KEY")
    if not secret:
        raise RuntimeError("SECRET_KEY non configurée.")
    return URLSafeTimedSerializer(secret, salt=TOKEN_SALT)


def issue_token(user: dict) -> str:
    serializer = _get_serializer()
    payload = {
        "uid": int(user["id_utilisateur"]),
        "username": user.get("username"),
        "role": user.get("role"),
        "jti": secrets.token_hex(12),
    }
    return serializer.dumps(payload)


def extract_bearer_token() -> str | None:
    auth = request.headers.get("Authorization") or ""
    if auth.lower().startswith("bearer "):
        tok = auth[7:].strip()
        if tok:
            return tok
    return None


def decode_token(token: str) -> dict | None:
    if not token:
        return None
    ttl = int(current_app.config.get("TOKEN_TTL_SECONDS", 43200))
    try:
        data = _get_serializer().loads(token, max_age=ttl)
    except (SignatureExpired, BadSignature):
        return None
    if not isinstance(data, dict) or data.get("jti") in _REVOKED_JTIS:
        return None
    return data


def revoke_token(token: str) -> None:
    data = decode_token(token)
    if data and data.get("jti"):
        _REVOKED_JTIS.add(data["jti"])


def load_active_user(user_id: int) -> dict | None:
    with get_db_cursor() as (cursor, conn):
        cursor.execute(
            """
            SELECT id_utilisateur, nom, username, role, email, actif
            FROM utilisateurs
            WHERE id_utilisateur = %s
              AND COALESCE(actif, 1) = 1
            LIMIT 1
            """,
            (user_id,),
        )
        return cursor.fetchone()


def get_current_user() -> dict | None:
    return getattr(g, "current_user", None)


def current_user_id() -> int | None:
    u = get_current_user()
    return int(u["id_utilisateur"]) if u and u.get("id_utilisateur") is not None else None


def _match_allowed_roles(method: str, path: str):
    for rule_method, rule_path, roles in _policy_rules():
        if rule_method != "*" and rule_method != method:
            continue
        if rule_path.endswith("/"):
            if path.startswith(rule_path):
                return roles
        else:
            if path == rule_path or path.startswith(rule_path + "/"):
                return roles
    return None


def enforce_api_security():
    """Middleware before_request appliqué uniquement aux routes /api/*."""
    path = request.path
    if not path.startswith("/api/"):
        return None

    # Préflight CORS
    if request.method == "OPTIONS":
        return None

    # Routes publiques explicites
    if (request.method, path) in PUBLIC_API_ROUTES:
        return None

    # Vérification du jeton Bearer
    token = extract_bearer_token()
    data = decode_token(token) if token else None
    if not data or not data.get("uid"):
        return jsonify({"success": False, "error": "Authentification requise."}), 401

    user = load_active_user(int(data["uid"]))
    if not user:
        return jsonify({"success": False, "error": "Session invalide ou compte désactivé."}), 401

    g.current_user = {
        "id_utilisateur": int(user["id_utilisateur"]),
        "nom": user.get("nom"),
        "username": user.get("username"),
        "role": user.get("role"),
        "email": user.get("email"),
    }
    g.auth_token = token

    # Contrôle RBAC deny-by-default
    allowed_roles = _match_allowed_roles(request.method, path)
    if allowed_roles is None:
        return jsonify({"success": False, "error": "Accès refusé (route non autorisée par la politique RBAC)."}), 403

    if g.current_user["role"] not in allowed_roles:
        return jsonify({"success": False, "error": "Permissions insuffisantes pour cette action."}), 403

    return None
