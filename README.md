# AppForge AI

AI Software Development Orchestration Platform — control plane για ανάπτυξη λογισμικού με πολλαπλούς agents, μόνιμη κατάσταση project και παράδοση κώδικα σε GitHub.

Αυτό το repository περιέχει προς το παρόν την **προδιαγραφή v1.0**, όχι ακόμη τον κώδικα της πλατφόρμας.

## Πού να ξεκινήσεις

- [Ευρετήριο προδιαγραφής](docs/spec/README.md)
- [Αποφάσεις σχεδιασμού](docs/spec/00-decisions.md)
- [Roadmap υλοποίησης](docs/spec/15-roadmap.md)
- [Προετοιμασία Docker Desktop](docs/setup/docker-desktop.md)

## Κατάσταση

| Παραδοτέο | Κατάσταση |
|---|---|
| Προδιαγραφή 15 κεφαλαίων | Ολοκληρωμένη |
| Φάση P1 (πυρήνας) | Σε εξέλιξη — API + UI |
| Φάση P0 (Docker, GitHub CLI) | Εκκρεμεί στον υπολογιστή |

## Εκκίνηση P1 (τοπικά)

**API** (τερματικό 1):

```powershell
cd services\api
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

**Web** (τερματικό 2):

```cmd
cd apps\web
run-web.bat
```

(Στο PowerShell χωρίς αλλαγή policy: `npm.cmd run dev` αντί για `npm run dev`.)

Άνοιγμα http://localhost:3000 · API docs http://127.0.0.1:8000/docs

Η βάση είναι **τοπική PostgreSQL** (`127.0.0.1:5432`, database `appforge`). Οδηγίες: [docs/setup/postgresql.md](docs/setup/postgresql.md). Αντιγράψτε `.env.example` → `.env` και προσαρμόστε κωδικό αν χρειάζεται.