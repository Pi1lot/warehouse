# Jumpstart

This guide sets up Warehouse on a new Ubuntu or Debian Linux machine. The web
application uses Python and Flask. It can keep its catalog in memory or store
it persistently in MongoDB. Docker Compose runs MongoDB for local development;
the MongoDB container includes `mongosh`.

## 1. Install the machine-level tools

Install Git, Python 3.10 or newer, the Python virtual environment and pip
packages, and Docker Engine with its Compose plugin. On Ubuntu or Debian:

```bash
sudo apt update
sudo apt install -y git python3 python3-venv python3-pip
```

Install Docker Engine and the Docker Compose plugin using Docker's official
instructions for your Linux distribution:
[Install Docker Engine](https://docs.docker.com/engine/install/). Start the
Docker service if the installation does not start it automatically. Check
that both commands work:

```bash
docker --version
docker compose version
```

Your account must be allowed to use Docker. Depending on the installation,
that may mean running Docker commands with `sudo`, or adding your account to
the `docker` group and signing in again. Docker group membership grants
administrator-level access to the machine.

No separate MongoDB server or host-installed `mongosh` is needed for the
local setup: Compose downloads and starts the MongoDB 8 image, which supplies
both `mongod` and `mongosh`.

## 2. Get the project and install Python dependencies

Clone the repository (replace the example URL with the repository URL):

```bash
git clone <repository-url> warehouse
cd warehouse
```

Create and activate a virtual environment, then install the pinned runtime
and development dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt -r requirements-dev.txt
```

The runtime packages are Flask and PyMongo. The development packages add
pytest and Ruff. Activate `.venv` again with `source .venv/bin/activate`
whenever you open a new terminal to work on the project.

## 3. Start MongoDB

From the project directory, start the database in the background:

```bash
docker compose up -d
docker compose ps
```

Compose publishes MongoDB on `localhost:27017` and stores its files in the
Docker volume `warehouse-mongo-data`, so the catalog survives container
restarts. The service has a health check; wait until it reports `healthy`
before connecting. The app's default MongoDB connection is
`mongodb://localhost:27017`, and its default database is `warehouse`.

Open MongoDB Shell inside the running container:

```bash
docker compose exec mongodb mongosh
```

At the `mongosh` prompt, check the server and inspect the catalog:

```javascript
db.adminCommand({ ping: 1 })
use warehouse
show collections
db.product.countDocuments()
```

Exit the shell with `exit`. The database and `product` collection are created
when the application or seed script first writes data. You can run `mongosh`
directly without an interactive prompt too:

```bash
docker compose exec mongodb mongosh --quiet --eval 'db.adminCommand({ ping: 1 })'
```

## 4. Run the application

Choose a backend by setting `STORE_BACKEND`. This setting is required; there
is no default.

For persistent storage, start MongoDB as described above, then run:

```bash
STORE_BACKEND=mongo python run.py
```

To use the empty, in-memory catalog instead (data is lost when the process
stops):

```bash
STORE_BACKEND=memory python run.py
```

The Flask server listens on `http://localhost:5000`. Open that address in a
browser. Useful API checks from another terminal are:

```bash
curl http://localhost:5000/meta
curl http://localhost:5000/api/products
curl http://localhost:5000/api/products/stats
```

Stop the server with `Ctrl+C`.

### MongoDB connection settings

The defaults work with the local Compose service. To use a different MongoDB
server or database, set these variables in the same terminal before starting
the app (or the seed script):

```bash
export STORE_BACKEND=mongo
export MONGO_URI='mongodb://localhost:27017'
export MONGO_DB='warehouse'
python run.py
```

`MONGO_URI` defaults to `mongodb://localhost:27017` and `MONGO_DB` defaults
to `warehouse`. If MongoDB requires credentials or TLS, use the connection
URI supplied by that server's administrator.

## 5. Add sample data (optional)

The `seed.py` script writes generated products to MongoDB, not to the memory
backend. Make sure MongoDB is running and activate the virtual environment,
then run:

```bash
python seed.py --count 50000
```

The default is 50,000 products. To discard the current `warehouse` database
before seeding, add `--reset`:

```bash
python seed.py --reset
```

**`--reset` deletes the configured database.** Use it only when you intend to
replace that catalog. For another size, pass `--count N`; the script suggests
at least 20,000 products but permits smaller counts.

## 6. Stop and restart MongoDB

Stop the container while keeping the saved catalog:

```bash
docker compose down
```

Start it again later with `docker compose up -d`. To permanently delete the
saved catalog as well, run `docker compose down -v` (this removes the Compose
data volume).

## Optional development commands

With the virtual environment active and MongoDB running, the project tests
can be run with:

```bash
pytest
```

To measure API response times, start the app and then, in another activated
terminal, run:

```bash
python bench.py --url http://localhost:5000 --runs 5
```
