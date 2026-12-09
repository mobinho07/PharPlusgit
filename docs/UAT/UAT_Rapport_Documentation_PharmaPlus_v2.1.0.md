# Rapport UAT & Documentation Complète de la Solution — PharmaPlus (v2.1.0 Multi-Pharmacie)

| Champ | Valeur |
|---|---|
| **Solution** | **PharmaPlus** — Plateforme Web Multi-Pharmacies de Gestion Pharmaceutique (Console SuperAdmin, POS, Stock par lots FEFO, Fournisseurs, BI, Reporting CSV, Réapprovisionnement Intelligent & Prévision ML) |
| **Version & Commit** | **v2.1.0** (Branche `main` · Tag Git `2.1.0` · Commit `cb93d68`) |
| **Date de recette** | **9 décembre 2026** (Passe 1 : Socle v2.0.2 + Sécurité P0 · Passe 2 : Architecture Multi-Pharmacie v2.1.0) |
| **Environnement testé** | Serveur unifié Flask (`http://127.0.0.1:5000`) + MySQL 8.0 : Base Master (`pharmaplus_master`) + Base `LEGACY` (`pharmaplus`, 48 000+ ventes) + Base provisionnée (`pharmaplus_pharma_pharma_gombe`) |
| **Périmètre couvert** | Documentation complète de la solution (architecture multi-tenant inspirée de **KelasiPlus**, stack technique, base Master & bases pharmacies, 25 Blueprints REST, sécurité P0 & 3 rôles `SuperAdmin`/`Admin`/`Vendeur`) + Recette UAT complète des **11 modules** |
| **Captures d'écran intégrées** | **22 / 22 captures** (`1280×800`, 100 % des écrans, modales, console SuperAdmin, isolation multi-pharmacie et vues RBAC couverts) |
| **Statut global de recette** | **VALIDÉ (35 / 35 cas de test PASS · 0 erreur HTTP · 0 régression · Isolation physique multi-pharmacie prouvée)** |

---

## 1. Synthèse exécutive — Évolution Audit → v2.0.2 → v2.1.0

Cette documentation constitue le **référentiel complet technique, fonctionnel et de recette (UAT)** de la solution **PharmaPlus v2.1.0**. Elle retrace la transformation du prototype mono-site initial en une **plateforme multi-pharmacies sécurisée**, isolée par base de données MySQL et pilotée par un **SuperAdmin** selon l'architecture éprouvée de **KelasiPlus**.

### Tableau récapitulatif de progression

| Axe | État initial | Jalon v2.0.2 (Sécurité & Métier) | Jalon v2.1.0 (Multi-Pharmacie) |
|---|---|---|---|
| **Architecture serveur** | Frontend séparé (`:5500`) + API (`:5000`) | **Serveur unifié Flask** (`:5000`, Jinja2 + static) | **Serveur unifié + DatabaseRouter multi-bases** |
| **Modèle d'isolation** | Mono-pharmacie (`pharmaplus`) | Mono-pharmacie sécurisée | **Master DB (`pharmaplus_master`) + 1 base MySQL isolée par pharmacie (`pharmaplus_pharma_*`) + continuité `LEGACY`** |
| **Modèle de rôles (RBAC)** | Aucun contrôle backend | 2 rôles (`Admin` / `Vendeur`), `deny-by-default` | **3 rôles (`SuperAdmin` / `Admin` / `Vendeur`) + changement MDP obligatoire + auto-provisioning** |
| **Intégrité métier & SQL** | Calculs faussés, lots expirés comptés, mojibake | Vues `SQL SECURITY INVOKER`, `FOR UPDATE`, UTF-8 propre | **Schéma DDL propre (`pharmacy_base_schema.sql`), cache ML isolé par pharmacie** |
| **Performance** | 19 POST / 30s + ML / 10s | `/api/dashboard/summary` (763 ms) + ML caché 5 min | **Routage dynamique sans surcoût + cache ML cloisonné par tenant** |
| **Couverture UAT & Preuves** | 0 test formalisé | 25 tests PASS + 16 captures | **35 / 35 tests PASS + 22 / 22 captures illustrées** |

---

## 2. Présentation de la solution et Stack technologique

### 2.1 Couverture fonctionnelle de PharmaPlus v2.1.0

