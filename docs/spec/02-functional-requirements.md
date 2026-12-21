# 2. Λειτουργικές απαιτήσεις

Κάθε απαίτηση έχει ID, προτεραιότητα και φάση από το [15-roadmap.md](15-roadmap.md).

Προτεραιότητα:

- **Must** — χωρίς αυτό η φάση δεν παραδίδεται.
- **Should** — στην ίδια φάση αν δεν σπάσει το Must.
- **Could** — καταγεγραμμένο, δεν δεσμεύει την φάση.
- **Won't** — ρητά εκτός μέχρι νεότερη απόφαση.

## 2.1 Projects

### FR-PRJ-01 — Δημιουργία project
- Προτεραιότητα: Must. Φάση: P1.
- Ο χρήστης δημιουργεί project με όνομα, περιγραφή και κατηγορία.
- Κατηγορίες: `new_application`, `maintenance`, `enhancement`, `migration`, `assessment`, `security_optimization`.
- Η κατηγορία `new_application` εκτελεί workflow νέας εφαρμογής. Από τη φάση P6 οι υπόλοιπες κατηγορίες συνδέουν υπάρχον repo και εκτελούν το template `existing_change`.
- Από τη φάση P9 ένα υπάρχον project μπαίνει και από ZIP. Μετά το ZIP ο χρήστης διαλέγει τοπικό git ή νέο ιδιωτικό GitHub repo.

### FR-PRJ-02 — Προφίλ στο project
- Προτεραιότητα: Must. Φάση: P1.
- Το project επιλέγει ένα ή περισσότερα προφίλ από τα ενεργά: `web-next`, `rest-fastapi`, `mobile-flutter`.
- Το `fabric-powerbi` φαίνεται ως μη διαθέσιμο, με εξήγηση ότι ανήκει σε επόμενη φάση.
- Συνδυασμός web + API είναι η προεπιλεγμένη επιλογή νέου project.

### FR-PRJ-03 — Κατάσταση project
- Προτεραιότητα: Must. Φάση: P1.
- Καταστάσεις: `draft`, `requirements`, `awaiting_plan_approval`, `planned`, `running`, `paused`, `blocked`, `ready_for_review`, `completed`, `archived`, `failed`.
- Η πρόοδος είναι ολοκληρωμένα tasks με επιτυχές quality gate, διά του συνόλου των tasks του εγκεκριμένου πλάνου.

### FR-PRJ-04 — Λίστα και λεπτομέρεια
- Προτεραιότητα: Must. Φάση: P1.
- Λίστα με κατάσταση, πρόοδο, ενεργούς agents, κόστος μήνα και εκκρεμείς εγκρίσεις.

### FR-PRJ-05 — Αρχειοθέτηση
- Προτεραιότητα: Should. Φάση: P1.
- Το αρχειοθετημένο project δεν δέχεται νέα runs. Το ιστορικό μένει αναγνώσιμο.

### FR-PRJ-07 — Μετατροπή σε maintenance
- Προτεραιότητα: Must. Φάση: P9.
- Project που έχει φτιαχτεί στο AppForge γυρίζει σε maintenance με ενέργεια του χρήστη, ακόμη κι αν δεν είναι `completed`.
- Αν υπάρχει ενεργό factory run, η μετατροπή απορρίπτεται μέχρι το run να τελειώσει ή να ακυρωθεί.
- Μετά τη μετατροπή το project δουλεύει με tickets. Το GitHub repo που δημιούργησε η πλατφόρμα μένει δεμένο.

### FR-PRJ-08 — Scan τεχνολογιών
- Προτεραιότητα: Must. Φάση: P9.
- Μετά από GitHub ή ZIP το AppForge σκανάρει το repo και δείχνει γλώσσες, manifests και προφίλ που αναγνώρισε.
- Αν βρεθεί τεχνολογία έξω από `web-next`, `rest-fastapi` και `mobile-flutter`, η οθόνη το γράφει και περιμένει να επιβεβαιώσει ο χρήστης τα προφίλ που μπορεί να δουλέψει.
- Χωρίς επιβεβαίωση δεν ανοίγει ticket που αλλάζει κώδικα.

