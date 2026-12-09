# Rapport UAT & Documentation Complète de la Solution — PharmaPlus (v2.0.2)

| Champ | Valeur |
|---|---|
| **Solution** | **PharmaPlus** — Application Web de Gestion Pharmaceutique (POS, Stock par lots FEFO, Fournisseurs, BI, Reporting CSV, Réapprovisionnement Intelligent & Prévision ML) |
| **Version & Commit** | **v2.0.2** (Branche `main` · Tag Git `2.0.2` · Commit `30aecd7`) |
| **Date de recette** | **9 décembre 2026** |
| **Environnement testé** | Serveur unifié Flask (`http://127.0.0.1:5000`) + Base MySQL 8.0 (`pharmaplus` : 48 000+ ventes historiques, 104 produits actifs, 29 fournisseurs) |
| **Périmètre couvert** | Documentation complète de la solution (architecture, stack technique, base de données, API, sécurité P0) + Recette UAT bout-en-bout des **9 modules** (`Login`, `Dashboard`, `Vente/POS`, `Produits & Lots`, `Fournisseurs`, `Reporting`, `Réapprovisionnement`, `Utilisateurs`, `Paramètres`) + validation RBAC `Admin` / `Vendeur` |
| **Captures d'écran intégrées** | **16 / 16 captures** (`1280×800`, 100 % des écrans, modales et vues RBAC couverts) |
| **Statut global de recette** | **VALIDÉ (25 / 25 cas de test PASS · 0 erreur HTTP · 0 erreur console · 0 régression)** — Prêt comme socle stable v2.0.2 avant l'évolution multi-pharmacie `SuperAdmin` / `Admin` / `Vendeur` |

---

## 1. Synthèse exécutive — Bilan de la mise à niveau v2.0.2

Cette documentation consolide l'ensemble de la solution **PharmaPlus v2.0.2** ainsi que la campagne complète de recette utilisateur (UAT) et de sécurité conduite le **9 décembre 2026**. Elle fait office de **référentiel technique, fonctionnel et d'exploitation** avant l'extension multi-sites.

### Évolution de la qualité (Audit initial → Livraison v2.0.2)

| Indicateur | État initial (pré-v2.0.2) | État final (v2.0.2 validé) | Impact |
|---|---|---|---|
| **Architecture serveur** | Frontend séparé (`:5500`) + API (`:5000`) | **Serveur Flask unifié** (`:5000`, rétrocompatible `:5500`) | Déploiement simplifié, même origine |
| **Sécurité & Authentification** | 0 auth backend, mots de passe en clair, PIN `1234` en dur, secrets dans Git | **Jetons signés Bearer + RBAC `deny-by-default` + hash Werkzeug 100 % + `.env` / `.gitignore` + anti-XSS** | Protection complète P0 validée |
| **Intégrité métier & SQL** | CA catégorie gonflé, lots expirés dans FEFO/réappro, ventes annulées dans vues, pas de `FOR UPDATE` | **Vues corrigées (`SQL SECURITY INVOKER`), transactions `FOR UPDATE`, validation `quantite > 0`, stock expiré isolé** | Exactitude comptable et stock |
| **Performance Dashboard & ML** | 19 requêtes POST / 30s + ML ré-entraîné / 10s (~1,3s/req) | **1 requête agrégée `/api/dashboard/summary` (763 ms) + ML `Ridge` caché 5 min (0 ms en cache)** | Charge divisée par >15 |
| **Interface & Encodage** | Débordements à `1280px`, navbar incohérente, 49 lignes mojibake, bug `${money(...)}` POS | **8/8 pages PASS sans débordement, navbar Jinja2 `_navbar.html` unifiée, UTF-8 100 % propre** | UX professionnelle homogène |
| **Couverture UAT & Captures** | 0 test formalisé | **25/25 tests PASS (19 fonctionnels + 6 sécurité) + 16 captures** | Traçabilité complète |

---

## 2. Présentation de la solution et Stack technologique

### 2.1 Vision fonctionnelle

