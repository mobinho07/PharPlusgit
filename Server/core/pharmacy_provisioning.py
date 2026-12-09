"""
Provisionnement automatique des bases par pharmacie (inspiré de KelasiPlus/backend/core/school_provisioning.py).
Cycle de vie : PENDING -> PROVISIONING -> CONFIGURING -> READY
                     `-> PROVISIONING_FAILED -> retry -> PENDING
"""
from pathlib import Path
from core.database_router import DatabaseRouter
from core.master_schema import write_audit


class PharmacyProvisioningError(RuntimeError):
    pass


class PharmacyProvisioningService:
    schema_file = Path(__file__).resolve().parents[1] / "migrations" / "pharmacy_base_schema.sql"
    required_tables = {
        "utilisateurs",
        "fournisseurs",
        "produits",
        "lot_stock",
        "ventes",
        "lignes_vente",
        "stock_mouvements",
        "historique_prix",
        "annulations_partielles",
        "parametres",
    }

    @classmethod
    def _iter_sql_statements(cls, sql_text: str):
        cleaned_lines = [ln for ln in sql_text.splitlines() if not ln.strip().startswith("--")]
        return [stmt.strip() for stmt in "\n".join(cleaned_lines).split(";") if stmt.strip()]

    @classmethod
    def sync_user_to_pharmacy_db(cls, database_name: str, master_user: dict) -> int:
        """
        Synchronise un utilisateur Master dans la table `utilisateurs` locale de la pharmacie
        afin de garantir l'intégrité référentielle des clés étrangères (ventes, lots, mouvements, prix).
        """
        role = master_user.get("role") if master_user.get("role") in ("Admin", "Vendeur") else "Admin"
        uname = (master_user.get("username") or "").strip().lower()
        nom = (master_user.get("nom") or uname).strip()
        email = master_user.get("email") or None
        pwd = master_user.get("mot_de_passe") or ""
        actif = int(master_user.get("actif") if master_user.get("actif") is not None else 1)

        conn = DatabaseRouter._connect(database_name)
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id_utilisateur FROM utilisateurs WHERE LOWER(username) = LOWER(%s) LIMIT 1",
                    (uname,),
                )
                existing = cur.fetchone()
                if existing:
                    local_id = int(existing["id_utilisateur"])
                    cur.execute(
                        """
                        UPDATE utilisateurs
                        SET nom=%s, email=%s, mot_de_passe=%s, role=%s, actif=%s, date_modification=NOW()
                        WHERE id_utilisateur=%s
                        """,
                        (nom, email, pwd, role, actif, local_id),
                    )
                else:
                    cur.execute(
                        """
                        INSERT INTO utilisateurs (nom, email, mot_de_passe, role, username, actif)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        """,
                        (nom, email, pwd, role, uname, actif),
                    )
                    local_id = int(cur.lastrowid)
            conn.commit()
            return local_id
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @classmethod
    def provision(cls, pharmacy_id: int, actor: dict | None = None, mark_ready: bool = False) -> dict:
        mconn = DatabaseRouter.get_master_connection()
        try:
            with mconn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id_pharmacy, code, nom, database_name, status, provisioning_status
                    FROM pharmacies
                    WHERE id_pharmacy = %s AND deleted_at IS NULL
                    LIMIT 1
                    """,
                    (pharmacy_id,),
                )
                pharmacy = cur.fetchone()
                if not pharmacy:
                    raise PharmacyProvisioningError("Pharmacie introuvable.")
                if pharmacy["provisioning_status"] in ("CONFIGURING", "READY"):
                    return pharmacy
                if pharmacy["provisioning_status"] == "PROVISIONING":
                    raise PharmacyProvisioningError("Le provisionnement de cette pharmacie est déjà en cours.")

                db_name = DatabaseRouter.pharmacy_database_name(pharmacy)
                cur.execute(
                    """
                    UPDATE pharmacies
                    SET provisioning_status='PROVISIONING', provisioning_error=NULL
                    WHERE id_pharmacy=%s
                    """,
                    (pharmacy_id,),
                )
            mconn.commit()
        finally:
            mconn.close()

        try:
            # 1. Créer la base MySQL
            srv = DatabaseRouter.get_server_connection()
            try:
                with srv.cursor() as scur:
                    scur.execute(
                        f"CREATE DATABASE IF NOT EXISTS `{db_name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                    )
                srv.commit()
            finally:
                srv.close()

            # 2. Installer les tables et vues de base
            if not cls.schema_file.exists():
                raise PharmacyProvisioningError(f"Fichier schéma introuvable : {cls.schema_file}")
            sql_text = cls.schema_file.read_text(encoding="utf-8")

            pconn = DatabaseRouter._connect(db_name)
            try:
                with pconn.cursor() as pcur:
                    for stmt in cls._iter_sql_statements(sql_text):
                        pcur.execute(stmt)
                    # Valider la présence de toutes les tables essentielles
                    pcur.execute("SHOW TABLES")
                    present = {next(iter(r.values())).lower() for r in pcur.fetchall()}
                    missing = cls.required_tables - present
                    if missing:
                        raise PharmacyProvisioningError(f"Tables manquantes après provisionnement : {sorted(missing)}")
                pconn.commit()
            except Exception:
                pconn.rollback()
                raise
            finally:
                pconn.close()

            # 3. Synchroniser les comptes Master rattachés à cette pharmacie dans `utilisateurs` local
            mconn2 = DatabaseRouter.get_master_connection()
            try:
                with mconn2.cursor() as cur:
                    cur.execute(
                        "SELECT id_user, nom, username, email, mot_de_passe, role, actif FROM master_users WHERE pharmacy_id=%s",
                        (pharmacy_id,),
                    )
                    m_users = cur.fetchall()
                    for mu in m_users:
                        local_id = cls.sync_user_to_pharmacy_db(db_name, mu)
                        cur.execute(
                            "UPDATE master_users SET legacy_user_id=%s WHERE id_user=%s",
                            (local_id, mu["id_user"]),
                        )

                    target_state = "READY" if mark_ready else "CONFIGURING"
                    cur.execute(
                        """
                        UPDATE pharmacies
                        SET provisioning_status=%s, provisioned_at=NOW(), provisioning_error=NULL
                        WHERE id_pharmacy=%s
                        """,
                        (target_state, pharmacy_id),
                    )
                mconn2.commit()
            finally:
                mconn2.close()

            write_audit(actor, "PHARMACY_PROVISIONED", f"Base `{db_name}` initialisée ({target_state})", pharmacy_id)

        except Exception as exc:
            mconn_err = DatabaseRouter.get_master_connection()
            try:
                with mconn_err.cursor() as cur:
                    cur.execute(
                        """
                        UPDATE pharmacies
                        SET provisioning_status='PROVISIONING_FAILED', provisioning_error=%s
                        WHERE id_pharmacy=%s
                        """,
                        (str(exc)[:2000], pharmacy_id),
                    )
                mconn_err.commit()
            finally:
                mconn_err.close()
            write_audit(actor, "PHARMACY_PROVISION_FAILED", str(exc)[:500], pharmacy_id)
            raise PharmacyProvisioningError(f"Échec du provisionnement : {exc}") from exc

        mconn3 = DatabaseRouter.get_master_connection()
        try:
            with mconn3.cursor() as cur:
                cur.execute(
                    "SELECT id_pharmacy, code, nom, database_name, status, provisioning_status FROM pharmacies WHERE id_pharmacy=%s",
                    (pharmacy_id,),
                )
                return cur.fetchone()
        finally:
            mconn3.close()