1. **Gouvernance Multi-Pharmacies (`SuperAdmin`)** : création de pharmacies avec leur premier `Admin`, provisionnement automatique d'une base MySQL dédiée (`PENDING → PROVISIONING → CONFIGURING → READY`), suspension/réactivation instantanée, archivage logique/restauration (`LEGACY` protégé), gestion multi-Admins, inspection contextuelle (`Ouvrir`) et journal d'audit Master.
2. **Gestion de stock pharmaceutique & Approvisionnement (`Admin`)** : catalogue produits, gestion par lots avec date d'expiration, suivi des fournisseurs (suppression protégée `409` / `cascade=1`), historique audité des prix (`historique_prix`) et traçabilité complète des mouvements (`stock_mouvements`).
3. **Caisse POS au comptoir (`Vendeur` & `Admin`)** : recherche instantanée par nom ou code-barres avec tri **FEFO** (*First Expired, First Out*), blocage strict des lots expirés et des ruptures, clavier numérique, mise en attente de paniers, et vérification administrateur côté serveur (`/api/auth/verify-admin`) pour les actions sensibles.
4. **Pilotage BI, Reporting & Intelligence Artificielle (`Admin`)** : tableau de bord agrégé (9 KPI + 3 prévisions ML + 7 graphiques Chart.js + alertes expiration/stock bas), 8 rapports filtrables avec export CSV, moteur de **réapprovisionnement intelligent** excluant les lots expirés, et **prévision des ventes ML** (`Ridge` sur calendrier continu).

### 2.2 Stack technologique

| Couche | Technologies & Modules | Rôle dans la solution |
|---|---|---|
| **Serveur Web & API** | Python 3.12 · Flask 3.0 · Flask-CORS · Jinja2 | Serveur unifié servant les **11 pages HTML** (avec partial `_navbar.html`), les assets statiques et **25 Blueprints REST**. |
| **Core Multi-Pharmacie** | `Server/core/master_schema.py` · `database_router.py` · `pharmacy_context.py` · `pharmacy_provisioning.py` | Base Master, validation stricte des noms de bases, résolution anti-usurpation du tenant, provisionnement automatisé MySQL. |
| **Sécurité & Auth** | `Server/security.py` · `itsdangerous` (`URLSafeTimedSerializer`) · `Werkzeug` (`scrypt`/`pbkdf2`) · `python-dotenv` | Jetons Bearer signés + révocation logout, RBAC `deny-by-default`, `must_change_password`, variables `.env`, protection XSS (`escHtml`). |
| **Base de données** | MySQL 8.0 · InnoDB · `PyMySQL` (`DictCursor`) | Base Master (3 tables) + Bases Pharmacies (10 tables InnoDB + 8 vues `SQL SECURITY INVOKER` par pharmacie). |
| **Data & ML** | `pandas` · `numpy` · `scikit-learn` (`Ridge`) | Calendrier continu, encodage one-hot jour / cyclique mois, prévisions J+1 / J+7 / J+30 avec cache 5 min par base pharmacie. |
| **Frontend & Dataviz** | HTML5 · CSS3 (`app.css`, `admin.css`) · JS Vanilla ES6 · Chart.js 4.4 (local) | Interface thème sombre responsive (validée `1280×800`), autonome hors connexion (Chart.js embarqué dans `vendor/`). |

### 2.3 Installation, configuration et démarrage

```powershell
# 1. Créer .env depuis le modèle et configurer MySQL / SECRET_KEY / SUPERADMIN
Copy-Item .env.example .env

# 2. Installer les dépendances backend
python -m pip install -r Server\requirements.txt

# 3. Appliquer les migrations idempotentes sur LEGACY (si mise à niveau d'une base existante)
python Server\migrations\apply_migrations.py
python Server\migrations\002_fix_utf8_encoding.py
python Server\migrations\003_hash_all_passwords.py

# 4. Lancer le serveur unifié Flask (initialise automatiquement pharmaplus_master)
Set-Location Server; python -u app.py
```

- **URL principale** : `http://127.0.0.1:5000/` (redirige vers `/login.html`)
- **Routes pages** : `/login.html`, `/change_password.html` (`/mot-de-passe`), `/superadmin.html` (`/superadmin`, `/pharmacies`), `/dashboard.html` (`/dashboard`), `/index.html` (`/pos`), `/products_admin.html` (`/produits`), `/suppliers_admin.html` (`/fournisseurs`), `/reporting.html` (`/rapports`), `/reapprov.html` (`/reapprov`), `/users_admin.html` (`/utilisateurs`), `/settings.html` (`/parametres`).

---

## 3. Architecture Multi-Pharmacie, Base de données et Sécurité

### 3.1 Architecture logique & Routage multi-bases

