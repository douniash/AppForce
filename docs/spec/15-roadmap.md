# 15. Roadmap και backlog

Η προδιαγραφή εγκρίνεται πριν ξεκινήσει ο κώδικας της πλατφόρμας. Η σειρά παρακάτω είναι η σειρά υλοποίησης μετά την έγκριση.

## 15.1 Φάσεις

### P0 — Θέση εργασίας

Δεν είναι κώδικας προϊόντος.

- Ενεργοποίηση SVM στο BIOS από τον χρήστη.
- Εγκατάσταση WSL και Docker Desktop, έλεγχος `hello-world`.
- Εγκατάσταση GitHub CLI και σύνδεση του `douniash@gmail.com`.
- Δημιουργία κλειδιού Anthropic και φύλαξη εκτός repo.

Η P1 και η P2 δεν περιμένουν το Docker. Η P3 το περιμένει.

### P1 — Πυρήνας

Schema της βάσης, API projects και agents, registry με τους ρόλους, gateway που κάνει ping στο Haiku, οθόνες Dashboard, Projects, Agent Registry, AI Models, Settings.

Κλείνει όταν ένα project δημιουργείται από το UI και το ping επιστρέφει επιτυχία.

### P2 — Απαιτήσεις μέχρι έγκριση

Requirements Studio, εκδόσεις, έγκριση πλάνου, εκτίμηση άνω φράγματος κόστους.

Κλείνει όταν ένα project φτάνει σε `planned` χωρίς να έχει γραφτεί κώδικας εφαρμογής.

### P3 — Factory loop για web και API

Template `new_web_api`, worker, worktrees, sandbox Node και Python, quality gates, PR προς `develop`, κόστος με δέσμευση, timeline, in-app ειδοποιήσεις, ADR.

Κλείνει όταν το `EV-WEB-01` περνά.

### P4 — Mobile

Εικόνα Flutter σε Linux, template `new_mobile`, target μόνο Android, `EV-MOBILE-01`.

### P5 — Μνήμη, preview, CI

Επιλεκτικό context, preview στο localhost, GitHub Actions με τα ίδια test commands, security scan εξαρτήσεων, ημερήσια σύνοψη ειδοποιήσεων αν χωρέσει.

### P6 — Υπάρχων κώδικας

Σύνδεση υπάρχοντος repo, repository intelligence, κατηγορίες maintenance και enhancement, βαθμολογία agents, benchmark δύο μοντέλων πάνω σε ένα eval.

### P7 — Fabric

Ενεργοποίηση του προφίλ `fabric-powerbi`, sandbox ή runner που ταιριάζει στον tenant, `EV-FABRIC-01`. Ξεκινά μόνο με ξεχωριστή απόφαση, γιατί χρειάζεται Fabric workspace που σήμερα δεν έχει οριστεί.

### P8 — Εμπορική πλατφόρμα

Υλοποίηση σε κομμάτια, με έλεγχο μετά από κάθε κομμάτι:

- P8.1: κωδικός ιδιοκτήτη, συνεδρία, προστασία API και UI.
- P8.2: TOTP δύο παραγόντων και κωδικοί ανάκτησης.
- P8.3: ομάδες και δικαιώματα owner, admin, member, viewer.
- P8.4: δημόσιο `/v1` με προσωπικά API tokens.
- P8.5: εξωτερικά κανάλια webhook, Slack, Teams, Telegram. Ο χρήστης δίνει το URL. Δεν επινοούνται tokens.
- P8.6: τοπικό billing από πραγματικά `usage_records`. Δεν υπάρχει payment processor.
- P8.7: τοπικό marketplace. Η εγκατάσταση γράφει στο registry αυτού του workspace.
- P8.8: visual workflow designer. Τα built-in templates μένουν read-only. Επεξεργασία γίνεται σε clone.
- P8.9: Vault για ονομασμένα secrets στο Windows keyring. Η τιμή δεν επιστρέφεται.
- P8.10: η μηχανή jobs στην PostgreSQL μένει. Το Temporal δεν εγκαθίσταται, γιατί ο πίνακας jobs καλύπτει την τοπική εκτέλεση.

### P9 — Maintenance

Οθόνη και ροή για υπάρχοντα projects και για projects που έχουν φτιαχτεί εδώ.

