"""The two tools the agent uses, both backed by the public ClinicalTrials.gov API v2."""
import requests

API_URL = "https://clinicaltrials.gov/api/v2/studies"


def search_trials(condition, location, max_results=10):
    """Find recruiting trials for a condition near a location. Returns a short list."""
    params = {
        "query.cond": condition,
        "query.locn": location,
        "filter.overallStatus": "RECRUITING",
        "pageSize": max_results,
        "fields": "NCTId,BriefTitle,Condition,LocationCity,LocationState",
    }
    resp = requests.get(API_URL, params=params, timeout=30)
    resp.raise_for_status()

    # The API doesn't sort sites by distance, so put sites whose city or state
    # appears in the requested location first, then keep the first three.
    wanted = location.lower()
    results = []
    for study in resp.json().get("studies", []):
        p = study["protocolSection"]
        sites = p.get("contactsLocationsModule", {}).get("locations", [])
        sites = [f"{s.get('city', '')}, {s.get('state', '')}".strip(", ") for s in sites]
        sites = list(dict.fromkeys(sites))  # drop duplicates, keep order
        sites.sort(key=lambda s: not any(part.lower() in wanted for part in s.split(", ") if part))
        results.append({
            "nct_id": p["identificationModule"]["nctId"],
            "title": p["identificationModule"]["briefTitle"],
            "conditions": p.get("conditionsModule", {}).get("conditions", []),
            "locations": sites[:3],
        })
    return results


def get_trial_details(nct_id):
    """Return a trial's eligibility criteria and basic limits (age, sex)."""
    params = {"fields": "NCTId,BriefTitle,Condition,EligibilityCriteria,MinimumAge,MaximumAge,Sex"}
    resp = requests.get(f"{API_URL}/{nct_id}", params=params, timeout=30)
    resp.raise_for_status()
    p = resp.json()["protocolSection"]
    elig = p.get("eligibilityModule", {})
    return {
        "nct_id": p["identificationModule"]["nctId"],
        "title": p["identificationModule"]["briefTitle"],
        "eligibility_criteria": elig.get("eligibilityCriteria", ""),
        "minimum_age": elig.get("minimumAge", "not stated"),
        "maximum_age": elig.get("maximumAge", "not stated"),
        "sex": elig.get("sex", "ALL"),
        "conditions": p.get("conditionsModule", {}).get("conditions", []),
    }


# JSON schemas passed to Claude so it knows how to call the tools.
TOOL_SCHEMAS = [
    {
        "name": "search_trials",
        "description": "Search ClinicalTrials.gov for recruiting trials by condition and location. "
                       "Returns NCT ID, title, conditions and a few nearby sites for each trial.",
        "input_schema": {
            "type": "object",
            "properties": {
                "condition": {"type": "string", "description": "Disease or condition, e.g. 'HER2-positive breast cancer'"},
                "location": {"type": "string", "description": "City and state, e.g. 'Pittsburgh, PA'"},
                "max_results": {"type": "integer", "description": "How many trials to return (default 10)"},
            },
            "required": ["condition", "location"],
        },
    },
    {
        "name": "get_trial_details",
        "description": "Get one trial's full eligibility criteria text, age limits, sex and conditions.",
        "input_schema": {
            "type": "object",
            "properties": {"nct_id": {"type": "string", "description": "Trial ID, e.g. 'NCT01234567'"}},
            "required": ["nct_id"],
        },
    },
]

TOOLS = {"search_trials": search_trials, "get_trial_details": get_trial_details}


if __name__ == "__main__":
    import json
    found = search_trials("HER2-positive breast cancer", "Pittsburgh, PA", max_results=3)
    print(json.dumps(found, indent=2))
    if found:
        details = get_trial_details(found[0]["nct_id"])
        details["eligibility_criteria"] = details["eligibility_criteria"][:500] + "..."
        print(json.dumps(details, indent=2))