```mermaid
flowchart LR
    subgraph Client["Navigateur Web (127.0.0.1:5000)"]
        AG["auth_guard.js\n(Bearer + X-Pharmacy-Id + Garde MDP/RBAC + escHtml)"]
        SAUI["Console SuperAdmin\n(superadmin.html)"]
        OPUI["Pages Pharmacie\n(Dashboard, POS, Produits, Fournisseurs, Rapports, Réappro, Users)"]
    end

    subgraph Flask["Serveur Unifié Flask (Server/app.py)"]
        SEC["security.py\n(RBAC 3 rôles · deny-by-default · must_change_password)"]
        CTX["pharmacy_context.py\n(Isolation stricte tenant)"]
        PROV["pharmacy_provisioning.py\n(PENDING -> PROVISIONING -> CONFIGURING -> READY)"]
        BP["25 Blueprints REST\n(/api/superadmin/* + 24 modules métier)"]
    end

    subgraph Router["DatabaseRouter (Server/core/database_router.py)"]
        MDB[("pharmaplus_master\npharmacies · master_users · audit_logs")]
        DB1[("pharmaplus (LEGACY)\n10 tables + 8 vues")]
        DB2[("pharmaplus_pharma_pharma_gombe\n10 tables + 8 vues")]
        DBN[("pharmaplus_pharma_<code>\n10 tables + 8 vues")]
    end

    SAUI --> AG
    OPUI --> AG
    AG -- "Authorization: Bearer <token>" --> SEC
    SEC --> CTX
    CTX --> BP
    BP --> PROV
    BP --> MDB
    PROV --> DB2
    PROV --> DBN
    BP -- "get_db_cursor()" --> DB1
    BP -- "get_db_cursor()" --> DB2
    BP -- "get_db_cursor()" --> DBN
```

### 3.2 Cycle de vie d'une pharmacie & Provisionnement automatique

```mermaid
stateDiagram-v2
    [*] --> PENDING : SuperAdmin crée Pharmacie + Admin (must_change_password=1)
    PENDING --> PROVISIONING : 1ère connexion Admin ou clic Provisionner
    PROVISIONING --> PROVISIONING_FAILED : Erreur DDL / MySQL
    PROVISIONING_FAILED --> PENDING : Retry par SuperAdmin
    PROVISIONING --> CONFIGURING : Base créée + 10 tables + 8 vues + synchro Admin
    CONFIGURING --> READY : Changement MDP obligatoire effectué par l'Admin
    READY --> SUSPENDED : Suspension par SuperAdmin (bloque logins & API)
    SUSPENDED --> READY : Réactivation par SuperAdmin
    READY --> ARCHIVED : Suppression logique (comptes désactivés)
    ARCHIVED --> READY : Restauration par SuperAdmin (Admins réactivés)
```

### 3.3 Schéma Base Master (`pharmaplus_master`) & Bases Pharmacies

| Base | Table | Clé / Contraintes | Rôle |
|---|---|---|---|
| **Master** | `pharmacies` | `id_pharmacy` PK · `UNIQUE(code)` · `UNIQUE(database_name)` | Registre du parc (`code`, `nom`, `ville`, `database_name`, `is_legacy`, `status`, `provisioning_status`, `deleted_at`). |
| **Master** | `master_users` | `id_user` PK · `UNIQUE(username)` · FK `pharmacy_id` | Annuaire global d'authentification (`role ENUM('SuperAdmin','Admin','Vendeur')`, `mot_de_passe` hashé, `actif`, `must_change_password`, `legacy_user_id`). |
| **Master** | `audit_logs` | `id_audit` PK · index `created_at`, `pharmacy_id` | Journal centralisé des actions sensibles (connexions, créations pharmacies/comptes, provisionnements, suspensions, changements de mot de passe). |
| **Pharmacie** | `produits`, `lot_stock`, `fournisseurs`, `ventes`, `lignes_vente`, `stock_mouvements`, `historique_prix`, `annulations_partielles`, `utilisateurs`, `parametres` | 10 tables InnoDB + 8 vues `SQL SECURITY INVOKER` | Données métier 100 % isolées physiquement par pharmacie. Les utilisateurs locaux sont synchronisés automatiquement pour garantir l'intégrité des clés étrangères. |

### 3.4 Règles de sécurité & Hiérarchie des 3 rôles (`Server/security.py`)

| Rôle | Périmètre & Pouvoirs | Restrictions strictes vérifiées |
|---|---|---|
| **`SuperAdmin`** | Console `/superadmin.html`, CRUD & cycle de vie de toutes les pharmacies, création/gestion des `Admin`, audit Master, inspection contextuelle d'une pharmacie via `X-Pharmacy-Id` | Ne peut ni suspendre ni archiver `LEGACY` ; ne peut pas être créé via `/api/users`. |
| **`Admin`** | Gestion complète de **sa propre pharmacie** (Dashboard, POS, Produits/Lots/Prix, Fournisseurs, Reporting, Réappro, Paramètres, création/gestion des `Vendeur`) | Bloqué en `403` sur `/api/superadmin/*`, bloqué en `403` s'il tente de créer un autre `Admin` ou d'usurper une autre pharmacie via `X-Pharmacy-Id`, auto-désactivation bloquée (`400`). |
| **`Vendeur`** | Exploitation POS sur **sa propre pharmacie** (`/index.html`, `/api/master/list`, `/api/saleMvt/vente`, `/api/lots/for-sale`) | Menus Admin masqués, bloqué en `403` sur toutes les routes Admin/SuperAdmin, redirection automatique vers `/index.html`, actions sensibles POS soumises à `/api/auth/verify-admin` (Admin de la même pharmacie uniquement). |

