# 6. AI providers και μοντέλα

## 6.1 Απόφαση εκκίνησης

Κύριος πάροχος: **Anthropic**. Εφεδρικός: **OpenAI**. Ένας λογαριασμός Anthropic αρκεί για να ξεκινήσει η υλοποίηση. Το OpenAI συνδέεται όταν υλοποιηθεί το fallback.

| Class | Πότε | Anthropic | OpenAI fallback | Τιμή εισόδου / εξόδου ανά 1M tokens |
|---|---|---|---|---|
| `coder` | Developer, QA, Mobile, καλά ορισμένα tasks | `claude-sonnet-5-5` | `gpt-6.2-sol` | 2 $ / 10 $ |
| `planner` | Analyst, Architect, Orchestrator plan, Reviewer | `claude-opus-5-5` | `gpt-6.3-astra` | Opus 4 $ / 20 $, Astra 8 $ / 40 $ |
| `cheap` | Ταξινόμηση, σύνοψη ειδοποίησης, commit message | `claude-haiku-5-5` | `gpt-6.2-sol` | Haiku από 0,10 $ / 0,50 $ |

Το `claude-fable-5-2` (8 $ / 40 $) δεν εκκινεί κανένα ρόλο. Παραμένει επιλέξιμο στις ρυθμίσεις αν ένα eval του planner αποτύχει συστηματικά με Opus.

Οι τιμές είναι οι δημοσιευμένες τιμές καταλόγου στις 17 Δεκεμβρίου 2026 και αποθηκεύονται στον πίνακα `model_prices`, ώστε ιστορικό κόστος να μην αλλάζει όταν αλλάξει ο τιμοκατάλογος.

## 6.2 Γιατί αυτό το ζεύγος

Ο όγκος των tokens είναι coder. Το Sonnet 5.5 είναι το γρήγορο μοντέλο της Anthropic για καλά ορισμένο agentic coding, στην ίδια τιμή με το GPT-6.2 Sol. Ο σχεδιασμός είναι λίγες κλήσεις με μεγάλη επίπτωση στο υπόλοιπο project, γι’ αυτό πάει στο Opus 5.5. Το Astra ως προεπιλογή θα τετραπλασίαζε το κόστος του coder χωρίς να το έχουμε μετρήσει στα δικά μας evals.

Δεύτερος προμηθευτής υπάρχει για rate limit και διακοπή της Anthropic. Δεν καλείται παράλληλα «για δεύτερη γνώμη» στο MVP. Η σύγκριση μοντέλων είναι το FR-AI-05, σε μεταγενέστερη φάση.

## 6.3 Gateway

Μία διεπαφή:

```text
complete(request) -> result
```

`request`: provider, model id, model class, messages, tool definitions, max output tokens, effort, metadata (`project_id`, `task_id`, `run_id`).

`result`: κείμενο, tool calls, usage (input, output, cache read, cache write), διάρκεια, εκτιμώμενο κόστος από τον πίνακα τιμών.

Σφάλματα που οδηγούν σε fallback, με τη σειρά: HTTP 429, HTTP 529, timeout, σύνδεση. Σφάλμα 400 από λάθος prompt δεν κάνει fallback. Κάνει `failed` το task, γιατί το ίδιο λάθος θα σταλεί και στον άλλον πάροχο.

Μία επανάληψη στον κύριο πάροχο, μετά μία κλήση στον εφεδρικό αν το project τον επιτρέπει και υπάρχει κλειδί. Αν δεν υπάρχει, το task γίνεται `blocked` με λόγο `provider_unavailable`.

## 6.4 Ρυθμίσεις

Αρχείο ρυθμίσεων εκτός git, ή γραμμές στη βάση, όχι secrets μέσα στο repo:

```text
planner_model = claude-opus-5-5
coder_model = claude-sonnet-5-5
cheap_model = claude-haiku-5-5
fallback_planner_model = gpt-6.3-astra
fallback_coder_model = gpt-6.2-sol
fallback_cheap_model = gpt-6.2-sol
```

Τα κλειδιά δεν μπαίνουν σε αυτό το αρχείο. Μπαίνουν στον secret store με ονόματα `anthropic_api_key` και `openai_api_key`.

## 6.5 Prompt caching

Τα σταθερά κομμάτια (system prompt της έκδοσης, κλειδωμένες απαιτήσεις, contract) στέλνονται ως cacheable prefix στον κύριο πάροχο. Το μεταβλητό κομμάτι (τελευταίο σφάλμα, diff) ακολουθεί. Η καταγραφή κρατά χωριστά τα cache tokens ώστε το κόστος να μην υπολογίζεται με τιμή πλήρους εισόδου.

## 6.6 Τι επιτρέπεται να φύγει προς τον πάροχο

Επιτρέπεται: απαιτήσεις, contracts, αποσπάσματα κώδικα του project, έξοδος tests, ADRs.

Δεν επιτρέπεται: τιμές secrets, περιεχόμενο `.env`, tokens GitHub, κλειδιά παρόχων, dumps βάσεων με δεδομένα εκτός του schema. Φίλτρο στο gateway αντικαθιστά μοτίβα κλειδιών πριν την αποστολή και πριν την αποθήκευση του ίχνους.

Ο κώδικας του project φεύγει προς την Anthropic γιατί αλλιώς ο agent δεν μπορεί να τον γράψει. Αυτό είναι αποδεκτό για προσωπικά projects του MVP και αναφέρεται στις ρυθμίσεις ως `source_leaves_machine = true`.

## 6.7 Έλεγχος ότι ο πάροχος είναι έτοιμος

Η οθόνη AI Models έχει ενέργεια Ping. Το ping στέλνει ένα μικρό αίτημα στο `cheap` μοντέλο και περιμένει απάντηση. Αποτυχία δείχνει τον κωδικό HTTP χωρίς το σώμα που μπορεί να περιέχει απόηχο του κλειδιού.

Για να ξεκινήσει η Φάση 0 της υλοποίησης χρειάζεται λογαριασμός Anthropic και API key. Το κλειδί δημιουργείται στην κονσόλα της Anthropic και επικολλάται μόνο στη φόρμα Settings της πλατφόρμας, όταν αυτή υπάρξει, ή σε τοπικό secret store εκτός repo. Δεν γράφεται σε markdown και δεν στέλνεται στη συνομιλία.

## 6.8 Μελλοντικοί πάροχοι (συμβόλαιο, όχι MVP)

Η ανάλυση προϊόντος αναφέρει περισσότερους vendors. Το gateway ορίζει διεπαφή `ProviderAdapter` με:

- `complete(request) -> result`
- `supported_models() -> list`
- `price_table() -> list`

Πάροχοι που μπορούν να προστεθούν χωρίς αλλαγή workflow:

| Provider | Σκοπός |
|---|---|
| OpenAI | Ήδη εφεδρικός |
| Google Gemini | multimodal, coding |
| Azure OpenAI | managed deployment |
| OpenRouter | πολλαπλά μοντέλα με ένα κλειδί |
| Ollama / τοπικά | offline, χωρίς έξοδο κώδικα προς cloud αν το επιλέξει ο χρήστης |

Η υλοποίηση του MVP περιορίζεται σε adapters Anthropic και OpenAI. Οι υπόλοιποι καταγράφονται εδώ ώστε το `model_prices` και το `usage_records.provider` να δέχονται νέες τιμές χωρίς migration του workflow.
