# Prior art (submission copy of docs/PRIOR_ART.md)

From the search recorded in the GreenRay final plan (10 December 2026). Not
re-checked during this build: the build machine had no internet. The two GitHub
entries were described from their search listings, not opened.

| Tool | What it does | Cloud or offline | Difference from GreenRay |
|---|---|---|---|
| EcoClaim | Scans shop URLs against terms restricted under Directive 2024/825; separate image checker for uploaded labels and packaging; AI rewrites in paid tiers | Cloud | GreenRay is offline, works live on a physical pack, and cites the Annex I point from a local rulebook; no language model, no rewrites |
| Veridex | Barcode scan; checks label marketing claims (health, organic) using Claude | Cloud | GreenRay is focused on EU green-claims wording, runs offline and uses no language model |
| greenwashing-detection-app (GitHub) | Classifies typed claim text as greenwashing, genuine or hype with DistilBERT | Web app, text input | GreenRay reads the pack through a camera and flags with a cited rule, not a classifier's verdict |
| greenwashing-check (GitHub) | AI agents check product claims against the FTC Green Guides and EU rules | LLM-based | GreenRay is offline and rules-based, with no language model; it reads live packaging |
| ClimateBERT environmental-claims model (research) | Detects whether a sentence is an environmental claim | Model | Detects claims but does not map them to legal rules; GreenRay maps each flag to an Annex I point |

We found no tool that is offline, works on a live camera and cites the rule on
every flag. That is a statement about our search, not proof that none exists.