---

## 4. Jeux de données UAT et Comptes vérifiés

### 4.1 Comptes applicatifs (Master DB `pharmaplus_master`)

| Utilisateur | Rôle | Identifiant | Mot de passe (hashé) | Pharmacie | Statut / Comportement vérifié |
|---|---|---|---|---|---|
| **Super Administrateur** | `SuperAdmin` | `superadmin` | `SuperPharma#2026` | Globale (Master) | Console `/superadmin.html`, création/inspection pharmacies, audit |
| **Admin Principal** | `Admin` | `adminP` | `mosungi123` | `LEGACY` (`pharmaplus`) | Gestion complète `LEGACY` (104 produits, 48 000+ ventes) |
| **Jean Vendeur** | `Vendeur` | `vendeurJ` | `vendeur123` | `LEGACY` (`pharmaplus`) | Accès POS strict, 7 liens Admin masqués, blocage `403` |
| **Marie Caissière** | `Vendeur` | `caisseM` | `caissiere123` | `LEGACY` (`pharmaplus`) | Compte actif, UTF-8 corrigé |
| **Dr. Grâce Mukendi** | `Admin` | `admin_gombe` | `TempGombe#2026` → `GombePharma#2026` | `PHARMA_GOMBE` | Auto-provisioning déclenché, MDP changé → pharmacie passée `READY` |
| **Vendeur Gombe** | `Vendeur` | `vend_gombe` | `VendGombe#2026` *(temporaire)* | `PHARMA_GOMBE` | Créé par `admin_gombe`, redirection obligatoire `/change_password.html` |

### 4.2 Opérations métier vérifiées sur les 2 pharmacies isolées

| Pharmacie | Base MySQL | Données insérées & vérifiées en recette |
|---|---|---|
| **`LEGACY`** | `pharmaplus` | Fournisseur `KinPharma Express SARL` (ID `29`), produit `Vitamine B12 1000mcg` (ID `105`), 4 lots `#2121–#2124`, ajustement `-5`, changement prix `$12.50 → $13.90`, 4 ventes du jour (`$206.00`) + 6 ventes J-6 à J-1, 1 retour partiel (`-$13.90`), 1 annulation (`#49065`). **0 fuite** depuis `PHARMA_GOMBE`. |
| **`PHARMA_GOMBE`** | `pharmaplus_pharma_pharma_gombe` | Base créée automatiquement (10 tables + 8 vues, 0 produit au départ), fournisseur `Fournisseur Gombe Med`, produit `Artemether Gombe 80mg` (`GOMBE-ART80`, `$15.00`, `Paludisme`), lot de `50` unités, 1 vente de `2` unités (`$30.00`, stock restant `48`). **0 fuite** depuis `LEGACY`. |

---

## 5. Matrice complète des cas de test UAT (`TC-01` à `TC-35`)