### FR-PRJ-09 — Tickets maintenance
- Προτεραιότητα: Must. Φάση: P9.
- Στην οθόνη maintenance ο χρήστης ανοίγει ένα ή πολλά tickets για update, upgrade ή extend.
- Νέο ticket μένει `draft` μέχρι να βγει πλάνο. Το πλάνο περιμένει έγκριση. Μετά την έγκριση το ticket γίνεται `running`.
- Πολλά tickets του ίδιου project μπορούν να τρέχουν μαζί, το καθένα σε δικό του branch.
- Λίστες της οθόνης: draft, running, και όσα περιμένουν έγκριση ή είναι blocked.
- Ο χρήστης βλέπει δέντρο αρχείων, commits, branch και diff απέναντι στο `develop`.
- Mark complete αρχειοθετεί το ticket. Η αλλαγή μένει στο branch του ticket. Το P9 δεν ανοίγει PR και δεν κάνει merge στο `develop`.

### FR-PRJ-06 — Διαγραφή
- Προτεραιότητα: Should. Φάση: P1.
- Ο χρήστης διαγράφει project μαζί με τις γραμμές της βάσης, το τοπικό repo, τα worktrees, το workspace και τα Docker containers του project.
- Τα κοινά sandbox images μένουν. Αν το GitHub repo δεν σβηστεί, η τοπική διαγραφή ολοκληρώνεται και το UI λέει ότι το remote έμεινε.

## 2.2 Requirements Studio

### FR-REQ-01 — Δομημένη συνέντευξη
- Προτεραιότητα: Must. Φάση: P2.
- Ο Analyst ρωτά με τη σειρά, προσαρμόζοντας την επόμενη ερώτηση στις απαντήσεις: σκοπός, κοινό, λειτουργίες, ρόλοι, UI, δεδομένα, integrations, τεχνολογία (δεσμευμένη από τα προφίλ), ασφάλεια, hosting, budget, κριτήρια αποδοχής.
- Όπου ο χρήστης δεν έχει τεχνική προτίμηση, ο agent προτείνει την προεπιλογή του προφίλ και περιμένει επιβεβαίωση.

### FR-REQ-02 — Αντιφάσεις
- Προτεραιότητα: Must. Φάση: P2.
- Ο Analyst καταγράφει αντιφάσεις και κενά ως ανοιχτά σημεία. Το πλάνο δεν περνά σε έγκριση όσο υπάρχει κρίσιμο ανοιχτό σημείο.

### FR-REQ-03 — Δομημένα αντικείμενα
- Προτεραιότητα: Must. Φάση: P2.
- Κάθε απάντηση γίνεται `requirement_item` με τύπο: `goal`, `audience`, `role`, `story`, `acceptance_criterion`, `constraint`, `integration`, `data_entity`, `open_question`.
- User story: ως ρόλος, θέλω, ώστε. Acceptance criterion: δοσμένο / όταν / τότε, επαληθεύσιμο από test.

### FR-REQ-04 — Εκδόσεις
- Προτεραιότητα: Must. Φάση: P2.
- Κάθε έγκριση κλειδώνει `requirement_version`. Αλλαγή μετά την έγκριση δημιουργεί νέα έκδοση και ζητά νέα έγκριση πριν συνεχίσει η υλοποίηση που επηρεάζεται.

### FR-REQ-05 — Παραδοτέα πλάνου
- Προτεραιότητα: Must. Φάση: P2.
- Η έκδοση παράγει: PRD (εξαγωγή), functional spec, technical spec, διάγραμμα δεδομένων, αρχιτεκτονική ανά προφίλ, user stories, acceptance criteria, implementation plan, εκτίμηση κόστους και χρόνου, προτεινόμενους agents.
- Wireframes είναι Should στη φάση P5. Δεν μπλοκάρουν την έγκριση του πρώτου web/API project.

