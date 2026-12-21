# 5. Orchestration και Workflow Engine

## 5.1 Χωρισμός ευθυνών

Το μοντέλο προτείνει περιεχόμενο: ιστορίες, contracts, λίστα tasks, κώδικα, σχόλια review. Η μηχανή είναι ο μόνος παράγοντας που αλλάζει κατάσταση task, ξοδεύει budget, ανοίγει sandbox και μιλά στο GitHub για PR.

Η κατάσταση ζει στην PostgreSQL. Ένας worker τραβά jobs. Αν ο worker πέσει, άλλο worker συνεχίζει από τη γραμμή του job. Δεν υπάρχει μνήμη εκτέλεσης μόνο μέσα στη διεργασία.

## 5.2 Καταστάσεις task

`pending` → `ready` → `running` → `passed`

Από το `running` επίσης: `failed`, `blocked`, `cancelled`.

Από το `failed`: `ready` αν απομένουν retries, αλλιώς `blocked`.

`blocked` επιστρέφει σε `ready` μόνο μετά από έγκριση ή νέα οδηγία χρήστη.

## 5.3 Template `new_web_api`

Για project με `web-next` και `rest-fastapi`.

```mermaid
flowchart TD
  req[AnalystInterview] --> plan[ArchitectPlan]
  plan --> approval[HumanPlanApproval]
  approval --> contract[ApiContract]
  contract --> contractOk[HumanContractApproval]
  contractOk --> dbTask[DatabaseSchema]
  dbTask --> apiTask[ApiImplementation]
  dbTask --> webTask[WebImplementation]
  apiTask --> qaApi[ApiTests]
  webTask --> qaWeb[WebTests]
  qaApi --> review[Reviewer]
  qaWeb --> review
  review --> pr[PullRequestToDevelop]
  pr --> mergeOk[HumanMergeApproval]
```

Κανόνες:

- `webTask` και `apiTask` δεν γίνονται `ready` πριν το contract είναι `passed` και εγκεκριμένο.
- Τα δύο implementation tasks έχουν ξένα file ownership: `apps/api/**` και `apps/web/**`. Το schema task έχει `db/**`.
- Ο QA του API γράφει tests κάτω από `apps/api/tests/**`. Ο QA του web κάτω από `apps/web/**/*.test.*`.
- Ο Reviewer ξεκινά όταν και τα δύο QA έχουν `passed`.
- Το PR ανοίγει η μηχανή, όχι ο Reviewer.

## 5.4 Template `new_mobile`

Φάση P4. Εξάρτηση: υπάρχει `passed` API contract στο ίδιο project, ή το project δηλώνει εξωτερικό OpenAPI artifact.

Στάδια: screen contract → έγκριση → `mobile_developer` σε `apps/mobile/**` → `flutter test` και `flutter build apk --debug` → review → PR.

Το template έχει ένα target, Android. Δεν υπάρχει παράλληλο Windows target.

## 5.5 Template `existing_change`

Φάση P6. Για κατηγορίες εκτός `new_application`. Προϋπόθεση: συνδεδεμένο υπάρχον repo και εγκεκριμένες απαιτήσεις.

Στάδια: `repo_intel` γράφει inventory πριν από αλλαγές → `change_impl` αλλάζει τον υπάρχοντα κώδικα χωρίς scaffold νέας εφαρμογής → `qa_change` τρέχει τα υπάρχοντα tests → review → PR προς `develop`.

## 5.5a Tickets maintenance

Φάση P9. Κάθε ticket είναι δικό του run πάνω στο maintenance project.

1. Το ticket ξεκινά `draft`.
2. Βγαίνει πλάνο και το ticket περιμένει έγκριση.
3. Μετά την έγκριση ο Ticket Agent κάνει αυτό που λέει το ticket σε branch `ticket/<id>` από το `develop` ή από τον τοπικό κλάδο βάσης. Ο χρήστης μπορεί προαιρετικά να ανοίξει συζήτηση με τον agent.
4. Άλλο ticket του ίδιου project μπορεί να τρέχει παράλληλα σε άλλο branch.
5. Το P9 δεν ανοίγει PR και δεν κάνει merge. Ο χρήστης διαβάζει diff και commits και μετά πατά Mark complete, που αρχειοθετεί το ticket.

## 5.6 File ownership και integrator

Πριν το `running`, το task έχει λίστα glob. Το `write_files` αποτυγχάνει εκτός λίστας και το γεγονός γράφεται στο ίχνος.

Μετά τα παράλληλα `passed` tasks, job `integrate` :

1. Δημιουργεί integration branch από `develop`.
2. Κάνει rebase κάθε task branch με τη σειρά που ορίζει το template.
3. Σε conflict σταματά, γράφει τα αρχεία που συγκρούονται και ανοίγει ένα task Developer περιορισμένο σε αυτά τα αρχεία.
4. Τρέχει τα test commands όλων των εμπλεκόμενων προφίλ.
5. Μόνο τότε επιτρέπεται το PR.

## 5.7 Checkpoints

