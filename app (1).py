# M&A deal screening and acquisition modelling platform. Money is in ₹ crore.
import altair as alt
import pandas as pd
import streamlit as st
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

st.set_page_config(page_title="M&A deal platform", layout="wide")
st.title("M&A deal screening and acquisition model")

# ---------- Data (all made up, for testing) ----------
companies = pd.DataFrame([
    ["Alpha Foods", "Packaged food", 850, 18, 16, 0.8, 18.0, 2.9],
    ["Bravo Beverages", "Beverages", 420, 25, 11, 2.9, 20.0, 2.2],
    ["Charlie Snacks", "Packaged food", 1600, 12, 14, 1.5, 16.0, 2.2],
    ["Delta Personal Care", "Personal care", 700, 9, 21, 0.3, 22.0, 4.6],
    ["Echo Spices", "Packaged food", 300, 30, 9, 1.9, 15.0, 1.4],
], columns=["company", "sector", "revenue", "growth_pct", "ebitda_margin_pct",
            "net_debt_ebitda", "ev_ebitda", "ev_sales"])
deals = pd.DataFrame([
    ["Deal A", 2023, 900, 19.0], ["Deal B", 2024, 1500, 22.0],
    ["Deal C", 2025, 600, 17.0],
], columns=["deal", "year", "enterprise_value", "ev_ebitda"])


def load(label, sample):
    file = st.sidebar.file_uploader(label, type="csv")
    if not file:
        return sample
    df = pd.read_csv(file)
    missing = set(sample.columns) - set(df.columns)
    if missing:
        st.sidebar.error(f"Missing columns: {', '.join(sorted(missing))}. Using sample data.")
        return sample
    return df.dropna(subset=list(sample.columns))


st.sidebar.header("Data")
companies = load("Companies CSV", companies)
deals = load("Precedent deals CSV", deals)
st.sidebar.download_button("Companies template", companies.to_csv(index=False), "companies.csv")
st.sidebar.download_button("Deals template", deals.to_csv(index=False), "deals.csv")
st.sidebar.caption("Sample figures are made up. Replace them before drawing conclusions.")

desk, model_tab, case_tab = st.tabs(["Deal desk", "Model", "Case file"])
tabs = model_tab.tabs(["Screen", "Valuation", "Synergies", "Merger model", "Sensitivity",
                       "Checks", "Deal structure", "Contribution"])
with desk:
    pick, ask = st.columns(2)

# ---------- 1. Screening ----------
with tabs[0]:
    a, b, c, d = st.columns(4)
    max_rev = a.number_input("Maximum revenue", value=2000)
    min_g = b.number_input("Minimum growth %", value=10)
    min_m = c.number_input("Minimum EBITDA margin %", value=10)
    max_lev = d.number_input("Maximum net debt / EBITDA", value=2.5)
    all_sectors = sorted(companies["sector"].unique())
    sectors = st.multiselect("Sectors that fit the buyer", all_sectors,
                             default=[s for s in all_sectors if s != "Personal care"])
    passed = companies[(companies.revenue <= max_rev) & (companies.growth_pct >= min_g)
                       & (companies.ebitda_margin_pct >= min_m)
                       & (companies.net_debt_ebitda <= max_lev)
                       & companies.sector.isin(sectors)].copy()
    st.subheader(f"{len(passed)} of {len(companies)} companies pass")
    passed["score"] = (passed.growth_pct.rank(pct=True) * 40
                       + passed.ebitda_margin_pct.rank(pct=True) * 40
                       + passed.net_debt_ebitda.rank(pct=True, ascending=False) * 20).round(1)
    st.dataframe(passed.sort_values("score", ascending=False), hide_index=True)
    names = list(companies.company)
    best = passed.sort_values("score", ascending=False).company
    target = pick.selectbox("Buyer: Tata Consumer. Choose a target", names,
                          index=names.index(best.iloc[0]) if len(best) else 0)

t = companies[companies.company == target].iloc[0]
revenue = float(t.revenue)
ebitda = revenue * t.ebitda_margin_pct / 100
net_debt = ebitda * t.net_debt_ebitda
if ebitda <= 0:
    st.error("This model needs a target with positive EBITDA. Pick another company.")
    st.stop()

