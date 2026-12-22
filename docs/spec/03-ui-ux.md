# 3. UI/UX ανά οθόνη

Γλώσσα διεπαφής: αγγλικά. Το οπτικό σύστημα είναι IBM Carbon. Προεπιλογή είναι το φωτεινό g10, με επιλογή για σκούρο g100. Οι οθόνες του MVP είναι όσες έχουν Must απαίτηση στις φάσεις P1–P4. Οι υπόλοιπες υπάρχουν στο μενού ως απενεργοποιημένες, με σύντομη εξήγηση, ώστε η πληροφοριακή αρχιτεκτονική να μην αλλάξει όταν προστεθούν.

## 3.1 Μενού

**Workspace**

- Dashboard
- Projects
- Tasks
- Approvals, με τον αριθμό των ανοιχτών εγκρίσεων
- Notifications

**AI Development**

- Agent Registry, μέσα στο Settings
- Runs
- Workflow Templates, μέσα στο Settings
- AI Models, μέσα στο Settings
- Knowledge Base (απενεργοποιημένο μέχρι P5)
- Tools (απενεργοποιημένο μέχρι να υπάρχει tool registry πέρα από τα ενσωματωμένα)

**Engineering**

- Repositories
- Testing
- Environments (το sandbox του project)
- Component Library (απενεργοποιημένο)

**Administration**

- Cost
- Security
- Team
- Settings

Στο επάνω μέρος, δίπλα στο Notifications, υπάρχει κουμπί «?». Το κείμενο βοήθειας μένει κρυφό μέχρι να πατηθεί. Τότε ανοίγει τι χρησιμεύει η σελίδα και τι μπορεί να κάνει ο χρήστης εκεί. Το ίδιο ισχύει στο `/login`.

## 3.2 Κοινές καταστάσεις

Κάθε λίστα και κάθε λεπτομέρεια προβλέπει:

- Empty: τι λείπει και ποια είναι η επόμενη ενέργεια.
- Loading.
- Error, με το μήνυμα του API και επανάληψη.
- Running.
- Blocked, με τον λόγο (έγκριση, budget, στασιμότητα, sandbox).
- Budget exceeded: τα νέα tasks είναι σε παύση και η ενέργεια είναι Increase budget.

## 3.3 Dashboard

Σκοπός: control room για όλα τα projects.

Περιοχή πάνω: τέσσερις μετρητές. Active projects, running agents, pending approvals, AI cost this month.

Πίνακας projects: όνομα, πρόοδος, πλήθος agents σε εκτέλεση, κόστος, κατάσταση.

Πίνακας δραστηριότητας: agent, ενέργεια, κατάσταση. Η γραμμή ανοίγει το task.

Κενή κατάσταση: ένα κουμπί New project.

## 3.4 Projects

Λίστα και φόρμα δημιουργίας.

Φόρμα:

- Name
- Category
- Profiles, με checkbox. Fabric φαίνεται disabled με κείμενο “Available in a later phase”.
- Budget (EUR), προεπιλογή 50
- Autonomy: Semi-autonomous προεπιλεγμένο

Λεπτομέρεια project: μία οθόνη. Πάνω φαίνονται status, βήμα, αν τρέχει agent και ποιος, και τα ανοιχτά tasks ή tickets. Οι καρτέλες είναι Overview, Requirements, Build, Maintenance, Repository, Cost. Το Maintenance δεν ανοίγει δεύτερη οθόνη project. Κάθε ροή δείχνει βήματα: νέο project, factory run, maintenance ticket.

## 3.5 Requirements Studio

Αριστερά η συνομιλία με τον Analyst. Δεξιά τα δομημένα items ομαδοποιημένα ανά τύπο, και τα ανοιχτά σημεία.

Ενέργειες: απάντηση, αποδοχή πρότασης του agent, επεξεργασία item, νέα έκδοση.

Η ενέργεια Request approval είναι ανενεργή όσο υπάρχει κρίσιμο ανοιχτό σημείο. Το tooltip λέει ποιο σημείο την κρατά κλειστή.

## 3.6 Plan approval

