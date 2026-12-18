# AppForge API (P1)

## Setup

```powershell
cd services\api
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Create the `appforge` database on local PostgreSQL (see [postgresql.md](../../docs/setup/postgresql.md)). Copy repo `.env.example` to `.env` at the repo root or set `DATABASE_URL` in `services/api/.env`.

## Run

From `services\api` with venv active:

```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Open http://127.0.0.1:8000/docs for Swagger.