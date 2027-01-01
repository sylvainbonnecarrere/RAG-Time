# RAG-Time

Bienvenue sur RAG-Time, une application RAG auto-hébergée qui permet de transformer vos documents en réponses sourcées avec des modèles exécutés localement et de garder le contrôle de vos données.

> **Installation one-click : en cours de développement.** Les commandes manuelles ci-dessous constituent le parcours de référence pour configurer une instance locale.
>
> **Statut :** socle de développement avec possibilité d’utiliser vos propres documents en local. Le code actuel ne constitue pas encore une application de production multi-utilisateur prête à l’emploi.
>
> **Licence :** une demande d’ajout de la licence MIT a été préparée pour validation du lead ; aucun fichier `LICENSE` n’est encore présent.

## Fonctionnalités

- Ingestion documentaire, versionnement et empreintes SHA-256.
- Recherche hybride dense et lexicale, réordonnancement et citations des sources.
- Streaming des réponses avec Server-Sent Events (SSE).
- File d’ingestion asynchrone avec Redis et ARQ.
- Exécution locale des modèles avec Ollama : `llama3.2:3b` pour la génération et `nomic-embed-text` pour les embeddings.

## Architecture et pipeline

| Couche | Technologie | Usage |
|---|---|---|
| Frontend | React, Vite, TypeScript | Interface web et consommation de l’API REST/SSE |
| Backend | FastAPI, Python 3.12+ | API, authentification de démo, ingestion et chat |
| Persistance | PostgreSQL 16 + pgvector | Documents, versions, chunks et embeddings |
| Jobs | Redis + ARQ | Traitement asynchrone de l’ingestion |
| Inférence | Ollama natif | Génération et embeddings locaux |

Le pipeline actuel est le suivant :

```text
Question → embedding → recherche dense pgvector + recherche lexicale PostgreSQL FTS
→ fusion RRF → réordonnancement → prompt sourcé → streaming SSE
```

Le filtre `tenant_id` est présent dans les requêtes SQL avant la limite de résultats. Cela ne remplace pas les contrôles d’autorisation applicatifs ni une validation RLS sur PostgreSQL réel.

Le code appelle la recherche lexicale « BM25 », mais la requête sparse utilise PostgreSQL Full-Text Search (`tsvector` et `ts_rank_cd`). Le réordonnancement essaie l’endpoint `/api/rerank` avec `bge-reranker-base`, puis utilise un score déterministe de repli si ce service est indisponible.

Aucun système RAG ne garantit « zéro hallucination ». La qualité doit être évaluée avec un jeu de questions de référence et des métriques de retrieval et de génération ; ces métriques ne sont pas publiées dans cette version de la documentation.

## Prérequis

- Node.js 20 ou supérieur et npm.
- Python 3.12 ou supérieur.
- Docker avec le plugin `docker compose`.
- Ollama installé et démarré.
- Ports locaux disponibles : `3000` (frontend), `8000` (API), `5432` (PostgreSQL), `6379` (Redis) et `11434` (Ollama).

Pour une instance strictement locale, utiliser des bindings loopback (`127.0.0.1`) et ne pas exposer PostgreSQL, Redis ou l’API sur un réseau public.

## Configuration locale avec des données réelles

### 1. Cloner le projet et créer la configuration

```bash
git clone https://github.com/sylvainbonnecarrere/RAG-Time.git
cd RAG-Time
cp .env.example .env
```

Sous PowerShell, remplacer la dernière commande par :

```powershell
Copy-Item .env.example .env
```

Ouvrir `.env` et adapter au moins les valeurs suivantes :

| Variable | Configuration locale attendue |
|---|---|
| `RAGTIME_ENV` | `development` pour un poste de développement |
| `SECRET_KEY` | Une clé secrète aléatoire, différente de la valeur du gabarit |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Les identifiants de la base locale, avec un mot de passe fort |
| `DATABASE_URL` | `postgresql+asyncpg://<utilisateur>:<mot-de-passe>@127.0.0.1:5432/<base>` |
| `REDIS_URL` | `redis://127.0.0.1:6379/0` pour les processus sur l’hôte |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` pour les processus sur l’hôte |
| `OLLAMA_LLM_MODEL` | `llama3.2:3b` |
| `OLLAMA_EMBED_MODEL` | `nomic-embed-text` |
| `VITE_API_MODE` | `real` pour utiliser le backend au lieu du client mémoire |
| `VITE_API_BASE_URL` | `/api/v1` avec le proxy Vite |
| `VITE_BACKEND_ORIGIN` | `http://127.0.0.1:8000` |
| `BACKEND_CORS_ORIGINS` | `["http://127.0.0.1:3000","http://localhost:3000"]` |
| `RAGTIME_DEMO_PASSWORD` | Uniquement pour une démo locale explicitement configurée ; laisser vide pour désactiver ces comptes |

Encoder les caractères spéciaux du mot de passe dans `DATABASE_URL`. Ne jamais committer `.env` ni recopier ses valeurs dans les logs ou la documentation.

La migration initiale suppose actuellement les identifiants `ragtime` et `ragtime_db` ; adapter le code avant de changer ces noms.

Les processus conteneurisés utilisent les noms de services `postgresql` et `redis`, et `host.docker.internal` pour joindre Ollama depuis un conteneur. Ne pas réutiliser sans adaptation les URL `127.0.0.1` dans les conteneurs.

