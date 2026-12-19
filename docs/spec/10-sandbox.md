# 10. Execution sandbox

## 10.1 Πού τρέχει τι

Η πλατφόρμα (web, API, worker, PostgreSQL) τρέχει στον υπολογιστή. Ο κώδικας που παράγουν οι agents δεν τρέχει σε αυτές τις διεργασίες. Τρέχει σε container Docker, ένα ενεργό container ανά project.

Προϋπόθεση: Docker Desktop με λειτουργικό engine. Η εγκατάσταση περιμένει ενεργοποίηση SVM στο BIOS, όπως στο [docker-desktop.md](../setup/docker-desktop.md). Μέχρι τότε οι φάσεις που δεν εκτελούν κώδικα (P1, P2) μπορούν να προχωρούν. Η P3 δεν παραδίδεται χωρίς επιτυχές `docker run hello-world`.

## 10.2 Εικόνες

| Προφίλ | Εικόνα | Εντολές που επιτρέπονται |
|---|---|---|
| `web-next` | `node:22` | `npm ci`, `npm test`, `npm run lint`, `npm run build` |
| `rest-fastapi` | `python:3.12-slim` | `pip install -r requirements.txt`, `pytest`, `ruff check` |
| `mobile-flutter` | `appforge-mobile-flutter` (Linux, καρφιτσωμένο Flutter SDK και Android SDK) | `flutter pub get`, `flutter test`, `flutter build apk --debug` |
| `fabric-powerbi` | καμία | καμία, μέχρι τη φάση Fabric |

Οι ετικέτες εκδόσεων καρφιτσώνονται στο repository των sandboxes και αλλάζουν με πρόθεση. Το `latest` δεν χρησιμοποιείται.

Εντολές `flutter build windows`, `flutter build ios` και υπογραφή APK για κατάστημα δεν επιτρέπονται σε αυτόν τον υπολογιστή.

## 10.3 Όρια

Προεπιλογές ανά container:

- CPUs: 4
- Μνήμη: 8 GB
- Δίσκος εγγράψιμου layer: 10 GB
- Χρόνος εντολής: το `max_runtime_minutes` του task
- Διεργασίες: 256
- Δίκτυο: allowlist του κεφαλαίου 9

Ο χρήστης τα αλλάζει ανά project μέσα σε πλαφόν του μηχανήματος (όχι πάνω από τους μισούς λογικούς πυρήνες και τη μισή RAM).

## 10.4 Σύστημα αρχείων

Το worktree του project μοντάρεται στο `/workspace`. Το worktree άλλου project δεν μοντάρεται. Ο κατάλογος της πλατφόρμας δεν μοντάρεται.

Μεταβλητές περιβάλλοντος του container: όσες δηλώνει το προφίλ (`CI=true`) και όσα credentials επέτρεψε το task. Αντιγραφή του περιβάλλοντος του host απαγορεύεται.

## 10.5 Αποτελέσματα

Κάθε εντολή επιστρέφει στη μηχανή: exit code, stdout και stderr κομμένα στο 1 MB, διάρκεια. Το πλήρες αρχείο μείνει στον δίσκο του project για το test report. Το μοντέλο λαμβάνει τα τελευταία 200 KB και το exit code.

Screenshots και preview ανήκουν στη φάση P5. Το container του web μπορεί τότε να δημοσιεύσει θύρα μόνο στο `127.0.0.1`.

## 10.6 Αποτυχία sandbox

Αν ο Docker daemon δεν απαντά, τα tasks που χρειάζονται `run_sandbox` μένουν `blocked` με λόγο `sandbox_unavailable`. Tasks σχεδιασμού που δεν τρέχουν εντολή συνεχίζουν.
