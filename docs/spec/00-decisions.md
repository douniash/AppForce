# Αρχείο αποφάσεων

Κατάσταση: κλειδωμένο για την προδιαγραφή v1.0. Αλλάζει μόνο με νέα απόφαση σε αυτό το αρχείο.

Η ανάλυση προϊόντος (17 Δεκεμβρίου 2026) μένει το όραμα. Αυτό το αρχείο είναι οι επιλογές με τις οποίες γράφεται η προδιαγραφή και, μετά την έγκρισή της, ο κώδικας.

## Κλειδωμένα

| ID | Απόφαση |
|---|---|
| D-01 | Η προδιαγραφή γράφεται στα ελληνικά. Το προϊόν (UI, API, commits, logs, ονόματα στο schema) είναι στα αγγλικά. |
| D-02 | Πρώτος χρήστης είναι ένας, τοπικά, σε Windows 11. Το σχήμα δεδομένων κρατά θέση για οργανισμό, χωρίς multi-tenant λειτουργίες στο MVP. |
| D-03 | Πλατφόρμα: Next.js (web), FastAPI (API και workers), **τοπική PostgreSQL** (`127.0.0.1`, DB `appforge`), Docker sandboxes. Η ανθεκτική εκτέλεση υλοποιείται πρώτα με πίνακα jobs στην PostgreSQL. Το Temporal είναι εξέλιξη, όχι προϋπόθεση. |
| D-04 | Τα stacks είναι Stack Profiles πάνω σε κοινό πυρήνα. |
| D-05 | Ενεργά προφίλ MVP: `web-next` (Next.js + PostgreSQL), `rest-fastapi` (Python FastAPI), `mobile-flutter` (Flutter για Android). Το `mobile-maui` αποσύρθηκε με την D-22. |
| D-06 | Το `fabric-powerbi` υπάρχει στο μητρώο προφίλ με κατάσταση `deferred`. Δεν υλοποιείται, δεν έχει sandbox και δεν μπαίνει σε golden project μέχρι ξεχωριστή φάση. |
| D-07 | Το mobile MVP παράγει μόνο Android APK. Windows desktop και iOS μένουν εκτός. Το iOS θέλει Mac runner. Το Windows target του παλιού MAUI δεν χτίζεται στο Linux sandbox. |
| D-08 | Κύριος πάροχος: Anthropic. Μαζική εργασία κώδικα, QA και review: `claude-sonnet-5-5`. Analyst, Architect και πλάνο του Orchestrator: `claude-opus-5-5`. Φθηνές εργασίες (σύνοψη, ταξινόμηση, commit message): `claude-haiku-5-5`. |
| D-09 | Εφεδρικός πάροχος: OpenAI. Αντίστοιχο του Sonnet: `gpt-6.2-sol`. Αντίστοιχο του Opus, μόνο όταν αποτύχει ο σχεδιασμός: `gpt-6.3-astra`. Το κλειδί OpenAI δεν χρειάζεται για να ξεκινήσει η Φάση 0. |
| D-10 | Το `claude-fable-5-2` δεν είναι μοντέλο εκκίνησης. Μπαίνει μόνο αν τα evals δείξουν ότι το Opus 5.5 δεν φτάνει, γιατί κοστίζει τα διπλάσια του Opus. |
| D-11 | Τα ακριβή model IDs ζουν σε ρυθμίσεις, όχι διάσπαρτα στον κώδικα. Αλλαγή μοντέλου δεν αλλάζει το workflow. |
| D-12 | Προσωπικό όριο εκκίνησης: €50 ανά project μέχρι να περάσει το πρώτο golden web project. Προειδοποίηση πλατφόρμας στα €100 τον μήνα. Και τα δύο αλλάζουν από τις ρυθμίσεις. |
| D-13 | GitHub λογαριασμός ιδιοκτήτη: `douniash@gmail.com`. Τα repos δημιουργούνται σε αυτόν τον λογαριασμό. Οι agents δεν κάνουν push στο `main`. |
| D-14 | Secrets προσωπικής χρήσης: κρυπτογραφημένα τοπικά. Δεν γράφονται σε prompts, logs, repos ή σε αυτό το έγγραφο. Vault όταν η πλατφόρμα φύγει από τον υπολογιστή. |
| D-15 | Οι απαιτήσεις είναι δεδομένα με εκδόσεις. Το markdown PRD είναι εξαγωγή. |
| D-16 | Η μηχανή workflow αποφασίζει σειρά, παραλληλία, retries, budget και δικαιώματα. Το μοντέλο γεμίζει το περιεχόμενο των tasks. |
| D-17 | Παράλληλη υλοποίηση ξεκινά μόνο μετά από εγκεκριμένο contract του προφίλ. |
| D-18 | Το quality gate διαβάζει την έξοδο του test runner. Δήλωση agent ότι «πέρασε» δεν μετράει. |
| D-19 | Stop: όριο κόστους task, όριο επαναλήψεων, ίδιο σφάλμα τρεις φορές. Μετά το run σταματά και ζητά άνθρωπο. |
| D-20 | Κάθε task έχει file ownership. Integrator κλείνει τα παράλληλα branches. |
| D-21 | Πέντε κοινοί ρόλοι στο MVP: Analyst, Architect, Developer, QA, Reviewer. Επιπλέον Mobile Developer για το προφίλ Flutter. Custom agents υπάρχουν στο registry, χωρίς marketplace. |
| D-22 | Αναθεώρηση 19 Δεκεμβρίου 2026. Το mobile stack του MVP είναι Flutter (Dart), όχι .NET MAUI. Το sandbox είναι Linux container με καρφιτσωμένο Flutter SDK. Το quality gate είναι `flutter test` και `flutter build apk --debug`. Δεν υπάρχει target Windows. Το προφίλ `mobile-maui` δεν επιλέγεται σε νέα project. |
| D-23 | Αναθεώρηση 21 Δεκεμβρίου 2026. Το P9 είναι maintenance. Υπάρχον project μπαίνει από GitHub repo ή από ZIP. Μετά το ZIP ο χρήστης διαλέγει τοπικό git ή νέο ιδιωτικό GitHub repo. Το scan δείχνει τεχνολογίες και περιμένει επιβεβαίωση προφίλ. Project που έχει φτιαχτεί εδώ γυρίζει σε maintenance οποτεδήποτε, εκτός αν έχει ενεργό factory run. Τα tickets τρέχουν παράλληλα σε δικά τους branches, μετά από πλάνο και έγκριση. Η παράδοση μένει στο branch του ticket. Το Mark complete αρχειοθετεί το ticket. Δεν ανοίγει PR και δεν κάνει merge στο `develop` σε αυτή τη φάση. |