### FR-REQ-06 — Επισυνάψεις
- Προτεραιότητα: Could. Φάση: P5.
- Screenshot, PDF, Excel, διάγραμμα. Αποθηκεύονται ως artifacts και δεν στέλνονται ολόκληρα στο μοντέλο. Στέλνεται σύνοψη συν το απόσπασμα που διάλεξε ο χρήστης.

## 2.3 Agents

### FR-AGT-01 — Registry
- Προτεραιότητα: Must. Φάση: P1.
- Κατάλογος ορισμών agent με ρόλο, προφίλ στα οποία επιτρέπεται, model class, εργαλεία, όρια κόστους και χρόνου, όριο επαναλήψεων, δικαιώματα ανάγνωσης/εγγραφής, κανόνες έγκρισης, αναμενόμενα artifacts.

### FR-AGT-02 — Ρόλοι MVP
- Προτεραιότητα: Must. Φάση: P3 για τους πέντε κοινούς, P4 για τον Mobile Developer.
- Analyst, Architect, Developer, QA, Reviewer, Mobile Developer.
- Data/BI agent υπάρχει ως ορισμός σε κατάσταση `disabled` μέχρι τη φάση Fabric.

### FR-AGT-03 — Εκδόσεις prompt
- Προτεραιότητα: Must. Φάση: P1.
- Κάθε αλλαγή instructions δημιουργεί νέα `agent_prompt_version`. Το run αποθηκεύει ποια έκδοση χρησιμοποιήθηκε.

### FR-AGT-04 — Custom agent
- Προτεραιότητα: Could. Φάση: P5.
- Ο χρήστης προσθέτει agent με δικά του instructions και επιτρεπόμενα εργαλεία από τον κατάλογο. Δεν μπορεί να δώσει στον agent δικαίωμα που δεν έχει ο ίδιος, ούτε πρόσβαση σε secret εκτός task scope.

### FR-AGT-05 — Βαθμολογία απόδοσης
- Προτεραιότητα: Could. Φάση: P6.
- Success rate, first-pass tests, μέσο κόστος ανά task. Ο Orchestrator δεν αλλάζει δικαιώματα με βάση τη βαθμολογία.

## 2.4 Orchestration

### FR-ORC-01 — Εκκίνηση από εγκεκριμένο πλάνο
- Προτεραιότητα: Must. Φάση: P3.
- Run ξεκινά μόνο από κλειδωμένη `requirement_version` και εγκεκριμένο implementation plan.

### FR-ORC-02 — DAG tasks
- Προτεραιότητα: Must. Φάση: P3.
- Ο Orchestrator σπάει το πλάνο σε tasks με εξαρτήσεις. Η μηχανή, όχι το μοντέλο, επιτρέπει την εκτέλεση όταν όλες οι εξαρτήσεις είναι `passed`.

### FR-ORC-03 — Templates
- Προτεραιότητα: Must. Φάση: P3.
- Template `new_web_api` για web + API. Template `new_mobile` προστίθεται στη φάση P4 και εξαρτάται από εγκεκριμένο API contract.
- Templates για bugfix, maintenance, security assessment και Fabric είναι Could μέχρι την αντίστοιχη φάση.

### FR-ORC-04 — Έλεγχος από τον χρήστη
- Προτεραιότητα: Must. Φάση: P3.
- Pause, resume, cancel run, ακύρωση task, νέα οδηγία σε task, αλλαγή προτεραιότητας, έγκριση ή απόρριψη παραδοτέου, επανεκκίνηση από τελευταίο checkpoint.

### FR-ORC-05 — Ανάκτηση
- Προτεραιότητα: Must. Φάση: P3.
- Μετά από restart του server, τα `passed` tasks δεν ξανατρέχουν. Το `running` task ξαναρχίζει από το checkpoint του ή επιστρέφει σε `ready` αν δεν υπάρχει checkpoint.

### FR-ORC-06 — File ownership
- Προτεραιότητα: Must. Φάση: P3.
- Κάθε task δηλώνει paths που επιτρέπεται να γράψει. Εγγραφή έξω από αυτά αποτυγχάνει το tool call. Όταν τελειώσουν τα παράλληλα tasks, Integrator (ρόλος της μηχανής, με τη βοήθεια Developer agent αν υπάρχει conflict) κάνει rebase στο integration branch.

