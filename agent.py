"""The trial-matching agent: a hand-written tool-use loop over the two ClinicalTrials.gov tools."""
import json
import sys

import anthropic

from tools import TOOL_SCHEMAS, TOOLS

MODEL = "claude-sonnet-5-5"
MAX_TURNS = 10
DISCLAIMER = "For research and demo use only. Not medical advice."

SYSTEM_PROMPT = """You help find clinical trials a patient might be eligible for. \
Use search_trials to find candidates, then get_trial_details to read the eligibility criteria \
for the most promising ones (no more than 5). For each trial you check, decide: LIKELY ELIGIBLE, \
POSSIBLY ELIGIBLE (information missing), or NOT ELIGIBLE. Base every reason on the trial's actual \
eligibility text, and quote the exact sentence you relied on. If the patient summary doesn't say \
something the criteria need, say it's unknown. Don't guess. Never invent criteria.

How to choose the verdict:
- NOT ELIGIBLE: the patient clearly fails at least one inclusion criterion or meets an exclusion criterion.
- LIKELY ELIGIBLE: every main inclusion criterion (condition, stage or severity, age, sex, required prior \
treatment) is stated in the summary and met, and no exclusion criterion applies.
- POSSIBLY ELIGIBLE: nothing rules the patient out, but a specific main criterion (a required test result, \
score, biomarker, risk status or treatment history) isn't in the summary.
Routine items that no short patient summary covers (consent, willingness to follow the protocol, standard \
lab values, pregnancy tests, general "no serious illness" exclusions) don't make a patient POSSIBLY \
ELIGIBLE on their own. You may still list them in missing_info.
Don't list trial site location as missing info; site locations aren't part of the trial details.

How to quote: copy every quote word for word from eligibility_criteria. If an age or sex limit appears only \
in the separate fields, quote it in exactly this form: "minimum_age: 18 Years", "maximum_age: 65 Years" \
or "sex: FEMALE", using the values given.

This is a one-shot search tool, not a chat: nobody can answer follow-up questions. Never ask the \
user anything or offer further searches. Finish with the JSON result only."""

# The final answer must match this schema (structured outputs), so it always parses.
OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "matches": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "nct_id": {"type": "string"},
                    "title": {"type": "string"},
                    "verdict": {"type": "string", "enum": ["LIKELY ELIGIBLE", "POSSIBLY ELIGIBLE", "NOT ELIGIBLE"]},
                    "reasons": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {"reason": {"type": "string"}, "quote": {"type": "string"}},
                            "required": ["reason", "quote"],
                            "additionalProperties": False,
                        },
                    },
                    "missing_info": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["nct_id", "title", "verdict", "reasons", "missing_info"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["matches"],
    "additionalProperties": False,
}

client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment


def run_tool(name, args, tool_funcs):
    """Run one tool call and return its result as a JSON string for Claude."""
    try:
        return json.dumps(tool_funcs[name](**args))
    except Exception as e:  # report tool failures back to Claude instead of crashing
        return json.dumps({"error": str(e)})


def run_agent(patient_summary, tools=TOOL_SCHEMAS, tool_funcs=TOOLS):
    """Run the agent. Returns {"matches": [...], "steps": [...]} plus "error" if something went wrong.

    `tools` (schemas shown to Claude) and `tool_funcs` (name -> function) let the eval
    offer only get_trial_details and serve it from a cache."""
    messages = [{"role": "user", "content": patient_summary}]
    steps = []
    for _ in range(MAX_TURNS):
        response = client.beta.messages.create(
            model=MODEL,
            max_tokens=16000,
            system=SYSTEM_PROMPT,
            tools=tools,
            output_config={"effort": "medium", "format": {"type": "json_schema", "schema": OUTPUT_SCHEMA}},
            # If the model declines, the API retries on a fallback model in the same call.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=messages,
        )
        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason == "refusal":
            return {"matches": [], "steps": steps, "error": "The model declined this request."}
        if response.stop_reason != "tool_use":
            text = "".join(b.text for b in response.content if b.type == "text")
            try:
                return {"matches": json.loads(text)["matches"], "steps": steps}
            except (ValueError, KeyError):
                return {"matches": [], "steps": steps, "error": f"Could not parse final answer: {text[:300]}"}

        results = []
        for block in response.content:
            if block.type == "tool_use":
                steps.append(f"{block.name}({', '.join(str(v) for v in block.input.values())})")
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": run_tool(block.name, block.input, tool_funcs)})
        messages.append({"role": "user", "content": results})

    return {"matches": [], "steps": steps, "error": f"Stopped after {MAX_TURNS} turns without a final answer."}


def print_result(result):
    print("Steps:")
    for step in result["steps"]:
        print(f"  {step}")
    if result.get("error"):
        print(f"\nError: {result['error']}")
    for m in result["matches"]:
        print(f"\n[{m['verdict']}] {m['nct_id']}: {m['title']}")
        print(f"  https://clinicaltrials.gov/study/{m['nct_id']}")
        for r in m["reasons"]:
            print(f"  - {r['reason']}")
            print(f'      "{r["quote"]}"')
        if m["missing_info"]:
            print(f"  Missing info: {', '.join(m['missing_info'])}")
    print(f"\n{DISCLAIMER}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # trial text has symbols like "≥" that Windows consoles can't print
    patient =" ".join(sys.argv[1:]) or (
        "58-year-old woman, stage II HER2-positive breast cancer, finished chemo 3 months ago, "
        "lives in Pittsburgh, PA"
    )
    print_result(run_agent(patient))
