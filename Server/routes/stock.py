from flask import Blueprint, request, jsonify
from database import get_db_cursor

stock_bp = Blueprint('stock', __name__)

@stock_bp.route('/movements', methods=['POST'])
def get_stock_movements():
    try:
        data = request.get_json()
        
        if not data or 'id_produit' not in data:
            return jsonify({'success': False, 'error': 'ID produit manquant'}), 400
        
        product_id = data['id_produit']
        
        with get_db_cursor() as (cursor,conn):
            query = """
            SELECT p.nom, sm.type_mouvement, sm.quantite, DATE_FORMAT(sm.date_mouvement, "%%d-%%m-%%Y") AS date_mouvement
            FROM stock_mouvements sm
            JOIN lot_stock ls ON sm.id_lot = ls.id_lot
            JOIN produits p ON ls.id_produit = p.id_produit
            WHERE p.id_produit = %s
            ORDER BY sm.date_mouvement DESC
            """
            cursor.execute(query, (product_id,))
            results = cursor.fetchall()
            
            
            return jsonify({'success': True, 'data': results})
    
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500