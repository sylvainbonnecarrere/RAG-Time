# Guide d’installation locale — RAG-Time

> **Installation one-click : en cours de développement.** Le parcours manuel ci-dessous est la référence pour Windows 11, PowerShell ou WSL2.
>
> Pour la configuration complète, les commandes multi-OS et les limites de production, consulter le [README](../README.md#configuration-locale-avec-des-données-réelles).

RAG-Time peut exécuter l’ingestion, les embeddings et la génération avec des services locaux. Le téléchargement initial des modèles nécessite une connexion réseau ; l’inférence utilise ensuite Ollama en local.

## Prérequis

- Node.js 20 ou supérieur et npm ;
- Python 3.12 ou supérieur ;
- Docker avec le plugin `docker compose` ;
- Ollama installé et démarré ;
- les ports `3000`, `8000`, `5432`, `6379` et `11434` disponibles.

Les besoins en CPU, mémoire et stockage dépendent des modèles et du corpus. Ne pas retenir de configuration matérielle minimale sans mesure sur l’instance cible.

## 1. Créer le fichier de configuration

À la racine du dépôt :

```powershell
Copy-Item .env.example .env
```

Adapter `.env` en suivant le tableau du [README](../README.md#configuration-locale-avec-des-données-réelles), notamment :

- remplacer `SECRET_KEY` et le mot de passe PostgreSQL par des valeurs locales fortes ;
- conserver la cohérence entre `POSTGRES_PASSWORD` et `DATABASE_URL` ;
- utiliser `VITE_API_MODE=real`, `VITE_API_BASE_URL=/api/v1` et `VITE_BACKEND_ORIGIN=http://127.0.0.1:8000` ;
- renseigner `OLLAMA_BASE_URL=http://127.0.0.1:11434` pour les processus sur l’hôte ;
- ne définir `RAGTIME_DEMO_PASSWORD` que pour une démo locale explicitement voulue.

Ne pas committer `.env`. La migration initiale suppose actuellement les identifiants `ragtime` et `ragtime_db` ; les adapter dans le code avant de changer ces noms.

Certaines variables du gabarit ne sont pas lues par le cœur applicatif sur cette version. Ne pas considérer `ENFORCE_TENANT_RLS` ou `STRICT_SECURE_COOKIES` comme des contrôles actifs sans modification et test du code.

## 2. Démarrer PostgreSQL et Redis sur le loopback

Le Compose publié sur `main` publie les ports sur toutes les interfaces par défaut. Sous PowerShell, limiter les publications à l’hôte local :

```powershell
$env:POSTGRES_PORT = "127.0.0.1:5432"
$env:REDIS_PORT = "127.0.0.1:6379"
docker compose -f docker-compose.yml up -d postgresql redis
docker compose -f docker-compose.yml ps
```

Le script `docker/postgres/init.sql` initialise le schéma et les données de démonstration lors de la première initialisation du volume PostgreSQL. Sur une base existante, vérifier `alembic current` avant d’appliquer les migrations.

`install/setup.ps1` peut servir au diagnostic et à l’initialisation partielle de l’environnement. Il ne lance pas à lui seul la pile complète et ne constitue pas une installation one-click validée.

## 3. Préparer Ollama

```powershell
ollama serve
ollama pull nomic-embed-text
ollama pull llama3.2:3b
curl http://127.0.0.1:11434/api/tags
```

Exécuter `ollama serve` dans un terminal dédié si le service n’est pas déjà actif.

## 4. Installer Python et appliquer les migrations

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements.txt
alembic upgrade head
```

Les dépendances Python du dépôt ne sont pas entièrement verrouillées. Pour une installation reproductible, figer les versions dans un environnement validé.

## 5. Démarrer la pile

La commande Windows suivante exécute la readiness, les migrations, l’API, le worker ARQ et Vite :

```powershell
npm ci
npm run dev:stack
```

Attention : `scripts/start_local_stack.ps1` écoute sur `0.0.0.0`. Pour une instance strictement locale, utiliser les commandes manuelles avec `--host 127.0.0.1` détaillées dans le [README](../README.md#5-démarrer-le-backend-le-worker-et-le-frontend).

## 6. Vérifier le parcours réel

```powershell
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/api/v1/auth/me
```

Le second appel doit retourner `401` sans session. Ouvrir `http://127.0.0.1:3000`, sélectionner un tenant existant, se connecter avec un compte explicitement configuré, importer un document, attendre `indexed`, puis vérifier les sources et `message.completed`.

Sur `main`, l’authentification de démo, la concordance des tenants et les contrôles d’autorisation restent à valider. Ne pas exposer cette instance sur un réseau public ni l’utiliser avec des données sensibles avant la levée des blocages documentés dans le README.
