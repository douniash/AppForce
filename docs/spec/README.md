# AppForge AI — Προδιαγραφή v1.0

AI Software Development Orchestration Platform. Ο χρήστης είναι Product Owner. Η πλατφόρμα κρατά την κατάσταση του project, τρέχει agents ασύγχρονα και παραδίδει ελεγμένο source code σε GitHub repository.

Η προδιαγραφή αυτή είναι το παραδοτέο πριν από κώδικα εφαρμογής. Οι αποφάσεις που την δένουν βρίσκονται στο [00-decisions.md](00-decisions.md).

| # | Κεφάλαιο |
|---|---|
| 0 | [Αποφάσεις](00-decisions.md) |
| 1 | [Όραμα και επιχειρηματικές απαιτήσεις](01-vision.md) |
| 2 | [Λειτουργικές απαιτήσεις](02-functional-requirements.md) |
| 3 | [UI/UX ανά οθόνη](03-ui-ux.md) |
| 4 | [Agent Registry και Agent Runtime](04-agent-runtime.md) |
| 5 | [Orchestration και Workflow Engine](05-orchestration.md) |
| 6 | [AI providers και μοντέλα](06-ai-providers.md) |
| 7 | [Μοντέλο δεδομένων](07-data-model.md) |
| 8 | [API](08-api.md) |
| 9 | [Ασφάλεια και δικαιώματα](09-security.md) |
| 10 | [Execution sandbox](10-sandbox.md) |
| 11 | [GitHub και CI/CD](11-github-cicd.md) |
| 12 | [Κόστος](12-cost.md) |
| 13 | [Δοκιμές και αποδοχή](13-testing-acceptance.md) |
| 14 | [Δομή repository πλατφόρμας](14-repository-structure.md) |
| 15 | [Roadmap και backlog](15-roadmap.md) |

Εγκατάσταση περιβάλλοντος: [PostgreSQL](../setup/postgresql.md), [Docker Desktop](../setup/docker-desktop.md).

## Σειρά ανάγνωσης για υλοποίηση

1. Αποφάσεις και όραμα.
2. Λειτουργικές απαιτήσεις με τα IDs που δείχνουν τη φάση.
3. Μοντέλο δεδομένων και API.
4. Workflow, agents, sandbox, GitHub, κόστος.
5. Οθόνες, αποδοχή, roadmap.

## Κατάσταση

Η προδιαγραφή v1.0 είναι **ολοκληρωμένη** (κεφάλαια 0–15) και αναμένει έγκριση Product Owner πριν ξεκινήσει κώδικας. Δεν υπάρχει ακόμη κώδικας εφαρμογής της πλατφόρμας. Το Fabric δεν είναι στο MVP. Το Docker περιμένει ενεργοποίηση SVM στο BIOS ([οδηγός](../setup/docker-desktop.md)).

### Έλεγχος πληρότητας έναντι του πλάνου

| Παραδοτέο πλάνου | Αρχείο |
|---|---|
| Αποφάσεις | [00-decisions.md](00-decisions.md) |
| Όραμα | [01-vision.md](01-vision.md) |
| Λειτουργικές απαιτήσεις (IDs, MoSCoW) | [02-functional-requirements.md](02-functional-requirements.md) |
| UI/UX | [03-ui-ux.md](03-ui-ux.md) |
| Agent runtime | [04-agent-runtime.md](04-agent-runtime.md) |
| Orchestration | [05-orchestration.md](05-orchestration.md) |
| AI providers | [06-ai-providers.md](06-ai-providers.md) |
| Data model | [07-data-model.md](07-data-model.md) |
| API | [08-api.md](08-api.md) |
| Security | [09-security.md](09-security.md) |
| Sandbox | [10-sandbox.md](10-sandbox.md) |
| GitHub / CI | [11-github-cicd.md](11-github-cicd.md) |
| Cost | [12-cost.md](12-cost.md) |
| Testing / acceptance | [13-testing-acceptance.md](13-testing-acceptance.md) |
| Repo structure | [14-repository-structure.md](14-repository-structure.md) |
| Roadmap / backlog | [15-roadmap.md](15-roadmap.md) |
