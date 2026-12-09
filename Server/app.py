import os
import secrets
from flask import Flask, jsonify, render_template, redirect, abort
from flask_cors import CORS
from config import Config
from core.master_schema import ensure_master_schema
from security import enforce_api_security
from routes.products import products_bp
from routes.productmgt import productmgt_bp
from routes.sales import sales_bp
from routes.stock import stock_bp
from routes.modStock import modStock_bp
from routes.saleMvt import saleMvt_bp
from routes.qte_stock_lot import qte_stock_bp
from routes.topProduitVendu import topProduitVendu_bp
from routes.produit_expiration import expire_bp
from routes.masterView import master_bp
from routes.dashboard import dashboard_bp
from routes.products2 import products2_bp
from routes.lots import lots_bp
from routes.stock2 import stock2_bp
from routes.price2 import price2_bp
from routes.fournisseurs import fournisseurs_bp
from routes.auth_api import auth_api_bp
from routes.users import users_bp
from routes.users_api import users_api_bp
from routes.logs_api import logs_api
from routes.reporting import reporting_bp
from routes.checkupdate import system_bp
from routes.reapprov import reapprov_bp
from routes.prevision import forecast_bp
from routes.superadmin import superadmin_bp

BASE_FRONTEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "baseP"))

app = Flask(
    __name__,
    template_folder=os.path.join(BASE_FRONTEND_DIR, "templates"),
    static_folder=os.path.join(BASE_FRONTEND_DIR, "static"),
    static_url_path="/static",
)

app.config.from_object(Config)
if not app.config.get("SECRET_KEY"):
    app.config["SECRET_KEY"] = secrets.token_hex(32)
    print("[WARN] PHARMAPLUS_SECRET_KEY absente de .env — clé éphémère générée pour cette session.")

CORS(
    app,
    resources={r"/api/*": {"origins": Config.CORS_ORIGINS}},
    allow_headers=["Content-Type", "Authorization", "X-Pharmacy-Id"],
)

# Initialisation idempotente de la base Master (`pharmaplus_master`)
try:
    ensure_master_schema()
except Exception as _boot_err:
    print(f"[WARN] Initialisation Master DB reportée : {_boot_err}")

# Middleware RBAC global sur /api/* (deny-by-default)
app.before_request(enforce_api_security)

# Enregistrement des blueprints API
app.register_blueprint(products_bp, url_prefix='/api/products')
app.register_blueprint(productmgt_bp, url_prefix='/api/productmgt')
app.register_blueprint(sales_bp, url_prefix='/api/sales')
app.register_blueprint(stock_bp, url_prefix='/api/stock')
app.register_blueprint(modStock_bp, url_prefix='/api/modStock')
app.register_blueprint(saleMvt_bp, url_prefix='/api/saleMvt')
app.register_blueprint(qte_stock_bp, url_prefix='/api/qteStockLot')
app.register_blueprint(topProduitVendu_bp, url_prefix='/api/produitVendu')
app.register_blueprint(expire_bp, url_prefix='/api/expire')
app.register_blueprint(master_bp, url_prefix='/api/master')
app.register_blueprint(dashboard_bp, url_prefix='/api/dashboard')
app.register_blueprint(products2_bp, url_prefix="/api/products2")
app.register_blueprint(lots_bp, url_prefix="/api/lots")
app.register_blueprint(stock2_bp, url_prefix="/api/stock2")
app.register_blueprint(price2_bp, url_prefix="/api/price2")
app.register_blueprint(fournisseurs_bp, url_prefix="/api/fournisseurs")
app.register_blueprint(auth_api_bp, url_prefix="/api/auth")
app.register_blueprint(users_bp, url_prefix="/api/users2")
app.register_blueprint(users_api_bp, url_prefix="/api/users")
app.register_blueprint(logs_api, url_prefix="/api/logs")
app.register_blueprint(reporting_bp, url_prefix="/api/reporting")
app.register_blueprint(system_bp, url_prefix="/api/system")
app.register_blueprint(reapprov_bp, url_prefix="/api/reapprov")
app.register_blueprint(forecast_bp, url_prefix="/api/forecast")
app.register_blueprint(superadmin_bp, url_prefix="/api/superadmin")

# Pages HTML servies directement par Flask (baseP/templates)
FRONTEND_PAGES = {
    "login.html",
    "change_password.html",
    "superadmin.html",
    "index.html",
    "dashboard.html",
    "products_admin.html",
    "suppliers_admin.html",
    "reporting.html",
    "reapprov.html",
    "settings.html",
    "users_admin.html",
}

PAGE_ALIASES = {
    "login": "login.html",
    "change-password": "change_password.html",
    "mot-de-passe": "change_password.html",
    "superadmin": "superadmin.html",
    "pharmacies": "superadmin.html",
    "pos": "index.html",
    "vente": "index.html",
    "dashboard": "dashboard.html",
    "produits": "products_admin.html",
    "fournisseurs": "suppliers_admin.html",
    "reporting": "reporting.html",
    "rapports": "reporting.html",
    "reapprov": "reapprov.html",
    "reapprovisionnement": "reapprov.html",
    "parametres": "settings.html",
    "settings": "settings.html",
    "utilisateurs": "users_admin.html",
}


@app.route('/')
def home():
    return redirect('/login.html')


@app.route('/api/health')
def health():
    return jsonify({'success': True, 'status': 'API en fonctionnement'})


@app.route('/<page_name>.html')
def serve_html_page(page_name):
    filename = f"{page_name}.html"
    if filename not in FRONTEND_PAGES:
        abort(404)
    return render_template(filename)


@app.route('/<alias>')
def serve_page_alias(alias):
    target = PAGE_ALIASES.get(alias.lower())
    if not target:
        abort(404)
    return render_template(target)


if __name__ == '__main__':
    print("Routes enregistrées:")
    for rule in app.url_map.iter_rules():
        print(rule)
    app.run(host=Config.FLASK_HOST, port=Config.FLASK_PORT, debug=Config.FLASK_DEBUG)