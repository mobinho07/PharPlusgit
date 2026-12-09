# PharmaPlus — Guide du projet à l'état actuel

## 1. Présentation

PharmaPlus est une application web de gestion pharmaceutique (caisse POS, gestion de stock par lots, suivi des expirations FEFO, fournisseurs, tableau de bord décisionnel, reporting CSV, réapprovisionnement intelligent et prévision des ventes par Machine Learning).

L'application est construite avec **Python / Flask**, **MySQL 8.0** (`PyMySQL`) et un frontend **HTML / CSS / JavaScript Vanilla** servi directement par Flask (avec Chart.js embarqué en local).

État couvert par ce guide :
- **Branche active** : `mysql-version` (après migration depuis SQL Server / `pyodbc` vers MySQL) ;
- **Serveur unifié** : Flask sert directement les pages (`baseP/templates/`) et les fichiers statiques (`baseP/static/`) ainsi que les 24 blueprints API (`/api/*`) ;
- **Corrections métier appliquées** : transactions verrouillées (`FOR UPDATE`), FEFO sans lots expirés, vues SQL corrigées (exclusion des ventes annulées et du stock périmé), agrégation `/api/dashboard/summary`, prévision ML `Ridge` sur calendrier continu avec cache serveur, et alignement du modèle de rôles `Admin` / `Vendeur` ;
- **Feuille de route cible** : passage au modèle multi-pharmacie `SuperAdmin` / `Admin` / `Vendeur` inspiré de **KelasiPlus**.

---

## 2. Architecture générale

```text
Navigateur (http://127.0.0.1:5000)
   |-- Pages HTML servies par Flask (baseP/templates/*.html)
   |-- Assets statiques (/static/css, /static/js, /static/img, /static/vendor)
   |-- Appels REST même origine (/api/*) [fallback :5000 si servi via :5500]
   v
Serveur Flask (Server/app.py - port 5000)
   |-- Routes Frontend (/, /<page>.html, alias /dashboard, /pos, ...)
   |-- 24 Blueprints API (/api/*)
   |-- Moteur de prévision ML (Server/routes/prevision.py - Ridge + cache 5 min)
   |-- Journalisation client (/api/logs -> Server/logs/pharplus_YYYYMMDD.log)
   |-- Maintenance Git (/api/system/version, /api/system/update)
   v
Couche Base de Données (Server/database.py - PyMySQL DictCursor)
   `-- Base MySQL `pharmaplus` : 9 tables InnoDB + 8 vues SQL
```

### Structure réelle du projet

```text
PharPlusgit/
├── DOC_GUIDE_PROJET_ETAT_ACTUEL.md        # Ce guide complet de référence
├── README.md                              # Présentation générale
├── pharmaplus_20260410-232635.sql         # Dump SQL historique de référence
├── requirements.txt                       # Freeze global historique (à nettoyer)
├── baseP/                                 # Frontend servi directement par Flask
│   ├── templates/                         # 9 pages HTML
│   │   ├── login.html
│   │   ├── index.html                     # Caisse POS / Module Vente
│   │   ├── dashboard.html                 # Tableau de bord KPI + ML
│   │   ├── products_admin.html            # Produits, lots, mouvements, prix
│   │   ├── suppliers_admin.html           # Fournisseurs (CRUD + cascade)
│   │   ├── reporting.html                 # 8 rapports + export CSV
│   │   ├── reapprov.html                  # Réapprovisionnement intelligent
│   │   ├── users_admin.html               # Gestion des utilisateurs
│   │   └── settings.html                  # Paramètres & mise à jour Git
│   └── static/
│       ├── css/                           # app.css, admin.css
│       ├── img/                           # Logos Mobisoft, avatar
│       ├── js/                            # 12 scripts métier & utilitaires
│       └── vendor/                        # chartjs + chartjs-datalabels (locaux)
├── Server/                                # Backend Flask
│   ├── app.py                             # Point d'entrée Flask (pages + API)
│   ├── config.py                          # Configuration MySQL
│   ├── database.py                        # Context managers PyMySQL
│   ├── requirements.txt                   # Dépendances backend exactes
│   ├── migrations/
│   │   ├── 001_fix_business_views_and_schema.sql
│   │   └── apply_migrations.py            # Exécuteur idempotent des migrations
│   ├── routes/                            # 24 modules Blueprint
│   └── logs/                              # Logs journaliers API client
└── _quarantaine/                          # Anciens fichiers archivés (hors prod)
```

---

## 3. Démarrage, installation et URLs

### Prérequis
- Python 3.12+ (environnement virtuel `.venv` présent à la racine)
- MySQL Server 8.0+ avec une base `pharmaplus`

### Installation et migrations

```powershell
# 1. Installer les dépendances backend
.\.venv\Scripts\python.exe -m pip install -r Server\requirements.txt