# ---------- 2. Valuation ----------
with tabs[1]:
    st.subheader(f"DCF assumptions for {target}")
    with st.expander("WACC calculator (CAPM)"):
        x, y, z = st.columns(3)
        rf = x.number_input("Risk-free rate %", value=7.0)
        erp = y.number_input("Equity risk premium %", value=7.0)
        beta = z.number_input("Levered beta", value=0.8)
        kd = x.number_input("Pre-tax cost of debt %", value=9.5)
        dw = y.number_input("Debt / capital %", 0.0, 100.0, 15.0)
        wtax = z.number_input("Tax rate for WACC %", value=25.2)
        calc = (rf + beta * erp) * (1 - dw / 100) + kd * (1 - wtax / 100) * dw / 100
        st.metric("Calculated WACC", f"{calc:.2f}%")
        st.caption("Enter this in the WACC box below to use it.")
    a, b, c, d = st.columns(4)
    growth = a.number_input("Revenue growth %", value=float(t.growth_pct), key=f"g{target}") / 100
    margin = b.number_input("EBITDA margin %", value=float(t.ebitda_margin_pct), key=f"m{target}") / 100
    da = c.number_input("D&A % of revenue", value=2.5) / 100
    capex = d.number_input("Capex % of revenue", value=3.5) / 100
    nwc = a.number_input("Working capital % of added revenue", value=10.0) / 100
    tax = b.number_input("Tax rate %", value=25.2) / 100
    wacc = c.number_input("WACC %", value=12.0) / 100
    tg = d.number_input("Terminal growth %", value=5.0) / 100
    if wacc <= tg:
        st.error("WACC must be higher than terminal growth.")
        st.stop()

    rows, prev = [], revenue
    for year in range(1, 6):
        sales = prev * (1 + growth)
        op = sales * margin
        fcf = (op - max(op - sales * da, 0) * tax - sales * capex - (sales - prev) * nwc)
        rows.append({"Year": year, "Revenue": sales, "EBITDA": op, "Free cash flow": fcf})
        prev = sales
    forecast = pd.DataFrame(rows)
    st.dataframe(forecast.round(1), hide_index=True)

    def dcf(w, g):
        pv = sum(f / (1 + w) ** y for y, f in zip(forecast.Year, forecast["Free cash flow"]))
        return pv + forecast["Free cash flow"].iloc[-1] * (1 + g) / (w - g) / (1 + w) ** 5

    st.subheader("Trading comparables")
    others = [n for n in companies.company if n != target]
    peer_names = st.multiselect("Peers", others, default=others, key=f"p{target}")
    peers = companies[companies.company.isin(peer_names)]
    st.dataframe(peers[["company", "ev_ebitda", "ev_sales"]], hide_index=True)

    st.subheader("Precedent transactions")
    st.dataframe(deals, hide_index=True)

    values = {"DCF": dcf(wacc, tg)}
    if len(peers):
        values["Comps (EV/EBITDA)"] = peers.ev_ebitda.median() * ebitda
        values["Comps (EV/Sales)"] = peers.ev_sales.median() * revenue
    if len(deals):
        values["Precedents"] = deals.ev_ebitda.median() * ebitda

    st.subheader("Valuation summary")
    cols = st.columns(len(values))
    weights = {}
    for col, (name, value) in zip(cols, values.items()):
        col.metric(name, f"₹{value:,.0f} cr")
        weights[name] = col.number_input(f"Weight: {name}", 0, 100, 25)
    if sum(weights.values()) == 0:
        st.error("Give at least one method a weight.")
        st.stop()
    standalone = sum(values[n] * weights[n] for n in values) / sum(weights.values())
    st.metric("Weighted enterprise value", f"₹{standalone:,.0f} cr")
    st.subheader("Football field: enterprise value range")
    ranges = [("DCF (WACC ±1%)", dcf(wacc + .01, tg),
               dcf(max(wacc - .01, tg + .005), tg))]
    if len(peers):
        ranges.append(("Comps (EV/EBITDA)", peers.ev_ebitda.min() * ebitda,
                       peers.ev_ebitda.max() * ebitda))
        ranges.append(("Comps (EV/Sales)", peers.ev_sales.min() * revenue,
                       peers.ev_sales.max() * revenue))
    if len(deals):
        ranges.append(("Precedents", deals.ev_ebitda.min() * ebitda,
                       deals.ev_ebitda.max() * ebitda))
    field = pd.DataFrame(ranges, columns=["Method", "Low", "High"])
    st.altair_chart(alt.Chart(field).mark_bar().encode(
        y=alt.Y("Method", title=None), x=alt.X("Low", title="₹ crore"), x2="High",
        tooltip=["Method", "Low", "High"]), width="stretch")

