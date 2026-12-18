-- Run as PostgreSQL superuser (postgres) once.
-- Application user appforge password: 123456

DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'appforge') THEN
    CREATE USER appforge WITH PASSWORD '123456' CREATEDB;
  ELSE
    ALTER USER appforge WITH PASSWORD '123456';
  END IF;
END
$$;

SELECT format('CREATE DATABASE %I OWNER appforge ENCODING ''UTF8''', 'appforge')
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'appforge')\gexec

GRANT ALL PRIVILEGES ON DATABASE appforge TO appforge;