- Είσοδος από GitHub repo ή από ZIP. Μετά το ZIP ο χρήστης διαλέγει τοπικό git ή νέο ιδιωτικό GitHub repo.
- Scan τεχνολογιών. Αν βρεθεί stack έξω από `web-next`, `rest-fastapi` και `mobile-flutter`, το UI δείχνει τι βρέθηκε και περιμένει επιβεβαίωση των προφίλ που μπορεί να δουλέψει.
- Κουμπί μετατροπής σε maintenance οποτεδήποτε, εκτός αν υπάρχει ενεργό factory run. Τότε πρώτα τελειώνει ή ακυρώνεται το run.
- Tickets, ένα ή πολλά. Κάθε ticket βγάζει πλάνο και περιμένει έγκριση πριν τρέξει.
- Παράλληλα tickets σε ξεχωριστά branches.
- Source control του ticket: δέντρο αρχείων, λίστα commits, branch, και diff απέναντι στο `develop`.
- Λίστες: draft, running, και όσα περιμένουν έγκριση ή είναι blocked.
- Mark complete αρχειοθετεί το ticket. Η αλλαγή μένει στο branch του ticket. Δεν ανοίγει PR και δεν γίνεται merge στο `develop` στο P9.

Οι απενεργοποιημένες οθόνες Home, Playground, Repositories, Testing, Deployments και Costs μένουν εκτός P9. Το Fabric μένει στην P7.

## 15.2 Backlog υλοποίησης

Τα IDs δείχνουν την πρώτη φάση που τα υλοποιεί. Οι απαιτήσεις μένουν στο κεφάλαιο 2.

| ID | Φάση | Παραδοτέο |
|---|---|---|
| BL-001 | P0 | Docker engine απαντά σε αυτόν τον υπολογιστή |
| BL-002 | P0 | `gh` συνδεδεμένο στον λογαριασμό ιδιοκτήτη |
| BL-003 | P0 | Anthropic key στο DPAPI store |
| BL-004 | P1 | Migrations για τους πίνακες του κεφαλαίου 7 |
| BL-005 | P1 | CRUD projects και απόρριψη deferred προφίλ |
| BL-006 | P1 | Registry σπόρος και prompt versions |
| BL-007 | P1 | Gateway ping |
| BL-008 | P1 | Οθόνες λίστας project και settings |
| BL-009 | P2 | Συνέντευξη Analyst και requirement items |
| BL-010 | P2 | Ροή έγκρισης πλάνου |
| BL-011 | P3 | Worker και καταστάσεις task |
| BL-012 | P3 | Template `new_web_api` |
| BL-013 | P3 | Sandbox Node και Python με allowlist εντολών |
| BL-014 | P3 | Git worktree, ownership, integrator |
| BL-015 | P3 | PR προς `develop` χωρίς push στο `main` |
| BL-016 | P3 | Δέσμευση κόστους και όρια 50/80/100 |
| BL-017 | P3 | Timeline run και ειδοποιήσεις |
| BL-018 | P3 | Eval `EV-WEB-01` πράσινο |
| BL-019 | P4 | Sandbox Flutter για Android και `EV-MOBILE-01` |
| BL-020 | P5 | Preview, CI, μνήμη context |
| BL-021 | P6 | Άνοιγμα υπάρχοντος repo |
| BL-022 | P7 | Fabric, μόνο μετά από νέα απόφαση |
| BL-023 | P8 | Multi-tenant και billing |
| BL-024 | P8.1 | Κωδικός ιδιοκτήτη και συνεδρία |
| BL-025 | P8.2 | TOTP δύο παραγόντων |
| BL-026 | P9 | Maintenance: GitHub ή ZIP, scan τεχνολογιών, tickets, source control |

## 15.3 Ορισμός του επόμενου βήματος μετά την έγκριση

Το επόμενο βήμα δεν είναι όλη η P1 μαζί. Είναι το BL-004 και το BL-005: βάση και δημιουργία project, με το UI στο ελάχιστο της λίστας. Παράλληλα, όποτε βολεύει μια επανεκκίνηση, ολοκληρώνεται το BL-001 γιατί χωρίς αυτό η P3 σταματά.

Το Fabric δεν έχει εργασία μέχρι να κλείσει τουλάχιστον το BL-018.