**PharmaPlus** accompagne le cycle opérationnel complet d'une officine pharmaceutique :
1. **Approvisionnement & Référentiel** : gestion des fournisseurs, du catalogue produits, des lots physiques avec date de péremption, et traçabilité intégrale des prix d'achat et de vente (`historique_prix`).
2. **Vente au comptoir (POS)** : recherche instantanée par nom ou code-barres avec sélection automatique **FEFO** (*First Expired, First Out*), blocage strict des lots expirés ou en rupture, clavier numérique, mise en attente de paniers, et validation sécurisée par un administrateur pour les remises/retraits.
3. **Pilotage & Intelligence opérationnelle** : tableau de bord KPI temps réel, 7 graphiques analytiques, 8 rapports filtrables avec export CSV, moteur de **réapprovisionnement intelligent** basé sur la consommation réelle 30 jours, et **prévision des ventes par Machine Learning** (J+1, J+7, J+30).
4. **Gouvernance & Sécurité** : gestion des comptes (`Admin` / `Vendeur`), contrôle d'accès strict par rôle (RBAC), audit des mouvements de stock et journalisation assainie.

### 2.2 Stack technologique

| Couche | Technologies & Bibliothèques | Rôle dans PharmaPlus |
|---|---|---|
| **Backend Web & API** | Python 3.12 · Flask 3.0 · Flask-CORS · Jinja2 | Serveur unifié servant les 9 pages HTML, les ressources statiques et 24 Blueprints REST (`/api/*`). |
| **Sécurité & Config** | `itsdangerous` (`URLSafeTimedSerializer`) · `Werkzeug` (`scrypt`/`pbkdf2`) · `python-dotenv` | Jetons Bearer signés à durée limitée, révocation au logout, RBAC centralisé `deny-by-default` (`Server/security.py`), variables `.env`. |
| **Base de données** | MySQL 8.0 · InnoDB · `PyMySQL` (`DictCursor`) | Persistance transactionnelle (10 tables, 8 vues SQL portables `SQL SECURITY INVOKER`, 3 migrations idempotentes). |
| **Data & Machine Learning** | `pandas` · `numpy` · `scikit-learn` (`Ridge`) | Agrégation journalière sur calendrier continu, encodage saisonnier (one-hot jour + cyclique mois), prévision CA et volume de ventes avec cache 5 min. |
| **Frontend & Dataviz** | HTML5 · CSS3 (thème sombre responsive) · JavaScript Vanilla ES6 · Chart.js 4.4 (local) | Interface légère sans framework lourd, fonctionne hors connexion Internet (Chart.js embarqué dans `baseP/static/vendor/`). |
| **Maintenance & Versioning** | Git (`main`, tags semver) · Scripts migrations Python/SQL | Suivi de version (`/api/system/version`), déploiement maîtrisé (`PHARMAPLUS_ALLOW_GIT_UPDATE=0` par défaut). |

### 2.3 Installation, démarrage et URLs

```powershell
# 1. Copier la configuration et renseigner les variables MySQL / SECRET_KEY
Copy-Item .env.example .env

# 2. Installer les dépendances backend
python -m pip install -r Server\requirements.txt

# 3. Appliquer les migrations idempotentes (schéma, vues, encodage, hash mots de passe)
python Server\migrations\apply_migrations.py
python Server\migrations\002_fix_utf8_encoding.py
python Server\migrations\003_hash_all_passwords.py

# 4. Démarrer le serveur unifié Flask
Set-Location Server; python -u app.py
```

- **Point d'entrée** : `http://127.0.0.1:5000/` (redirige vers `/login.html`)
- **Pages servies par Flask** : `/login.html` (`/login`), `/dashboard.html` (`/dashboard`), `/index.html` (`/pos`, `/vente`), `/products_admin.html` (`/produits`), `/suppliers_admin.html` (`/fournisseurs`), `/reporting.html` (`/rapports`), `/reapprov.html` (`/reapprov`), `/users_admin.html` (`/utilisateurs`), `/settings.html` (`/parametres`).
- **Santé API** : `GET http://127.0.0.1:5000/api/health`

---

## 3. Architecture technique, Base de données et Sécurité

### 3.1 Architecture logique et flux bout-en-bout

