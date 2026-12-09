from flask import Blueprint, request, jsonify
from database import get_db_cursor
import json

topProduitVendu_bp = Blueprint('produitVendu', __name__)

@topProduitVendu_bp.route('/list', methods=['POST'])
def get_products_list():
    data = request.get_json(silent=True) or {}
    try:
        with get_db_cursor() as (cursor, conn):
            query = """
            SELECT v.id_vente,
                   DATE_FORMAT(v.date_vente, '%%d-%%m-%%Y') AS date_vente,
                   u.id_utilisateur,
                   u.nom AS vendeur,
                   v.montant_total
            FROM ventes v
            JOIN utilisateurs u ON v.id_utilisateur = u.id_utilisateur
            WHERE v.annule = '0'
              AND CAST(v.date_vente AS DATE) BETWEEN %s AND %s
            ORDER BY v.date_vente ASC
            LIMIT %s"""

            cursor.execute(query, (data.get('date_debut'), data.get('date_fin'), int(data.get('limit') or 100)))
            results = cursor.fetchall()
            return jsonify({'success': True, 'data': results})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@topProduitVendu_bp.route('/resultat', methods=['POST'])
def get_products_in_stock():
    data = request.get_json(silent=True) or {}
    try:
        with get_db_cursor() as (cursor, conn):
            if data.get("lite") == "Y":
                query = """
                SELECT
                    p.nom AS Nom_produit,
                    SUM(lv.quantite * lv.prix_unitaire) AS Montant_vendu,
                    SUM(lv.quantite) AS Quantite_vendue,
                    (SELECT COALESCE(SUM(ls2.quantite), 0)
                     FROM lot_stock ls2
                     WHERE ls2.id_produit = p.id_produit) AS Quantite_stock,
                    DATE_FORMAT(v.date_vente, "%%d-%%m-%%Y") AS date_vente
                FROM produits p
                JOIN lot_stock ls ON p.id_produit = ls.id_produit
                JOIN lignes_vente lv ON ls.id_lot = lv.id_lot
                JOIN ventes v ON lv.id_vente = v.id_vente
                WHERE v.annule = '0'
                  AND CAST(v.date_vente AS DATE) BETWEEN %s AND %s
                GROUP BY p.nom, p.id_produit, DATE_FORMAT(v.date_vente, "%%d-%%m-%%Y")
                ORDER BY SUM(lv.quantite * lv.prix_unitaire) DESC
                LIMIT %s"""
            else:
                query = """
                SELECT
                    p.nom AS Nom_produit,
                    SUM(lv.quantite * lv.prix_unitaire) AS Montant_vendu,
                    SUM(lv.quantite) AS Quantite_vendue,
                    (SELECT COALESCE(SUM(ls2.quantite), 0)
                     FROM lot_stock ls2
                     WHERE ls2.id_produit = p.id_produit) AS Quantite_stock
                FROM produits p
                JOIN lot_stock ls ON p.id_produit = ls.id_produit
                JOIN lignes_vente lv ON ls.id_lot = lv.id_lot
                JOIN ventes v ON lv.id_vente = v.id_vente
                WHERE v.annule = '0'
                  AND CAST(v.date_vente AS DATE) BETWEEN %s AND %s
                GROUP BY p.nom, p.id_produit
                ORDER BY SUM(lv.quantite * lv.prix_unitaire) DESC
                LIMIT %s"""
            cursor.execute(query, (data.get('date_debut'), data.get('date_fin'), int(data.get('limit') or 100)))
            results = cursor.fetchall()

            return jsonify({'success': True, 'data': results})
    
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500