Μία οθόνη έγκρισης με το πλάνο, την εκτίμηση κόστους, τα προφίλ, τα contracts που θα παραχθούν και τη λίστα tasks υψηλού επιπέδου.

Ενέργειες: Approve, Reject with notes. Το Reject επιστρέφει στο studio με τις σημειώσεις ως νέα ανοιχτά σημεία.

## 3.7 Run detail

Κεφαλίδα: κατάσταση, κόστος έναντι δέσμευσης, κουμπιά Pause, Resume, Cancel.

Γράφημα εξαρτήσεων των tasks (λίστα ομαδοποιημένη ανά στάδιο είναι αποδεκτή στο MVP, γράφημα είναι Should).

Πίνακας tasks με κατάσταση. Επιλογή task ανοίγει timeline: tool calls, diffs, test output, model, tokens.

## 3.8 Approvals

Ουρά. Κάθε κάρτα δείχνει τύπο (plan, architecture, budget, merge, permission), project, περίληψη και ενέργειες Approve / Reject.

## 3.9 Agent Registry

Πίνακας ορισμών: όνομα, ρόλος, model class, ενεργό. Η λεπτομέρεια δείχνει την τρέχουσα prompt version, τα εργαλεία και τα όρια. Επεξεργασία ορίων είναι Must. Επεξεργασία instructions δημιουργεί νέα version και είναι Should.

## 3.10 AI Models

Δείχνει τον κύριο και τον εφεδρικό πάροχο, τα model IDs ανά class, και αν υπάρχει αποθηκευμένο κλειδί (ναι/όχι, ποτέ η τιμή). Ενέργεια: αποθήκευση κλειδιού, δοκιμαστική κλήση `ping`.

## 3.11 Cost

Ανά project: budget, reserved, actual, υπόλοιπο, ποσοστό, κατάσταση Within budget / Approaching limit / Limit exceeded.

Πίνακας ανά agent και ανά model. Αλλαγή budget από αυτή την οθόνη.

## 3.11a Team

Λίστα μελών με ρόλο. Ο owner και ο admin προσθέτουν μέλος με email, όνομα, αρχικό κωδικό και ρόλο `admin`, `member` ή `viewer`. Αλλάζουν ρόλο και αφαιρούν μέλος. Ο owner δεν αφαιρείται.

## 3.12 Settings

Το Settings ανοίγει με υπομενού: Overall, AI Agents, AI Models, Workflows. Το Overall δείχνει owner, Database, Docker και GitHub, και τα προσωπικά API tokens για το `/v1`. Τα AI Agents, AI Models και Workflows ανοίγουν μέσα σε αυτή την οθόνη. Η αλλαγή κωδικού και το TOTP ανοίγουν από το όνομα χρήστη στο header, σε ξεχωριστή οθόνη Account settings. Το TOTP δείχνει QR για scan από authenticator app και εμφανίζει recovery codes μία φορά. Δεν επιλέγεται πάροχος: Google Authenticator, Microsoft Authenticator και κάθε εφαρμογή TOTP διαβάζουν το ίδιο QR. Η έξοδος από τη συνεδρία μένει στο ίδιο μενού του ονόματος.

## 3.12a Sign in

Οθόνη `/login` χωρίς το shell. Στην πρώτη εκκίνηση ζητά νέο κωδικό και επιβεβαίωση. Μετά ζητά email και κωδικό. Αν το TOTP είναι ενεργό, ακολουθεί πεδίο για κωδικό authenticator ή recovery.

## 3.13 Οθόνες P8

- Notifications: εξωτερικά κανάλια με URL που δίνει ο χρήστης. Η λίστα και το chat χωρίζονται 50%-50%. Το Investigate ανοίγει δεξιά τον notification agent, με τη διαδικασία και τις ερωτήσεις που χρειάζεται για να λύσει την ειδοποίηση.
- Billing: μηνιαία χρήση AI σε EUR, draft/issue/paid ως τοπική λογιστική.
- Marketplace: τοπικός κατάλογος, εγκατάσταση στο registry.
- Workflows: κάρτες κόμβων ανά εξάρτηση. Clone για επεξεργασία.
- Vault: ονόματα secrets, ποτέ οι τιμές.