```mermaid
flowchart LR
    subgraph Client["Navigateur Web (127.0.0.1:5000)"]
        AG["auth_guard.js\n(Bearer + Garde RBAC + escHtml)"]
        UI["9 Pages Jinja2 + _navbar.html\n(POS, BI, Produits, Fournisseurs, Rapports, Réappro)"]
        CH["Chart.js 4.4 (Vendor local)"]
    end

    subgraph Flask["Serveur Unifié Flask (Server/app.py)"]
        SEC["security.py\n(before_request · RBAC deny-by-default)"]
        BP["24 Blueprints REST (/api/*)"]
        ML["prevision.py\n(Ridge ML + Cache 5 min)"]
        LOG["logs_api.py\n(Assaini + plafonné)"]
    end

    DB[("MySQL 8.0\n10 tables InnoDB\n8 vues SQL INVOKER")]

    UI --> AG
    AG -- "Authorization: Bearer <token>" --> SEC
    SEC -- "401 / 403 si non autorisé" --> Client
    SEC -- "g.current_user validé" --> BP
    BP --> DB
    BP --> ML
    ML --> DB
    UI --> LOG
    UI --> CH
```

### 3.2 Modèle de données MySQL (`pharmaplus`)

| Table InnoDB | Clé primaire | Relations principales | Rôle métier |
|---|---|---|---|
| `produits` | `id_produit` | — | Fiche article (`nom`, `description`, `prix_unitaire`, `code_barre`, `category`, `seuil`, `actif`, `stock_minimum`, `stock_maximum`, `delai_livraison_jours`, `stock_securite_jours`). |
| `lot_stock` | `id_lot` | `id_produit`, `fournisseur`, `id_utilisateur` | Stock physique par lot (`quantite` restante, `date_approvisionnement`, `date_expiration`, `prix_achat`). |
| `fournisseurs` | `id_fournisseur` | — | Référentiel fournisseurs (`nom`, `contact`, `telephone`, `email`). Suppression protégée (`409` si lots liés). |
| `ventes` | `id_vente` | `id_utilisateur` | En-tête de vente (`date_vente`, `montant_total`, `annule` `'0'`/`'1'`, `annule_par`, `motif_annulation`). |
| `lignes_vente` | `id_ligne_vente` | `id_vente`, `id_lot` | Lignes vendues par lot (`quantite`, `prix_unitaire` figé à la vente). |
| `stock_mouvements` | `id_mouvement` | `id_lot`, `id_utilisateur` | Journal d'audit stock (`entree`, `sortie`, `ajustement`, `retour`, `annulation vente`, `Modification Stock`, `raison`). |
| `historique_prix` | `id_historique` | `id_produit`, `modifie_par` | Historique complet des changements de prix (`ancien_prix`, `nouveau_prix`, `date_modification`, `motif`). |
| `annulations_partielles` | `id_annulation` | `id_vente`, `id_utilisateur` | Traçabilité des retours partiels clients (`montant_rembourse`, `date_annulation`, `motif`). |
| `utilisateurs` | `id_utilisateur` | — | Comptes (`nom`, `username` UNIQUE, `email` UNIQUE, `mot_de_passe` `VARCHAR(255)` hashé, `role ENUM('Admin','Vendeur')`, `actif`). |
| `parametres` | `id_param` | `modifie_par` | Paramètres applicatifs clé/valeur. |

**Vues SQL portables (`SQL SECURITY INVOKER`)** : `vue_produits_disponibles`, `vue_ventes_30_jours`, `vue_top_produits_vendus`, `vue_produits_expiration_proche`, `vue_produits_stock_bas`, `vue_resume_stock`, `vue_declassements`, `v_stock`.

### 3.3 Dispositif de sécurité P0 (`Server/security.py` + `auth_guard.js`)

- **Secrets externalisés** : `.env` (ignoré par `.gitignore`), `.env.example` versionné, `PHARMAPLUS_SECRET_KEY` aléatoire 64 caractères hexadécimaux, `FLASK_DEBUG=0` et `PHARMAPLUS_ALLOW_GIT_UPDATE=0` par défaut.
- **Mots de passe 100 % hashés** : migration `003_hash_all_passwords.py` appliquée sur tous les comptes ; aucun fallback en clair dans `auth_api.py`.
- **Jetons signés & révocation** : `POST /api/auth/login` génère un jeton `URLSafeTimedSerializer` (TTL 12 h) avec identifiant unique `jti`, vérifié en base (`actif = 1`) à chaque appel et révoqué immédiatement sur `POST /api/auth/logout`.
- **RBAC centralisé `deny-by-default`** : toute route `/api/*` non explicitement autorisée dans `_policy_rules()` est bloquée en `403`. Les rôles actuels sont `Admin` (accès complet) et `Vendeur` (accès POS strict : `/index.html`, `/api/master/list`, `/api/saleMvt/vente`, `/api/lots/for-sale`, `/api/auth/me`, `/api/auth/verify-admin`).
- **Anti-usurpation & Anti-XSS** : `id_utilisateur` dérivé côté serveur sur les écritures (`saleMvt`, `lots`, `price2`) ; blocage de l'auto-désactivation d'un Admin ; vérification serveur `/api/auth/verify-admin` en remplacement du PIN codé en dur ; helper global `window.escHtml()` sur tous les rendus DOM dynamiques ; masquage des champs sensibles dans `logs_api.py` et exclusion de `/api/auth/` dans `api_logger.js`.

