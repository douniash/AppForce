# 8. API

Το control plane εκθέτει JSON πάνω από HTTP, από το FastAPI, στον τοπικό υπολογιστή. Προεπιλογή βάσης: `http://127.0.0.1:8000`. Το web μιλά μόνο σε αυτό. Δεν υπάρχει δημόσιο API στο MVP.

Σφάλματα: `{ "error": { "code": "...", "message": "..." } }` με HTTP 400, 404, 409, 422, 503.

## 8.1 Projects

| Μέθοδος και διαδρομή | Λειτουργία |
|---|---|
| `GET /projects` | Λίστα με πρόοδο, κόστος, ανοιχτές εγκρίσεις |
| `POST /projects` | Δημιουργία. Απορρίπτει deferred προφίλ με 422. Για maintenance και enhancement δέχεται `existing_repo` |
| `GET /projects/{id}` | Λεπτομέρεια |
| `POST /projects/{id}/archive` | Αρχειοθέτηση |
| `DELETE /projects/{id}` | Διαγραφή project μαζί με βάση, τοπικό repo, worktrees, workspace και Docker leftovers |
| `PATCH /projects/{id}/budget` | Νέο budget, μόνο αύξηση ή μείωση αν το υπόλοιπο το επιτρέπει |

## 8.2 Requirements

| Μέθοδος και διαδρομή | Λειτουργία |
|---|---|
| `POST /projects/{id}/requirement-sessions` | Ξεκινά συνέντευξη και ανοιχτή έκδοση |
| `POST /requirement-versions/{id}/messages` | Μήνυμα χρήστη προς τον Analyst |
| `GET /requirement-versions/{id}` | Έκδοση και items |
| `POST /requirement-versions/{id}/submit` | Πάει σε `awaiting_approval` αν δεν υπάρχουν κρίσιμα ανοιχτά σημεία |

## 8.3 Approvals και runs

| Μέθοδος και διαδρομή | Λειτουργία |
|---|---|
| `GET /approvals?status=open` | Ουρά |
| `POST /approvals/{id}/decide` | Σώμα: `approved` ή `rejected`, και `notes` |
| `POST /projects/{id}/runs` | Ξεκινά run από approved έκδοση και template |
| `GET /runs/{id}` | Run, tasks, πρόοδος |
| `POST /runs/{id}/pause` | Παύση |
| `POST /runs/{id}/resume` | Συνέχεια |
| `POST /runs/{id}/cancel` | Ακύρωση |
| `GET /tasks/{id}` | Timeline tool calls και checkpoints |
| `POST /tasks/{id}/instructions` | Νέα οδηγία και επιστροφή σε `ready` |

## 8.4 Agents, μοντέλα, κόστος

| Μέθοδος και διαδρομή | Λειτουργία |
|---|---|
| `GET /agents` | Registry |
| `GET /agents/scores` | Success rate, first-pass και μέσο κόστος. Δεν αλλάζει δικαιώματα |
| `PATCH /agents/{key}` | Όρια και status. Αλλαγή instructions γίνεται `POST /agents/{key}/prompt-versions` |
| `GET /models` | Classes, ids, αν υπάρχει κλειδί |
| `POST /models/ping` | Δοκιμή cheap μοντέλου |
| `POST /evals/benchmark` | Τρέχει το ίδιο eval σε δύο μοντέλα. Δεν αλλάζει το προεπιλεγμένο μοντέλο |
| `GET /projects/{id}/repository` | Δεμένο repo και αν δημιουργήθηκε ή συνδέθηκε |
| `POST /projects/{id}/repository` | Συνδέει υπάρχον GitHub repo. Σώμα: `repo` |
| `GET /projects/{id}/intelligence` | Τελευταίο inventory του συνδεδεμένου repo |
| `POST /projects/{id}/intelligence` | Ξανασκανάρει το τοπικό checkout |
| `PUT /secrets/{name}` | Αποθήκευση κλειδιού. Το GET δεν επιστρέφει την τιμή |
| `GET /projects/{id}/cost` | Budget, reserved, actual, είδη κόστους, ανάλυση ανά agent και model |
| `GET /memory` | Εγγραφές μνήμης. Προαιρετικό `project_id` |
| `POST /memory` | Νέα εγγραφή global, project, agent ή task |
| `GET /projects/{id}/preview` | Κατάσταση preview στο `127.0.0.1` |
| `POST /projects/{id}/preview` | Σηκώνει web preview μόνο στο localhost |
| `DELETE /projects/{id}/preview` | Σταματά το preview |
| `GET /projects/{id}/ci` | Τελευταίο αποτέλεσμα CI |
| `POST /projects/{id}/ci` | Καταγράφει αποτέλεσμα CI. Αποτυχία ανοίγει defect |
| `POST /projects/{id}/ci/refresh` | Ανοίγει PR προς `develop` με το workflow αν λείπει και διαβάζει το τελευταίο GitHub Actions |
| `GET /projects/{id}/security-scan` | Τελευταίο scan εξαρτήσεων |
| `POST /projects/{id}/security-scan` | Τρέχει scan. Κρίσιμο εύρημα μπλοκάρει merge |
| `GET /notifications` | In-app |
| `GET /notifications/summary` | Ημερήσια σύνοψη |
| `POST /notifications/{id}/read` | Σήμανση |

## 8.5 Ροή γεγονότων

`GET /runs/{id}/events` με `text/event-stream`. Γεγονότα: `task.updated`, `tool.finished`, `approval.opened`, `cost.updated`. Αν ο client αποσυνδεθεί, η επόμενη ανάγνωση του `GET /runs/{id}` είναι αρκετή για να ζωγραφιστεί η ίδια κατάσταση.

## 8.6 Παράδειγμα δημιουργίας project

```json
{
  "name": "Class booking",
  "category": "new_application",
  "profiles": ["web-next", "rest-fastapi"],
  "budget_eur": 50,
  "autonomy": "semi_autonomous"
}
```

Απάντηση 201 με το project σε κατάσταση `draft`.