### FR-ORC-07 — Στασιμότητα
- Προτεραιότητα: Must. Φάση: P3.
- Το ίδιο κανονικοποιημένο σφάλμα test ή build τρεις φορές βάζει το task σε `blocked` και ανοίγει έγκριση.

## 2.5 AI providers

### FR-AI-01 — Gateway
- Προτεραιότητα: Must. Φάση: P1.
- Όλες οι κλήσεις μοντέλου περνούν από ένα gateway. Οι agents δεν κρατούν API keys.

### FR-AI-02 — Κύριος και εφεδρικός
- Προτεραιότητα: Must για Anthropic στη P1. Should για OpenAI fallback στη P3.
- Model classes: `planner`, `coder`, `cheap`, σύμφωνα με το [06-ai-providers.md](06-ai-providers.md).

### FR-AI-03 — Καταγραφή χρήσης
- Προτεραιότητα: Must. Φάση: P1.
- Κάθε κλήση γράφει provider, model, input/output tokens, cache tokens, διάρκεια, κόστος, task id. Το σώμα του prompt αποθηκεύεται στο ίχνος του run και κόβονται μοτίβα που μοιάζουν με secrets.

### FR-AI-04 — Απαγόρευση vendor
- Προτεραιότητα: Should. Φάση: P3.
- Project μπορεί να απαγορεύσει provider. Αν απαγορεύσει τον κύριο και δεν υπάρχει επιτρεπτός εφεδρικός, το run δεν ξεκινά.

### FR-AI-05 — Benchmark
- Προτεραιότητα: Could. Φάση: P6.
- Το ίδιο eval task τρέχει σε δύο μοντέλα και συγκρίνει pass/fail και κόστος. Δεν αλλάζει αυτόματα το προεπιλεγμένο μοντέλο.

## 2.6 Monitoring

### FR-MON-01 — Control room
- Προτεραιότητα: Must. Φάση: P3.
- Αρχική οθόνη: ενεργά projects, running agents, εκκρεμείς εγκρίσεις, κόστος μήνα.

### FR-MON-02 — Λεπτομέρεια run
- Προτεραιότητα: Must. Φάση: P3.
- Για κάθε task: κατάσταση, τελευταία ενέργεια, έναρξη, διάρκεια, model, tokens, κόστος, αρχεία, tests, εξαρτήσεις, checkpoint, αίτημα έγκρισης, αποτέλεσμα εργαλείων.

### FR-MON-03 — Ζωντανή ροή
- Προτεραιότητα: Should. Φάση: P3.
- Ενημέρωση οθόνης με Server-Sent Events. Αν πέσει η σύνδεση, η οθόνη ξαναδιαβάζει την κατάσταση από το API.

## 2.7 GitHub

### FR-GIT-01 — Σύνδεση λογαριασμού
- Προτεραιότητα: Must. Φάση: P1.
- Σύνδεση του λογαριασμού `douniash@gmail.com` μέσω GitHub CLI ή fine-grained token στο secret store.

### FR-GIT-02 — Repository ανά project
- Προτεραιότητα: Must. Φάση: P3.
- Δημιουργία νέου repo ή σύνδεση υπάρχοντος. Προεπιλογή νέου repo για `new_application`.

### FR-GIT-03 — Branch ανά task
- Προτεραιότητα: Must. Φάση: P3.
- Κάθε developer task δουλεύει σε δικό του branch και worktree. Commit message περιγράφει το task id.

### FR-GIT-04 — Pull request
- Προτεραιότητα: Must. Φάση: P3.
- Μετά το quality gate ανοίγει PR προς `develop`. Merge στο `develop` θέλει έγκριση. Το `main` είναι protected και εκτός MVP αυτοματισμού.

### FR-GIT-05 — CI
- Προτεραιότητα: Should. Φάση: P5.
- GitHub Actions τρέχει το ίδιο test command με το sandbox. Αποτυχία CI ανοίγει defect task.

