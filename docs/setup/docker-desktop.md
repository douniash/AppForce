# Αρχικό βήμα: Docker Desktop

Κατάσταση στις 17 Δεκεμβρίου 2026, σε αυτόν τον υπολογιστή:

| Έλεγχος | Αποτέλεσμα |
|---|---|
| Windows | 11 Pro, 10.0.26200, x64 |
| Επεξεργαστής | AMD Ryzen 9 3900XT |
| BIOS | American Megatrends Inc. 5021, 26 Σεπτεμβρίου 2024 |
| Virtualization Enabled In Firmware | Όχι |
| Hypervisor ενεργός | Όχι |
| Docker CLI | Δεν είναι εγκατεστημένο |
| Docker Desktop στο winget | `Docker.DockerDesktop` 4.103.0 |
| WSL default version | 2, χωρίς δικαιώματα διαχείρισης για έλεγχο των Windows features |

Το Docker Desktop σε Windows τρέχει πάνω σε WSL2. Το WSL2 δεν ξεκινά όταν το SVM του AMD είναι κλειστό στο BIOS. Εγκατάσταση του Docker πριν ανοίξει το SVM θα ολοκληρώσει το πακέτο και μετά θα αποτύχει στην εκκίνηση.

## Βήμα 1 — Το κάνεις εσύ, μία φορά

1. Αποθήκευσε την ανοιχτή δουλειά και κάνε επανεκκίνηση.
2. Μπες στο BIOS/UEFI. Σε αυτή τη μητρική με AMI πάτα `Del` ή `F2` μόλις ανάψει η οθόνη.
3. Ενεργοποίησε το **SVM Mode**. Ανάλογα με τον κατασκευαστή βρίσκεται σε ένα από τα παρακάτω:
   - Advanced → CPU Configuration → SVM Mode → Enabled
   - Advanced → AMD CBS → CPU Common Options → SVM Mode → Enabled
   - Tweaker / CPU Features → SVM Mode → Enabled
4. Αποθήκευσε και βγες (συνήθως `F10`). Άφησε τα Windows να φορτώσουν κανονικά.
5. Γύρνα στη συνομιλία και πες ότι το BIOS ολοκληρώθηκε.

Δεν χρειάζεται IOMMU, Secure Boot αλλαγή, ή Hyper-V χειροκίνητα σε αυτό το βήμα.

## Βήμα 2 — Το κάνουμε μαζί μετά το reboot

Μόλις επιβεβαιωθεί ότι το `Virtualization Enabled In Firmware` έγινε Yes, τρέχουν με τη σειρά:

```powershell
wsl --install
winget install -e --id Docker.DockerDesktop --accept-package-agreements --accept-source-agreements
```

Το `wsl --install` ζητά επανεκκίνηση. Μετά από αυτήν:

1. Άνοιγμα του Docker Desktop και αποδοχή των όρων, με backend WSL2.
2. Έλεγχος:

```powershell
docker version
docker run --rm hello-world
```

Ο έλεγχος πέτυχε όταν το `docker version` δείχνει και Client και Server, και το `hello-world` τυπώνει μήνυμα επιτυχίας.

## Γιατί δεν εγκαθίσταται τώρα

Η εικονικοποίηση στο firmware είναι απενεργοποιημένη. Τα Windows features για WSL θέλουν επίσης διαχειριστή. Η σωστή σειρά είναι SVM, μετά WSL, μετά Docker Desktop, με τις επανεκκινήσεις που ζητά η κάθε εντολή.
