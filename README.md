# Cost Optimize Recommender

Azure cost optimization platform that syncs subscription inventory, collects utilization metrics, and surfaces savings recommendations.

**Stack:** Python (FastAPI microservices), React, PostgreSQL, Azure SDK

## Quick start (Docker Desktop)

```bash
cp docker/.env.example docker/.env
./docker/build.sh up
```

- Frontend: http://127.0.0.1:3000
- API gateway: http://127.0.0.1:8080
- API docs (gateway): http://127.0.0.1:8080/docs

### Mock mode (no Azure credentials)

Set `AZURE_MOCK_MODE=true` in `docker/.env` (and `docker/desktop/.env`) and run `./docker/build.sh up`. Costs, inventory and findings come from fixtures in `data/mock_azure`; nothing calls Azure. The example files default to `false`, so a fresh copy talks to real Azure.

### End-to-end tests

```bash
./docker/build.sh e2e            # builds the stack in mock mode, seeds mock data, runs Playwright (e2e/)
E2E_NO_BUILD=1 ./docker/build.sh e2e   # skip the image build
```

e2e writes mock subscriptions into the stack's Postgres volume and leaves the backends in mock mode. It refuses to run if the database already holds non-mock subscriptions; run `./docker/build.sh reset-db` first, or set `E2E_ALLOW_SHARED_DB=1` to proceed anyway. Set `AZURE_MOCK_MODE=false` and re-run `up` afterwards to return to real Azure.

### Real Azure

Set `AZURE_MOCK_MODE=false` and provide credentials (`AZURE_AUTH_MODE`, `AZURE_TENANT_ID`, and a service principal or `az login` as described in `docker/.env.example`, or configure via the Settings UI). The identity needs only read-only roles at subscription scope:

- Reader
- Cost Management Reader
- Monitoring Reader

Copy `docker/desktop/.env.example` to `docker/desktop/.env` if compose prompts for it. `./docker/build.sh up` can create env files from examples.

## Local development (without Docker)

```bash
cp .env.example .env          # bare-metal / uvicorn
pip install -r requirements.txt -r requirements-dev.txt

# All routes in one process (tests and API smoke)
uvicorn app.integration_app:app --host 127.0.0.1 --port 8000 --reload

# Frontend
cd frontend && npm install && npm start
```

## Repository layout

| Folder | Purpose |
|--------|---------|
| [app/](app/README.md) | Shared backend library, routers, optimizer, resource definitions |
| [services/](services/README.md) | Production microservices (gateway, inventory, cost, analysis, metrics) |
| [frontend/](frontend/README.md) | React UI |
| [data/](data/README.md) | Threshold JSON, assessment specs, Azure reference data |
| [it_services/](it_services/README.md) | Per-resource Python packages (metrics, rules, SKU data) |
| [docker/](docker/README.md) | Docker Compose, build scripts, local stack |
| [tests/](tests/README.md) | Pytest suite |
| [migrations/](migrations/README.md) | SQL schema migrations |
| [design/](design/README.md) | Static UI concept prototypes |

## Tests

```bash
pytest tests/
# or focused suite:
./scripts/run-fast-tests.sh
```

## Configuration

- Root `.env.example` — bare-metal / single-process dev
- `docker/.env.example` — Docker stack (Postgres, auth, workers)
- See [docker/README.md](docker/README.md) for profiles (`dev` vs `prod`)

### Mock Azure mode

Set `AZURE_MOCK_MODE=true` (default `false`; enabled in the Docker `.env.example` files) to run the whole app
without Azure credentials. The credential, every ARM / Cost Management / Monitor / Advisor call and the public
Retail Prices API are answered from deterministic fixtures in `data/mock_azure/` (2 subscriptions, 5 resource
groups, ~50 resources with 90 days of costs and metrics, including idle VMs, unattached disks, oversized App
Service plans and orphaned public IPs). Real parsing, persistence and analysis still run. Regenerate the fixtures
with `python scripts/gen_mock_azure.py`. Trigger a sync with `POST /sync/full?subscription_id=<id>&wait=true`.
