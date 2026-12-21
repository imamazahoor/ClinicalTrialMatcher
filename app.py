"""Simple Streamlit UI for the trial matcher. Run with: streamlit run app.py"""
import streamlit as st

from agent import DISCLAIMER, run_agent

# Synthetic examples: (age, sex, location, condition and details).
EXAMPLES = {
    "Breast cancer after chemo (Pittsburgh)": (
        58, "Female", "Pittsburgh, PA",
        "Stage II HER2-positive breast cancer, finished chemo 3 months ago."),
    "Type 2 diabetes (Boston)": (
        62, "Male", "Boston, MA",
        "Type 2 diabetes for 8 years, on metformin, HbA1c 8.1%, BMI 33. No history of heart disease."),
    "Few details given (Houston)": (
        45, "Not specified", "Houston, TX",
        "Recently diagnosed with lung cancer. No other details available."),
    "Many exclusions (Chicago)": (
        67, "Male", "Chicago, IL",
        "Metastatic colorectal cancer with active, untreated brain metastases. ECOG performance status 3. "
        "On dialysis for kidney failure."),
}
VERDICT_COLORS = {"LIKELY ELIGIBLE": "green", "POSSIBLY ELIGIBLE": "orange", "NOT ELIGIBLE": "red"}


def load_example():
    age, sex, location, details = EXAMPLES[st.session_state.example]
    st.session_state.update(age=age, sex=sex, location=location, details=details)


if "details" not in st.session_state:  # first visit: prefill with the first example
    st.session_state.example = next(iter(EXAMPLES))
    load_example()

# Configure the page layout
st.set_page_config(
page_title="Clinical Trial Matcher",
page_icon="🧪",
layout="wide"
)

st.title("Clinical Trial Matcher")
st.write("Describe a synthetic patient, and an AI agent will search ClinicalTrials.gov for recruiting "
         "trials and explain whether the patient might qualify.")

st.selectbox("Try an example", list(EXAMPLES), key="example", on_change=load_example)
col1, col2, col3 = st.columns(3)
age = col1.number_input("Age", min_value=0, max_value=120, key="age")
sex = col2.selectbox("Sex", ["Female", "Male", "Not specified"], key="sex")
location = col3.text_input("Location (city, state)", key="location")
details = st.text_area("Condition and details (synthetic only)", key="details", height=100)

if st.button("Find trials", type="primary") and details.strip() and location.strip():
    person = "patient" if sex == "Not specified" else sex.lower()
    patient = f"{age}-year-old {person}, lives in {location}. {details.strip()}"
    with st.spinner("Searching trials and reading eligibility criteria..."):
        result = run_agent(patient)

    if result.get("error"):
        st.error(result["error"])
    elif not result["matches"]:
        st.info("No matching trials found.")

    for m in result["matches"]:
        with st.container(border=True):
            st.subheader(m["title"])
            st.markdown(f"[{m['nct_id']}](https://clinicaltrials.gov/study/{m['nct_id']})")
            st.badge(m["verdict"], color=VERDICT_COLORS.get(m["verdict"], "gray"))
            for r in m["reasons"]:
                st.markdown(f"- {r['reason']}")
                st.caption(f'"{r["quote"]}"')
            if m["missing_info"]:
                st.markdown("**Missing info:** " + ", ".join(m["missing_info"]))

    with st.expander("How the agent got here"):
        st.caption(f"Patient summary sent to the agent: {patient}")
        for i, step in enumerate(result["steps"], 1):
            st.text(f"{i}. {step}")

st.caption(DISCLAIMER)