| ID | Module / Domaine | Scénario exécuté | Résultat observé | Statut |
|---|---|---|---|---|
| **TC-01** | Accueil & Garde | Accès non authentifié à `/` et `/dashboard.html` | Redirection immédiate vers `/login.html` (`auth_guard.js`) | **PASS** |
| **TC-02** | Auth Admin | Connexion Admin `LEGACY` (`adminP` / `mosungi123`) | HTTP `200`, jeton Bearer signé émis, redirection `/dashboard.html` | **PASS** |
| **TC-03** | Dashboard BI | Chargement agrégé `GET /api/dashboard/summary` (`LEGACY`) | 20 requêtes en `763 ms`, CA Jour `$206.00`, Nb ventes `4`, Marge 30j `$296.00`, 7 graphes actifs | **PASS** |
| **TC-04** | Prévision ML | `GET /api/forecast/sales` (froid + cache + pharmacie neuve) | `LEGACY` : J+1 `$1,100.89 / 24 ventes` (`0 ms` caché) · `PHARMA_GOMBE` : `Données insuffisantes (< 14j)` | **PASS** |
| **TC-05** | POS / Catalogue | Chargement `/index.html` et recherche FEFO (`Vitamine B12`, `Para`) | Vue 3 colonnes sans débordement ; suggestions avec `Lot #` et `Exp:` | **PASS** |
| **TC-06** | POS / Panier | Ajout article au panier et calcul HT / Taxes / TTC | Ligne `Vitamine B12 1000mcg` (`$13.90`), totaux calculés | **PASS** |
| **TC-07** | POS / Sécurité | Clic `Retirer` → modale *Autorisation administrateur requise* | Vérification serveur `/api/auth/verify-admin` (zéro PIN en dur) | **PASS** |
| **TC-08** | Ventes / Atomique | Enregistrement vente `POST /api/saleMvt/vente` | Verrou `FOR UPDATE`, stock décrémenté, mouvement `'sortie'` créé | **PASS** |
| **TC-09** | Ventes / Négatif | Tentative de vente ou retour avec quantité négative (`-5`, `-2`) | Rejet strict HTTP `400` côté backend | **PASS** |
| **TC-10** | Retour & Annul. | Retour partiel `#49061` et annulation totale `#49065` | Stocks réintégrés, mouvements créés, vente annulée exclue des KPI | **PASS** |
| **TC-11** | Produits & Prix | `Vitamine B12 1000mcg` : fiche + prix `$12.50 → $13.90` + mouvements | Statut API `OK`, historique prix, lot `#2121` et tous mouvements affichés | **PASS** |
| **TC-12** | Lots & Stock | Approvisionnement (`POST /api/lots`) + ajustement (`PUT /api/lots/2121`) | Modale approvisionnement propre ; ajustement `-5` tracé | **PASS** |
| **TC-13** | Fournisseurs | `KinPharma Express SARL` + liste `suppliers_admin.html` | 25 fournisseurs affichés, UTF-8 propre, boutons `Modifier`/`Supprimer` visibles | **PASS** |
| **TC-14** | Reporting | *Ventes par jour* + *Déclassements / ajustements* + CSV | En-têtes français, format `$`, alignement droite, ajustement `-5` visible | **PASS** |
| **TC-15** | Réapprovisionnement | Chargement `/reapprov.html` (`GET /api/reapprov/suggestions`) | 104 produits, stock expiré isolé en badge rouge, colonne `Urgence` complète | **PASS** |
| **TC-16** | Utilisateurs | Liste `Admin`/`Vendeur`, rejet rôle invalide, anti-auto-désactivation | UTF-8 propre (`Marie Caissière`), auto-désactivation bloquée (`400` + `disabled`) | **PASS** |
| **TC-17** | Paramètres | Affichage `/settings.html` + `GET /api/system/version` | Panneaux côte à côte, `Version: 2.1.0 (main)` affiché | **PASS** |
| **TC-18** | Maintenance | `POST /api/system/update` avec `PHARMAPLUS_ALLOW_GIT_UPDATE=0` | Verrouillé par défaut en HTTP `403` | **PASS** |
| **TC-19** | Encodage UTF-8 | Vérification globale après migration `002_fix_utf8_encoding.py` | 49 lignes réparées, zéro mojibake dans toute l'application | **PASS** |
| **TC-20** | Sécurité / Hash | Audit `master_users` et `utilisateurs` après `003_hash_all_passwords.py` | 100 % des mots de passe hashés (`scrypt:`), 0 mot de passe en clair | **PASS** |
| **TC-21** | Sécurité / 401 | 7 appels API protégés sans en-tête `Authorization` | Tous rejetés en HTTP `401 Unauthorized` | **PASS** |
| **TC-22** | Sécurité / RBAC API | Connexion `vendeurJ` : POS autorisé, routes Admin/SuperAdmin testées | POS `200`, toutes routes Admin & SuperAdmin rejetées en `403` | **PASS** |
| **TC-23** | Sécurité / RBAC UI | Navigation `vendeurJ` dans le navigateur | Redirection `/index.html`, 7 liens Admin masqués, `/users_admin.html` bloqué | **PASS** |
| **TC-24** | Verify-Admin | `POST /api/auth/verify-admin` (Vendeur / faux MDP / Admin même pharmacie) | `403`, `403`, puis `200` pour Admin de la même pharmacie | **PASS** |
| **TC-25** | Logout / Révoc. | `POST /api/auth/logout` puis appel `GET /api/auth/me` | Révocation immédiate du jeton (`401`), retour `/login.html` | **PASS** |
| **TC-26** | Multi / SuperAdmin | Connexion `superadmin` → `/superadmin.html`, KPI, pharmacies & audit | Redirection `/superadmin.html`, 4 KPI, `LEGACY` + `PHARMA_GOMBE`, 12+ logs audit | **PASS** |
| **TC-27** | Multi / RBAC SA | Appel `GET /api/superadmin/pharmacies` par `adminP` (`Admin`) | Rejet strict HTTP `403 Forbidden` | **PASS** |
| **TC-28** | Multi / Création | `POST /api/superadmin/pharmacies` (`PHARMA_GOMBE` + `admin_gombe`, `PENDING`) | Pharmacie + Admin créés en Master dans une transaction unique (`must_change_password=1`) | **PASS** |
| **TC-29** | Multi / Auto-Prov. | 1ère connexion `admin_gombe` sur pharmacie `PENDING` | Provisionnement auto de `pharmaplus_pharma_pharma_gombe` (10 tables + 8 vues) → `CONFIGURING` | **PASS** |
| **TC-30** | Multi / MDP Oblig. | Appel `GET /api/products2` par `admin_gombe` avant changement MDP ; login `vend_gombe` | API `403 PASSWORD_CHANGE_REQUIRED` ; UI redirige automatiquement vers `/change_password.html` | **PASS** |
| **TC-31** | Multi / Passage READY | `POST /api/auth/change-password` par `admin_gombe` | Mot de passe mis à jour (Master + local) et pharmacie passée `CONFIGURING → READY` | **PASS** |
| **TC-32** | Multi / Isolation | Produit `Artemether Gombe 80mg` + vente `$30.00` dans `PHARMA_GOMBE` vs `LEGACY` | `PHARMA_GOMBE` = 1 produit / `$30.00` ; `LEGACY` = 0 fuite ; `X-Pharmacy-Id: 1` par `admin_gombe` rejeté `403` | **PASS** |
| **TC-33** | Multi / Hiérarchie | `admin_gombe` tente de créer un `Admin` puis crée `vend_gombe` (`Vendeur`) | Création `Admin` bloquée `403` ; création `Vendeur` réussie `200` | **PASS** |
| **TC-34** | Multi / Suspension | Suspension `PHARMA_GOMBE` → test API & login `admin_gombe` → réactivation | Bloqué `403` pendant suspension ; accès rétabli `200` après réactivation | **PASS** |
| **TC-35** | Multi / Protection | Tentative de suspension/archivage de `LEGACY` par `SuperAdmin` | Protégé et refusé proprement (`400`) | **PASS** |

