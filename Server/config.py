import os
from dotenv import load_dotenv

# Charge .env à la racine du projet (prioritaire) puis Server/.env si présent
_ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
load_dotenv(os.path.join(_ROOT_DIR, ".env"))
load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))


class Config:
    # Configuration MySQL (chargée depuis .env / variables d'environnement)
    DB_HOST = os.environ.get("DB_HOST", "localhost")
    DB_USER = os.environ.get("DB_USER", "root")
    DB_PASSWORD = os.environ.get("DB_PASSWORD", "")
    DB_NAME = os.environ.get("DB_NAME", "pharmaplus")
    DB_PORT = int(os.environ.get("DB_PORT", "3306"))

    # Architecture Multi-Pharmacie (inspirée de KelasiPlus)
    MYSQL_MASTER_DB = os.environ.get("MYSQL_MASTER_DB", "pharmaplus_master")
    MYSQL_PHARMACY_DB_PREFIX = os.environ.get("MYSQL_PHARMACY_DB_PREFIX", "pharmaplus_pharma_")
    SUPERADMIN_USERNAME = os.environ.get("SUPERADMIN_USERNAME", "superadmin")
    SUPERADMIN_PASSWORD = os.environ.get("SUPERADMIN_PASSWORD", "SuperPharma#2026")
    SUPERADMIN_NAME = os.environ.get("SUPERADMIN_NAME", "Super Administrateur PharmaPlus")
    SUPERADMIN_EMAIL = os.environ.get("SUPERADMIN_EMAIL", "superadmin@pharmaplus.local")

    # Sécurité
    SECRET_KEY = os.environ.get("PHARMAPLUS_SECRET_KEY") or ""
    TOKEN_TTL_SECONDS = int(os.environ.get("PHARMAPLUS_TOKEN_TTL_SECONDS", "43200"))
    ALLOW_GIT_UPDATE = os.environ.get("PHARMAPLUS_ALLOW_GIT_UPDATE", "0").strip().lower() in ("1", "true", "yes")

    # Serveur Flask
    FLASK_HOST = os.environ.get("FLASK_HOST", "127.0.0.1")
    FLASK_PORT = int(os.environ.get("FLASK_PORT", "5000"))
    FLASK_DEBUG = os.environ.get("FLASK_DEBUG", "0").strip().lower() in ("1", "true", "yes")
    CORS_ORIGINS = [
        o.strip()
        for o in os.environ.get(
            "CORS_ORIGINS",
            "http://localhost:5000,http://127.0.0.1:5000,http://localhost:5500,http://127.0.0.1:5500",
        ).split(",")
        if o.strip()
    ]
