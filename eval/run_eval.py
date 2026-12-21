"""Evaluate the agent's eligibility judgments against hand-labeled cases.

Run from the project root:  python eval/run_eval.py
For each case the agent judges only one trial (no search). We report verdict accuracy,
a confusion table, and quote grounding (does every quote really appear in the criteria?).
Trial details are cached in eval/cache/ so later runs see exactly the same text.
"""
import json
import os
import sys

EVAL_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(EVAL_DIR))  # so we can import agent.py and tools.py

from agent import run_agent  # noqa: E402
from tools import TOOL_SCHEMAS, get_trial_details  # noqa: E402

CACHE_DIR = os.path.join(EVAL_DIR, "cache")
VERDICTS = ["LIKELY ELIGIBLE", "POSSIBLY ELIGIBLE", "NOT ELIGIBLE"]


def cached_trial_details(nct_id):
    """get_trial_details, but saved to eval/cache/<nct_id>.json on first fetch and reused after."""
    path = os.path.join(CACHE_DIR, f"{nct_id}.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    details = get_trial_details(nct_id)
    os.makedirs(CACHE_DIR, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(details, f, indent=2, ensure_ascii=False)
    return details


def normalize(text):
    """Lowercase, collapse whitespace, and drop the backslash escapes the API puts in the text (e.g. '1\\.')."""
    return " ".join(text.replace("\\", "").lower().split())


def judge(case):
    """Ask the agent about one patient and one trial. Returns the match dict, or None."""
    nct_id = case["nct_id"]
    prompt = (f"{case['patient']}\n\nEvaluate only trial {nct_id}. Do not search for other trials: "
              f"call get_trial_details for {nct_id} and return exactly one match for it.")
    detail_tool = [t for t in TOOL_SCHEMAS if t["name"] == "get_trial_details"]
    result = run_agent(prompt, tools=detail_tool, tool_funcs={"get_trial_details": cached_trial_details})
    if result.get("error"):
        print(f"  agent error: {result['error']}")
    return next((m for m in result["matches"] if m["nct_id"] == nct_id), None)


def main():
    with open(os.path.join(EVAL_DIR, "cases.json"), encoding="utf-8") as f:
        cases = json.load(f)

    correct = 0
    confusion = {(e, p): 0 for e in VERDICTS for p in VERDICTS + ["NO ANSWER"]}
    total_quotes, ungrounded, failures = 0, [], []

    for case in cases:
        print(f"Running {case['id']} ({case['nct_id']})...")
        match = judge(case)
        predicted = match["verdict"] if match else "NO ANSWER"
        confusion[(case["expected_verdict"], predicted)] += 1
        if predicted == case["expected_verdict"]:
            correct += 1
        else:
            failures.append((case, predicted, match))

        # Quotes may come from the criteria text or from the structured age/sex fields (in the
        # "minimum_age: 18 Years" form the system prompt asks for).
        d = cached_trial_details(case["nct_id"])
        criteria = normalize(f"{d['eligibility_criteria']}\nminimum_age: {d['minimum_age']}; "
                             f"maximum_age: {d['maximum_age']}; sex: {d['sex']}")
        for r in (match or {}).get("reasons", []):
            total_quotes += 1
            if not r["quote"].strip() or normalize(r["quote"]) not in criteria:
                ungrounded.append((case["id"], r["quote"]))

    # 1. Verdict accuracy and confusion table (rows = expected, columns = predicted)
    print(f"\nVerdict accuracy: {correct}/{len(cases)} = {correct / len(cases):.0%}")
    short = {"LIKELY ELIGIBLE": "LIKELY", "POSSIBLY ELIGIBLE": "POSSIBLY", "NOT ELIGIBLE": "NOT", "NO ANSWER": "NO ANSWER"}
    cols = VERDICTS + ["NO ANSWER"]
    print("\nConfusion table (rows = expected, columns = predicted)")
    print(f"{'':>10}" + "".join(f"{short[c]:>11}" for c in cols))
    for e in VERDICTS:
        print(f"{short[e]:>10}" + "".join(f"{confusion[(e, p)]:>11}" for p in cols))

    # 2. Quote grounding: the hallucination check
    grounded = total_quotes - len(ungrounded)
    rate = f"{grounded / total_quotes:.0%}" if total_quotes else "n/a"
    print(f"\nQuote grounding: {grounded}/{total_quotes} quotes found in the criteria text = {rate}")
    for case_id, quote in ungrounded:
        print(f'  UNGROUNDED [{case_id}] "{quote}"')

    # 3. Failed cases, with the agent's reasons, to study
    print(f"\nFailed cases: {len(failures)}")
    for case, predicted, match in failures:
        print(f"\n- {case['id']} ({case['nct_id']}): expected {case['expected_verdict']}, got {predicted}")
        print(f"  Patient: {case['patient']}")
        for r in (match or {}).get("reasons", []):
            print(f"  * {r['reason']}")
            print(f'      "{r["quote"]}"')
        if match and match["missing_info"]:
            print(f"  Missing info: {', '.join(match['missing_info'])}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # criteria text has symbols like "≥"
    main()