# ---------- 3. Synergies ----------
with tabs[2]:
    a, b, c = st.columns(3)
    cost_pct = a.number_input("Cost savings % of target revenue", value=2.0) / 100
    rev_pct = b.number_input("Extra revenue % of target revenue", value=4.0) / 100
    rev_margin = c.number_input("Margin on extra revenue %", value=15.0) / 100
    integration = a.number_input("Total integration cost", value=round(revenue * 0.04, 1),
                                 key=f"i{target}")
    phase = [0.4, 0.7, 1, 1, 1]
    cost_split = [0.6, 0.4, 0, 0, 0]
    syn = pd.DataFrame({
        "Year": range(1, 6),
        "EBITDA synergy": [p * s * (cost_pct + rev_pct * rev_margin)
                           for p, s in zip(phase, forecast.Revenue)],
        "Integration cost": [integration * x for x in cost_split],
    })
    syn["After tax"] = (syn["EBITDA synergy"] - syn["Integration cost"]) * (1 - tax)
    st.dataframe(syn.round(1), hide_index=True)
    pv_syn = sum(v / (1 + wacc) ** y for y, v in zip(syn.Year, syn["After tax"]))
    pv_syn += (syn["EBITDA synergy"].iloc[-1] * (1 - tax) * (1 + tg)
               / (wacc - tg) / (1 + wacc) ** 5)
    st.metric("Present value of synergies", f"₹{pv_syn:,.0f} cr")
    st.caption("Phased in 40%, 70%, then 100%. Extra capex and working capital are ignored.")

