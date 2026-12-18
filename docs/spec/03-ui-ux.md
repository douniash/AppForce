# 3. UI/UX ανά οθόνη

Γλώσσα διεπαφής: αγγλικά. Οι οθόνες του MVP είναι όσες έχουν Must απαίτηση στις φάσεις P1–P4. Οι υπόλοιπες υπάρχουν στο μενού ως απενεργοποιημένες, με σύντομη εξήγηση, ώστε η πληροφοριακή αρχιτεκτονική να μην αλλάξει όταν προστεθούν.

## 3.1 Μενού

**Workspace**

- Dashboard
- Projects
- Tasks
- Approvals, με τον αριθμό των ανοιχτών εγκρίσεων
- Notifications

**AI Development**

- Agent Registry
- Runs
- Workflow Templates (ανάγνωση των έτοιμων templates)
- AI Models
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
- Settings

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

Λεπτομέρεια project, σε καρτέλες: Overview, Requirements, Plan, Runs, Repository, Cost.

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

## 3.12 Settings

Διαδρομή δεδομένων PostgreSQL, όριο μήνα, λογαριασμός GitHub (email εμφανές, token κρυφό), κατάσταση Docker (reachable ή ο λόγος που δεν είναι).

## 3.13 Όσα δεν σχεδιάζονται ως πλήρεις οθόνες στο MVP

Workflow designer με καμβά, marketplace, billing, Fabric workspace, visual σχολιασμός πάνω σε screenshot, multi-user διαχείριση. Το μενού δεν τις παρουσιάζει ως λειτουργικές.