---

## 4. Jeux de données UAT et Comptes vérifiés

### 4.1 Comptes applicatifs testés

| Utilisateur | Rôle | Identifiant | Mot de passe (stocké hashé) | Périmètre vérifié |
|---|---|---|---|---|
| **Admin Principal** | `Admin` | `adminP` | `mosungi123` | Accès intégral (9 modules, 24 blueprints, auto-désactivation bloquée) |
| **Jean Vendeur** | `Vendeur` | `vendeurJ` | `vendeur123` | Accès POS seul (`/index.html`), 7 liens Admin masqués, blocage `403` sur routes Admin |
| **Marie Caissière** | `Vendeur` | `caisseM` | `caissiere123` | Compte actif, encodage UTF-8 corrigé (`Marie Caissière`) |

### 4.2 Jeu de données métier inséré et validé en recette (décembre 2026)

| Opération | Endpoint appelé | Entité créée / modifiée | Traçabilité vérifiée |
|---|---|---|---|
| **Nouveau fournisseur** | `POST /api/fournisseurs` | `KinPharma Express SARL` (ID `29`, Dr. Patrick Nzuzi) | Visible dans *Fournisseurs* & *Top fournisseurs 30j* |
| **Nouveau produit** | `POST /api/products2` | `Vitamine B12 1000mcg` (ID `105`, `VITB12-2026`, `Vitamines`) | Visible dans *Produits*, *POS* et *Réappro* |
| **Approvisionnements (4 lots)** | `POST /api/lots` | Lots `#2121` (`Vitamine B12`, 120), `#2122` (`Amlodipine 10mg`, 150), `#2123` (`Paracetamol`, 200), `#2124` (`Amoxicilline`, 80, exp. `2026-12-26`) | 4 mouvements `'entree'` + alerte expiration proche |
| **Modification de stock** | `PUT /api/lots/2121` | Lot `#2121` ajusté `120 → 115` (`-5`) | Mouvement `'ajustement'` visible dans *Produits* & *Reporting* |
| **Changement de prix** | `POST /api/price2/change` | `Vitamine B12 1000mcg` : `$12.50 → $13.90` | Trace dans `historique_prix` (*Ajustement tarifaire décembre 2026*) |
| **Ventes du jour + historique 7j** | `POST /api/saleMvt/vente` | 4 ventes aujourd'hui (`#49061–#49064`, CA `$206.00`) + 6 ventes J-6 à J-1 | 7 graphiques Dashboard alimentés + stock décrémenté (`#2121` → `93`) |
| **Retour partiel** | `POST /api/saleMvt/retour` | 1 unité `Vitamine B12` retournée sur vente `#49061` (`-$13.90`) | Stock réintégré + mouvement `'retour'` + `annulations_partielles` |
| **Annulation complète** | `POST /api/saleMvt/annuler` | Vente `#49065` annulée (*Erreur de saisie caisse*) | Stock réintégré + mouvement `'annulation vente'` + exclue des KPI |

---

## 5. Matrice complète des cas de test UAT (`TC-01` à `TC-25`)