# ---------- 4. Merger model ----------
with tabs[3]:
    st.subheader("Buyer: Tata Consumer (FY26 consolidated; price 28 Dec 2026)")
    a, b, c, d = st.columns(4)
    price = a.number_input("Share price (₹)", min_value=1.0, value=1124.8)
    shares = b.number_input("Shares outstanding (crore)", min_value=0.1, value=98.97)
    profit = c.number_input("Net profit", min_value=1.0, value=1547.0)
    b_ebitda = d.number_input("EBITDA", min_value=1.0, value=2815.0)
    b_growth = a.number_input("Profit growth %", value=10.0) / 100
    cash = b.number_input("Cash available for the deal", min_value=0.0, value=2000.0)
    b_debt = c.number_input("Current net debt", value=-2978.0)
    max_pro_lev = d.number_input("Maximum combined net debt / EBITDA", value=2.5)

    st.subheader("Offer and financing")
    a, b, c, d = st.columns(4)
    premium = ask.slider("Offer premium over standalone value %", 0, 60, 20) / 100
    fees = b.number_input("Deal fees % of offer", value=2.0) / 100
    rate = c.number_input("Interest rate on debt %", value=9.5) / 100
    cash_yield = d.number_input("Return earned on cash %", value=6.5) / 100
    manual = st.toggle("Choose the funding mix myself")
    if manual:
        cash_pct = a.slider("Cash %", 0, 100, 30)
        debt_pct = b.slider("Debt %", 0, 100 - cash_pct, min(40, 100 - cash_pct))

    st.subheader("Purchase price allocation inputs")
    a, b, c, d = st.columns(4)
    book = a.number_input("Target book equity", value=round(revenue * 0.4, 1), key=f"bk{target}")
    ppe_up = b.number_input("PP&E write-up", value=round(revenue * 0.02, 1), key=f"pp{target}")
    intang = c.number_input("New intangible assets", value=round(revenue * 0.15, 1), key=f"in{target}")
    life = d.number_input("Write-off period (years)", min_value=1, value=10)
    b_rev = a.number_input("Buyer revenue", min_value=1.0, value=20290.0)
    amort = (ppe_up + intang) / life

    equity = standalone - net_debt
    if equity <= 0:
        st.error("Target's debt exceeds its value, so there is no equity to buy.")
        st.stop()

    def model(prem, mix, syn_scale=1.0):
        offer = equity * (1 + prem)
        uses = offer * (1 + fees)
        cash_used, debt, stock = (uses * x / 100 for x in mix)
        new_shares = stock * 1e7 / price / 1e7  # ₹ crore / ₹ per share = crore shares
        out = []
        for i in range(3):
            target_profit = (forecast.EBITDA[i] - forecast.Revenue[i] * da
                             - net_debt * rate - amort) * (1 - tax)
            synergy = (syn["EBITDA synergy"][i] * syn_scale - syn["Integration cost"][i]) * (1 - tax)
            financing = (debt * rate + cash_used * cash_yield) * (1 - tax)
            own = profit * (1 + b_growth) ** (i + 1)
            combined = own + target_profit + synergy - financing
            old_eps = own / shares
            new_eps = combined / (shares + new_shares)
            out.append({"Year": i + 1, "Buyer EPS": old_eps, "Combined EPS": new_eps,
                        "Accretion %": (new_eps / old_eps - 1) * 100})
        leverage = ((b_debt + net_debt + cash_used + debt)
                    / (b_ebitda + forecast.EBITDA[0]))
        return pd.DataFrame(out), leverage, cash_used, offer

    if not manual:
        options = []
        for cp in range(0, 101, 10):
            for dp in range(0, 101 - cp, 10):
                r, lev, used, _ = model(premium, (cp, dp, 100 - cp - dp))
                if used <= cash and lev <= max_pro_lev:
                    options.append((r["Accretion %"][1], cp, dp))
        _, cash_pct, debt_pct = max(options) if options else (0, 0, 0)
    stock_pct = 100 - cash_pct - debt_pct
    c.metric("Stock %", f"{stock_pct}%")
    mix = (cash_pct, debt_pct, stock_pct)
    result, leverage, cash_used, offer = model(premium, mix)
    a, b, c = st.columns(3)
    a.metric("Offer for equity", f"₹{offer:,.0f} cr")
    b.metric("Implied EV / EBITDA", f"{(offer + net_debt) / ebitda:.1f}x")
    c.metric("Combined net debt / EBITDA", f"{leverage:.2f}x")
    if cash_used > cash:
        st.warning("This mix needs more cash than the buyer has.")
    st.dataframe(result.round(2), hide_index=True)

    st.subheader("Cash, debt and stock compared")
    compare = []
    for name, m in [("All cash", (100, 0, 0)), ("All debt", (0, 100, 0)),
                    ("All stock", (0, 0, 100)), ("Your mix", mix)]:
        r, lev, used, _ = model(premium, m)
        compare.append({"Structure": name, "Year 1 %": r["Accretion %"][0],
                        "Year 2 %": r["Accretion %"][1], "Year 3 %": r["Accretion %"][2],
                        "Net debt / EBITDA": lev, "Enough cash": used <= cash})
    st.dataframe(pd.DataFrame(compare).round(2), hide_index=True)

# ---------- 5. Sensitivity ----------
with tabs[4]:
    st.subheader("Year 2 EPS accretion %: premium against synergies achieved")
    st.dataframe(pd.DataFrame(
        {f"{int(s * 100)}% synergies": [round(model(p / 100, mix, s)[0]["Accretion %"][1], 2)
                                        for p in (0, 10, 20, 30, 40)]
         for s in (0, 0.5, 1, 1.25)},
        index=[f"{p}% premium" for p in (0, 10, 20, 30, 40)]))
    st.subheader("DCF enterprise value: WACC against terminal growth")
    st.dataframe(pd.DataFrame(
        {f"g {100 * g:.1f}%": [round(dcf(w, g)) if w > g else None
                               for w in (wacc - .01, wacc, wacc + .01)]
         for g in (tg - .01, tg, tg + .01)},
        index=[f"WACC {100 * w:.1f}%" for w in (wacc - .01, wacc, wacc + .01)]))