## 2.8 Ποιότητα

### FR-QA-01 — Tests από τις απαιτήσεις
- Προτεραιότητα: Must. Φάση: P3.
- Ο QA γράφει acceptance tests από τα criteria πριν δηλωθεί ολοκληρωμένη η υλοποίηση. Τα tests αποτυγχάνουν αρχικά αν η λειτουργία λείπει.

### FR-QA-02 — Πραγματική εκτέλεση
- Προτεραιότητα: Must. Φάση: P3.
- Το sandbox τρέχει το test command του προφίλ. Αποθηκεύεται exit code, stdout, stderr και διάρκεια.

### FR-QA-03 — Βρόχος διόρθωσης
- Προτεραιότητα: Must. Φάση: P3.
- Αποτυχία δημιουργεί defect task προς τον Developer που έχει το file ownership. Σταματά στο όριο επαναλήψεων ή στασιμότητας.

### FR-QA-04 — Ανεξάρτητος reviewer
- Προτεραιότητα: Must. Φάση: P3.
- Ο Reviewer δεν είναι ο Developer του ίδιου task. Μπορεί να απορρίψει το PR με σχόλια που γίνονται νέα tasks.

### FR-QA-05 — Security scan
- Προτεραιότητα: Should. Φάση: P5.
- Έλεγχος εξαρτήσεων και βασικών ευρημάτων στο diff. Κρίσιμο εύρημα μπλοκάρει το merge.

## 2.9 Κόστος

### FR-CST-01 — Επίπεδα
- Προτεραιότητα: Must. Φάση: P1 για καταγραφή, P3 για όρια.
- Καταγραφή ανά project, agent, model, provider, task, run, ημέρα και μήνα.

### FR-CST-02 — Δέσμευση
- Προτεραιότητα: Must. Φάση: P3.
- Πριν ξεκινήσει task δεσμεύεται εκτιμώμενο κόστος. Αν η δέσμευση υπερβαίνει το υπόλοιπο, το task μένει `paused`.

### FR-CST-03 — Όρια
- Προτεραιότητα: Must. Φάση: P3.
- Ειδοποίηση στο 50% και στο 80%. Στο 100% κανένα νέο task δεν ξεκινά μέχρι ο χρήστης να αυξήσει το budget.

### FR-CST-04 — Είδη κόστους
- Προτεραιότητα: Should. Φάση: P5.
- Ξεχωριστά: εκτίμηση AI, πραγματικό AI, υποδομή, αποθήκευση, εξωτερικά APIs. Στο MVP μετράται το πραγματικό AI κόστος. Τα υπόλοιπα είναι μηδέν μέχρι να υπάρχουν τιμολόγια.

## 2.10 Ασφάλεια και εγκρίσεις

### FR-SEC-01 — Secrets έξω από τα prompts
- Προτεραιότητα: Must. Φάση: P1.
- Τα εργαλεία που χρειάζονται credential το λαμβάνουν στο sandbox ως μεταβλητή περιβάλλοντος με διάρκεια το task. Η τιμή δεν επιστρέφεται στο μοντέλο.

### FR-SEC-02 — Υποχρεωτικές εγκρίσεις
- Προτεραιότητα: Must. Φάση: P2 για το πλάνο, P3 για τις υπόλοιπες.
- Πάντα έγκριση για: κλείδωμα πλάνου, αλλαγή βασικής αρχιτεκτονικής, υπέρβαση budget, merge σε `develop`, παραχώρηση νέου δικαιώματος σε agent.
- Production deploy και καταστροφική αλλαγή βάσης είναι Won't στο MVP γιατί δεν υπάρχει production deploy.

### FR-SEC-03 — Αυτονομία
- Προτεραιότητα: Must. Φάση: P2.
- Επίπεδα project: `manual`, `semi_autonomous`, `autonomous`. Η προεπιλογή είναι `semi_autonomous`: οι agents προχωρούν μέσα στο εγκεκριμένο πλάνο και σταματούν στις υποχρεωτικές εγκρίσεις.
- Το `autonomous` δεν παρακάμπτει το FR-SEC-02.

