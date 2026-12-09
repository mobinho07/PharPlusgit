from contextlib import contextmanager
import pymysql
from flask import has_request_context
from config import Config
from core.database_router import DatabaseRouter
from core.pharmacy_context import get_current_pharmacy


def _resolve_active_db_name() -> str:
    if has_request_context():
        ph = get_current_pharmacy()
        if ph and ph.get("database_name"):
            return DatabaseRouter.pharmacy_database_name(ph)
    return DatabaseRouter.validate_database_name(Config.DB_NAME)


@contextmanager
def get_db_connection(database_name: str | None = None):
    conn = None
    try:
        target_db = (
            DatabaseRouter.validate_database_name(database_name)
            if database_name
            else _resolve_active_db_name()
        )
        conn = DatabaseRouter._connect(target_db)
        yield conn
    except pymysql.MySQLError as e:
        print(f"Erreur de connexion à la base MySQL: {e}")
        raise
    finally:
        if conn:
            conn.close()


@contextmanager
def get_db_cursor(database_name: str | None = None):
    with get_db_connection(database_name=database_name) as conn:
        cursor = conn.cursor()
        try:
            yield cursor, conn
        finally:
            cursor.close()


@contextmanager
def get_master_connection():
    conn = None
    try:
        conn = DatabaseRouter.get_master_connection()
        yield conn
    except pymysql.MySQLError as e:
        print(f"Erreur de connexion à la base Master MySQL: {e}")
        raise
    finally:
        if conn:
            conn.close()


@contextmanager
def get_master_cursor():
    with get_master_connection() as conn:
        cursor = conn.cursor()
        try:
            yield cursor, conn
        finally:
            cursor.close()

