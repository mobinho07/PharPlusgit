-- Schéma de base propre pour le provisionnement d'une nouvelle pharmacie PharmaPlus (MySQL 8.0)

CREATE TABLE IF NOT EXISTS utilisateurs (
  id_utilisateur INT NOT NULL AUTO_INCREMENT,
  nom VARCHAR(100) DEFAULT NULL,
  email VARCHAR(100) DEFAULT NULL,
  mot_de_passe VARCHAR(255) DEFAULT NULL,
  date_creation DATETIME DEFAULT CURRENT_TIMESTAMP,
  role ENUM('Admin','Vendeur') NOT NULL DEFAULT 'Vendeur',
  username VARCHAR(30) NOT NULL,
  date_modification DATETIME DEFAULT NULL,
  actif TINYINT NOT NULL DEFAULT 1,
  PRIMARY KEY (id_utilisateur),
  UNIQUE KEY uq_utilisateurs_username (username),
  UNIQUE KEY email (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS fournisseurs (
  id_fournisseur INT NOT NULL AUTO_INCREMENT,
  nom VARCHAR(100) NOT NULL,
  contact VARCHAR(100) DEFAULT NULL,
  telephone VARCHAR(20) DEFAULT NULL,
  email VARCHAR(100) DEFAULT NULL,
  PRIMARY KEY (id_fournisseur)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS produits (
  id_produit INT NOT NULL AUTO_INCREMENT,
  nom VARCHAR(100) NOT NULL,
  description TEXT,
  prix_unitaire DECIMAL(10,2) NOT NULL,
  code_barre VARCHAR(50) DEFAULT NULL,
  image_produit VARCHAR(255) DEFAULT NULL,
  date_creation DATETIME DEFAULT CURRENT_TIMESTAMP,
  actif TINYINT(1) DEFAULT 1,
  category VARCHAR(50) DEFAULT NULL,
  seuil INT DEFAULT 10,
  unite_mesure VARCHAR(10) DEFAULT NULL,
  stock_minimum INT DEFAULT 10,
  stock_maximum INT DEFAULT 200,
  delai_livraison_jours INT DEFAULT 7,
  stock_securite_jours INT DEFAULT 14,
  PRIMARY KEY (id_produit)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS lot_stock (
  id_lot INT NOT NULL AUTO_INCREMENT,
  id_produit INT DEFAULT NULL,
  quantite INT NOT NULL,
  date_approvisionnement DATE NOT NULL,
  date_expiration DATE DEFAULT NULL,
  fournisseur INT DEFAULT NULL,
  prix_achat DECIMAL(10,2) DEFAULT NULL,
  id_utilisateur INT DEFAULT NULL,
  PRIMARY KEY (id_lot),
  KEY idx_lot_stock_expiration (date_expiration),
  KEY idx_lot_stock_produit (id_produit),
  KEY idx_lot_stock_fournisseur (fournisseur),
  KEY idx_lot_stock_user (id_utilisateur),
  CONSTRAINT lot_stock_ibfk_1 FOREIGN KEY (id_produit) REFERENCES produits (id_produit),
  CONSTRAINT lot_stock_ibfk_2 FOREIGN KEY (id_utilisateur) REFERENCES utilisateurs (id_utilisateur),
  CONSTRAINT lot_stock_ibfk_3 FOREIGN KEY (fournisseur) REFERENCES fournisseurs (id_fournisseur)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS ventes (
  id_vente INT NOT NULL AUTO_INCREMENT,
  date_vente DATETIME NOT NULL,
  montant_total DECIMAL(10,2) NOT NULL,
  id_utilisateur INT DEFAULT NULL,
  annule CHAR(1) DEFAULT '0',
  date_retour DATETIME DEFAULT NULL,
  annule_par INT DEFAULT NULL,
  motif_annulation VARCHAR(255) DEFAULT NULL,
  PRIMARY KEY (id_vente),
  KEY idx_ventes_date (date_vente),
  KEY idx_ventes_user (id_utilisateur),
  CONSTRAINT ventes_ibfk_1 FOREIGN KEY (id_utilisateur) REFERENCES utilisateurs (id_utilisateur)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS lignes_vente (
  id_ligne_vente INT NOT NULL AUTO_INCREMENT,
  id_vente INT DEFAULT NULL,
  id_lot INT DEFAULT NULL,
  quantite INT NOT NULL,
  prix_unitaire DECIMAL(10,2) NOT NULL,
  date_retour DATETIME DEFAULT NULL,
  type_ligne VARCHAR(50) DEFAULT NULL,
  PRIMARY KEY (id_ligne_vente),
  KEY idx_lignes_vente_vente (id_vente),
  KEY idx_lignes_vente_lot (id_lot),
  CONSTRAINT lignes_vente_ibfk_1 FOREIGN KEY (id_vente) REFERENCES ventes (id_vente),
  CONSTRAINT lignes_vente_ibfk_2 FOREIGN KEY (id_lot) REFERENCES lot_stock (id_lot)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS stock_mouvements (
  id_mouvement INT NOT NULL AUTO_INCREMENT,
  id_lot INT DEFAULT NULL,
  quantite INT NOT NULL,
  type_mouvement VARCHAR(20) DEFAULT NULL,
  date_mouvement DATETIME NOT NULL,
  id_utilisateur INT DEFAULT NULL,
  raison VARCHAR(100) DEFAULT 'vente',
  PRIMARY KEY (id_mouvement),
  KEY idx_sm_lot (id_lot),
  KEY idx_sm_user (id_utilisateur),
  KEY idx_sm_date (date_mouvement),
  CONSTRAINT stock_mouvements_ibfk_1 FOREIGN KEY (id_lot) REFERENCES lot_stock (id_lot),
  CONSTRAINT stock_mouvements_ibfk_2 FOREIGN KEY (id_utilisateur) REFERENCES utilisateurs (id_utilisateur)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS historique_prix (
  id_historique INT NOT NULL AUTO_INCREMENT,
  id_produit INT NOT NULL,
  ancien_prix DECIMAL(10,2) DEFAULT NULL,
  nouveau_prix DECIMAL(10,2) DEFAULT NULL,
  date_modification DATETIME DEFAULT CURRENT_TIMESTAMP,
  modifie_par INT DEFAULT NULL,
  motif VARCHAR(255) DEFAULT NULL,
  PRIMARY KEY (id_historique),
  KEY idx_hp_prod (id_produit),
  KEY idx_hp_user (modifie_par),
  CONSTRAINT historique_prix_ibfk_1 FOREIGN KEY (id_produit) REFERENCES produits (id_produit),
  CONSTRAINT historique_prix_ibfk_2 FOREIGN KEY (modifie_par) REFERENCES utilisateurs (id_utilisateur)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS annulations_partielles (
  id_annulation INT NOT NULL AUTO_INCREMENT,
  id_vente INT NOT NULL,
  montant_rembourse DECIMAL(10,2) DEFAULT NULL,
  date_annulation DATETIME DEFAULT CURRENT_TIMESTAMP,
  id_utilisateur INT DEFAULT NULL,
  motif VARCHAR(255) DEFAULT NULL,
  PRIMARY KEY (id_annulation),
  KEY idx_ap_vente (id_vente),
  KEY idx_ap_user (id_utilisateur),
  CONSTRAINT annulations_partielles_ibfk_1 FOREIGN KEY (id_vente) REFERENCES ventes (id_vente),
  CONSTRAINT annulations_partielles_ibfk_2 FOREIGN KEY (id_utilisateur) REFERENCES utilisateurs (id_utilisateur)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS parametres (
  id_param INT NOT NULL AUTO_INCREMENT,
  nom VARCHAR(30) NOT NULL,
  valeur VARCHAR(255) NOT NULL,
  date_creation DATETIME DEFAULT CURRENT_TIMESTAMP,
  date_modification DATETIME DEFAULT CURRENT_TIMESTAMP,
  modifie_par INT DEFAULT NULL,
  PRIMARY KEY (id_param),
  KEY idx_param_user (modifie_par),
  CONSTRAINT parametres_ibfk_1 FOREIGN KEY (modifie_par) REFERENCES utilisateurs (id_utilisateur)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE OR REPLACE SQL SECURITY INVOKER VIEW v_stock AS
SELECT
  p.nom AS nom,
  SUM(ls.quantite) AS quantite,
  DATE_FORMAT(ls.date_expiration, '%d-%m-%Y') AS date_expiration,
  ls.prix_achat AS prix_achat,
  ls.fournisseur AS fournisseur
FROM produits p
JOIN lot_stock ls ON p.id_produit = ls.id_produit
WHERE ls.quantite > 0
GROUP BY p.nom, ls.date_expiration, ls.prix_achat, ls.fournisseur;

CREATE OR REPLACE SQL SECURITY INVOKER VIEW vue_declassements AS
SELECT
  s.id_mouvement AS id_mouvement,
  p.nom AS produit,
  s.quantite AS quantite,
  s.date_mouvement AS date_mouvement,
  s.raison AS raison
FROM stock_mouvements s
JOIN lot_stock l ON s.id_lot = l.id_lot
JOIN produits p ON l.id_produit = p.id_produit
WHERE LOWER(s.raison) = 'declassement';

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