### FR-SEC-04 — Audit
- Προτεραιότητα: Must. Φάση: P1.
- Κάθε ενέργεια χρήστη και κάθε tool call γράφεται σε `audit_events`.

## 2.11 Ειδοποιήσεις και μνήμη

### FR-NTF-01 — In-app
- Προτεραιότητα: Must. Φάση: P3.
- Γεγονότα: task completed, task failed, instructions required, approval required, budget threshold, tests failed, security issue.
- Ημερήσια σύνοψη είναι Could.

### FR-NTF-02 — Email και chat
- Προτεραιότητα: Won't στο MVP. Φάση μελλοντική.
- Email, Teams, Slack, Telegram, webhooks μένουν στο μοντέλο ως κανάλια χωρίς υλοποίηση.

### FR-KNW-01 — Τέσσερα επίπεδα
- Προτεραιότητα: Should. Φάση: P5.
- Global, project, agent, task context. Το context που στέλνεται στο μοντέλο είναι επιλογή σχετικών εγγραφών, όχι ολόκληρο το repo.

### FR-KNW-02 — ADR
- Προτεραιότητα: Must. Φάση: P3.
- Κάθε αρχιτεκτονική απόφαση που εγκρίνεται γράφεται ως ADR: πλαίσιο, απόφαση, συνέπειες.

### FR-KNW-03 — Repository intelligence
- Προτεραιότητα: Should. Φάση: P6.
- Για υπάρχον repo: inventory, χάρτης modules, εξαρτήσεις, endpoints, schema, tests, γνωστά προβλήματα πριν από αλλαγές agents.

## 2.12 Sandbox και προφίλ

### FR-SBX-01 — Απομόνωση
- Προτεραιότητα: Must. Φάση: P3.
- Build και tests τρέχουν σε container του project. Δεν τρέχουν στον server της πλατφόρμας. Όρια CPU, RAM, χρόνος, δίκτυο, δίσκος.

### FR-SBX-02 — Εικόνες προφίλ
- Προτεραιότητα: Must. Φάση: P3 για Node και Python, P4 για .NET.
- Fabric image είναι Won't μέχρι τη φάση Fabric.

### FR-SBX-03 — Preview
- Προτεραιότητα: Should. Φάση: P5.
- Το web προφίλ μπορεί να σηκώσει preview στο sandbox και να δώσει URL στον χρήστη στον τοπικό υπολογιστή.

## 2.13 Αντιστοίχιση κατηγορίας ανάλυσης

Η ανάλυση περιγράφει και λειτουργίες που εδώ είναι Won't ή Could. Δεν χάθηκαν. Στο τοπικό P8 μπήκαν visual designer, marketplace, billing και κανάλια ειδοποιήσεων. Το P9 είναι maintenance με tickets. Περιμένουν ακόμα: multi-tenant πέρα από μία ομάδα, license compliance, component library, scheduled maintenance, live visual feedback πάνω σε screenshot.

## 2.14 Πρώτη φάση υλοποίησης ανά ενότητα

Συνοπτική αντιστοίχιση των Must απαιτήσεων με το [15-roadmap.md](15-roadmap.md). Οι Could/Won't δεν εμφανίζονται.

| Ενότητα | Πρώτη φάση με Must |
|---|---|
| 2.1 Projects | P1, maintenance tickets στο P9 |
| 2.2 Requirements | P2 |
| 2.3 Agents (κοινοί ρόλοι) | P1 registry, P3 εκτέλεση |
| 2.4 Orchestration | P3 |
| 2.5 AI providers | P1 Anthropic, P3 fallback |
| 2.6 Monitoring | P3 |
| 2.7 GitHub | P1 σύνδεση, P3 PR |
| 2.8 Ποιότητα | P3 |
| 2.9 Κόστος | P1 καταγραφή, P3 όρια |
| 2.10 Security / approvals | P1 audit, P2 plan approval, P3 merge |
| 2.11 Notifications / memory | P3 in-app, P5 context |
| 2.12 Sandbox / profiles | P3 web+api, P4 mobile |
