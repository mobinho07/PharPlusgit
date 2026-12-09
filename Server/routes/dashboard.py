from flask import Blueprint, request, jsonify
from database import get_db_cursor

dashboard_bp = Blueprint('dashboard', __name__)

QUERIES = {
    # KPIs
    "kpi_ca_jour": """
        SELECT COALESCE(SUM(montant_total),0) AS ca_jour
        FROM ventes
        WHERE DATE(date_vente) = CURDATE() AND annule='0';
    """,
    "kpi_nb_ventes_jour": """
        SELECT COUNT(*) AS nb_ventes_jour
        FROM ventes
        WHERE DATE(date_vente) = CURDATE() AND annule='0';
    """,
    "kpi_nb_alertes_stock": """
        SELECT COUNT(*) AS nb_alertes_stock
        FROM vue_produits_stock_bas;
    """,
    "kpi_nb_produits_actifs": """
        SELECT COUNT(DISTINCT p.id_produit) AS nb_produits_actifs
        FROM produits p
        JOIN lot_stock ls ON p.id_produit = ls.id_produit
        WHERE p.actif = 1
          AND ls.quantite > 0
          AND (ls.date_expiration IS NULL OR ls.date_expiration > CURDATE());
    """,
    "kpi_valeur_stock": """
        SELECT COALESCE(SUM(ls.quantite * ls.prix_achat),0) AS valeur_stock
        FROM lot_stock ls
        WHERE ls.quantite > 0;
    """,
    "kpi_ca_ytd": """
        SELECT COALESCE(SUM(montant_total),0) AS ca_ytd
        FROM ventes
        WHERE annule='0' AND date_vente >= DATE_FORMAT(CURDATE(),'%Y-01-01');
    """,

    # Graphs ventes
    "chart_ventes_30j": """
        SELECT jour, total_vente
        FROM vue_ventes_30_jours
        ORDER BY jour;
    """,
    "chart_ca_mensuel_ytd": """
        SELECT DATE_FORMAT(date_vente,'%Y-%m') AS mois,
               SUM(montant_total) AS ca_mois
        FROM ventes
        WHERE annule='0' AND YEAR(date_vente)=YEAR(CURDATE())
        GROUP BY DATE_FORMAT(date_vente,'%Y-%m')
        ORDER BY mois;
    """,
    "chart_ca_par_semaine_12": """
        SELECT YEARWEEK(date_vente, 3) AS an_semaine,
               MIN(DATE(date_vente)) AS debut_semaine,
               SUM(montant_total) AS ca_semaine
        FROM ventes
        WHERE annule='0' AND date_vente >= (CURDATE() - INTERVAL 84 DAY)
        GROUP BY YEARWEEK(date_vente,3)
        ORDER BY an_semaine;
    """,

    # Top & répartition
    "top5_produits_30j": """
        SELECT produit, total_vendu
        FROM vue_top_produits_vendus
        ORDER BY total_vendu DESC
        LIMIT 5;
    """,
    "repartition_categorie_30j": """
        SELECT COALESCE(p.category, 'Non classé') AS category,
               COALESCE(SUM(lv.quantite * lv.prix_unitaire), 0) AS ca
        FROM ventes v
        JOIN lignes_vente lv ON v.id_vente = lv.id_vente
        JOIN lot_stock ls ON lv.id_lot = ls.id_lot
        JOIN produits p ON ls.id_produit = p.id_produit
        WHERE v.annule='0' AND v.date_vente >= (CURDATE() - INTERVAL 30 DAY)
        GROUP BY p.category
        ORDER BY ca DESC;
    """,

    # Alertes / stock
    "alertes_expiration_30j": """
        SELECT v.produit,
               DATE_FORMAT(v.date_expiration, '%d-%m-%Y') AS date_expiration,
               v.quantite
        FROM vue_produits_expiration_proche v
        WHERE v.quantite > 0
        ORDER BY v.date_expiration ASC;
    """,
    "stock_bas": """
        SELECT produit, total_stock, seuil
        FROM vue_produits_stock_bas
        ORDER BY total_stock ASC;
    """,
    "resume_stock": """
        SELECT produit, total_stock
        FROM vue_resume_stock
        ORDER BY total_stock DESC;
    """,
    "stock_delta_30j": """
        SELECT DATE(date_mouvement) AS jour,
               SUM(CASE
                       WHEN LOWER(type_mouvement) IN ('entree', 'retour', 'annulation', 'annulation vente') THEN quantite
                       WHEN LOWER(type_mouvement) = 'sortie' THEN -quantite
                       WHEN LOWER(type_mouvement) IN ('ajustement', 'modification stock') THEN quantite
                       ELSE 0
                   END) AS delta
        FROM stock_mouvements
        WHERE date_mouvement >= (CURDATE() - INTERVAL 30 DAY)
        GROUP BY DATE(date_mouvement)
        ORDER BY jour;
    """,

    # Nombre produits expirés encore en stock
    "kpi_nb_produits_expires_en_stock": """
    SELECT COUNT(*) AS nb_produits_expires_en_stock
    FROM lot_stock ls
    JOIN produits p ON p.id_produit = ls.id_produit
    WHERE p.actif = 1
      AND ls.quantite > 0
      AND ls.date_expiration IS NOT NULL
      AND ls.date_expiration < CURDATE();
    """,

    # Marge brute 30 jours
    "kpi_marge_brute_30j": """
    SELECT COALESCE(SUM( (lv.prix_unitaire - ls.prix_achat) * lv.quantite ),0) AS marge_brute_30j
    FROM ventes v
    JOIN lignes_vente lv ON v.id_vente = lv.id_vente
    JOIN lot_stock ls ON lv.id_lot = ls.id_lot
    WHERE v.annule='0'
      AND v.date_vente >= (CURDATE() - INTERVAL 30 DAY);
    """,

    # Nombre de fournisseurs (30 jours)
    "kpi_nb_fournisseurs_30j": """
    SELECT COUNT(DISTINCT ls.fournisseur) AS nb_fournisseurs_30j
    FROM lot_stock ls
    WHERE ls.fournisseur IS NOT NULL
      AND ls.date_approvisionnement >= (CURDATE() - INTERVAL 30 DAY);
    """,

    # Top fournisseurs (30 jours) — basé sur la quantité initiale approvisionnée
    "chart_top_fournisseurs_30j": """
    SELECT f.nom AS fournisseur,
           COALESCE(SUM(COALESCE(ent.qte_entree, ls.quantite) * ls.prix_achat), 0) AS total_achat
    FROM lot_stock ls
    JOIN fournisseurs f ON f.id_fournisseur = ls.fournisseur
    LEFT JOIN (
        SELECT id_lot, SUM(quantite) AS qte_entree
        FROM stock_mouvements
        WHERE LOWER(type_mouvement) = 'entree'
        GROUP BY id_lot
    ) ent ON ent.id_lot = ls.id_lot
    WHERE ls.date_approvisionnement >= (CURDATE() - INTERVAL 30 DAY)
    GROUP BY f.nom
    ORDER BY total_achat DESC
    LIMIT 7;
    """,

    # Prévision
    "forecast_sma7": """
        WITH d AS (
          SELECT DATE(date_vente) AS jour, SUM(montant_total) AS ca
          FROM ventes
          WHERE annule='0' AND date_vente >= (CURDATE() - INTERVAL 60 DAY)
          GROUP BY DATE(date_vente)
        )
        SELECT jour, ca,
               AVG(ca) OVER (ORDER BY jour ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) AS sma7
        FROM d
        ORDER BY jour;
    """
}

@dashboard_bp.route('/query', methods=["POST"])
def dashboard():
    payload = request.get_json(silent=True) or {}
    name = payload.get("name")
    if not name:
        return jsonify({"success": False, "error": "Paramètre 'name' requis"}), 400

    sql = QUERIES.get(name)
    if not sql:
        return jsonify({"success": False, "error": f"Requête inconnue: {name}"}), 400

    try:
        with get_db_cursor() as (cursor, conn):
            cursor.execute(sql)
            rows = cursor.fetchall()  # DictCursor -> dicts
        return jsonify({"success": True, "name": name, "data": rows})
    except Exception as e:
        print("Erreur /api/dashboard:", e)
        return jsonify({"success": False, "error": str(e)}), 500


@dashboard_bp.route('/summary', methods=["GET"])
def dashboard_summary():
    """Agrège toutes les requêtes du dashboard en une seule connexion DB."""
    try:
        data = {}
        with get_db_cursor() as (cursor, conn):
            for name, sql in QUERIES.items():
                cursor.execute(sql)
                data[name] = cursor.fetchall()
        return jsonify({"success": True, "data": data})
    except Exception as e:
        print("Erreur /api/dashboard/summary:", e)
        return jsonify({"success": False, "error": str(e)}), 500