Certaines variables du gabarit ne pilotent pas le cœur applicatif sur cette version, notamment `ENFORCE_TENANT_RLS`, `STRICT_SECURE_COOKIES`, `REDIS_HOST`, `PROMETHEUS_PORT` et `ALERTMANAGER_PORT`. `POSTGRES_HOST` n’est utilisé que par les scripts de backup/restore. Vérifier chaque variable avant de considérer qu’un contrôle est actif.

### 2. Démarrer PostgreSQL et Redis en local

Le Compose publié sur `main` publie les ports sur toutes les interfaces par défaut. Pour limiter l’infrastructure au loopback, définir les ports d’hôte avec une adresse explicite.

Sous Bash :

```bash
POSTGRES_PORT=127.0.0.1:5432 REDIS_PORT=127.0.0.1:6379 \
  docker compose -f docker-compose.yml up -d postgresql redis
```

Sous PowerShell :

```powershell
$env:POSTGRES_PORT = "127.0.0.1:5432"
$env:REDIS_PORT = "127.0.0.1:6379"
docker compose -f docker-compose.yml up -d postgresql redis
```

Vérifier les conteneurs :

```bash
docker compose -f docker-compose.yml ps
```

Le script `docker/postgres/init.sql` initialise le schéma et les données de démonstration lors de la première initialisation du volume PostgreSQL. Pour une base existante, vérifier l’état avec `alembic current` avant d’appliquer de nouvelles migrations.

### 3. Préparer Ollama

Dans un terminal dédié :

```bash
ollama serve
```

Puis télécharger les modèles requis :

```bash
ollama pull nomic-embed-text
ollama pull llama3.2:3b
curl http://127.0.0.1:11434/api/tags
```

Le téléchargement initial nécessite une connexion réseau. L’inférence et les embeddings utilisent ensuite le modèle local, sans appel à une API LLM externe.

### 4. Installer les dépendances Python et appliquer les migrations

Sous Bash :

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
alembic upgrade head
```

Sous PowerShell :

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements.txt
alembic upgrade head
```

Le fichier `backend/requirements.txt` actuel contient des contraintes minimales, pas un verrouillage complet des versions. Pour une installation reproductible, figer les dépendances dans un environnement ou un fichier de verrouillage validé.

### 5. Démarrer le backend, le worker et le frontend

Dans un premier terminal, avec l’environnement Python activé :

```bash
uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Dans un deuxième terminal, avec l’environnement Python activé :

```bash
# Bash
PYTHONPATH=backend python -m arq app.core.worker.WorkerSettings
```

Sous PowerShell :

```powershell
$env:PYTHONPATH = (Get-Location).Path + "\backend"
python -m arq app.core.worker.WorkerSettings
```

Dans un troisième terminal :

```bash
npm ci
npx vite --host 127.0.0.1 --port 3000
```

Le script npm `dev` écoute par défaut sur `0.0.0.0` ; la commande Vite ci-dessus est préférée pour une instance strictement locale. Sur Windows, `npm run dev:stack` peut lancer les migrations, l’API, le worker et Vite, mais ce script utilise également `0.0.0.0` et ne remplace pas une installation one-click multi-OS validée.

### 6. Vérifier le parcours avec vos documents

```bash
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/api/v1/auth/me
```

Le second appel doit retourner `401` sans session. Ouvrir ensuite `http://127.0.0.1:3000`, sélectionner un tenant existant, se connecter avec un compte explicitement configuré, importer un document, attendre que son job soit `indexed`, puis vérifier les sources et l’événement `message.completed` du chat.

Le compte de démo et le tenant actif doivent être cohérents ; les membreships et les droits d’accès restent à valider. Sur cette version de `main`, l’authentification reste une démo et ce parcours doit être validé avec les vrais services avant tout usage avec des données sensibles.

## Limites avant une mise en production

Les points suivants restent des blocages sur `main` :

- Les comptes `admin@ragtime.local` et `auditeur@ragtime.local` sont des comptes de démo conditionnés par `RAGTIME_DEMO_PASSWORD` ; il n’y a pas de stockage utilisateur de production dans cette version.
- `backend/app/api/deps.py` accepte encore un fallback `Authorization: Bearer`. Les routes de chat ne déclarent pas de dépendance `current_user`, et la vérification `X-Tenant-ID` compare seulement le header au payload.
- Les routes tenants, documents et presets ne sont pas toutes protégées par des contrôles d’authentification et de membership équivalents à ceux attendus pour un usage multi-utilisateur.
- `backend/app/core/database.py` capture certaines erreurs de `SET ROLE`/`RESET ROLE` et continue l’exécution. La RLS doit être testée avec PostgreSQL réel et doit être fail-closed.
- Le Compose et `.env.example` contiennent des valeurs par défaut et des publications réseau à durcir. Les dépendances Python ne sont pas entièrement verrouillées.
- Aucun résultat chiffré de Recall@k, MRR, nDCG, fidélité ou taux d’abstention n’est fourni ici. Les tests avec mocks ne remplacent pas une évaluation RAG ni une validation d’intégration.

## Tests et contrôles

Avec les dépendances installées et les services de test disponibles :

```bash
npm ci
npm run lint
npm run build
npm run test:in-app

pytest backend/tests/ -v
ruff check backend/
mypy backend/ --ignore-missing-imports
```

Les tests backend attendent PostgreSQL et Redis ; Ollama peut être mocké pour la CI. Une validation réelle du parcours chunks → chat nécessite les services réels et leurs artefacts.

## Documentation complémentaire

- [Cadrage de l’installateur](./guide/installateur/README.md)
- [Guide d’installation Windows](./install/install.md)
