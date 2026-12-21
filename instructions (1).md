# Clinical Trial Matcher: Build Instructions

## What we're building

A small agent, with a simple web UI, that takes a short, **synthetic** patient summary and finds recruiting clinical trials the patient might qualify for. It uses Claude with tool use to search ClinicalTrials.gov, read each trial's eligibility criteria, and explain why each trial is or isn't a match. It ships with a small evaluation script that measures how accurate those judgments are.

Example:

```
$ python agent.py "58-year-old woman, stage II HER2-positive breast cancer, finished chemo 3 months ago, lives in Pittsburgh, PA"
```

Output: a short list of trials, each with a verdict, the reasons, and the exact eligibility text each reason is based on.

## Keep it simple (read this first)

This is a weekend project. Simple, readable code matters more than features.

- **Plain Python and the `anthropic` SDK only.** Write the tool-use loop by hand. No LangChain, LlamaIndex, CrewAI or other agent frameworks.
- **Three dependencies:** `anthropic`, `requests` and `streamlit`. Nothing else unless absolutely needed.
- **The UI is one small Streamlit file.** No React, Flask, FastAPI, custom CSS, authentication or multi-page apps.
- **No** database, Docker, async code, classes or inheritance, config systems, logging frameworks, or retry libraries.
- **About 350 lines of code in total.** If a file is getting long, stop and simplify.
- **Ask before adding anything** that isn't in this document.
- **Build one step at a time** (see "Build order") and stop after each step so I can review and run it.

## File layout

```
trial-matcher/
├── agent.py           # the agent loop (plus a small CLI)
├── app.py             # simple Streamlit UI
├── tools.py           # the two tools that call ClinicalTrials.gov
├── eval/
│   ├── cases.json     # synthetic patients and hand-labeled answers
│   └── run_eval.py    # runs the eval and prints metrics
├── requirements.txt
└── README.md
```

## Setup

- Read the API key from the `ANTHROPIC_API_KEY` environment variable.
- Put the model name in one constant at the top of `agent.py`, e.g. `MODEL = "claude-sonnet-5-5"`. Check docs.claude.com for the current model name before running.

## The tools (`tools.py`)

Use the public ClinicalTrials.gov API v2 (`https://clinicaltrials.gov/api/v2/studies`). It needs no key. Check its documentation for exact parameter names before writing the code.

1. **`search_trials(condition, location, max_results=10)`**
   - Searches recruiting trials (`overallStatus = RECRUITING`) by condition and location.
   - Returns a short list: `nct_id`, `title`, `conditions`, and the nearest few locations (city and state only).
   - Keep the output small. Don't pass raw API JSON back to the model.

2. **`get_trial_details(nct_id)`**
   - Returns: `nct_id`, `title`, `eligibility_criteria` (the raw text), `minimum_age`, `maximum_age`, `sex`, and `conditions`.

Also define the matching JSON tool schemas that get passed to Claude.

## The agent loop (`agent.py`)

1. Send the patient summary with a clear system prompt (below) and the two tools.
2. Loop: if Claude asks to use a tool, run it and send back the result. Stop when Claude returns a final answer, or after **10 turns** at most.
3. Print the final answer.

**System prompt (keep it roughly like this):**

> You help find clinical trials a patient might be eligible for. Use search_trials to find candidates, then get_trial_details to read the eligibility criteria for the most promising ones (no more than 5). For each trial you check, decide: LIKELY ELIGIBLE, POSSIBLY ELIGIBLE (information missing), or NOT ELIGIBLE. Base every reason on the trial's actual eligibility text, and quote the exact sentence you relied on. If the patient summary doesn't say something the criteria need, say it's unknown. Don't guess. Never invent criteria.

**Final output format:** ask Claude to return JSON like this, then print it readably:

```json
{
  "matches": [
    {
      "nct_id": "NCT01234567",
      "title": "...",
      "verdict": "LIKELY ELIGIBLE",
      "reasons": [
        {"reason": "Age is within range", "quote": "Age 18 years or older"}
      ],
      "missing_info": ["ECOG performance status"]
    }
  ]
}
```

End the printed output with one line: *"For research and demo use only. Not medical advice."*

Put the loop in one function, `run_agent(patient_summary) -> dict`, so both the CLI and the UI can call it. Have it also return a simple list of the tool calls it made, as `steps`, for the UI to show.

## The UI (`app.py`)

One Streamlit page, about 60 lines. Run it with `streamlit run app.py`.

- A title and a one-line description
- A text area for the patient summary, prefilled with one synthetic example, and a **Find trials** button
- A spinner while the agent runs
- One card (`st.container(border=True)`) per trial, showing:
  - the title, with the NCT ID linked to `https://clinicaltrials.gov/study/<NCT ID>`
  - the verdict as a colored label (green for LIKELY, amber for POSSIBLY, red for NOT ELIGIBLE)
  - the reasons as bullets, each with its quote in small gray text underneath
  - missing info, if any
- A collapsed **"How the agent got here"** expander listing the tool calls in order, e.g. `search_trials(breast cancer, Pittsburgh)` then `get_trial_details(NCT...)`
- The "Not medical advice" line at the bottom

Use Streamlit's built-in components only. No custom styling.

## The evaluation (`eval/`)

This is the most important part of the project. Keep it small but real.

**`cases.json`:** 15–20 cases. Each case is one synthetic patient plus one specific trial (`nct_id`) and a hand-labeled `expected_verdict`. I will write the labels myself after reading each trial's criteria. Start with 3 example cases and a clear format I can extend.

```json
[
  {
    "id": "case_01",
    "patient": "58-year-old woman, stage II HER2-positive breast cancer...",
    "nct_id": "NCT01234567",
    "expected_verdict": "LIKELY ELIGIBLE"
  }
]
```

**`run_eval.py`:** for each case, ask the agent to judge **only that one trial** (call `get_trial_details`, skip the search), then compute:

1. **Verdict accuracy:** the share of cases where the verdict matches the label. Also print a simple 3x3 confusion table.
2. **Quote grounding:** for every reason, check that its `quote` actually appears in the trial's eligibility text (case-insensitive and whitespace-normalized). Report the share of grounded quotes and list every ungrounded one. This is the hallucination check.
3. A short list of failed cases with the agent's reasons, so I can study them.

To keep results repeatable, cache each trial's details in `eval/cache/` the first time they're fetched, and reuse the cache on later runs.

## Build order (stop after each step)

1. `tools.py` with both functions. A tiny `if __name__ == "__main__":` test that prints one search and one trial. **Stop.**
2. `agent.py` with the tool-use loop and system prompt. Run it on one example patient. **Stop.**
3. JSON output, readable printing, and the `run_agent()` function. **Stop.**
4. `app.py`, the Streamlit UI. **Stop.**
5. `eval/cases.json` with 3 example cases, and `run_eval.py` with both metrics and caching. **Stop.**
6. `README.md`. **Stop.**

## README contents

Keep it to about one page:

- What it does, plus a screenshot of the UI
- How it works: a short description of the loop and the two tools (a simple ASCII diagram is fine)
- How to run the UI, the CLI and the eval
- **Eval results:** the accuracy, grounding rate and confusion table from the latest run
- **Failure cases:** 2–3 examples of where it went wrong and why
- **What I'd improve next:** 3 short bullets
- Note: synthetic patients only; not medical advice

## Rules for data

- Use **only synthetic patient summaries.** Never real patient data.
- Trial data comes only from the public ClinicalTrials.gov API.
