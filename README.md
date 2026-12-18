# Referral & Eligibility Intake Agent

**[Live dashboard](https://friendforestinc-owner.github.io/referral-intake-agent/)**: click any card to see the fax, the extracted fields, the findings and the drafted messages.
**[2-minute demo video](https://drive.google.com/file/d/1QsdolUB4-l18Jlwg2q5mDbBS6oGll9RO/view)** (AI narration).

**A first-pass intake agent for a specialty clinic's front office.** Faxed referrals come in; the agent reads them,
checks every identifier and insurance rule, routes each packet to the right work queue, and drafts the one message
that moves it forward. Staff approve every message before it is sent.

> **All data in this repository is synthetic.** Patients, providers, plans and identifiers are invented. NPIs and
> Medicare IDs are random values that pass the format rules. Any match to a real person or provider is coincidental.

![Dashboard](docs/screenshot_board.png)

## Why

Specialty practices still receive most referrals by fax. Before anyone can schedule, someone has to:

1. Key the fax into the system.
2. Check the IDs.
3. Work out whether the patient's plan needs an authorization.
4. Chase whatever is missing.

That last step is the slow one. In my own enrollment-help practice, an incomplete set of documents usually takes **two
or three rounds** of calls and messages to finish. The agent's job is to find every open item on the first pass and ask
for all of them **in one message**.

## What it does

```
fax PDF ──► 1. extract (vision model) ──► 2. check + route (plain code) ──► 3. draft follow-up ──► review queue
            structured JSON, raw IDs      NPI / MBI / CIN / ICD-10 rules     fax: template            dashboard
            low-confidence fields         auth rules by plan type            patient text: model,
                                          Medi-Cal / Covered CA screening    in their language
```

| Queue | Sent there when | Draft |
|---|---|---|
| ✓ Ready to schedule | Every check passes | Text to the patient, in their language |
| ▲ Get authorization | Medicare Advantage HMO, Medi-Cal managed care or Medi-Medi plan with no auth number | Fax to the referring office, plus a status text to the patient |
| ! Request missing info | Missing field, bad check digit, invalid Medicare ID, unsigned referral, referral more than 90 days old | One fax listing every item, plus a status text to the patient |
| $ Coverage assistance | Self-pay patient: income screened against the 2026 Medi-Cal limit and 2027 Covered California subsidy rules | Text offering a call with an enrollment specialist |
| ● Human review | Medicare under age 65 (disability or ESRD basis needs checking), or the model unsure about a critical ID | none |

### Design choices

- **The model transcribes; code decides.**
  - The vision model copies IDs exactly as printed and never "fixes" them.
  - Check digits, formats, authorization rules and income thresholds are plain Python ([agent/rules.py](agent/rules.py)) driven by a dated config file with sources ([config/rules_2026.json](config/rules_2026.json)).
  - Every decision can be audited.
- **Rules backstop the model.**
  - Two IDs in the set are wrong as printed: an NPI with two digits transposed, and a Medicare ID with the letter **O**, which Medicare never issues. The model transcribes them faithfully; the check-digit and format rules catch both.
  - When the model labels "Pacific Gold Medicare (PPO)" as Original Medicare, a domain rule corrects it: Original Medicare has no PPO.
- **Use the model only where it adds something.**
  - Faxes to doctors' offices are assembled from rule text, so every request traces back to a check. An earlier version let the model write them, and it padded the list with requests nobody needed.
  - Patient texts *are* written by the model, because writing in the patient's own language is the point: Spanish, Mandarin, and Cantonese in Traditional characters.
  - Texts never mention diagnoses, never guess a title or gender, and never promise eligibility.
- **Screening, not determination.** The coverage screen tells an enrollment specialist where to start. It never asks for immigration status. Since 1/1/2026, adults 19 and over with unsatisfactory immigration status cannot newly enroll in full-scope Medi-Cal, so a person confirms eligibility.

## Results

The packet set covers 20 synthetic fax packets:

- referral forms and letter-style referrals;
- forms in Chinese (Mandarin and Cantonese) and Spanish;
- handwritten diagnosis codes, authorization numbers and income;
- copies of insurance cards;
- one barely legible scan.

Each packet has a hand-made answer key: the expected queue, the expected findings, and every field.

| Model `gpt-5.4-mini` | v1 prompt (1 run) | v2 prompt (8 runs, 160 packets) |
|---|---|---|
| Routed exactly as the answer key says | 20/20 | 158/160. The other 2 went to human review because the model flagged an ID it couldn't read with confidence (the safe direction). |
| Needed checks skipped | 0 | **0** |
| Findings: recall / precision | 100% / 92% | recall 100% every run; precision 100% in 6 runs, 92% in 2 (the extra low-confidence flag) |
| Fields matching the answer key (~410) | 98.1% | 99.5–99.8% |
| Median time per packet | ~4 s | ~3–4 s |
| Wall clock, 20 packets, 4 workers | 26 s | 17–20 s |

**What changed from v1 to v2.** The v1 misses were definition problems, not reading problems:

- The model put the whole address into the street field.
- It filed a "Medicare ID" as a plan member ID.

Two clearer field definitions in the schema fixed both.

**Rules added after repeat runs.** In one run the model labelled "Pacific Gold Medicare (PPO)" as an HMO and asked
for an authorization the plan does not need. Now, whenever the model's plan type disagrees with the printed plan name,
the printed name wins. The rule was re-applied to the saved runs without new model calls (`--rules-only`).

**What still goes wrong.** Handwritten authorization numbers: in some runs "BMM" came back as "BMWM". No rule can see that error. In production, the number is confirmed in the plan's portal before the visit.

## Run it

```bash
pip install -r requirements.txt
python data/generate_packets.py                  # 20 synthetic fax PDFs + answer keys (already committed)
python -m agent.pipeline --dry-run               # rules only, answer key as the extraction, no API key needed
export OPENAI_API_KEY=...                        # then the real thing
python -m agent.pipeline --model gpt-5.4-mini    # extract -> check -> route -> draft
python -m agent.evaluate --model gpt-5.4-mini    # score against the answer key
python -m agent.dashboard --model gpt-5.4-mini   # build docs/index.html (static; open it in a browser)
```

## Repository layout

```
agent/ids.py         NPI (Luhn with the 80840 prefix), Medicare MBI, Medi-Cal CIN, ICD-10 format checks
agent/extract.py     vision-model extraction with a strict JSON schema
agent/rules.py       checks, routing, coverage screening (all deterministic)
agent/followup.py    templated fax-backs + model-written patient texts
agent/pipeline.py    runs everything; --dry-run, --rules-only, --redraft
agent/evaluate.py    routing / findings / field accuracy against the answer key
agent/dashboard.py   static review dashboard
config/rules_2026.json   thresholds with sources (HHS 2026 guidelines, DHCS ACWDL 26-01, IRS Rev. Proc. 2026-26, Covered CA 2027)
data/                synthetic packets and answer keys
results/             saved runs (v1, v2 and repeats) with their evaluations
```

## Production next steps

- Real-time eligibility through a clearinghouse (X12 270/271), in place of format checks alone.
- NPPES lookup for the referring provider.
- Auth numbers verified in plan portals.
- EHR write-back.
- Fax-server integration.
- An eval set built from de-identified real referrals, with a per-field confidence threshold tuned on it.

## About

Built by **Penglin (Andrew) Cheng**, founder of [ReQualifyCare](https://requalifycare.ai), a bilingual
enrollment-help practice in the Bay Area for Medicare, Medi-Cal and Covered California. I am a licensed California
insurance agent, and I build my own tools with AI coding agents.

My real workflow is the template for this demo:

- **Intake.** It arrives through WeChat, LINE, text, email, phone and paper.
- **Personal intake agent.** It is connected to my case portal and handles intake and scheduling.
- **Case analysis.** Each case gets its own project in Codex or Claude Code. The AI's first-pass judgment is right about 90% of the time and gets better with my review. That is why this agent routes uncertain cases to a person instead of guessing.
