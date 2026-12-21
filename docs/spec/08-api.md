# 8. API

Το control plane εκθέτει JSON πάνω από HTTP, από το FastAPI, στον τοπικό υπολογιστή. Προεπιλογή βάσης: `http://127.0.0.1:8000`. Το web μιλά σε αυτό με cookie συνεδρίας. Από το P8.4 υπάρχει και δημόσιο `/v1` με προσωπικό API token.

Σφάλματα: `{ "error": { "code": "...", "message": "..." } }` με HTTP 400, 401, 404, 409, 422, 503.

## 8.0 Auth

| Μέθοδος και διαδρομή | Λειτουργία |
|---|---|
| `GET /auth/status` | Αν χρειάζεται πρώτη ρύθμιση κωδικού και αν υπάρχει συνεδρία |
| `POST /auth/setup` | Ορίζει τον πρώτο κωδικό του ιδιοκτήτη. Σώμα: `password` |
| `POST /auth/login` | Είσοδος. Σώμα: `email`, `password`. Βάζει HttpOnly cookie |
| `POST /auth/logout` | Κλείνει τη συνεδρία |
| `POST /auth/password` | Αλλαγή κωδικού. Σώμα: `current_password`, `new_password` |
| `GET /auth/2fa` | Αν το TOTP είναι ενεργό ή εκκρεμεί επιβεβαίωση |
| `POST /auth/2fa/setup` | Ξεκινά TOTP. Επιστρέφει `secret` και `otpauth_uri` μία φορά |
| `POST /auth/2fa/enable` | Επιβεβαιώνει TOTP. Σώμα: `code`. Επιστρέφει recovery codes μία φορά |
| `POST /auth/2fa/cancel` | Ακυρώνει εκκρεμές setup |
| `POST /auth/2fa/verify` | Ολοκληρώνει είσοδο. Σώμα: `code` authenticator ή recovery |
| `POST /auth/2fa/disable` | Κλείνει TOTP. Σώμα: `password`, `code` |

Οι υπόλοιπες διαδρομές, εκτός από `GET /health` και τα δημόσια `/auth` της εισόδου, θέλουν έγκυρη συνεδρία. Αν το TOTP είναι ενεργό, το `POST /auth/login` δεν ανοίγει συνεδρία πριν το `/auth/2fa/verify`.

## 8.0a Team

| Μέθοδος και διαδρομή | Λειτουργία |
|---|---|
| `GET /team` | Ομάδα, ρόλος του συνδεδεμένου χρήστη και μέλη |
| `POST /team/members` | Προσθήκη μέλους. Σώμα: `email`, `display_name`, `password`, `role` |
| `PATCH /team/members/{id}` | Αλλαγή ρόλου. Ο owner δεν αλλάζει |
| `DELETE /team/members/{id}` | Αφαίρεση μέλους. Ο owner δεν αφαιρείται |

## 8.0b Public API

| Μέθοδος και διαδρομή | Λειτουργία |
|---|---|
| `GET /api-tokens` | Ενεργά tokens του συνδεδεμένου χρήστη. Δεν επιστρέφει το secret |
| `POST /api-tokens` | Νέο token. Σώμα: `name`. Το secret επιστρέφεται μία φορά |
| `DELETE /api-tokens/{id}` | Ανάκληση |
| `GET /v1/me` | Email, όνομα και ρόλος. Header: `Authorization: Bearer af_...` |
| `GET /v1/projects` | Ίδια λίστα projects |
| `GET /v1/projects/{id}` | Λεπτομέρεια |
| `POST /v1/projects` | Δημιουργία. Ο ρόλος του token ισχύει: viewer παίρνει 403 |

## 8.0c Υπόλοιπο P8

| Μέθοδος και διαδρομή | Λειτουργία |
|---|---|
| `GET/POST /notification-channels` | Λίστα και νέο κανάλι. Σώμα: `kind`, `name`, `target_url` |
| `POST /notification-channels/{id}/test` | Δοκιμαστική αποστολή |
| `DELETE /notification-channels/{id}` | Διαγραφή καναλιού |
| `GET /billing` | Χρήση μήνα και τιμολόγια από `usage_records` |
| `POST /billing/invoices` | Draft τιμολόγιο για τον μήνα |
| `POST /billing/invoices/{id}/issue` | Έκδοση |
| `POST /billing/invoices/{id}/paid` | Σήμανση πληρωμένου, χωρίς payment processor |
| `GET /marketplace` | Τοπικός κατάλογος |
| `POST /marketplace/{key}/install` | Εγκατάσταση στο registry |
| `GET /workflows` | Templates |
| `POST /workflows/clone` | Clone built-in για επεξεργασία |
| `PUT /workflows/{key}` | Αποθήκευση custom template |
| `GET /vault` | Ονόματα secrets, ποτέ τιμές |
| `PUT /vault/{name}` | Αποθήκευση τιμής. Μόνο owner |
| `DELETE /vault/{name}` | Διαγραφή. Μόνο owner |

## 8.1 Projects

| Μέθοδος και διαδρομή | Λειτουργία |
|---|---|
| `GET /projects` | Λίστα με πρόοδο, κόστος, ανοιχτές εγκρίσεις |
| `POST /projects` | Δημιουργία. Απορρίπτει deferred προφίλ με 422. Για maintenance και enhancement δέχεται `existing_repo` |
| `POST /projects/upload` | P9. Ανέβασμα ZIP. Μετά ο χρήστης διαλέγει τοπικό git ή νέο GitHub repo |
| `POST /projects/{id}/maintenance` | P9. Μετατροπή σε maintenance. 409 αν υπάρχει ενεργό factory run |
| `POST /projects/{id}/profiles/confirm` | P9. Επιβεβαίωση προφίλ μετά το scan |
| `GET /maintenance` | P9. Maintenance projects και tickets σε draft, running, waiting ή blocked |
| `POST /projects/{id}/tickets` | P9. Νέο ticket σε `draft` |
| `POST /tickets/{id}/plan` | P9. Βγάζει πλάνο και πάει σε `awaiting_approval` |
| `POST /tickets/{id}/decide` | P9. Έγκριση ή απόρριψη πλάνου |
| `GET /tickets/{id}/source` | P9. Αρχεία, commits, branch και diff απέναντι στο `develop` |
| `POST /tickets/{id}/complete` | P9. Mark complete και archive |
| `GET /tickets/{id}/messages` | Συζήτηση του ticket agent |
| `POST /tickets/{id}/messages` | Μήνυμα προς τον ticket agent. Σώμα: `content` |
| `POST /tickets/{id}/apply` | Ο ticket agent εφαρμόζει το εγκεκριμένο ticket στο branch του |
| `GET /maintenance/{id}/preview` | Κατάσταση του live site |
| `POST /maintenance/{id}/preview` | Σηκώνει το live site στο localhost. Σώμα: `branch` προαιρετικό |
| `DELETE /maintenance/{id}/preview` | Σταματά το live site |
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