| ID | Module / Domaine | Scénario exécuté | Résultat observé | Statut |
|---|---|---|---|---|
| **TC-01** | Accueil & Garde | Accès non authentifié à `/` et `/dashboard.html` | Redirection immédiate vers `/login.html` (`auth_guard.js`) | **PASS** |
| **TC-02** | Authentification | Connexion Admin (`adminP` / `mosungi123`) | HTTP `200`, jeton Bearer signé émis, redirection `/dashboard.html` | **PASS** |
| **TC-03** | Dashboard BI | Chargement agrégé `GET /api/dashboard/summary` | 20 requêtes en `763 ms`, CA Jour `$206.00`, Nb ventes `4`, Marge 30j `$296.00`, 7 graphes actifs | **PASS** |
| **TC-04** | Prévision ML | Chargement `GET /api/forecast/sales` (froid + cache) | Prévisions J+1 (`$1,100.89 / 24 ventes`), J+7 et J+30 ; `0 ms` en cache 5 min | **PASS** |
| **TC-05** | POS / Catalogue | Chargement `/index.html` et recherche FEFO (`Vitamine B12`, `Para`) | Vue 3 colonnes sans débordement ; suggestions avec `Lot #` et `Exp:` | **PASS** |
| **TC-06** | POS / Panier | Ajout article au panier et calcul HT / Taxes / TTC | Ligne `Vitamine B12 1000mcg` (`$13.90`), sous-total/taxes/total cohérents | **PASS** |
| **TC-07** | POS / Sécurité | Clic `Retirer` → modale *Autorisation administrateur requise* | Modale serveur `/api/auth/verify-admin` (zéro PIN en dur) | **PASS** |
| **TC-08** | Ventes / Transactions | Enregistrement vente atomique `POST /api/saleMvt/vente` | Verrou `FOR UPDATE`, stock décrémenté, mouvement `'sortie'` créé | **PASS** |
| **TC-09** | Ventes / Validation | Tentative de vente ou retour avec quantité négative (`-5`, `-2`) | Rejet strict HTTP `400` côté backend | **PASS** |
| **TC-10** | Ventes / Retour & Annul. | Retour partiel `#49061` et annulation totale `#49065` | Stocks réintégrés, mouvements enregistrés, vente annulée exclue des KPI | **PASS** |
| **TC-11** | Produits & Lots | Création `Vitamine B12 1000mcg`, consultation fiche + lots + prix | Statut API `OK`, fiche `$13.90`, historique prix `$12.50 → $13.90`, lot `#2121`, mouvements complets | **PASS** |
| **TC-12** | Lots & Stock | Approvisionnement (`POST /api/lots`) + ajustement (`PUT /api/lots/2121`) | Modale approvisionnement propre ; ajustement `-5` tracé dans `stock_mouvements` | **PASS** |
| **TC-13** | Fournisseurs | Création `KinPharma Express SARL` + affichage liste `suppliers_admin.html` | 25 fournisseurs affichés, UTF-8 propre, boutons `Modifier` & `Supprimer` 100 % visibles | **PASS** |
| **TC-14** | Reporting | Rapport *Ventes par jour* + bascule *Déclassements / ajustements* | En-têtes français, format `$`, alignement droite, ajustement `-5` visible | **PASS** |
| **TC-15** | Réapprovisionnement | Chargement `/reapprov.html` (`GET /api/reapprov/suggestions`) | 104 produits, stock expiré isolé en badge rouge, colonne `Urgence` complète sans coupure | **PASS** |
| **TC-16** | Utilisateurs | Liste `Admin` / `Vendeur`, modale création, rejet rôle invalide (`manager`) | 3 comptes UTF-8 propres, rôle invalide rejeté `400`, auto-désactivation bloquée (`400` + UI `disabled`) | **PASS** |
| **TC-17** | Paramètres | Affichage `/settings.html` + `GET /api/system/version` | Panneaux côte à côte, `Version: 2.0.2 (main)` affiché | **PASS** |
| **TC-18** | Maintenance | Appel `POST /api/system/update` avec `PHARMAPLUS_ALLOW_GIT_UPDATE=0` | Verrouillé par défaut en HTTP `403` | **PASS** |
| **TC-19** | Encodage UTF-8 | Vérification globale après migration `002_fix_utf8_encoding.py` | 49 lignes réparées, zéro mojibake (`Montréal`, `Québec`, `Diabète`, `Marie Caissière`) | **PASS** |
| **TC-20** | Sécurité / Hash | Audit de la table `utilisateurs` après `003_hash_all_passwords.py` | 100 % des mots de passe hashés (`scrypt:`), 0 mot de passe en clair | **PASS** |
| **TC-21** | Sécurité / 401 | 7 appels API sans en-tête `Authorization` | Tous rejetés en HTTP `401 Unauthorized` | **PASS** |
| **TC-22** | Sécurité / RBAC API | Connexion `vendeurJ` : POS autorisé, 6 routes Admin testées | POS en `200`, toutes les routes Admin rejetées en `403 Forbidden` | **PASS** |
| **TC-23** | Sécurité / RBAC UI | Navigation `vendeurJ` dans le navigateur | Redirection `/index.html`, 7 liens Admin masqués, `/users_admin.html` redirigé vers `/index.html` | **PASS** |
| **TC-24** | Sécurité / Verify-Admin | `POST /api/auth/verify-admin` (Vendeur / mauvais MDP / Admin valide) | `403`, `403`, puis `200` pour `adminP` | **PASS** |
| **TC-25** | Sécurité / Logout | `POST /api/auth/logout` puis appel `GET /api/auth/me` avec l'ancien jeton | Révocation immédiate (`401`), redirection `/login.html` | **PASS** |