---

## 6. Parcours illustré complet de toutes les fonctionnalités (22 captures)

### 6.1 Authentification & Page de connexion (`/login.html`)

Point d'entrée unique de la plateforme (`/` redirige vers `/login.html`). `POST /api/auth/login` authentifie l'utilisateur contre `pharmaplus_master.master_users`, vérifie l'état de sa pharmacie, déclenche si nécessaire le provisionnement automatique à la première connexion d'un `Admin`, puis redirige selon le rôle (`SuperAdmin` → `/superadmin.html`, `Admin` → `/dashboard.html`, `Vendeur` → `/index.html`, ou `/change_password.html` si un changement de mot de passe est requis).

![Écran 01 — Page de connexion PharmaPlus](screenshots/01_login.png)
*Capture 01 : Page de connexion sécurisée `/login.html` (authentification Bearer signée).*

---

### 6.2 Console SuperAdmin Multi-Pharmacie (`/superadmin.html`)

Exclusivement accessible au rôle **`SuperAdmin`** (onglet `🏛️ Pharmacies`), la console pilote l'ensemble du parc pharmaceutique : indicateurs globaux (`Pharmacies`, `Prêtes READY`, `En attente/Config`, `Utilisateurs actifs`), table des pharmacies avec cycle de vie et actions rapides (`Ouvrir`, `Provisionner`, `Admins`, `Suspendre`, `Archiver`/`Restaurer`), et journal d'audit Master en temps réel.

![Écran 17 — Console SuperAdmin Multi-Pharmacie](screenshots/17_superadmin_console.png)
*Capture 02 : Console `/superadmin.html` — 4 KPI globaux, pharmacies `LEGACY` et `PHARMA_GOMBE` en `READY`/`ACTIVE` avec bases MySQL dédiées, et journal d'audit Master.*

Le bouton `+ Nouvelle pharmacie` ouvre un formulaire transactionnel créant simultanément la fiche pharmacie (code unique → base `pharmaplus_pharma_<code>`), son premier compte `Admin` avec mot de passe temporaire obligatoire, et l'option de provisionnement immédiat.

