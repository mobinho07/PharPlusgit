"""
Schéma Master idempotent (`pharmaplus_master`) inspiré de KelasiPlus/backend/core/schema.py :
- Crée la base `pharmaplus_master` si absente
- Crée `pharmacies`, `master_users`, `audit_logs`
- Enregistre la pharmacie historique `LEGACY` pointant sur `Config.DB_NAME` (`pharmaplus`)
- Bootstrap du compte `SuperAdmin`
- Synchronise automatiquement les comptes existants de la base `LEGACY` (`adminP`, `vendeurJ`, `caisseM`) dans `master_users`
"""
from werkzeug.security import generate_password_hash
from config import Config
from core.database_router import DatabaseRouter


MASTER_DDL = [
    """
    CREATE TABLE IF NOT EXISTS pharmacies (
      id_pharmacy INT NOT NULL AUTO_INCREMENT,
      code VARCHAR(40) NOT NULL,
      nom VARCHAR(120) NOT NULL,
      ville VARCHAR(80) DEFAULT NULL,
      adresse VARCHAR(255) DEFAULT NULL,
      telephone VARCHAR(30) DEFAULT NULL,
      email VARCHAR(120) DEFAULT NULL,
      database_name VARCHAR(64) NOT NULL,
      is_legacy TINYINT(1) NOT NULL DEFAULT 0,
      status ENUM('ACTIVE','SUSPENDED','ARCHIVED') NOT NULL DEFAULT 'ACTIVE',
      provisioning_status ENUM('PENDING','PROVISIONING','CONFIGURING','READY','PROVISIONING_FAILED') NOT NULL DEFAULT 'PENDING',
      provisioning_error TEXT DEFAULT NULL,
      provisioned_at DATETIME DEFAULT NULL,
      deleted_at DATETIME DEFAULT NULL,
      created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
      PRIMARY KEY (id_pharmacy),
      UNIQUE KEY uq_pharmacies_code (code),
      UNIQUE KEY uq_pharmacies_db (database_name)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
    """
    CREATE TABLE IF NOT EXISTS master_users (
      id_user INT NOT NULL AUTO_INCREMENT,
      pharmacy_id INT DEFAULT NULL,
      legacy_user_id INT DEFAULT NULL,
      nom VARCHAR(100) NOT NULL,
      username VARCHAR(50) NOT NULL,
      email VARCHAR(120) DEFAULT NULL,
      mot_de_passe VARCHAR(255) NOT NULL,
      role ENUM('SuperAdmin','Admin','Vendeur') NOT NULL,
      actif TINYINT(1) NOT NULL DEFAULT 1,
      must_change_password TINYINT(1) NOT NULL DEFAULT 0,
      created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
      PRIMARY KEY (id_user),
      UNIQUE KEY uq_master_users_username (username),
      KEY idx_master_users_pharmacy (pharmacy_id),
      CONSTRAINT fk_master_users_pharmacy FOREIGN KEY (pharmacy_id) REFERENCES pharmacies (id_pharmacy)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
    """
    CREATE TABLE IF NOT EXISTS audit_logs (
      id_audit INT NOT NULL AUTO_INCREMENT,
      actor_user_id INT DEFAULT NULL,
      actor_username VARCHAR(50) DEFAULT NULL,
      actor_role VARCHAR(20) DEFAULT NULL,
      pharmacy_id INT DEFAULT NULL,
      action VARCHAR(80) NOT NULL,
      details TEXT DEFAULT NULL,
      created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY (id_audit),
      KEY idx_audit_created (created_at),
      KEY idx_audit_pharmacy (pharmacy_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
]


def ensure_master_schema() -> None:
    master_db = DatabaseRouter.master_database_name()

    # 1. Créer la base Master si absente
    srv = DatabaseRouter.get_server_connection()
    try:
        with srv.cursor() as cur:
            cur.execute(
                f"CREATE DATABASE IF NOT EXISTS `{master_db}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
        srv.commit()
    finally:
        srv.close()

    # 2. Créer les tables Master + pharmacie LEGACY + SuperAdmin + sync comptes LEGACY
    conn = DatabaseRouter.get_master_connection()
    try:
        with conn.cursor() as cur:
            for ddl in MASTER_DDL:
                cur.execute(ddl)

            # Pharmacie historique LEGACY
            cur.execute("SELECT id_pharmacy FROM pharmacies WHERE code = 'LEGACY' LIMIT 1")
            leg = cur.fetchone()
            if not leg:
                cur.execute(
                    """
                    INSERT INTO pharmacies (
                        code, nom, ville, database_name, is_legacy,
                        status, provisioning_status, provisioned_at
                    )
                    VALUES ('LEGACY', 'Pharmacie Principale (LEGACY)', 'Kinshasa', %s, 1, 'ACTIVE', 'READY', NOW())
                    """,
                    (Config.DB_NAME,),
                )
                legacy_id = cur.lastrowid
            else:
                legacy_id = int(leg["id_pharmacy"])

            # Bootstrap SuperAdmin (idempotent)
            sa_user = Config.SUPERADMIN_USERNAME.strip().lower()
            cur.execute("SELECT id_user FROM master_users WHERE LOWER(username) = LOWER(%s) LIMIT 1", (sa_user,))
            if not cur.fetchone():
                cur.execute(
                    """
                    INSERT INTO master_users (
                        pharmacy_id, nom, username, email, mot_de_passe,
                        role, actif, must_change_password
                    )
                    VALUES (NULL, %s, %s, %s, %s, 'SuperAdmin', 1, 0)
                    """,
                    (
                        Config.SUPERADMIN_NAME,
                        sa_user,
                        Config.SUPERADMIN_EMAIL,
                        generate_password_hash(Config.SUPERADMIN_PASSWORD),
                    ),
                )

        conn.commit()

        # 3. Synchroniser les utilisateurs existants de la base LEGACY (`pharmaplus`) vers `master_users`
        _sync_legacy_users(conn, legacy_id)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _sync_legacy_users(master_conn, legacy_pharmacy_id: int) -> None:
    try:
        leg_conn = DatabaseRouter._connect(Config.DB_NAME)
    except Exception:
        return

    try:
        with leg_conn.cursor() as lcur:
            lcur.execute(
                "SELECT id_utilisateur, nom, username, email, mot_de_passe, role, actif FROM utilisateurs"
            )
            legacy_rows = lcur.fetchall()

        with master_conn.cursor() as mcur:
            for u in legacy_rows:
                uname = (u.get("username") or "").strip().lower()
                if not uname:
                    continue
                role = u.get("role") if u.get("role") in ("Admin", "Vendeur") else "Vendeur"
                mcur.execute("SELECT id_user FROM master_users WHERE LOWER(username) = LOWER(%s) LIMIT 1", (uname,))
                existing = mcur.fetchone()
                if not existing:
                    pwd = u.get("mot_de_passe") or ""
                    if ":" not in pwd or pwd.split(":", 1)[0] not in ("pbkdf2", "scrypt"):
                        pwd = generate_password_hash(pwd or "ChangeMe123!")
                    mcur.execute(
                        """
                        INSERT INTO master_users (
                            pharmacy_id, legacy_user_id, nom, username, email,
                            mot_de_passe, role, actif, must_change_password
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 0)
                        """,
                        (
                            legacy_pharmacy_id,
                            int(u["id_utilisateur"]),
                            u.get("nom") or uname,
                            uname,
                            u.get("email"),
                            pwd,
                            role,
                            int(u.get("actif") if u.get("actif") is not None else 1),
                        ),
                    )
        master_conn.commit()
    finally:
        leg_conn.close()


def write_audit(actor: dict | None, action: str, details: str = "", pharmacy_id: int | None = None) -> None:
    conn = DatabaseRouter.get_master_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO audit_logs (actor_user_id, actor_username, actor_role, pharmacy_id, action, details)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    actor.get("id_user") if actor else None,
                    actor.get("username") if actor else None,
                    actor.get("role") if actor else None,
                    pharmacy_id,
                    action,
                    (details or "")[:2000],
                ),
            )
        conn.commit()
    finally:
        conn.close()
