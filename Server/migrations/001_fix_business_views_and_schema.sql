-- Migration 001 : Corrections métier des vues SQL et contraintes de schéma
-- Compatible MySQL 8.0 (portable : SQL SECURITY INVOKER sans DEFINER codé en dur)

-- 1. Agrandir mot_de_passe pour supporter les hashes Werkzeug scrypt/pbkdf2 (~162 car.)
ALTER TABLE utilisateurs
  MODIFY COLUMN mot_de_passe VARCHAR(255) DEFAULT NULL;

-- 2. Vues corrigées (ventes annulées exclues, lots expirés exclus du stock vendable)
CREATE OR REPLACE SQL SECURITY INVOKER VIEW vue_ventes_30_jours AS
SELECT
  CAST(v.date_vente AS DATE) AS jour,
  COALESCE(SUM(v.montant_total), 0) AS total_vente
FROM ventes v
WHERE v.annule = '0'
  AND CAST(v.date_vente AS DATE) BETWEEN (CURDATE() - INTERVAL 30 DAY) AND CURDATE()
GROUP BY CAST(v.date_vente AS DATE);

CREATE OR REPLACE SQL SECURITY INVOKER VIEW vue_top_produits_vendus AS
SELECT
  p.nom AS produit,
  COALESCE(SUM(lv.quantite), 0) AS total_vendu
FROM lignes_vente lv
JOIN lot_stock ls ON lv.id_lot = ls.id_lot
JOIN produits p ON ls.id_produit = p.id_produit
JOIN ventes v ON lv.id_vente = v.id_vente
WHERE v.annule = '0'
  AND v.date_vente BETWEEN (NOW() - INTERVAL 30 DAY) AND NOW()
GROUP BY p.id_produit, p.nom
ORDER BY total_vendu DESC
LIMIT 5;

CREATE OR REPLACE SQL SECURITY INVOKER VIEW vue_produits_expiration_proche AS
SELECT
  p.nom AS produit,
  ls.date_expiration AS date_expiration,
  ls.quantite AS quantite
FROM produits p
JOIN lot_stock ls ON p.id_produit = ls.id_produit
WHERE p.actif = 1
  AND ls.quantite > 0
  AND ls.date_expiration BETWEEN CURDATE() AND (CURDATE() + INTERVAL 30 DAY);

CREATE OR REPLACE SQL SECURITY INVOKER VIEW vue_produits_stock_bas AS
SELECT
  p.nom AS produit,
  COALESCE(SUM(
    CASE
      WHEN ls.quantite > 0 AND (ls.date_expiration IS NULL OR ls.date_expiration > CURDATE())
      THEN ls.quantite
      ELSE 0
    END
  ), 0) AS total_stock,
  COALESCE(p.seuil, 10) AS seuil
FROM produits p
LEFT JOIN lot_stock ls ON p.id_produit = ls.id_produit
WHERE p.actif = 1
GROUP BY p.id_produit, p.nom, p.seuil
HAVING total_stock < COALESCE(p.seuil, 10);

CREATE OR REPLACE SQL SECURITY INVOKER VIEW vue_resume_stock AS
SELECT
  p.nom AS produit,
  COALESCE(SUM(
    CASE
      WHEN ls.quantite > 0 AND (ls.date_expiration IS NULL OR ls.date_expiration > CURDATE())
      THEN ls.quantite
      ELSE 0
    END
  ), 0) AS total_stock
FROM produits p
LEFT JOIN lot_stock ls ON p.id_produit = ls.id_produit
WHERE p.actif = 1
GROUP BY p.id_produit, p.nom;

CREATE OR REPLACE SQL SECURITY INVOKER VIEW vue_produits_disponibles AS
SELECT
  p.id_produit AS id_produit,
  p.nom AS nom_produit,
  p.description AS description,
  p.unite_mesure AS unite_mesure,
  p.code_barre AS code_barre,
  p.prix_unitaire AS prix_vente,
  p.image_produit AS image_produit,
  DATE_FORMAT(p.date_creation, '%d-%m-%Y') AS date_ajout_produit,
  p.actif AS actif,
  ls.id_lot AS id_lot,
  ls.quantite AS quantite,
  DATE_FORMAT(ls.date_approvisionnement, '%d-%m-%Y') AS date_approvisionnement,
  DATE_FORMAT(ls.date_expiration, '%d-%m-%Y') AS date_expiration,
  ls.prix_achat AS prix_achat,
  f.id_fournisseur AS id_fournisseur,
  f.nom AS fournisseur_nom,
  f.contact AS fournisseur_contact,
  f.telephone AS fournisseur_telephone,
  f.email AS fournisseur_email,
  u.id_utilisateur AS id_utilisateur,
  u.nom AS utilisateur_nom,
  u.email AS utilisateur_email
FROM produits p
LEFT JOIN lot_stock ls ON p.id_produit = ls.id_produit
LEFT JOIN fournisseurs f ON ls.fournisseur = f.id_fournisseur
LEFT JOIN utilisateurs u ON ls.id_utilisateur = u.id_utilisateur
WHERE ls.quantite > 0
  AND p.actif = 1
  AND (ls.date_expiration > CURDATE() OR ls.date_expiration IS NULL);
