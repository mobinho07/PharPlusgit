"""
Sécurité centralisée PharmaPlus Multi-Pharmacie (inspirée de KelasiPlus/backend/security.py) :
- Authentification par jetons signés Bearer contre `pharmaplus_master.master_users`
- Isolation stricte multi-pharmacie (`resolve_pharmacy_for_user`)
- Changement obligatoire de mot de passe (`must_change_password = 1`) avant accès métier
- RBAC centralisé `deny-by-default` pour les 3 rôles : `SuperAdmin` / `Admin` / `Vendeur`
"""
import secrets
from flask import current_app, g, jsonify, request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from database import get_master_cursor
from core.pharmacy_context import resolve_pharmacy_for_user
from core.pharmacy_provisioning import PharmacyProvisioningService

ALL_ROLES = frozenset({"SuperAdmin", "Admin", "Vendeur"})
ADMIN_ROLES = frozenset({"SuperAdmin", "Admin"})
SUPERADMIN_ROLES = frozenset({"SuperAdmin"})

TOKEN_SALT = "pharmaplus-auth-v1"
_REVOKED_JTIS = set()

# Routes publiques API (aucun jeton requis)
PUBLIC_API_ROUTES = {
    ("GET", "/api/health"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/logout"),
}

# Routes autorisées même si `must_change_password = 1`
PASSWORD_CHANGE_ALLOWED_ROUTES = {
    ("GET", "/api/auth/me"),
    ("POST", "/api/auth/change-password"),
    ("POST", "/api/auth/logout"),
}


def _policy_rules():
    """
    Règles RBAC centralisées par méthode et préfixe/chemin.
    Toute route /api/* non déclarée ici est refusée par défaut (403).
    """
    return [
        # --- Console SuperAdmin (exclusivement SuperAdmin) ---
        ("*", "/api/superadmin/", SUPERADMIN_ROLES),

        # --- Authentification & identité ---
        ("GET", "/api/auth/me", ALL_ROLES),
        ("POST", "/api/auth/change-password", ALL_ROLES),
        ("POST", "/api/auth/verify-admin", ALL_ROLES),

        # --- Caisse POS (Vendeur + Admin + SuperAdmin) ---
        ("GET", "/api/master/list", ALL_ROLES),
        ("POST", "/api/saleMvt/vente", ALL_ROLES),
        ("GET", "/api/lots/for-sale", ALL_ROLES),
        ("GET", "/api/products2/ping", ALL_ROLES),
        ("GET", "/api/products2/by-barcode/", ALL_ROLES),
        ("POST", "/api/logs", ALL_ROLES),

        # --- Annulations & retours (Admin + SuperAdmin) ---
        ("POST", "/api/saleMvt/annuler", ADMIN_ROLES),
        ("POST", "/api/saleMvt/retour", ADMIN_ROLES),

        # --- Tableaux de bord, Reporting, Prévisions, Réapprov ---
        ("*", "/api/dashboard/", ADMIN_ROLES),
        ("*", "/api/forecast/", ADMIN_ROLES),
        ("*", "/api/reporting/", ADMIN_ROLES),
        ("*", "/api/reapprov/", ADMIN_ROLES),

        # --- Catalogue Produits, Lots, Prix, Stock, Fournisseurs ---
        ("*", "/api/products2", ADMIN_ROLES),
        ("*", "/api/lots", ADMIN_ROLES),
        ("*", "/api/price2/", ADMIN_ROLES),
        ("*", "/api/stock2/", ADMIN_ROLES),
        ("*", "/api/fournisseurs", ADMIN_ROLES),

        # --- Gestion des utilisateurs de la pharmacie ---
        ("*", "/api/users/", ADMIN_ROLES),
        ("*", "/api/users2", ADMIN_ROLES),

        # --- Maintenance système ---
        ("*", "/api/system/", ADMIN_ROLES),

        # --- Endpoints legacy ---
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
        "uid": int(user.get("id_user") or user.get("id_utilisateur")),
        "username": user.get("username"),
        "role": user.get("role"),
        "pharmacy_id": user.get("pharmacy_id"),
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


def load_active_master_user(user_id: int) -> dict | None:
    with get_master_cursor() as (cursor, conn):
        cursor.execute(
            """
            SELECT id_user, pharmacy_id, legacy_user_id, nom, username, email,
                   mot_de_passe, role, actif, must_change_password
            FROM master_users
            WHERE id_user = %s
              AND COALESCE(actif, 1) = 1
            LIMIT 1
            """,
            (user_id,),
        )
        return cursor.fetchone()


def get_current_user() -> dict | None:
    return getattr(g, "current_user", None)


def current_user_id() -> int | None:
    """
    Retourne l'ID utilisateur local (`utilisateurs.id_utilisateur`) dans la base pharmacie active,
    afin de respecter les clés étrangères métier (`ventes`, `lot_stock`, `stock_mouvements`, `historique_prix`).
    """
    u = get_current_user()
    if not u:
        return None
    local_id = u.get("legacy_user_id")
    if local_id:
        return int(local_id)

    # Cas SuperAdmin opérant dans une pharmacie spécifique : synchro paresseuse dans `utilisateurs` local
    ph = getattr(g, "pharmacy", None)
    if ph and ph.get("database_name") and ph.get("provisioning_status") in ("CONFIGURING", "READY"):
        full_u = load_active_master_user(int(u["id_user"]))
        if full_u:
            synced_id = PharmacyProvisioningService.sync_user_to_pharmacy_db(ph["database_name"], full_u)
            u["legacy_user_id"] = synced_id
            return synced_id
    return int(u["id_user"])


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
    """Middleware before_request appliqué à toutes les routes /api/*."""
    path = request.path
    if not path.startswith("/api/"):
        return None

    if request.method == "OPTIONS":
        return None

    if (request.method, path) in PUBLIC_API_ROUTES:
        return None

    token = extract_bearer_token()
    data = decode_token(token) if token else None
    if not data or not data.get("uid"):
        return jsonify({"success": False, "error": "Authentification requise."}), 401

    user = load_active_master_user(int(data["uid"]))
    if not user:
        return jsonify({"success": False, "error": "Session invalide ou compte désactivé."}), 401

    g.current_user = {
        "id_user": int(user["id_user"]),
        "id_utilisateur": int(user["legacy_user_id"] or user["id_user"]),
        "legacy_user_id": int(user["legacy_user_id"]) if user.get("legacy_user_id") else None,
        "pharmacy_id": int(user["pharmacy_id"]) if user.get("pharmacy_id") else None,
        "nom": user.get("nom"),
        "username": user.get("username"),
        "role": user.get("role"),
        "email": user.get("email"),
        "must_change_password": bool(user.get("must_change_password")),
    }
    g.auth_token = token

    # Contrôle RBAC deny-by-default
    allowed_roles = _match_allowed_roles(request.method, path)
    if allowed_roles is None:
        return jsonify({"success": False, "error": "Accès refusé (route non autorisée par la politique RBAC)."}), 403
    if g.current_user["role"] not in allowed_roles:
        return jsonify({"success": False, "error": "Permissions insuffisantes pour cette action."}), 403

    # Changement obligatoire de mot de passe avant tout accès métier
    if g.current_user["must_change_password"] and (request.method, path) not in PASSWORD_CHANGE_ALLOWED_ROUTES:
        return jsonify({
            "success": False,
            "code": "PASSWORD_CHANGE_REQUIRED",
            "error": "Changement de mot de passe obligatoire avant d'accéder à l'application.",
        }), 403

    # Résolution du contexte pharmacie (sauf console globale /api/superadmin/*)
    if not path.startswith("/api/superadmin/"):
        pharmacy, err = resolve_pharmacy_for_user(g.current_user)
        if err:
            return jsonify({"success": False, "error": err}), 403
        g.pharmacy = pharmacy

        # Pour les routes métier hors /api/auth/*, la base pharmacie doit être provisionnée
        if not path.startswith("/api/auth/"):
            if not pharmacy or pharmacy.get("provisioning_status") not in ("CONFIGURING", "READY"):
                return jsonify({
                    "success": False,
                    "error": "La base de cette pharmacie n'est pas encore prête (état : "
                             + str(pharmacy.get("provisioning_status") if pharmacy else "INCONNU") + ").",
                }), 503
    else:
        g.pharmacy = None

    return None
