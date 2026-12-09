from flask import Blueprint, jsonify
from database import get_db_cursor

reapprov_bp = Blueprint("reapprovisionnement", __name__)

@reapprov_bp.route("/suggestions", methods=["GET"])
def suggestions():
    sql = """
        SELECT
            t.id_produit,
            t.produit,
            t.stock_actuel,
            t.stock_expire,
            t.quantite_vendue_30j,
            ROUND(t.quantite_vendue_30j / 30, 2) AS conso_jour,

            CASE
                WHEN t.quantite_vendue_30j = 0 THEN NULL
                ELSE ROUND(t.stock_actuel / (t.quantite_vendue_30j / 30), 1)
            END AS jours_restants,

            t.stock_minimum,
            t.stock_maximum,
            t.delai_livraison_jours,
            t.stock_securite_jours,

            GREATEST(
                0,
                CEIL(
                    GREATEST(
                        (t.quantite_vendue_30j / 30) * (t.delai_livraison_jours + t.stock_securite_jours),
                        t.stock_minimum
                    ) - t.stock_actuel
                )
            ) AS quantite_recommandee,

            CASE
                WHEN t.stock_actuel <= t.stock_minimum THEN 'CRITIQUE'
                WHEN t.quantite_vendue_30j = 0 THEN 'A_SURVEILLER'
                WHEN t.stock_actuel / (t.quantite_vendue_30j / 30) <= t.delai_livraison_jours THEN 'URGENT'
                WHEN t.stock_actuel / (t.quantite_vendue_30j / 30) <= (t.delai_livraison_jours + t.stock_securite_jours) THEN 'A_COMMANDER'
                ELSE 'OK'
            END AS urgence
        FROM (
            SELECT
                p.id_produit,
                p.nom AS produit,
                COALESCE(SUM(
                    CASE
                        WHEN ls.quantite > 0 AND (ls.date_expiration IS NULL OR ls.date_expiration > CURDATE())
                        THEN ls.quantite
                        ELSE 0
                    END
                ), 0) AS stock_actuel,
                COALESCE(SUM(
                    CASE
                        WHEN ls.quantite > 0 AND ls.date_expiration IS NOT NULL AND ls.date_expiration <= CURDATE()
                        THEN ls.quantite
                        ELSE 0
                    END
                ), 0) AS stock_expire,
                COALESCE(v30.quantite_vendue_30j, 0) AS quantite_vendue_30j,
                COALESCE(p.stock_minimum, p.seuil, 10) AS stock_minimum,
                COALESCE(p.stock_maximum, 200) AS stock_maximum,
                COALESCE(p.delai_livraison_jours, 7) AS delai_livraison_jours,
                COALESCE(p.stock_securite_jours, 14) AS stock_securite_jours
            FROM produits p
            LEFT JOIN lot_stock ls ON ls.id_produit = p.id_produit
            LEFT JOIN (
                SELECT
                    ls2.id_produit,
                    SUM(lv.quantite) AS quantite_vendue_30j
                FROM ventes v
                JOIN lignes_vente lv ON lv.id_vente = v.id_vente
                JOIN lot_stock ls2 ON ls2.id_lot = lv.id_lot
                WHERE v.annule = '0'
                  AND v.date_vente >= DATE_SUB(CURDATE(), INTERVAL 30 DAY)
                GROUP BY ls2.id_produit
            ) v30 ON v30.id_produit = p.id_produit
            WHERE p.actif = 1
            GROUP BY
                p.id_produit,
                p.nom,
                v30.quantite_vendue_30j,
                p.stock_minimum,
                p.seuil,
                p.stock_maximum,
                p.delai_livraison_jours,
                p.stock_securite_jours
        ) t
        ORDER BY
            FIELD(urgence, 'CRITIQUE', 'URGENT', 'A_COMMANDER', 'A_SURVEILLER', 'OK'),
            quantite_recommandee DESC;
    """

    try:
        with get_db_cursor() as (cursor, conn):
            cursor.execute(sql)
            rows = cursor.fetchall()

        return jsonify({"success": True, "data": rows})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500