# 2. Appliquer les migrations SQL idempotentes (vues + contraintes)
.\.venv\Scripts\python.exe Server\migrations\apply_migrations.py

# 3. Lancer le serveur unifié Flask (pages + API)
.\.venv\Scripts\python.exe Server\app.py
```

### URLs principales (servies directement par Flask)

| Page / Service | URL principale | Alias disponibles |
|---|---|---|
| Accueil (redirection) | `http://127.0.0.1:5000/` | Redirige vers `/login.html` |
| Connexion | `http://127.0.0.1:5000/login.html` | `/login` |
| Caisse POS (Vente) | `http://127.0.0.1:5000/index.html` | `/pos`, `/vente` |
| Tableau de bord | `http://127.0.0.1:5000/dashboard.html` | `/dashboard` |
| Produits & Lots | `http://127.0.0.1:5000/products_admin.html` | `/produits` |
| Fournisseurs | `http://127.0.0.1:5000/suppliers_admin.html` | `/fournisseurs` |
| Reporting & CSV | `http://127.0.0.1:5000/reporting.html` | `/reporting`, `/rapports` |
| Réapprovisionnement | `http://127.0.0.1:5000/reapprov.html` | `/reapprov`, `/reapprovisionnement` |
| Utilisateurs | `http://127.0.0.1:5000/users_admin.html` | `/utilisateurs` |
| Paramètres & MAJ | `http://127.0.0.1:5000/settings.html` | `/settings`, `/parametres` |
| Santé API | `http://127.0.0.1:5000/api/health` | — |

> **Compatibilité Live Server (`:5500`)** : tous les scripts frontend détectent automatiquement le port. Sur `:5000`, ils appellent `/api/...` en même origine ; sur `:5500`, ils ciblent automatiquement `http://127.0.0.1:5000/api/...`.

---

## 4. Modèle de rôles : État actuel et Architecture cible (inspirée de KelasiPlus)

### 4.1 État actuel (`Admin` / `Vendeur` — Sécurité P0 active)

La table `utilisateurs` utilise `role ENUM('Admin', 'Vendeur')` et **tous les mots de passe sont hashés avec Werkzeug** (aucun fallback en clair).

L'authentification et le RBAC sont centralisés dans `Server/security.py` (inspiré de `KelasiPlus/backend/security.py`) :
- **Jetons signés** : `POST /api/auth/login` émet un jeton signé (`itsdangerous.URLSafeTimedSerializer`, TTL configurable via `PHARMAPLUS_TOKEN_TTL_SECONDS`, défaut 12h), révocable par `POST /api/auth/logout`.
- **RBAC `deny-by-default`** : toute route `/api/*` non explicitement déclarée dans `_policy_rules()` est refusée (`403`). Seuls `/api/health`, `/api/auth/login` et `/api/auth/logout` sont publics.
- **Vérification active en base** : chaque requête vérifie que l'utilisateur est toujours `actif = 1` et utilise son rôle en base.
- **Anti-usurpation** : `id_utilisateur` sur les écritures (`saleMvt`, `lots`, `price2`) est dérivé côté serveur depuis le jeton authentifié (`current_user_id()`).
- **Vérification admin POS** : le PIN en dur côté client a été remplacé par `POST /api/auth/verify-admin`.
- **Protection frontend** : `auth_guard.js` injecte `Authorization: Bearer <token>`, vérifie `/api/auth/me`, redirige vers `/login.html` sur `401`, masque les menus Admin aux `Vendeur` et fournit `window.escHtml()` contre les XSS.

| Rôle | Périmètre fonctionnel autorisé |
|---|---|
| `Admin` | Gestion complète de la pharmacie : produits, lots, prix, fournisseurs, utilisateurs, dashboard, reporting, réapprovisionnement, annulations/retours, paramètres (`PHARMAPLUS_ALLOW_GIT_UPDATE=0` par défaut) |
| `Vendeur` | Caisse POS uniquement (`/index.html`, `/api/master/list`, `/api/saleMvt/vente`, `/api/lots/for-sale`, `/api/auth/me`, `/api/auth/verify-admin`) |

### 4.2 Architecture Multi-Pharmacie ACTIVE : `SuperAdmin` / `Admin` / `Vendeur` (inspirée de KelasiPlus)