![Écran 18 — Modale de création d'une pharmacie et de son Admin](screenshots/18_superadmin_modale_creation.png)
*Capture 03 : Modale de création d'une nouvelle pharmacie et de son Administrateur initial.*

Le bouton `Admins` sur chaque pharmacie affiche l'ensemble de ses comptes (statut actif / mot de passe temporaire) et permet au `SuperAdmin` d'ajouter de nouveaux comptes `Admin` synchronisés automatiquement dans la base locale de la pharmacie.

![Écran 19 — Modale de gestion des Admins d'une pharmacie](screenshots/19_superadmin_modale_admins.png)
*Capture 04 : Modale « Comptes — Pharmacie de la Gombe (PHARMA_GOMBE) » listant `admin_gombe` (`Admin`) et `vend_gombe` (`Vendeur`, `MDP temp.`).*

---

### 6.3 Isolation Multi-Pharmacie & Changement de mot de passe obligatoire

En cliquant sur `Ouvrir` pour `PHARMA_GOMBE`, le `SuperAdmin` bascule son contexte actif via l'en-tête sécurisé `X-Pharmacy-Id` (interdit aux `Admin`/`Vendeur` d'autres pharmacies). La pastille `Pharmacie: Pharmacie de la Gombe (PHARMA_GOMBE)` confirme le tenant courant, le tableau de bord n'affiche que les chiffres propres à cette pharmacie (`$30.00`, `1` vente), et les prévisions ML affichent proprement `Données insuffisantes (< 14j)`.

![Écran 20 — Tableau de bord isolé PHARMA_GOMBE](screenshots/20_multi_dashboard_gombe.png)
*Capture 05 : Tableau de bord isolé sur `PHARMA_GOMBE` — `CA Aujourd'hui: $30.00`, `1` vente, `1` produit actif et état explicite sur les prévisions ML.*

Dans le module Produits de `PHARMA_GOMBE`, seul `Artemether Gombe 80mg` (lot `#1`, stock `48`, mouvements `entree` +50 et `sortie` 2) apparaît : aucune donnée des 104 produits de `LEGACY` n'est visible.

![Écran 21 — Catalogue produits isolé PHARMA_GOMBE](screenshots/21_multi_produits_gombe.png)
*Capture 06 : Preuve visuelle d'isolation physique sur `/products_admin.html` (`PHARMA_GOMBE`) — seul `Artemether Gombe 80mg` existe dans la base `pharmaplus_pharma_pharma_gombe`.*

Tout nouvel utilisateur créé (`Admin` ou `Vendeur`) ou dont le mot de passe a été réinitialisé (`must_change_password = 1`) est automatiquement redirigé vers `/change_password.html` et bloqué en `403 PASSWORD_CHANGE_REQUIRED` sur le métier tant qu'il n'a pas défini un mot de passe personnel d'au moins 8 caractères.

![Écran 22 — Changement de mot de passe obligatoire](screenshots/22_changement_mdp_obligatoire.png)
*Capture 07 : Écran `/change_password.html` imposé automatiquement à la connexion de `vend_gombe`.*

---

### 6.4 Tableau de bord décisionnel & Prévisions ML (`/dashboard.html` — Pharmacie `LEGACY`)

Sur une pharmacie disposant d'un historique riche (`LEGACY`, 48 000+ ventes), `/api/dashboard/summary` agrège les 20 requêtes en une seule connexion (`763 ms`), alimentant les 9 KPI, les 3 prévisions ML (`Ridge` + cache 5 min par base), les 7 graphiques Chart.js locaux et les 3 panneaux d'alertes.

![Écran 02 — Tableau de bord KPI et prévisions ML](screenshots/02_dashboard_top.png)
*Capture 08 : Vue supérieure du Tableau de bord (`LEGACY`) — 12 cartes KPI & Prévisions ML (`CA Aujourd'hui: $206.00`, `CA YTD: $478,722.90`, `Marge brute 30j: $296.00`, statut API `OK`).*

![Écran 03 — Graphiques Chart.js et panneau d'alertes](screenshots/03_dashboard_charts.png)
*Capture 09 : Les 7 graphiques Chart.js alimentés et le panneau Alertes (Expirations proches triées chronologiquement, Stock bas et Résumé stock).*

---

### 6.5 Caisse POS — Module Vente (`/index.html`)

Interface 3 colonnes (*Saisie rapide* + clavier numérique, *Panier en cours*, *Paniers en attente*), autocomplétion FEFO avec numéro de lot et date d'expiration, blocage des lots expirés ou en rupture, verrou transactionnel `FOR UPDATE` et modale d'autorisation administrateur serveur (`/api/auth/verify-admin`).

![Écran 04 — Caisse POS accueil 3 colonnes](screenshots/04_pos_accueil.png)
*Capture 10 : Écran d'accueil de la caisse POS (`POS-01`) en disposition 3 colonnes.*

![Écran 05 — Recherche FEFO et panier POS en cours](screenshots/05_pos_recherche_panier.png)
*Capture 11 : Panier alimenté avec `Vitamine B12 1000mcg` (`Lot #2121`, `$13.90`) et autocomplétion FEFO active pour `Para`.*

![Écran 06 — Modale d'autorisation administrateur serveur](screenshots/06_pos_modale_admin.png)
*Capture 12 : Modale d'autorisation administrateur vérifiée côté serveur (`/api/auth/verify-admin`).*

---

### 6.6 Gestion des Produits, Lots, Mouvements & Prix (`/products_admin.html`)

Fiche produit CRUD, historique audité des prix (`historique_prix`), tableau des lots avec badge rouge `Expiré` automatique, création/ajustement de lots (`lot_stock` + `stock_mouvements`) et journal complet des mouvements.

![Écran 07 — Fiche produit Vitamine B12, historique prix, lot et mouvements](screenshots/07_produits_fiche.png)
*Capture 13 : Fiche `Vitamine B12 1000mcg` (ID `105`) — prix `$13.90`, historique `$12.50 → $13.90`, lot `#2121` (`Stock: 93`) et mouvements complets.*

![Écran 08 — Modale d'approvisionnement nouveau lot](screenshots/08_produits_modale_lot.png)
*Capture 14 : Modale d'approvisionnement (*Nouveau lot*) créant atomiquement le lot et le mouvement `'entree'`.*

---

### 6.7 Gestion des Fournisseurs (`/suppliers_admin.html`)

CRUD fournisseurs avec recherche multi-champs, encodage UTF-8 propre et protection anti-suppression (`409 Conflict` avec option `cascade=1`).

![Écran 09 — Gestion des fournisseurs](screenshots/09_fournisseurs.png)
*Capture 15 : Liste des fournisseurs (`KinPharma Express SARL`, `BioPharm Montréal`, `MediStock Québec`, `Laboratoires SantéPlus`) avec boutons `Modifier` et `Supprimer` entièrement visibles.*

---

### 6.8 Reporting analytique & Export CSV (`/reporting.html`)

8 rapports filtrables par période avec en-têtes français, formatage monétaire `$`, alignement à droite et export CSV UTF-8.

![Écran 10 — Reporting Ventes par jour](screenshots/10_reporting_ventes.png)
*Capture 16 : Rapport « Ventes par jour » sur l'année courante avec export CSV.*

![Écran 11 — Reporting Déclassements et ajustements](screenshots/11_reporting_ajustements.png)
*Capture 17 : Rapport « Déclassements / ajustements » affichant l'ajustement `-5` sur `Vitamine B12 1000mcg` (Lot `#2121`).*

---

### 6.9 Réapprovisionnement intelligent (`/reapprov.html`)

Suggestions de commande basées sur la consommation réelle 30 jours, le délai fournisseur, le stock de sécurité et le stock valide (unités expirées isolées en badge rouge).

![Écran 12 — Réapprovisionnement intelligent](screenshots/12_reapprovisionnement.png)
*Capture 18 : Tableau des 104 produits actifs avec badges d'unités expirées (`exp.`) et colonne `Urgence` complète.*

---

### 6.10 Gestion des Utilisateurs (`/users_admin.html`)

Gestion des utilisateurs synchronisée entre `pharmaplus_master.master_users` et la table locale `utilisateurs` de la pharmacie courante. Un `Admin` ne peut créer que des comptes `Vendeur` et ne peut pas se désactiver lui-même.

![Écran 13 — Liste des utilisateurs](screenshots/13_utilisateurs_liste.png)
*Capture 19 : Liste des utilisateurs de la pharmacie (`Admin Principal`, `Jean Vendeur`, `Marie Caissière`) avec protection anti-auto-désactivation.*

![Écran 14 — Modale création nouvel utilisateur](screenshots/14_utilisateurs_modale.png)
*Capture 20 : Modale de création de compte utilisateur.*

---

### 6.11 Paramètres & Versionnement système (`/settings.html`)

Affichage en direct de la version et de la branche Git (`Version: 2.1.0 (main)`), avec mise à jour distante verrouillée par défaut (`PHARMAPLUS_ALLOW_GIT_UPDATE=0`).

![Écran 15 — Paramètres et version système 2.1.0](screenshots/15_parametres.png)
*Capture 21 : Page Paramètres affichant `Version: 2.1.0 (main)` et le formulaire de configuration.*

---

### 6.12 Contrôle d'accès RBAC — Vue restreinte Vendeur (`/index.html`)

Lors d'une connexion `Vendeur` (`vendeurJ`), seuls le module `Vente` et le bouton `Déconnexion` sont accessibles ; tous les modules d'administration sont masqués et protégés en `403`.

![Écran 16 — Vue RBAC restreinte Vendeur](screenshots/16_rbac_vendeur_pos.png)
*Capture 22 : Session `Jean Vendeur (Vendeur)` — navigation restreinte au module POS (`Vente`).*

---

## 7. Feuille de route suivante — Industrialisation (v2.2 / v3.0)

1. **Consolidation API** : suppression des 9 blueprints historiques dupliqués (`products`, `productmgt`, `sales`, `stock`, `modStock`, `qte_stock_lot`, `topProduitVendu`, `produit_expiration`, `users`) une fois toute dépendance externe vérifiée.
2. **Qualité & CI/CD** : transformation des scripts de validation en suite `pytest` officielle + workflow GitHub Actions.
3. **Déploiement Production** : serveur WSGI (`waitress` / `gunicorn`), conteneurisation `Dockerfile` + `docker-compose.yml` (Flask + MySQL), et maintenance de schémas multi-pharmacies depuis la console SuperAdmin.
