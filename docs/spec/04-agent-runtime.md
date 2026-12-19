# 4. Agent Registry και Agent Runtime

## 4.1 Αρχή

Ο agent είναι εγγραφή στο registry συν ένα prompt version συν ένα σύνολο εργαλείων. Δεν είναι ελεύθερη διεργασία με δικό της κλειδί και δικό της δικαίωμα να γεννά άλλους agents. Νέο task δημιουργεί μόνο η μηχανή workflow.

## 4.2 Ορισμός

Πεδία `agent_definitions`:

| Πεδίο | Σημασία |
|---|---|
| `key` | Σταθερό αναγνωριστικό, π.χ. `analyst` |
| `role` | Ρόλος προϊόντος |
| `model_class` | `planner`, `coder` ή `cheap` |
| `fallback_model_class` | Ίδια class στον εφεδρικό πάροχο |
| `allowed_profiles` | Προφίλ στα οποία μπορεί να ανατεθεί |
| `allowed_tools` | Υποσύνολο του tool catalog |
| `max_cost_eur_per_task` | Σκληρό όριο |
| `max_runtime_minutes` | Σκληρό όριο |
| `max_retries` | Προεπιλογή 3 |
| `write_paths_policy` | `none`, `declared_ownership`, `integration_branch` |
| `approval_rules` | Λίστα γεγονότων που ανοίγουν έγκριση |
| `expected_artifacts` | Τύποι artifact που κλείνουν επιτυχώς το task |
| `status` | `active` ή `disabled` |

## 4.3 Ρόλοι MVP

| Key | Class | Προφίλ | Γράφει κώδικα | Κλείνει όταν |
|---|---|---|---|---|
| `analyst` | planner | όλα τα ενεργά | όχι | δεν υπάρχουν κρίσιμα ανοιχτά σημεία και υπάρχει requirement version |
| `architect` | planner | όλα τα ενεργά | μόνο contracts και ADR | υπάρχουν OpenAPI ή screen contract και ADR |
| `developer` | coder | web, api | ναι, μέσα στο ownership | τα tests του task περνούν στο sandbox |
| `mobile_developer` | coder | mobile | ναι, μέσα στο ownership | το Flutter test και το Android APK build του task περνούν |
| `qa` | coder | όλα τα ενεργά | μόνο tests | υπάρχει test report με exit code |
| `reviewer` | planner | όλα τα ενεργά | όχι | υπάρχει απόφαση approve ή request changes |

Ο `data_bi` μένει `disabled`.

Προεπιλεγμένα όρια coder: 3 € και 30 λεπτά ανά task. Προεπιλεγμένα όρια planner: 1,50 € και 15 λεπτά ανά task. Αλλάζουν ανά agent από το registry.

## 4.4 Prompt versions

Το κείμενο system instructions αποθηκεύεται ολόκληρο στην έκδοση. Το run κρατά `prompt_version_id`. Παλιές εκδόσεις δεν σβήνονται.

Το κοινό συμπλήρωμα σε κάθε coder prompt, ανεξάρτητο από το προφίλ:

> When you change code that can be run, built, or type-checked, the platform will run the profile test command. Do not claim the work is done. Finish by listing the files you changed inside your ownership and the artifact ids you produced.

Η πλατφόρμα δεν εμπιστεύεται αυτή τη δήλωση. Την χρησιμοποιεί ως περίληψη. Η ολοκλήρωση έρχεται από το sandbox.

Effort στον πάροχο:

- Sonnet σε καλά ορισμένο coding task: `medium`. Αν το task αποτύχει μία φορά, η επανάληψη ανεβαίνει σε `high`.
- Opus σε πλάνο και review: `medium`.
- Haiku: `low` ή το προεπιλεγμένο του μοντέλου για ταξινόμηση.

## 4.5 Εργαλεία

Κατάλογος MVP:

| Tool | Ποιοι | Επίδραση |
|---|---|---|
| `read_requirements` | όλοι | Διαβάζει την κλειδωμένη έκδοση |
| `write_requirement_items` | analyst | Γράφει items στην ανοιχτή έκδοση |
| `write_artifact` | architect, qa, reviewer | Γράφει contract, ADR, test report, review |
| `declare_tasks` | architect | Προτείνει tasks. Η μηχανή τα επικυρώνει |
| `git_worktree` | developer, mobile_developer | Δημιουργεί branch και worktree |
| `write_files` | developer, mobile_developer, qa | Μόνο σε paths του ownership |
| `run_sandbox` | developer, mobile_developer, qa, μηχανή | Τρέχει επιτρεπόμενη εντολή του προφίλ |
| `github_pr` | μηχανή | Ανοίγει PR. Δεν καλείται ελεύθερα από τον agent |
| `request_approval` | όλοι | Ανοίγει εγγραφή έγκρισης και σταματά το task |

Εντολές sandbox επιτρέπονται μόνο αν ανήκουν στο προφίλ (install, test, build, lint). Ελεύθερο shell έξω από τη λίστα απορρίπτεται.

## 4.6 Κύκλος ενός task

1. Η μηχανή περνά το task σε `running` και δεσμεύει κόστος.
2. Φτιάχνει context: requirement items του task, artifacts εξαρτήσεων, file ownership, τελευταίο σφάλμα αν είναι retry, σχετικά memory items.
3. Καλεί το gateway με το prompt version του agent.
4. Εκτελεί τα tool calls με τη σειρά. Κάθε call γράφεται στο ίχνος.
5. Αν ο agent σταματήσει χωρίς το αναμενόμενο artifact ή χωρίς επιτυχές test, το task γίνεται `failed` και ακολουθεί ο κανόνας retry.
6. Αν εξαντληθούν τα retries ή χτυπήσει στασιμότητα, γίνεται `blocked`.

## 4.7 Τι δεν επιτρέπεται στον agent

- Να διαβάσει secret value.
- Να γράψει στο `main` ή να κάνει merge.
- Να ξεκινήσει άλλον agent.
- Να αλλάξει το δικό του `allowed_tools` ή το budget του project.
- Να καλέσει δίκτυο έξω από το gateway και το sandbox allowlist.
- Να διαβάσει worktree άλλου project.
