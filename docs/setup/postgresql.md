# Τοπική PostgreSQL

Ο server **PostgreSQL 17** τρέχει στον υπολογιστή σας (`postgresql-x64-17`). Τα binaries είναι στο:

`D:\Databases\PostgreSQL\17\bin`

## 1. Δημιουργία βάσης και χρήστη (μία φορά)

Ανοίξτε **pgAdmin** ή PowerShell (θα ζητηθεί ο κωδικός του `postgres` που ορίσατε στην εγκατάσταση):

```powershell
& "D:\Databases\PostgreSQL\17\bin\psql.exe" -U postgres -h localhost -p 5432 -d postgres
```

Στο `psql` εκτελέστε:

```sql
DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'appforge') THEN
    CREATE USER appforge WITH PASSWORD '123456' CREATEDB;
  ELSE
    ALTER USER appforge WITH PASSWORD '123456';
  END IF;
END
$$;
```

Ή εκτελέστε το script:

```powershell
$env:PGPASSWORD = '<postgres-superuser-password>'
& "D:\Databases\PostgreSQL\17\bin\psql.exe" -U postgres -h localhost -p 5432 -d postgres -f "C:\Users\user\.cursor\projects\AI_Agent_Management\services\api\scripts\init_db.sql"
```

Για μόνο αλλαγή κωδικού του `appforge`: `scripts/set_appforge_password.sql`.

## 2. Σύνδεση της πλατφόρμας

Αντιγράψτε το `.env.example` από τη ρίζα του repo σε `.env` (ή επεξεργαστείτε το υπάρχον):

```env
DATABASE_URL=postgresql+psycopg://appforge:123456@127.0.0.1:5432/appforge
```

Εναλλακτικά, μόνο στο `services/api/.env` αν προτιμάτε.

## 3. Έλεγχος

Με ενεργό venv στο `services/api`:

```powershell
.\.venv\Scripts\python -c "from app.config import settings; from sqlalchemy import create_engine, text; e=create_engine(settings.database_url); print(e.connect().execute(text('select 1')).scalar())"
```

Πρέπει να τυπώσει `1`. Στη συνέχεια ξεκινήστε το API με `uvicorn` — τα tables δημιουργούνται αυτόματα στην πρώτη εκκίνηση.

## Σημείωση

Η SQLite **δεν** χρησιμοποιείται πλέον ως προεπιλογή. Για προσωρινή χρήση SQLite ορίστε ρητά `DATABASE_URL=sqlite:///...` στο `.env`.