## Αναβλήθηκαν

| ID | Θέμα | Πότε |
|---|---|---|
| W-01 | Microsoft Fabric / Power BI | Μετά το factory loop και το Flutter Android, σε δική του φάση |
| W-02 | Εγκατάσταση Docker Desktop | Μετά την ενεργοποίηση SVM στο BIOS. Βήματα στο [docker-desktop.md](../setup/docker-desktop.md) |
| W-03 | GitHub CLI και `gh auth login` | Φάση 0 της υλοποίησης, με τον λογαριασμό του D-13 |
| W-04 | Κλειδί Anthropic στον τοπικό secret store | Φάση 0. Δεν επικολλάται σε chat ή σε αρχείο του repo |
| W-05 | Κλειδί OpenAI | Όταν υλοποιηθεί το fallback, όχι για την πρώτη κλήση |
| W-06 | iOS builds | Όταν υπάρξει Mac runner |
| W-07 | Multi-tenant πέρα από μία τοπική ομάδα | Εκτός του τοπικού P8. Billing, marketplace, designer, κανάλια και Vault είναι τοπικά. Το Temporal μένει εκτός όσο φτάνει ο πίνακας jobs. |

## Γιατί αυτός ο πάροχος

Η πλατφόρμα ξοδεύει τα περισσότερα tokens σε επαναλαμβανόμενες, καλά ορισμένες αλλαγές κώδικα μέσα σε sandbox, και λίγα tokens σε αποφάσεις αρχιτεκτονικής. Γι’ αυτό ο κύριος όγκος πάει στο Sonnet 5.5 (2 $ / 10 $ ανά εκατομμύριο tokens) και ο σχεδιασμός στο Opus 5.5 (4 $ / 20 $). Το Haiku 5.5 κόβει το κόστος των μικρών βοηθητικών κλήσεων.

Το OpenAI μπαίνει ως δεύτερος προμηθευτής, όχι ως δεύτερος εγκέφαλος σε κάθε task. Το Sol είναι στην ίδια ζώνη τιμής με το Sonnet. Το Astra κοστίζει όσο το Fable και χρησιμοποιείται μόνο όταν αποτύχει πλάνο του Opus.

Η αποθήκευση prompt cache της Anthropic (ανάγνωση cache στο Sonnet περίπου 0,20 $ ανά εκατομμύριο tokens) ταιριάζει με το context ενός project που ξαναστέλνεται σε κάθε task.
