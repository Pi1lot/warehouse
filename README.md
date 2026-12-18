# Warehouse

Une interface web et une API de catalogue produits.

Pré-requis :

- Un système Linux ;
- Python 3.10 minimum ;
- Connaissances de base du langage Python.


## Premier démarrage

Le backend `memory` démarre avec un catalogue vide à chaque lancement. Le
backend `mongo` conserve les données dans MongoDB.

Pour le démarrer :

```bash
# 1. Virtualenv + dépendances
sudo apt install python3-virtualenv
virtualenv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt

# 2. Démarrer MongoDB 8 (nécessaire pour le backend Mongo, le seeding
# et les tests)
docker compose up -d

# 3. Lancer l'API (backend de référence en mémoire uniquement :
# catalogue neuf et vide à chaque démarrage) :
STORE_BACKEND=memory python run.py
```

L'API tourne sur `http://localhost:5000`. À essayer :

```bash
curl http://localhost:5000/meta
curl "http://localhost:5000/api/products?page=1&sort_field=price&sort_ascending=true"
curl "http://localhost:5000/api/products/stats"
```


## Les backends

Deux backends implémentent le même contrat de repository :

- `memory_repository.py:InMemoryProductRepository` :
  l'implémentation de référence. Toute donnée stockée ici est perdue au
  redémarrage du service.
- `mongo_repository.py:MongoProductRepository` :
  implémentation MongoDB persistante.

### Schéma MongoDB

Le backend Mongo utilise une collection `product`. Chaque document contient
les champs d'un seul produit, dont `category` et `brand` sous forme de chaînes
(le nom directement embarqué), par exemple :

```json
{"_id": "…", "name": "…", "category": "Books", "brand": "Acme"}
```

Les catégories et marques sont des valeurs dérivées des produits : il n'y a
pas de collections séparées avec des listes de produits. Une catégorie ou
marque sans produit n'existe donc pas dans ce backend. Renommer met à jour les
produits concernés; supprimer détache leurs valeurs. Les identifiants API des
catégories et marques sont leurs noms (un renommage change donc l'identifiant).

MongoDB limite chaque document BSON à 16 Mio. Le catalogue n'est jamais
enregistré dans un document unique : chaque produit est inséré dans son propre
document, et les insertions en lot (`create_products`) restent une suite de
documents indépendants. La limite s'applique donc à un produit individuel,
pas au nombre total de produits.

La variable d'environnement `STORE_BACKEND` est obligatoire (pas de valeur
par défaut). Pour basculer sur l'implémentation MongoDB, donnez-lui la
valeur `mongo`. Par exemple:

```bash
STORE_BACKEND=mongo python run.py
```

ou

```bash
export STORE_BACKEND=mongo
python run.py
```


## Génération de données

Le script `seed.py` génère des produits et les insère dans la base de données
MongoDB.

Pour pouvoir l'utiliser, vous devez d'abord compléter `MongoProductRepository`.

```bash
python seed.py --reset         # d'abord effacer toute la base de données, puis insérer
python seed.py --count 100000  # une autre taille (minimum : 20000)
```

Le jeu de données est déterministe (graine RNG fixe), sauf `created_at`. Toutes
les insertions passent par `create_products` par lots de 500 ; `seed.py` ne
construit volontairement aucun index. C'est l'application qui le fait au
démarrage.


## Tests

```bash
pytest
```

Ces tests automatiques testent le backend `memory` aussi bien que le backend
`mongo`. Tant que vous n'aurez pas implémenté correctement le backend `mongo`,
ils échoueront.

Alternativement:

```bash
# -x : s'arrete au premier test qui échoue
# -vv : sortie plus détaillée
pytest -xvv
```

Pour ne lancer qu'un seul test, utiliser son identifiant complet tel que
donné par `pytest -v` (les guillemets sont obligatoires : sans eux, le
shell interprète les crochets) :

```bash
pytest -vv "tests/test_repository.py::test_get_product_missing[memory]"
```

Avec `--log-level INFO`, les lignes journalisées apparaissent dans le rapport
des tests qui échouent ; avec `--log-cli-level INFO` en plus, elles
s'affichent aussi en direct pendant l'exécution :

```bash
pytest -xvv --log-level INFO --log-cli-level INFO
```


## Mesure des performances

Le script `bench.py` (bibliothèque standard uniquement) mesure les temps de
réponse de l'API : moyenne / min / max en millisecondes sur N allers-retours
par scénario. Outre la liste, la consultation d'un produit par identifiant,
la liste des catégories et les statistiques, il mesure trois scénarios de
recherche : par catégorie, par marque et par nom (`search_text`). Chaque
scénario résout une valeur concrète au démarrage (première catégorie,
première marque, nom complet du premier produit de la page 1) ; c'est le
terrain de comparaison idéal pour évaluer l'impact des index MongoDB.
L'API doit être en cours d'exécution, et idéalement alimentée par `seed.py`
: sur un catalogue vide, les scénarios de liste, de consultation et de
recherche sont ignorés.

```bash
python bench.py --url http://localhost:5000 --runs 5
```


## Avertissement

Ceci est un exercice pédagogique, pas un produit. Aucune mesure de
sécurité n'est implémentée : pas d'authentification ni
d'autorisation, et la validation des entrées n'est pas une priorité.
N'exposez jamais cette application à un réseau que vous ne
contrôlez pas.