# ---------- 6. Recommendation ----------
with tabs[5]:
    value_created = standalone + pv_syn - (offer + net_debt) - offer * fees
    checks = {
        "Passes the screen": target in set(passed.company),
        "Value plus synergies exceeds price and fees": value_created > 0,
        "EPS is not diluted in year 2": result["Accretion %"][1] >= 0,
        "Combined leverage is within the limit": leverage <= max_pro_lev,
        "Buyer has enough cash for this mix": cash_used <= cash,
    }
    verdict = "BUY" if all(checks.values()) else "PASS"
    (st.success if verdict == "BUY" else st.error)(f"{verdict}: {target}")
    for name, ok in checks.items():
        st.write(("✅ " if ok else "❌ ") + name)
    st.metric("Value created for the buyer", f"₹{value_created:,.0f} cr")
    memo = (f"{verdict}: {target}\nStandalone EV: {standalone:,.0f} cr\n"
            f"Offer for equity: {offer:,.0f} cr\nPV of synergies: {pv_syn:,.0f} cr\n"
            f"Value created: {value_created:,.0f} cr\n"
            f"Year 2 accretion: {result['Accretion %'][1]:.2f}%\nLeverage: {leverage:.2f}x\n")
    st.download_button("Download deal summary", memo, "deal_summary.txt")
    st.caption("A simplified model: it ignores debt repayment, three-statement forecasts "
               "and the combined balance sheet.")

# ---------- 7. Deal structure ----------
uses = offer * (1 + fees)
debt_raised, stock_value = uses * debt_pct / 100, uses * stock_pct / 100
new_shares = stock_value / price
with tabs[6]:
    a, b = st.columns(2)
    a.subheader("Sources")
    a.dataframe(pd.DataFrame(
        [["Buyer cash", cash_used], ["New debt", debt_raised], ["Buyer stock", stock_value],
         ["Target net debt assumed", net_debt],
         ["Total", uses + net_debt]], columns=["Source", "₹ crore"]).round(1), hide_index=True)
    b.subheader("Uses")
    b.dataframe(pd.DataFrame(
        [["Purchase of equity", offer], ["Fees", offer * fees],
         ["Target net debt", net_debt], ["Total", uses + net_debt]],
        columns=["Use", "₹ crore"]).round(1), hide_index=True)
    st.subheader("Goodwill")
    dtl = (ppe_up + intang) * tax
    goodwill = offer - book - ppe_up - intang + dtl
    st.dataframe(pd.DataFrame(
        [["Equity purchase price", offer], ["Less: book equity", -book],
         ["Less: PP&E write-up", -ppe_up], ["Less: intangible assets", -intang],
         ["Add: deferred tax liability", dtl], ["Goodwill", goodwill]],
        columns=["Item", "₹ crore"]).round(1), hide_index=True)
    if goodwill < 0:
        st.warning("Negative goodwill: check book equity and the write-ups.")

# ---------- 8. Contribution and value created ----------
with tabs[7]:
    own = shares / (shares + new_shares) * 100
    st.subheader("Contribution analysis")
    rows = [("Ownership after the deal", own)]
    target_np = (forecast.EBITDA[0] - forecast.Revenue[0] * da - net_debt * rate) * (1 - tax)
    for label, mine, theirs in [("Revenue", b_rev, revenue), ("EBITDA", b_ebitda, ebitda),
                                ("Net profit", profit, target_np)]:
        rows.append((label, mine / (mine + theirs) * 100))
    contrib = pd.DataFrame(rows, columns=["Measure", "Buyer %"])
    contrib["Target %"] = 100 - contrib["Buyer %"]
    st.dataframe(contrib.round(1), hide_index=True)
    st.subheader("Value created per buyer share")
    combined_equity = (price * shares + standalone + pv_syn - net_debt
                       - debt_raised - cash_used)
    implied = combined_equity / (shares + new_shares)
    a, b, c = st.columns(3)
    a.metric("Share price before", f"₹{price:,.1f}")
    b.metric("Implied price after", f"₹{implied:,.1f}")
    c.metric("Change per share", f"₹{implied - price:,.1f}")

# ---------- Case file viewer ----------
def show(cell, formulas):
    v = cell.value
    if v is None:
        return ""
    if formulas:
        return str(v)
    if hasattr(v, "strftime"):
        return v.strftime("%d %b %Y")
    if isinstance(v, (int, float)):
        fmt = cell.number_format
        if "%" in fmt:
            return f"{v:.1%}"
        if float(v).is_integer():
            return str(int(v)) if 1900 <= v <= 2100 else f"{v:,.0f}"
        return f"{v:,.2f}"
    return str(v)