---

## 6. Parcours illustré de toutes les fonctionnalités (16 captures)

### 6.1 Authentification & Page de connexion (`/login.html`)

Point d'entrée unique de l'application (`/` redirige automatiquement vers `/login.html`). La connexion interroge `POST /api/auth/login`, vérifie le mot de passe hashé en base, émet un jeton Bearer signé et redirige l'utilisateur selon son rôle (`/dashboard.html` pour `Admin`, `/index.html` pour `Vendeur`).

![Écran 01 — Page de connexion PharmaPlus](screenshots/01_login.png)
*Capture 01 : Page de connexion sécurisée `/login.html` (thème sombre, logo Mobisoft Solutions, authentification Bearer).*

---

### 6.2 Tableau de bord décisionnel & Prévisions ML (`/dashboard.html`)

Le tableau de bord centralise en **un seul appel agrégé** (`GET /api/dashboard/summary`) 9 indicateurs clés de performance (CA du jour, nombre de ventes, alertes stock bas, produits actifs en stock vendable, valeur stock d'achat, CA YTD, lots expirés encore en stock, marge brute 30j, fournisseurs actifs 30j) complétés par les **3 cartes de prévision ML** (`GET /api/forecast/sales` — modèle `Ridge` sur calendrier continu avec cache 5 min).

![Écran 02 — Tableau de bord KPI et prévisions ML](screenshots/02_dashboard_top.png)
*Capture 02 : Vue supérieure du Tableau de bord — navbar unifiée sur 1 ligne, 12 cartes KPI & Prévisions ML (`CA Aujourd'hui: $206.00`, `CA YTD: $478,722.90`, `Marge brute 30j: $296.00`, statut API `OK`).*

Les 7 graphiques Chart.js (servis localement depuis `/static/vendor/chartjs/`) et les 3 panneaux d'alertes (Expirations proches à 30j triées chronologiquement, Stock bas et Résumé stock) offrent une vision instantanée de l'activité commerciale et des risques officinaux.

![Écran 03 — Graphiques Chart.js et panneau d'alertes](screenshots/03_dashboard_charts.png)
*Capture 03 : Les 7 graphiques analytiques alimentés (Ventes 30j, Prévision SMA7, CA mensuel YTD, CA 12 semaines, Top 5 produits, Répartition CA par catégorie, Top fournisseurs) et panneau Alertes sans débordement horizontal.*

---

### 6.3 Caisse POS — Module Vente (`/index.html`)

Le module Vente est structuré en **3 colonnes ergonomiques** : *Saisie rapide* (recherche produit FEFO, lecteur code-barres, actions rapides et clavier numérique tactile), *Panier en cours* (calcul temps réel sous-total, taxes et total TTC) et *Paniers en attente* (mise en suspens et reprise instantanée).

![Écran 04 — Caisse POS accueil 3 colonnes](screenshots/04_pos_accueil.png)
*Capture 04 : Écran d'accueil de la caisse POS (`POS-01`) en disposition 3 colonnes côte à côte.*

Lors de la saisie dans le champ de recherche, le catalogue (`vue_produits_disponibles`) propose les lots actifs non expirés classés en **FEFO** en affichant explicitement le **numéro de lot**, le prix, le stock disponible et la date d'expiration. Le contrôle de stock empêche tout dépassement avant même la validation serveur (`FOR UPDATE`).

![Écran 05 — Recherche FEFO et panier POS en cours](screenshots/05_pos_recherche_panier.png)
*Capture 05 : Panier alimenté avec `Vitamine B12 1000mcg` (`Lot #2121`, `$13.90`) et menu d'autocomplétion FEFO actif pour `Para`.*

Les actions sensibles au comptoir (retrait d'article, modification manuelle de quantité, application d'une remise) ouvrent une modale d'autorisation vérifiée côté serveur via `POST /api/auth/verify-admin`, éliminant tout code PIN statique dans le navigateur.

![Écran 06 — Modale d'autorisation administrateur serveur](screenshots/06_pos_modale_admin.png)
*Capture 06 : Modale d'autorisation administrateur connectée à `/api/auth/verify-admin` (identifiant + mot de passe masqué).*

---

### 6.4 Gestion des Produits, Lots, Mouvements & Historique des Prix (`/products_admin.html`)

Interface maître-détail sur 3 colonnes réunissant la recherche filtrée (statut actif/inactif, catégorie), la fiche produit CRUD (`/api/products2`), l'historique audité des prix (`/api/price2/history`), le tableau des lots (`/api/lots`, avec badge rouge `Expiré` automatique sur les lots périmés) et le fil des mouvements de stock (`/api/stock2/movements`).

![Écran 07 — Fiche produit Vitamine B12, historique prix, lot et mouvements](screenshots/07_produits_fiche.png)
*Capture 07 : Sélection de `Vitamine B12 1000mcg` (ID `105`) — prix `$13.90`, historique `$12.50 → $13.90`, lot `#2121` (`Stock: 93`, exp. `2028-06-30`) et journal des mouvements (`entree`, `ajustement`, `sortie`, `retour`, `annulation vente`).*

Le bouton *Approvisionner (Nouveau lot)* permet d'enregistrer une nouvelle réception fournisseur en créant atomiquement le lot dans `lot_stock` et le mouvement `'entree'` associé dans `stock_mouvements` avec l'utilisateur authentifié dérivé côté serveur.

![Écran 08 — Modale d'approvisionnement nouveau lot](screenshots/08_produits_modale_lot.png)
*Capture 08 : Modale de création de lot (quantité, date d'expiration, fournisseur, prix d'achat, raison).*

---

### 6.5 Gestion des Fournisseurs (`/suppliers_admin.html`)

Module CRUD complet (`/api/fournisseurs`) avec recherche temps réel multi-champs (`nom`, `contact`, `email`) et protection d'intégrité référentielle : toute tentative de suppression d'un fournisseur lié à des lots retourne un conflit `409` avec choix explicite de détachement (`cascade=1`).

![Écran 09 — Gestion des fournisseurs](screenshots/09_fournisseurs.png)
*Capture 09 : Liste des 25 fournisseurs (`KinPharma Express SARL`, `BioPharm Montréal`, `MediStock Québec`, `Laboratoires SantéPlus`), encodage UTF-8 propre et boutons `Modifier` / `Supprimer` intégralement visibles.*

---

### 6.6 Reporting analytique & Export CSV (`/reporting.html`)

Le module Reporting expose **8 rapports paramétrables par période** (`POST /api/reporting/query`) avec libellés français, formatage monétaire `$`, alignement numérique à droite et téléchargement CSV UTF-8 en un clic : *Ventes par jour*, *Ventes par mois*, *Top produits*, *Marge brute par mois*, *Approvisionnements par fournisseur*, *Mouvements de stock*, *Déclassements / ajustements* et *Lots à expiration*.

![Écran 10 — Reporting Ventes par jour](screenshots/10_reporting_ventes.png)
*Capture 10 : Rapport « Ventes par jour » sur l'année courante (154 lignes, en-têtes français, export CSV prêt).*

![Écran 11 — Reporting Déclassements et ajustements](screenshots/11_reporting_ajustements.png)
*Capture 11 : Rapport « Déclassements / ajustements » traçant en tête l'ajustement `-5` effectué le `2026-12-09` sur `Vitamine B12 1000mcg` (Lot `#2121`).*

---

### 6.7 Réapprovisionnement intelligent (`/reapprov.html`)

Moteur d'aide à la commande (`GET /api/reapprov/suggestions`) croisant le stock valide non expiré, les ventes nettes des 30 derniers jours, le délai fournisseur (`delai_livraison_jours`), le stock de sécurité (`stock_securite_jours`) et le seuil minimal (`stock_minimum`). Les quantités expirées sont isolées dans un badge dédié afin de ne jamais masquer une rupture réelle.

![Écran 12 — Réapprovisionnement intelligent](screenshots/12_reapprovisionnement.png)
*Capture 12 : Tableau des 104 produits actifs avec stock valide, badges d'unités expirées (`exp.`), consommation journalière, jours restants, quantité recommandée et colonne `Urgence` (`À surveiller`, `OK`, `Critique`) intégralement lisible.*

---

### 6.8 Gestion des Utilisateurs (`/users_admin.html`)

Administration des comptes applicatifs (`/api/users/*`) alignée sur les rôles `Admin` et `Vendeur` : recherche multi-critères, création avec contrôle d'unicité `username` et hachage Werkzeug automatique, activation/désactivation (avec protection anti-auto-désactivation du compte connecté), et réinitialisation de mot de passe.

![Écran 13 — Liste des utilisateurs](screenshots/13_utilisateurs_liste.png)
*Capture 13 : Gestion des comptes — `Admin Principal` (`adminP`, bouton `Désactiver` protégé/grisé), `Jean Vendeur` (`vendeurJ`) et `Marie Caissière` (`caisseM`).*

![Écran 14 — Modale création nouvel utilisateur](screenshots/14_utilisateurs_modale.png)
*Capture 14 : Modale de création d'utilisateur proposant exclusivement les rôles officiels `Vendeur` et `Admin`.*

---

### 6.9 Paramètres & Versionnement système (`/settings.html`)

Interface dédiée aux paramètres applicatifs et au suivi de version Git (`GET /api/system/version`). Par sécurité P0, la mise à jour distante (`POST /api/system/update`) est protégée par RBAC Admin et désactivée par défaut tant que `PHARMAPLUS_ALLOW_GIT_UPDATE=1` n'est pas explicitement activé dans `.env`.

![Écran 15 — Paramètres et version système 2.0.2](screenshots/15_parametres.png)
*Capture 15 : Page Paramètres affichant les deux panneaux côte à côte et la version courante `Version: 2.0.2 (main)`.*

---

### 6.10 Contrôle d'accès RBAC — Vue restreinte Vendeur (`/index.html`)

Lorsqu'un compte `Vendeur` (`vendeurJ`) se connecte, il est dirigé directement vers la caisse POS. L'interface masque automatiquement l'ensemble des 7 modules d'administration, tandis que `auth_guard.js` et `Server/security.py` bloquent toute tentative d'accès direct par URL ou par appel API (`403 Forbidden`).

![Écran 16 — Vue RBAC restreinte Vendeur](screenshots/16_rbac_vendeur_pos.png)
*Capture 16 : Session `Jean Vendeur (Vendeur)` — barre de navigation strictement limitée au module `Vente` et au bouton `Déconnexion`.*

---

## 7. Feuille de route v3.0 — Multi-Pharmacie (inspirée de KelasiPlus)

Le socle **v2.0.2** étant stabilisé, sécurisé et documenté, la prochaine phase d'évolution portera sur l'architecture **multi-pharmacies** calquée sur le modèle **KelasiPlus** :

1. **Modèle 3 rôles (`SuperAdmin` / `Admin` / `Vendeur`)** :
   - Le `SuperAdmin` gère le parc des pharmacies (création, suspension, archivage/restauration), crée les comptes `Admin` de chaque pharmacie et supervise la conformité des schémas.
   - Chaque `Admin` administre uniquement **sa propre pharmacie** et gère ses comptes `Vendeur`.
2. **Isolation multi-tenant (`Database Router`)** :
   - Base **Master** (`pharmaplus_master`) : registre des pharmacies, utilisateurs globaux, modules activés, audit centralisé.
   - Bases **Pharmacies** (`pharmaplus_pharma_<code>`) provisionnées automatiquement selon le cycle `PENDING → PROVISIONING → CONFIGURING → READY`, avec changement obligatoire de mot de passe initial.
3. **Industrialisation** : suppression des blueprints legacy dupliqués, suite de tests automatisés `pytest`, serveur WSGI (`waitress`/`gunicorn`) et conteneurisation Docker (`Dockerfile` + `docker-compose.yml`).
