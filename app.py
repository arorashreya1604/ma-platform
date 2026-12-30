# Step 1: target screening
# Run: pip install streamlit pandas    then    streamlit run app.py
import pandas as pd
import streamlit as st

st.set_page_config(page_title="M&A deal screener", layout="wide")
st.title("Acquisition target screener")

# Made-up companies and figures for testing. Money is in ₹ crore.
sample = pd.DataFrame(
    [
        ["Alpha Foods", "Packaged food", 850, 18, 16, 0.8],
        ["Bravo Beverages", "Beverages", 420, 25, 11, 2.9],
        ["Charlie Snacks", "Packaged food", 1600, 12, 14, 1.5],
        ["Delta Personal Care", "Personal care", 700, 9, 21, 0.3],
        ["Echo Spices", "Packaged food", 300, 30, 9, 1.9],
    ],
    columns=["company", "sector", "revenue", "growth_pct",
             "ebitda_margin_pct", "net_debt_ebitda"],
)

file = st.sidebar.file_uploader("Upload your own CSV (same column names)", type="csv")
if file:
    data = pd.read_csv(file)
    missing = set(sample.columns) - set(data.columns)
    if missing:
        st.error(f"Missing columns: {', '.join(sorted(missing))}")
        st.stop()
else:
    data = sample
    st.info("Showing made-up sample data.")

st.sidebar.header("Screening criteria")
max_revenue = st.sidebar.number_input("Maximum revenue (₹ crore)", value=2000)
min_growth = st.sidebar.slider("Minimum revenue growth (%)", -10, 50, 10)
min_margin = st.sidebar.slider("Minimum EBITDA margin (%)", 0, 40, 10)
max_leverage = st.sidebar.slider("Maximum net debt / EBITDA", 0.0, 6.0, 2.5)
sectors = st.sidebar.multiselect(
    "Sectors that overlap with the buyer",
    sorted(data["sector"].unique()),
    default=sorted(data["sector"].unique()),
)

passed = data[
    (data["revenue"] <= max_revenue)
    & (data["growth_pct"] >= min_growth)
    & (data["ebitda_margin_pct"] >= min_margin)
    & (data["net_debt_ebitda"] <= max_leverage)
    & data["sector"].isin(sectors)
].copy()

st.subheader(f"{len(passed)} of {len(data)} companies pass")
if passed.empty:
    st.warning("No company passes. Loosen one of the criteria.")
else:
    # Rank among the companies that passed. Higher score is better.
    passed["score"] = (
        passed["growth_pct"].rank(pct=True) * 40
        + passed["ebitda_margin_pct"].rank(pct=True) * 40
        + passed["net_debt_ebitda"].rank(pct=True, ascending=False) * 20
    ).round(1)
    st.dataframe(passed.sort_values("score", ascending=False), hide_index=True)