def sheet_table(ws, formulas=False):
    grid = [[show(c, formulas) for c in row] for row in ws.iter_rows()]
    df = pd.DataFrame(grid, index=range(1, len(grid) + 1),
                      columns=[get_column_letter(i + 1) for i in range(ws.max_column)])
    return df.loc[(df != "").any(axis=1), (df != "").any(axis=0)]


with case_tab:
    st.subheader("Full case file workbook")
    case = st.file_uploader("Upload the case file (.xlsx)", type="xlsx")
    if case:
        formulas = st.toggle("Show formulas instead of values")
        book_file = load_workbook(case, data_only=not formulas)
        name = st.selectbox("Sheet", book_file.sheetnames)
        st.dataframe(sheet_table(book_file[name], formulas), height=600)
        st.caption("A read-only view. Changing inputs in the other tabs does not change "
                   "these figures, and Excel charts are not shown.")

# ---------- Deal desk: the answers ----------
walk_offer = (standalone + pv_syn - net_debt) / (1 + fees)
walk_premium = (walk_offer / equity - 1) * 100
pv_int = sum(c * (1 - tax) / (1 + wacc) ** y for y, c in zip(syn.Year, syn["Integration cost"]))
benefit = pv_syn + pv_int
needed = ((offer * (1 + fees) + net_debt - standalone + pv_int) / benefit * 100
          if benefit > 0 else None)
if needed is None:
    needed_text = "No synergies assumed"
elif needed <= 0:
    needed_text = "None needed"
else:
    needed_text = f"{needed:.0f}% of plan"
accretion = result["Accretion %"][1]
mix_text = f"{cash_pct}% cash, {debt_pct}% debt, {stock_pct}% stock"
failed = [name for name, ok in checks.items() if not ok]

with desk:
    (st.success if verdict == "BUY" else st.error)(
        f"{verdict} {target} at a {premium:.0%} premium (₹{offer:,.0f} crore for the equity)")
    if failed:
        st.write("Why not: " + "; ".join("fails '" + f + "'" for f in failed) + ".")
    a, b, c, d = st.columns(4)
    a.metric("Walk-away price", f"₹{walk_offer:,.0f} cr", f"{walk_premium:.0f}% premium",
             delta_color="off")
    b.metric("Synergies needed", needed_text)
    c.metric("Year 2 EPS effect", f"{accretion:+.2f}%")
    d.metric("Value created", f"₹{value_created:,.0f} cr")
    st.write(f"**Funding:** {mix_text}." + ("" if manual else
             " This gives the best year 2 EPS within the cash and debt limits (10% steps)."))

    st.subheader("Price against value (equity, ₹ crore)")
    bars = pd.DataFrame({"Item": ["Standalone", "With synergies", "Your offer + fees"],
                         "Value": [equity, equity + pv_syn, offer * (1 + fees)]})
    st.altair_chart(alt.Chart(bars).mark_bar().encode(
        x=alt.X("Value", title="₹ crore"), y=alt.Y("Item", sort=None, title=None),
        tooltip=["Item", "Value"]), width="stretch")

    top = max(bars.Value.max(), 1)
    html_bars = "".join(
        f"<p>{r.Item}: ₹{r.Value:,.0f} cr<br><span style='display:inline-block;height:14px;"
        f"background:#1f4e79;width:{max(r.Value, 0) / top * 100:.0f}%'></span></p>"
        for r in bars.itertuples())
    items = "".join(f"<li>{'Pass' if ok else 'Fail'}: {n}</li>" for n, ok in checks.items())
    page = (f"<meta charset='utf-8'><body style='font-family:Arial;max-width:700px;margin:auto'>"
            f"<h1>Tata Consumer and {target}: {verdict}</h1>"
            f"<p>Offer ₹{offer:,.0f} cr. Walk-away ₹{walk_offer:,.0f} cr. "
            f"Year 2 EPS {accretion:+.2f}%. Funding: {mix_text}.</p>{html_bars}<ul>{items}</ul>"
            f"<p>Illustrative model. Verify all inputs before use.</p></body>")
    st.download_button("Download one-page deal summary", page, "deal_summary.html")
    st.caption("Sample targets are made up unless you upload your own companies CSV. "
               "Check the buyer figures and assumptions in the Model tab.")
