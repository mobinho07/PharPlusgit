"""Routeur MySQL explicite Master / Pharmacie (inspiré de KelasiPlus/backend/core/database/router.py)."""
import re
import pymysql
from config import Config


class DatabaseRoutingError(RuntimeError):
    """Levée lorsqu'une cible de base de données est absente ou non autorisée."""


class DatabaseRouter:
    database_pattern = re.compile(r"^[A-Za-z0-9_]{1,64}$")

    @classmethod
    def validate_database_name(cls, database_name: str) -> str:
        value = str(database_name or "").strip()
        if not cls.database_pattern.fullmatch(value):
            raise DatabaseRoutingError(f"Nom de base de données invalide : {value!r}")
        return value

    @staticmethod
    def _connect(database_name: str | None):
        kwargs = {
            "host": Config.DB_HOST,
            "port": getattr(Config, "DB_PORT", 3306),
            "user": Config.DB_USER,
            "password": Config.DB_PASSWORD,
            "charset": "utf8mb4",
            "cursorclass": pymysql.cursors.DictCursor,
            "autocommit": False,
        }
        if database_name:
            kwargs["database"] = database_name
        return pymysql.connect(**kwargs)

    @classmethod
    def get_server_connection(cls):
        return cls._connect(None)

    @classmethod
    def master_database_name(cls) -> str:
        return cls.validate_database_name(Config.MYSQL_MASTER_DB)

    @classmethod
    def pharmacy_database_name(cls, pharmacy) -> str:
        if not pharmacy:
            raise DatabaseRoutingError("Contexte pharmacie requis pour accéder à la base métier.")
        raw = (
            pharmacy.get("database_name")
            if isinstance(pharmacy, dict)
            else getattr(pharmacy, "database_name", None)
        )
        db_name = cls.validate_database_name(raw)
        prefix = Config.MYSQL_PHARMACY_DB_PREFIX
        if db_name != Config.DB_NAME and not db_name.startswith(prefix):
            raise DatabaseRoutingError(
                f"La base pharmacie doit être '{Config.DB_NAME}' (LEGACY) ou commencer par '{prefix}'."
            )
        return db_name

    @classmethod
    def get_master_connection(cls):
        return cls._connect(cls.master_database_name())

    @classmethod
    def get_pharmacy_connection(cls, pharmacy):
        return cls._connect(cls.pharmacy_database_name(pharmacy))
