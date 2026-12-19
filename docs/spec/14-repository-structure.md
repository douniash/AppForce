# 14. Δομή repository πλατφόρμας

Το repo της πλατφόρμας είναι αυτό το workspace. Τα repos που παράγει η πλατφόρμα είναι άλλα, στον λογαριασμό GitHub του ιδιοκτήτη. Δεν ανακατεύονται.

## 14.1 Δέντρο

```text
docs/
  spec/                 προδιαγραφή
  setup/                εγκατάσταση περιβάλλοντος
apps/
  web/                  Next.js, UI του control plane
services/
  api/                  FastAPI, control plane και gateway
workers/
  runner/               worker που τραβά jobs από την PostgreSQL
profiles/
  web-next/             scaffold και εντολές του προφίλ
  rest-fastapi/
  mobile-flutter/
  fabric-powerbi/       μόνο README ότι είναι deferred
sandboxes/
  web-next/Dockerfile
  rest-fastapi/Dockerfile
  mobile-flutter/Dockerfile
evals/
  EV-WEB-01/
  EV-API-01/
  EV-MOBILE-01/
```

Οι κατάλογοι `apps/`, `services/`, `workers/`, `profiles/`, `sandboxes/` και `evals/` δημιουργούνται στην υλοποίηση, όχι σε αυτή τη φάση της προδιαγραφής. Σήμερα υπάρχουν μόνο τα `docs/`.

## 14.2 Όρια ενοτήτων

- Το `apps/web` δεν καλεί πάροχο AI και δεν ανοίγει Docker.
- Το `services/api` δεν τρέχει tests παραγόμενων εφαρμογών μέσα στη διεργασία του. Τα βάζει σε ουρά.
- Το `workers/runner` είναι ο μόνος που καλεί το gateway για λογαριασμό task και τον Docker.
- Το `profiles/*` είναι δεδομένα: εντολές, globs, scaffold. Δεν περιέχει επιχειρησιακή λογική εγκρίσεων.

## 14.3 Ρυθμίσεις που δεν μπαίνουν στο git

- Αρχείο κλειδιών (DPAPI).
- Τοπική συμβολοσειρά σύνδεσης της PostgreSQL αν περιέχει κωδικό.
- Αντίγραφα worktrees των παραγόμενων projects. Ζουν σε κατάλογο δεδομένων έξω από τον πηγαίο κώδικα, για παράδειγμα `%LOCALAPPDATA%\AppForge\worktrees`.

Στο git μπαίνει `.env.example` με τα ονόματα των μεταβλητών και χωρίς τιμές.

## 14.4 Γλώσσες

TypeScript στο web. Python 3.12 στο API και στον worker. Τα prompts αποθηκεύονται στη βάση, όχι ως μοναδική πηγή μέσα σε τυχαία αρχεία. Ο σπόρος των αρχικών prompts μπορεί να ζει σε `profiles/` και να φορτώνεται μία φορά.

## 14.5 Ένα παραγόμενο repo

Όταν το project έχει web και API, το repo που δημιουργείται στον GitHub έχει:

```text
apps/web/
apps/api/
db/
```

Όταν προστεθεί mobile:

```text
apps/mobile/
```

Αυτή η δομή είναι σύμβαση των templates. Δεν είναι η δομή της πλατφόρμας.