## 3.14 Maintenance

Διαδρομή `/maintenance`. Λίστα maintenance projects και κουμπί για νέο υπάρχον project από GitHub ή ZIP. Το άνοιγμα project πηγαίνει στην ενιαία οθόνη `/projects/{id}`. Οι φόρμες εισαγωγής ανοίγουν σε popup. Στη συντήρηση, η φόρμα νέου ticket είναι ανοιχτή. Τα tickets μένουν αριστερά και ανοίγουν όταν υπάρχει ανοιχτό ticket. Το πάτημα ticket αντικαθιστά τη φόρμα με τον επεξεργαστή του ticket και τα βήματα. Η συνομιλία με τον agent ανοίγει δεξιά από τον επεξεργαστή του ticket, σε δικό της panel. Το Maximize την ανοίγει σε μεγάλο popup. Τα tickets μένουν αριστερά. Το source control μένει σε popup.

Μετά το ZIP η οθόνη ρωτά αν ο κώδικας μένει τοπικό git ή ανεβαίνει σε νέο ιδιωτικό GitHub repo.

Μετά το scan δείχνει τεχνολογίες και ζητά επιβεβαίωση προφίλ πριν από αλλαγή κώδικα.

Σε project που έχει φτιαχτεί εδώ υπάρχει ενέργεια μετατροπής σε maintenance. Αν τρέχει factory run, η ενέργεια μένει κλειστή μέχρι να τελειώσει ή να ακυρωθεί το run.

Μέσα στο maintenance project:

- Άνοιγμα ενός ή πολλών tickets.
- Λίστες Draft, Running, και Waiting ή Blocked.
- Ticket σε draft μέχρι πλάνο και έγκριση.
- Μετά την έγκριση ο Ticket Agent κάνει την αλλαγή. Το κουμπί Talk to agent ανοίγει προαιρετική συζήτηση.
- Source control: αρχεία, commits, branch, diff απέναντι στο `develop`.
- Στο Repository, όταν το project είναι σε maintenance, τα αρχεία φαίνονται σε δέντρο με φακέλους και αρχεία, με προεπισκόπηση του επιλεγμένου αρχείου και κουμπί λήψης του source. Οι γραμμές και τα αρχεία που άλλαξαν από την προηγούμενη ολοκληρωμένη έκδοση τονίζονται πράσινα όταν προστέθηκαν ή άλλαξαν, και κόκκινα όταν αφαιρέθηκαν. Δίπλα σε αρχείο ή φάκελο που άλλαξε εμφανίζεται θαυμαστικό. Όσο φορτώνουν τα αρχεία και τα commits, η καρτέλα δείχνει Loading repository. Φαίνονται και όλα τα commits του project.
- Μετά από commit σε ticket branch, το branch ανεβαίνει αυτόματα στο GitHub. Δεν γίνεται push στο `main`.
- Mark complete κάνει commit ό,τι μένει στο ticket branch, το συγχωνεύει στο `develop`, και ανεβάζει το `develop` στο GitHub. Το επόμενο ticket ξεκινά από αυτό το `develop`, ώστε να κρατούνται οι προηγούμενες αλλαγές. Τα ολοκληρωμένα tickets μένουν σε χωριστό panel κάτω από τα ανοιχτά, και το panel είναι κλειστό.
- Όταν το live site τρέχει, δίπλα στον σύνδεσμο υπάρχει κουμπί Stop.
- Από το maintenance project ανοίγει το live site στο `127.0.0.1`, από το `develop` ή από branch ticket. Το preview φορτώνει τα αρχεία του συγκεκριμένου branch, μαζί με τα styles του project. Αν το site ήδη τρέχει σε άλλο branch, το άνοιγμα το ξανασηκώνει στο branch του ticket. Δίπλα στο Live site, πράσινο φως που αναβοσβήνει σημαίνει ότι το site απαντά. Κόκκινο φως σημαίνει ότι είναι κάτω.

Κάθε σελίδα έχει Help με το τι κάνει και σε τι χρησιμεύει.

Fabric workspace και visual σχολιασμός πάνω σε screenshot μένουν εκτός.