PharmaPlus implémente désormais l'architecture multi-pharmacies isolées calquée sur **KelasiPlus** :

- **`Server/core/master_schema.py`** : crée idempotentement la base Master `pharmaplus_master` (`pharmacies`, `master_users`, `audit_logs`), enregistre la pharmacie historique `LEGACY` (`pharmaplus`), crée le `SuperAdmin` bootstrap (`superadmin`) et synchronise les comptes existants.
- **`Server/core/database_router.py` + `Server/database.py`** : valide strictement les noms de bases (`^[A-Za-z0-9_]{1,64}$`, préfixe `pharmaplus_pharma_` ou `LEGACY`) et route automatiquement `get_db_cursor()` vers la base de la pharmacie active (`g.pharmacy["database_name"]`).
- **`Server/core/pharmacy_context.py`** : verrouille chaque `Admin` et `Vendeur` sur son `pharmacy_id` authentifié (toute tentative d'usurpation via `X-Pharmacy-Id` est rejetée en `403`) ; seul le `SuperAdmin` peut sélectionner une pharmacie active.
- **`Server/core/pharmacy_provisioning.py`** : provisionne automatiquement une base `pharmaplus_pharma_<code>` à partir de `Server/migrations/pharmacy_base_schema.sql` (10 tables + 8 vues `SQL SECURITY INVOKER` + synchronisation des utilisateurs locaux), gérant le cycle `PENDING → PROVISIONING → CONFIGURING → READY` (et `PROVISIONING_FAILED` + retry).
- **`Server/routes/superadmin.py`** (`/api/superadmin/*`) : console complète réservée au `SuperAdmin` (`overview`, CRUD pharmacies, provisionnement, suspension/réactivation, archivage logique/restauration, gestion des Admins, journal d'audit Master).
- **Changement de mot de passe obligatoire** (`POST /api/auth/change-password` + `baseP/templates/change_password.html`) : tout compte créé ou réinitialisé (`must_change_password = 1`) est bloqué en `403 PASSWORD_CHANGE_REQUIRED` sur le métier jusqu'au changement ; pour l'`Admin` d'une pharmacie en `CONFIGURING`, cette étape fait passer la pharmacie à **`READY`**.
- **Interfaces dédiées** : `baseP/templates/superadmin.html` (`/superadmin`) et `baseP/templates/change_password.html` (`/change-password`, `/mot-de-passe`).

```text
Navigateur
   |-- Authorization: Bearer <token> (ou session HttpOnly)
   v
API Flask (Server/app.py)
   |-- security.py          : authentification, changement MDP obligatoire, RBAC par défaut (deny-by-default)
   |-- pharmacy_context.py  : résolution stricte de la pharmacie courante (pharmacy_id)
   |-- blueprints/routes    : POS, Produits/Lots, Fournisseurs, Dashboard, Reporting, Réapprov, ML
   v
Database Router (inspiré de KelasiPlus)
   |-- Base Master (`pharmaplus_master`) : pharmacies, utilisateurs globaux, licences/modules, audit
   `-- Base Pharmacie (`pharmaplus_pharma_<code>`) : produits, lot_stock, ventes, lignes_vente, fournisseurs, stock_mouvements...
```

#### Matrice des rôles cible

| Rôle | Responsabilités principales |
|---|---|
| `SuperAdmin` | Gestion du parc de pharmacies (CRUD, suspension, archivage/restauration), création des comptes `Admin` par pharmacie, provisioning automatique des bases pharmacies, supervision globale et maintenance des schémas |
| `Admin` | Administration de **sa propre pharmacie uniquement** (produits, lots, prix, fournisseurs, rapports, paramètres) et création/gestion des comptes `Vendeur` de sa pharmacie |
| `Vendeur` | Exploitation quotidienne en caisse POS sur **sa propre pharmacie uniquement** (ventes, consultation stock disponible) |

#### Règles structurantes (calquées sur KelasiPlus)
1. **Isolation stricte par pharmacie** : chaque `Admin` et `Vendeur` est attaché à son `pharmacy_id` authentifié ; aucun header client ne permet d'usurper une autre pharmacie.
2. **Hiérarchie de création des comptes** :
   - Le rôle `SuperAdmin` ne peut jamais être attribué via `/api/users` ;
   - Seul le `SuperAdmin` crée et administre les pharmacies ainsi que leurs comptes `Admin` ;
   - Un `Admin` ne peut créer/gérer que des comptes `Vendeur` rattachés à sa propre pharmacie.
3. **Cycle de vie d'une pharmacie** :
   ```text
   PENDING -> PROVISIONING -> CONFIGURING -> READY
                       `----> PROVISIONING_FAILED -> retry -> PENDING
   ```
   - Une pharmacie suspendue ou archivée bloque la connexion de ses utilisateurs.
   - Une base `LEGACY` (`pharmaplus` actuelle) est conservée pour assurer la continuité lors de la bascule.
4. **Mot de passe initial / réinitialisé** : impose un changement de mot de passe obligatoire avant tout accès métier (`must_change_password`).

---

## 5. Base de données MySQL (`pharmaplus`)

### 5.1 Inventaire des 9 tables InnoDB

| Table | Clé primaire | Clés étrangères | Rôle métier & colonnes principales |
|---|---|---|---|
| `produits` | `id_produit` | — | Catalogue produits (`nom`, `description`, `prix_unitaire`, `code_barre`, `image_produit`, `actif`, `category`, `seuil`, `unite_mesure`, `stock_minimum`, `stock_maximum`, `delai_livraison_jours`, `stock_securite_jours`, `date_creation`). |
| `lot_stock` | `id_lot` | `id_produit → produits`, `fournisseur → fournisseurs`, `id_utilisateur → utilisateurs` | Lots physiques en stock (`quantite` restante, `date_approvisionnement`, `date_expiration`, `prix_achat`). Index sur `id_produit` et `date_expiration`. |
| `fournisseurs` | `id_fournisseur` | — | Référentiel fournisseurs (`nom`, `contact`, `telephone`, `email`). |
| `ventes` | `id_vente` | `id_utilisateur → utilisateurs` | En-têtes de ventes (`date_vente`, `montant_total`, `annule` `'0'`/`'1'`, `date_retour`, `annule_par`, `motif_annulation`). Index sur `date_vente`. |
| `lignes_vente` | `id_ligne_vente` | `id_vente → ventes`, `id_lot → lot_stock` | Détail par lot vendu (`quantite`, `prix_unitaire` capturé au moment de la vente, `date_retour`, `type_ligne`). |
| `stock_mouvements` | `id_mouvement` | `id_lot → lot_stock`, `id_utilisateur → utilisateurs` | Journal d'audit de tous les mouvements (`quantite`, `type_mouvement` : `entree`, `sortie`, `ajustement`, `retour`, `annulation vente`, `Modification Stock`, `date_mouvement`, `raison`). |
| `historique_prix` | `id_historique` | `id_produit → produits`, `modifie_par → utilisateurs` | Traçabilité des changements de prix (`ancien_prix`, `nouveau_prix`, `date_modification`, `motif`). |
| `annulations_partielles` | `id_annulation` | `id_vente → ventes`, `id_utilisateur → utilisateurs` | Historique des retours partiels clients (`montant_rembourse`, `date_annulation`, `motif`). |
| `utilisateurs` | `id_utilisateur` | — | Comptes applicatifs (`nom`, `username` **UNIQUE**, `email` **UNIQUE**, `mot_de_passe` `VARCHAR(255)`, `role ENUM('Admin','Vendeur')`, `actif`, `date_creation`, `date_modification`). |
| `parametres` | `id_param` | `modifie_par → utilisateurs` | Paramètres clé/valeur de l'application (`nom`, `valeur`, ex. `auto_refresh = 'Y'`). |

*(Total : 10 tables de base incluant `parametres`.)*

### 5.2 Inventaire des 8 vues SQL

| Vue SQL | Définition métier (après migration `001`) | Utilisée par |
|---|---|---|
| `vue_produits_disponibles` | Jointure `produits` + `lot_stock` + `fournisseurs` + `utilisateurs` pour les lots vendables (`actif=1`, `quantite > 0`, non expiré ou sans date). | `masterView.py` (catalogue POS) |
| `vue_ventes_30_jours` | CA journalier sur 30 jours, **ventes annulées exclues (`annule='0'`)**. | `dashboard.py` |
| `vue_top_produits_vendus` | Top 5 produits en quantité vendue sur 30 jours, **ventes annulées exclues (`annule='0'`)**. | `dashboard.py` |
| `vue_produits_expiration_proche` | Lots actifs en stock (`quantite > 0`) expirant entre aujourd'hui et +30 jours. | `dashboard.py` |
| `vue_produits_stock_bas` | Produits actifs dont la somme du stock **non expiré** est inférieure à `COALESCE(seuil, 10)` (`LEFT JOIN` : inclut les ruptures totales à 0). | `dashboard.py` |
| `vue_resume_stock` | Total du stock **non expiré** par produit actif (`LEFT JOIN`). | `dashboard.py` |
| `vue_declassements` | Mouvements de stock dont `raison = 'declassement'`. | Consultation SQL / Reporting |
| `v_stock` | Agrégation historique par produit/expiration/prix/fournisseur (`quantite > 0`). | `products.py` (legacy) |

### 5.3 Migrations SQL (`Server/migrations/`)

- `Server/migrations/001_fix_business_views_and_schema.sql` : agrandit `utilisateurs.mot_de_passe` à `VARCHAR(255)` et recrée les 6 vues principales en `SQL SECURITY INVOKER` (sans `DEFINER` dépendant de la machine).
- `Server/migrations/apply_migrations.py` : exécute la migration de façon idempotente, garantit l'existence des 4 colonnes de réapprovisionnement sur `produits` et ajoute l'index `UNIQUE` sur `utilisateurs.username`.

---

## 6. Inventaire complet de l'API Backend (24 Blueprints)

### 6.1 Modules actifs (utilisés par le frontend actuel)

| Blueprint | Fichier | Préfixe | Endpoints | Rôle métier |
|---|---|---|---|---|
| `auth_api` | `routes/auth_api.py` | `/api/auth` | `POST /login` | Authentification utilisateur (`username` / `password`) contre `utilisateurs` (`actif=1`). |
| `master` | `routes/masterView.py` | `/api/master` | `GET /list` | Retourne `vue_produits_disponibles` pour alimenter la caisse POS. |
| `saleMvt` | `routes/saleMvt.py` | `/api/saleMvt` | `POST /vente`<br>`POST /annuler`<br>`POST /retour` | Enregistrement de vente atomique (`FOR UPDATE`, contrôle actif/stock/expiration), annulation complète, retour partiel avec réintégration stock et mouvements. |
| `dashboard` | `routes/dashboard.py` | `/api/dashboard` | `GET /summary`<br>`POST /query` | 19 requêtes KPI/graphes/alertes : `/summary` agrège tout en 1 seule connexion DB ; `/query` conserve la compatibilité par nom unitaire. |
| `forecast_bp` | `routes/prevision.py` | `/api/forecast` | `GET /sales` (`?refresh=1`) | Prévision des ventes (CA + nb ventes) à J+1, 7j et 30j via régression `Ridge` + cache mémoire 5 min. |
| `products2` | `routes/products2.py` | `/api/products2` | `GET /ping`<br>`GET ""`<br>`GET /<id>`<br>`POST ""`<br>`PUT /<id>`<br>`PATCH /<id>/status`<br>`GET /by-barcode/<code>` | CRUD produits moderne, recherche filtrée (`search`, `active`, `category`, `limit`), activation/désactivation, lookup code-barres. |
| `lots` | `routes/lots.py` | `/api/lots` | `GET ""`<br>`GET /for-sale`<br>`POST ""`<br>`PUT /<id>` | Liste des lots d'un produit, sélection FEFO excluant les lots expirés, approvisionnement (crée un mouvement `entree`), ajustement de lot (`FOR UPDATE` + mouvement `ajustement`). |
| `stock2` | `routes/stock2.py` | `/api/stock2` | `GET /movements` | Historique paginé (`limit`) des mouvements de stock par `product_id` ou `lot_id`. |
| `price2` | `routes/price2.py` | `/api/price2` | `GET /history`<br>`POST /change` | Historique des prix et mise à jour de `produits.prix_unitaire` avec insertion dans `historique_prix`. |
| `fournisseurs` | `routes/fournisseurs.py` | `/api/fournisseurs` | `GET /list`<br>`GET /<id>`<br>`GET /search`<br>`POST ""`<br>`PUT /<id>`<br>`DELETE /<id>?cascade=0\|1` | CRUD complet fournisseurs, recherche multi-champs, blocage `409` si lié à des lots (ou détachement `cascade=1`). |
| `reporting` | `routes/reporting.py` | `/api/reporting` | `GET /reports`<br>`POST /query` | 8 rapports filtrables par période (`date_from`, `date_to`) : ventes/jour, ventes/mois, top produits, marge brute/mois, approvisionnements/fournisseur, mouvements, déclassements/ajustements, lots à expiration. |
| `reapprovisionnement` | `routes/reapprov.py` | `/api/reapprov` | `GET /suggestions` | Calcul des suggestions de commande par produit actif (stock valide vs stock expiré, conso 30j, jours restants, qté recommandée, niveau d'urgence). |
| `users_api` | `routes/users_api.py` | `/api/users` | `GET /list`<br>`POST /create`<br>`PUT /update/<id>`<br>`POST /reset_password/<id>` | Gestion des utilisateurs (`Admin` / `Vendeur`), filtre `q`/`role`/`actif`, unicité `username`, hash Werkzeug. |
| `logs_api` | `routes/logs_api.py` | `/api/logs` | `POST ""` | Reçoit les logs batch (`lines`) ou unitaires (`line`) depuis `api_logger.js` et écrit dans `Server/logs/pharplus_YYYYMMDD.log`. |
| `system_bp` | `routes/checkupdate.py` | `/api/system` | `GET /version`<br>`POST /update` | Retourne le hash Git et la branche active ; déclenche `git pull origin <branche>` + `pip install -r Server/requirements.txt`. |

### 6.2 Modules legacy / historiques (conservés pour rétrocompatibilité, candidats à consolidation)

| Blueprint | Fichier | Préfixe | Endpoints | Remarque |
|---|---|---|---|---|
| `products` | `routes/products.py` | `/api/products` | `POST /stock` | Remplacé par `/api/products2` + `/api/lots`. |
| `productmgt` | `routes/productmgt.py` | `/api/productmgt` | `POST/PUT/DELETE /produit`<br>`PUT /prix` | Remplacé par `/api/products2` + `/api/price2` (suppression protégée en soft-delete si ventes liées). |
| `sales` | `routes/sales.py` | `/api/sales` | `POST /top-sold` | Remplacé par `/api/reporting/query` (`top_products`). Bug `DictCursor` corrigé. |
| `stock` | `routes/stock.py` | `/api/stock` | `POST /movements` | Remplacé par `GET /api/stock2/movements`. |
| `modStock` | `routes/modStock.py` | `/api/modStock` | `POST/PUT /stock` | Remplacé par `/api/lots`. |
| `qte_stock` | `routes/qte_stock_lot.py` | `/api/qteStockLot` | `POST /lot_stock` | Requête simple de stock par lot au-dessus d'un seuil. |
| `produitVendu` | `routes/topProduitVendu.py` | `/api/produitVendu` | `POST /list`<br>`POST /resultat` | Liste des ventes et synthèse produits vendus (ventes annulées désormais exclues). |
| `expire` | `routes/produit_expiration.py` | `/api/expire` | `POST /produit` | Lots en stock expirant dans les `nbJours` jours. |
| `users` | `routes/users.py` | `/api/users2` | `GET/POST /`<br>`PUT/DELETE /<id>`<br>`PUT /<id>/password` | Doublon REST de `/api/users` (`users_api.py`). |

---

## 7. Inventaire complet du Frontend (`baseP/`)

### 7.1 Pages HTML (`baseP/templates/`)

| Page | CSS | Scripts JS chargés | Fonctionnalités principales |
|---|---|---|---|
| `login.html` | `admin.css` | `api_logger.js`, `login.js` | Authentification, stockage `auth_user` / `user_id` / `user_name` / `user_role` dans `localStorage`, redirection vers `dashboard.html`. |
| `index.html` | `app.css` | `nav.js`, `script.js` | Caisse POS : recherche par nom (autocomplétion FEFO) ou code-barres, clavier numérique, contrôle du stock lot, mise en attente de paniers, validation paiement (`POST /api/saleMvt/vente`), modale PIN pour remise/modification/retrait. |
| `dashboard.html` | `app.css` | `chart.umd.min.js`, `chartjs-plugin-datalabels.min.js`, `api_logger.js`, `dashboard.js`, `nav.js` | 9 KPI + 3 cartes prévision ML + 7 graphiques Chart.js + 3 listes d'alertes (expirations 30j, stock bas, résumé stock) + auto-refresh 30s (1 requête agrégée) + prévision toutes les 5 min. |
| `products_admin.html` | `admin.css` | `nav.js`, `products_admin.js` | Fiche produit CRUD, filtrage actif/catégorie/recherche, gestion des lots (création/modification), historique des mouvements et historique des prix. |
| `suppliers_admin.html` | `admin.css` | `suppliers_admin.js`, `nav.js` | CRUD fournisseurs, recherche instantanée (debounce 250ms), modale de suppression sécurisée avec option détachement `cascade=1`. |
| `reporting.html` | `app.css` | `reporting.js`, `nav.js` | Sélecteur de 8 rapports + plage de dates + rendu tableau échappé + téléchargement CSV (`;` UTF-8). |
| `reapprov.html` | `app.css` | `reapprov.js`, `nav.js` | Tableau priorisé par urgence (`CRITIQUE`, `URGENT`, `A_COMMANDER`, `A_SURVEILLER`, `OK`) avec stock valide, stock expiré signalé, conso/jour, jours restants et quantité recommandée. |
| `users_admin.html` | `admin.css` | `users_admin.js`, `nav.js` | Liste filtrable par recherche/rôle (`Admin`/`Vendeur`)/statut, création utilisateur, activation/désactivation, réinitialisation mot de passe. |
| `settings.html` | `admin.css` | `nav.js`, `parametres.js` | Affichage version/branche Git et bouton de mise à jour système (`POST /api/system/update`) + formulaire paramètres globaux (UI). |

### 7.2 Scripts transverses (`baseP/static/js/`)

- `nav.js` : met en surbrillance l'onglet actif (compatible `.html` et alias Flask), affiche la pastille utilisateur connecté et injecte le bouton **Déconnexion**.
- `api_logger.js` : enveloppe `window.fetch`, enfile les requêtes/réponses/erreurs et les envoie par lots toutes les 15s à `/api/logs`.
- `auth_guard.js` : squelette de garde d'authentification (en attente de l'implémentation JWT + `/api/auth/me` dans la phase sécurité).

---

## 8. Logiques métier détaillées

### 8.1 Cycle de vente, FEFO et gestion de stock
1. Le catalogue POS (`GET /api/master/list`) lit `vue_produits_disponibles`, ne retournant que les lots actifs, en stock (`quantite > 0`) et non expirés.
2. En recherche nom ou code-barres, le frontend trie en **FEFO** (expiration la plus proche en premier) et bloque tout ajout dépassant la quantité disponible du lot.
3. Lors de la validation (`POST /api/saleMvt/vente`) :
   - Validation stricte des entiers (`id_lot > 0`, `quantite > 0`) ;
   - Verrouillage pessimiste de chaque lot (`SELECT ... FOR UPDATE`) ;
   - Vérification produit actif (`actif = 1`), stock suffisant et date d'expiration non dépassée ;
   - Décrémentation de `lot_stock.quantite`, insertion dans `lignes_vente`, écriture dans `stock_mouvements` (`sortie`), mise à jour de `ventes.montant_total` dans une transaction unique (avec `rollback()` explicite en cas d'erreur).
4. **Annulation** (`POST /api/saleMvt/annuler`) : verrouille la vente (`FOR UPDATE`), empêche la double annulation, réintègre le stock des lots, enregistre des mouvements `'annulation vente'` et marque `ventes.annule = '1'`.
5. **Retour partiel** (`POST /api/saleMvt/retour`) : valide `0 < qte_retour <= quantite_vendue`, réintègre le stock, ajuste/supprime la ligne, recalcule `ventes.montant_total` et trace dans `annulations_partielles`.

### 8.2 Réapprovisionnement intelligent (`GET /api/reapprov/suggestions`)
Pour chaque produit actif :
- `stock_actuel` = somme des lots positifs **non expirés** (les lots périmés sont isolés dans `stock_expire`) ;
- `conso_jour` = `quantite_vendue_30j / 30` (ventes non annulées des 30 derniers jours) ;
- `jours_restants` = `stock_actuel / conso_jour` (ou `NULL` si aucune vente sur 30j) ;
- `quantite_recommandee` = $\max\left(0,\ \lceil \max(\text{conso\_jour} \times (\text{délai} + \text{sécurité}),\ \text{stock\_minimum}) - \text{stock\_actuel} \rceil\right)$ ;
- Classification d'urgence par ordre de priorité : `CRITIQUE` (`stock_actuel <= stock_minimum`) → `URGENT` (`jours_restants <= delai_livraison_jours`) → `A_COMMANDER` (`jours_restants <= delai + securite`) → `A_SURVEILLER` (aucune vente 30j) → `OK`.

### 8.3 Prévision des ventes ML (`GET /api/forecast/sales`)
- Agrège les ventes non annulées par jour et réindexe sur un **calendrier continu** (les jours sans vente valent `0`), sur une fenêtre glissante maximale de 365 jours ;
- Construit les variables explicatives : `day_index` (jours calendaires réels), encodage **one-hot** des 7 jours de la semaine (`dow_0..dow_6`) et encodage **cyclique** du mois ($\sin(2\pi m/12)$, $\cos(2\pi m/12)$) ;
- Entraîne deux régressions linéaires régularisées (`Ridge(alpha=1.0)`) pour prédire `ca_prevu` et `ventes_prevues` sur les 30 prochains jours à partir de `max(today, last_history_date)` ;
- Résultat mis en cache en mémoire pendant **5 minutes** (`?refresh=1` force le recalcul).

---

## 9. Historique des correctifs métier appliqués & Prochaines étapes

### Correctifs métier déjà livrés
- **SQL & Vues** : `utilisateurs.mot_de_passe` passé en `VARCHAR(255)`, unicité sur `username`, exclusion des ventes annulées dans `vue_ventes_30_jours` et `vue_top_produits_vendus`, exclusion des lots vides/expirés dans `vue_produits_expiration_proche` et `vue_produits_stock_bas` (avec `LEFT JOIN`), portabilité `SQL SECURITY INVOKER`.
- **Calculs & Transactions** : correction de `repartition_categorie_30j` (`lv.quantite * lv.prix_unitaire`), tri chronologique réel d'`alertes_expiration_30j`, calcul des achats fournisseurs basé sur les entrées initiales (`stock_mouvements` `'entree'`), validation `quantite > 0` + verrouillage `FOR UPDATE` dans `saleMvt.py` et `lots.py`, exclusion des lots expirés dans `/api/lots/for-sale` et `/api/reapprov/suggestions`, correction `DictCursor` dans `sales.py`, noms de tables en minuscules pour compatibilité Linux MySQL, branche dynamique dans `checkupdate.py`.
- **Performance & ML** : endpoint agrégé `GET /api/dashboard/summary` (1 requête au lieu de 19), modèle ML `Ridge` sur calendrier continu avec cache 5 min, rafraîchissement forecast frontend passé de 10s à 5 min.
- **Serveur unifié & UI** : Flask sert directement `baseP/templates` et `baseP/static`, `API_BASE` dynamique dans tous les scripts JS, Chart.js chargé localement depuis `/static/vendor/`, correction du lien `reapprov.html`, ajout de `/api/products2/ping`, alignement des rôles `Admin`/`Vendeur`.

### Correctifs Sécurité P0 & UI déjà livrés
- **Configuration & Hygiène Git** : `.env` (gitignored) + `.env.example` + `.gitignore` complet ; retrait des logs, `.zip` et `.pyc` de l'index Git ; suppression du mot de passe MySQL en dur dans `Server/config.py` ; `FLASK_DEBUG=0` et `PHARMAPLUS_ALLOW_GIT_UPDATE=0` par défaut.
- **Authentification & RBAC** : migration `003_hash_all_passwords.py` (zéro mot de passe en clair en base), suppression du fallback en clair dans `auth_api.py`, jetons signés + révocation (`logout`) + `GET /api/auth/me` + `POST /api/auth/verify-admin`, middleware `Server/security.py` `deny-by-default`, `id_utilisateur` dérivé serveur, blocage auto-désactivation Admin, assainissement des logs dans `logs_api.py` et `api_logger.js`.
- **Frontend & UI** : navbar Jinja2 unifiée `_navbar.html`, `auth_guard.js` actif sur toutes les pages protégées, échappement XSS sur tous les `innerHTML`, correction des débordements à `1280×800`, migration `002_fix_utf8_encoding.py` (49 lignes mojibake nettoyées).

### Architecture Multi-Pharmacie (`SuperAdmin` / `Admin` / `Vendeur`) livrée
- Base Master `pharmaplus_master`, `DatabaseRouter`, `pharmacy_context.py`, `PharmacyProvisioningService` (`pharmacy_base_schema.sql`), `Server/routes/superadmin.py`, `superadmin.html` et `change_password.html`.
- Isolation physique complète validée entre `LEGACY` (`pharmaplus`) et `PHARMA_GOMBE` (`pharmaplus_pharma_pharma_gombe`), cache ML `prevision.py` isolé par base pharmacie, hiérarchie 3 rôles appliquée.

### Prochaines étapes planifiées
1. **Industrialisation** : suppression des routes legacy dupliquées, suite de tests `pytest` + tests E2E, serveur WSGI (`waitress`/`gunicorn`) et conteneurisation Docker (`Dockerfile` + `docker-compose.yml`).
2. **Rapport UAT v3.0 Multi-Pharmacie** : régénération des livrables `.md`, `.docx` et `.pdf` incluant la console SuperAdmin et le parcours multi-sites.