Στο τέλος κάθε επιτυχημένου tool call γράφεται checkpoint: task id, σειρά, artifact ids, git sha του worktree. Το retry συνεχίζει από το τελευταίο checkpoint αντί να ξανακάνει τα επιτυχημένα calls, εκτός αν το σφάλμα είναι στο ίδιο το τελευταίο call.

## 5.8 Stop conditions

Το task σταματά και δεν ξαναμπαίνει μόνο του σε `ready` όταν ισχύει οποιοδήποτε:

- Το πραγματικό κόστος έφτασε το `max_cost_eur_per_task`.
- Η διάρκεια έφτασε το `max_runtime_minutes`.
- Τα retries έφτασαν το `max_retries`.
- Το κανονικοποιημένο σφάλμα (ίδιο command, ίδια πρώτη γραμμή stderr, ίδιος exit code) εμφανίστηκε τρεις φορές.
- Το sandbox δεν είναι διαθέσιμο.
- Το υπόλοιπο budget του project δεν καλύπτει νέα δέσμευση.

## 5.9 Ενέργειες χρήστη

| Ενέργεια | Αποτέλεσμα |
|---|---|
| Pause run | Νέα jobs δεν ξεκινούν. Το τρέχον tool call αφήνεται να τελειώσει ή κόβεται στο όριο χρόνου. |
| Resume | Τα `ready` ξαναμπαίνουν στην ουρά. |
| Cancel run | Τα ανοιχτά tasks γίνονται `cancelled`. Τα branches μένουν στο repo. |
| Redirect | Νέο σχόλιο χρήστη μπαίνει στο context και το task επιστρέφει σε `ready`. |
| Retry from checkpoint | Μηδενίζει τον μετρητή retries μόνο αν το ζητήσει ρητά ο χρήστης, και ξαναδεσμεύει κόστος. |

## 5.10 Πρόοδος

`progress = passed tasks / tasks that belong to the approved plan`.

Tasks που προστέθηκαν ως defects μετράνε στον παρονομαστή. Ακυρωμένα tasks βγαίνουν και από τους δύο όρους.

## 5.11 Ουρά jobs

Κάθε μετάβαση που χρειάζεται εργασία εκτός του HTTP request γράφει γραμμή στον πίνακα `jobs` (κεφάλαιο 7).

Παράδειγμα: όταν όλες οι εξαρτήσεις ενός task είναι `passed`, η μηχανή δεν καλεί αμέσως το μοντέλο. Γράφει `execute_task` με `task_id` και `available_at = now()`.

Μετά το `passed` ενός developer task, γράφεται `run_sandbox` με την εντολή test του προφίλ. Μόνο αν το exit code είναι 0 το task μένει `passed`. Αλλιώς `failed`.

Η σειρά προτεραιότητας: `integrate_branches` και `open_pull_request` χαμηλότερα από `execute_task` των tasks που μπλοκάρουν την πρόοδο, ώστε ένα run να μην ανοίγει PR πριν κλείσουν τα tests.

## 5.12 Σκελετός `workflow_templates.definition`

Το JSON του template `new_web_api` είναι λίστα κόμβων. Κάθε κόμβος έχει `key`, `agent_key`, `ownership_globs`, `depends_on` (array keys).

```json
{
  "key": "new_web_api",
  "nodes": [
    { "key": "analyst", "agent_key": "analyst", "depends_on": [] },
    { "key": "architect_plan", "agent_key": "architect", "depends_on": ["analyst"] },
    { "key": "api_contract", "agent_key": "architect", "depends_on": ["architect_plan"] },
    { "key": "database", "agent_key": "developer", "ownership_globs": ["db/**"], "depends_on": ["api_contract"] },
    { "key": "api_impl", "agent_key": "developer", "ownership_globs": ["apps/api/**"], "depends_on": ["database"] },
    { "key": "web_impl", "agent_key": "developer", "ownership_globs": ["apps/web/**"], "depends_on": ["api_contract"] },
    { "key": "qa_api", "agent_key": "qa", "ownership_globs": ["apps/api/tests/**"], "depends_on": ["api_impl"] },
    { "key": "qa_web", "agent_key": "qa", "ownership_globs": ["apps/web/**/*.test.*"], "depends_on": ["web_impl"] },
    { "key": "review", "agent_key": "reviewer", "depends_on": ["qa_api", "qa_web"] }
  ],
  "gates": [
    { "after": "architect_plan", "approval_type": "plan" },
    { "after": "api_contract", "approval_type": "architecture" },
    { "after": "review", "approval_type": "merge" }
  ]
}
```

Τα κόμβοι `analyst` και `architect_plan` αντιστοιχούν στη φάση Requirements (κεφάλαιο 2) πριν από run. Στο MVP η συνέντευξη και η έγκριση πλάνου ολοκληρώνονται πριν το `POST /projects/{id}/runs`. Το template του run ξεκινά από `api_contract`· τα προηγούμενα στάδια έχουν ήδη παραχθεί artifacts στην κλειδωμένη `requirement_version`.
