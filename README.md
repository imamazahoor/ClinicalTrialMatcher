# Clinical Trial Matcher

A small AI agent that reads a short patient summary, finds recruiting clinical trials on ClinicalTrials.gov, and explains whether the patient might qualify for each one. Every reason is backed by a word-for-word quote from the trial's eligibility criteria, so you can check it yourself.

![Screenshot of the app](/demo/demo-1.png)
![Screenshot of the app](/demo/demo-2.png)
![Screenshot of the app](/demo/demo-3.png)
![Screenshot of the app](/demo/demo-4.png)

Each trial gets one of three verdicts:

- **LIKELY ELIGIBLE**: the patient meets every main requirement, and nothing rules them out.
- **POSSIBLY ELIGIBLE**: nothing rules them out, but a key detail (like a test result) is missing from the summary.
- **NOT ELIGIBLE**: the patient fails a requirement or matches an exclusion.

> Synthetic patients only. For research and demo use only. Not medical advice.

## How it works

Claude runs in a simple loop with two tools. It decides which tool to call, reads the result, and repeats until it has an answer (at most 10 turns).

```
 patient summary
       │
       ▼
 ┌──────────┐  search_trials(condition, location)   ┌──────────────────┐
 │  Claude  │ ────────────────────────────────────► │ ClinicalTrials   │
 │  (agent  │  get_trial_details(nct_id)            │ .gov API (v2)    │
 │   loop)  │ ◄──────────────────────────────────── │                  │
 └──────────┘          trial data                   └──────────────────┘
       │
       ▼
 JSON: one verdict per trial, with reasons, exact quotes and missing info
```

- **`search_trials`** finds recruiting trials for a condition near a location.
- **`get_trial_details`** returns one trial's eligibility criteria, age limits and sex.

Claude checks up to 5 promising trials. The final answer must follow a fixed JSON format, so the app can always display it.

| File | What it does |
|---|---|
| `tools.py` | The two tools that call ClinicalTrials.gov |
| `agent.py` | The agent loop, the system prompt and a small command-line interface |
| `app.py` | The Streamlit web page |
| `eval/cases.json` | 20 synthetic patients, each paired with one trial and a hand-checked verdict |
| `eval/run_eval.py` | Runs the evaluation and prints the results |

## How to run

You need Python 3.9+ and an Anthropic API key.

```
pip install -r requirements.txt
$env:ANTHROPIC_API_KEY = "sk-ant-..."     # PowerShell (macOS/Linux: export ANTHROPIC_API_KEY=...)
```

**Web app:** pick an example or fill in age, sex, location and condition, then click **Find trials**.

```
streamlit run app.py
```

**Command line:**

```
python agent.py "58-year-old woman, stage II HER2-positive breast cancer, finished chemo 3 months ago, lives in Pittsburgh, PA"
```

**Evaluation** (about 40 API calls):

```
python eval/run_eval.py
```

## Evaluation results

The evaluation has 20 synthetic patients. Each is paired with one real trial and a verdict I labeled by hand after reading that trial's criteria. The agent judges just that one trial (no search), and we measure two things:

1. **Verdict accuracy:** how often the agent's verdict matches the label.
2. **Quote grounding:** whether every quote the agent gives really appears in the trial's eligibility text (or its age/sex fields). This is the check for made-up criteria.

Trial data is saved in `eval/cache/`, so every run sees the same text.

| Metric | Result |
|---|---|
| Verdict accuracy | **18 / 20 (90%)** |
| Quote grounding | **96 / 96 (100%)** |

Confusion table (rows = correct label, columns = agent's verdict):

|              | LIKELY | POSSIBLY | NOT |
|--------------|:------:|:--------:|:---:|
| **LIKELY**   | 5      | 2        | 0   |
| **POSSIBLY** | 0      | 6        | 0   |
| **NOT**      | 0      | 0        | 7   |

The agent caught every patient who should be excluded (7/7), including ones with a single hidden exclusion such as a childhood asthma diagnosis or a current ileostomy. It never called an ineligible patient eligible. Both mistakes were the agent being more cautious than the label.

## Failure cases

**case_10: melanoma surgical margins trial.** The agent said POSSIBLY instead of LIKELY. The patient's stage, tumor thickness, tumor site, age and ECOG score all match. But the agent treated surgical details as open questions: whether a 2 cm margin is possible, and whether a sentinel lymph node biopsy is planned. A surgeon would decide those at enrollment, and no patient summary would include them. The agent's line between "main criterion" and "routine detail" was stricter than mine here.

**case_11: rheumatoid arthritis trial.** The agent said POSSIBLY instead of LIKELY, and it has a fair point. The patient stopped a biologic drug (etanercept), and the trial excludes anyone who stopped one within 4 weeks of enrolling. The summary doesn't say when she stopped. This is really a gap in the patient summary I wrote, and the agent found it.

## What I'd improve next

- **Evaluate the search step too.** The evaluation only checks how the agent judges a trial it's given, not whether it finds the right trials in the first place.
- **Sort trial sites by actual distance.** The search lists sites in the patient's city or state first, but it doesn't measure distance. Using coordinates would find the truly nearest sites.

## Notes

- All patients are synthetic.
- Trial data comes only from the public ClinicalTrials.gov API.
- This project is for research and demos only. It is not medical advice.
