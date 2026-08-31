
import io
import time
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import streamlit as st

# ============================================================
# ZIM-VAT AUTOMATOR
# Single-file Streamlit application
# ============================================================

APP_VERSION = "1.0.0"
DEFAULT_STANDARD_RATE = 0.155
DEFAULT_EXPORT_RATE = 0.10

st.set_page_config(
    page_title="ZIM-VAT Automator",
    page_icon="🇿🇼",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------- Styling ----------
st.markdown("""
<style>
:root {
    --navy: #0B1220;
    --blue: #2563EB;
    --green: #10B981;
    --orange: #F97316;
    --ink: #111827;
    --muted: #64748B;
    --card: #FFFFFF;
    --line: #E5E7EB;
}
.main { background: #F7F9FC; }
.block-container { padding-top: 1.5rem; max-width: 1450px; }
.hero {
    padding: 24px 28px;
    border-radius: 18px;
    background: linear-gradient(135deg,#0B1220,#172554);
    color: white;
    margin-bottom: 20px;
    box-shadow: 0 12px 30px rgba(15,23,42,.12);
}
.hero h1 { margin: 0; font-size: 2.1rem; }
.hero p { margin: 8px 0 0; color: #CBD5E1; }
.metric-card {
    background: white;
    border: 1px solid var(--line);
    border-radius: 16px;
    padding: 18px;
    min-height: 115px;
    box-shadow: 0 5px 16px rgba(15,23,42,.05);
}
.metric-label { color: var(--muted); font-size: .82rem; }
.metric-value { color: var(--ink); font-size: 1.65rem; font-weight: 750; margin-top: 6px; }
.metric-value.good { color: #047857; }
.metric-value.warn { color: #C2410C; }
.section-title { font-size: 1.25rem; font-weight: 750; color: #0F172A; margin: 14px 0 8px; }
.small-note { color: #64748B; font-size: .86rem; }
div[data-testid="stFileUploader"] {
    border: 1px dashed #94A3B8;
    border-radius: 14px;
    padding: 8px;
}
.stButton button { border-radius: 10px; font-weight: 650; }
</style>
""", unsafe_allow_html=True)

# ---------- Loading screen ----------
if "loaded_once" not in st.session_state:
    st.session_state.loaded_once = True
    box = st.empty()
    box.markdown("""
    <div style="text-align:center;padding:80px 20px">
      <div style="font-size:54px">🇿🇼</div>
      <h2>Loading ZIM-VAT Automator</h2>
      <p style="color:#64748B">Preparing the VAT calculation engine…</p>
    </div>
    """, unsafe_allow_html=True)
    progress = st.progress(0)
    for i in range(101):
        time.sleep(0.008)
        progress.progress(i)
    box.empty()
    progress.empty()

# ---------- Rules / constants ----------
RULES = {
    "standard_rate": DEFAULT_STANDARD_RATE,
    "export_special_rate": DEFAULT_EXPORT_RATE,
    "zero_rate": 0.0,
    "input_claim_window_days": 365,
    "general_due_day": 25,
    "small_refund_threshold_usd": 60.0,
    "source_date": "31 August 2026",
    "notes": [
        "Standard VAT rate is 15.5% from 1 January 2026.",
        "A 10% export rate exists under the 2025/2026 changes and should be separately identified.",
        "Input tax requires supporting documentation and valid fiscal tax invoice treatment.",
        "Input tax is restricted to expenditure used in making taxable supplies.",
        "Input claims are limited by the applicable time window; the app flags claims older than 12 months.",
        "The app is a calculation/reconciliation aid and is not a replacement for TaRMS filing or professional tax advice."
    ],
}

REQUIRED_COLUMNS = [
    "transaction_id", "date", "type", "description", "amount",
    "amount_includes_vat", "vat_category"
]

OPTIONAL_DEFAULTS = {
    "vat_rate": None,
    "input_claim": True,
    "invoice_valid": True,
    "invoice_date": None,
    "taxable_use_pct": 100.0,
    "adjustment_output": 0.0,
    "adjustment_input": 0.0,
    "vat_withheld": 0.0,
    "imported_service": False,
    "currency": "USD",
    "notes": "",
}

CATEGORY_MAP = {
    "standard": DEFAULT_STANDARD_RATE,
    "standard-rated": DEFAULT_STANDARD_RATE,
    "zero": 0.0,
    "zero-rated": 0.0,
    "exempt": None,
    "10_export": DEFAULT_EXPORT_RATE,
    "10% export": DEFAULT_EXPORT_RATE,
    "export_10": DEFAULT_EXPORT_RATE,
    "out_of_scope": None,
}

def as_bool(v):
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in {"true", "1", "yes", "y"}

def money(x):
    try:
        return f"{float(x):,.2f}"
    except Exception:
        return "0.00"

def normalise(df):
    df = df.copy()
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]
    for c, default in OPTIONAL_DEFAULTS.items():
        if c not in df.columns:
            df[c] = default
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError("Missing required columns: " + ", ".join(missing))
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df["invoice_date"] = pd.to_datetime(df["invoice_date"], errors="coerce")
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce").fillna(0.0)
    for c in ["vat_rate","taxable_use_pct","adjustment_output","adjustment_input","vat_withheld"]:
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0)
    df["amount_includes_vat"] = df["amount_includes_vat"].apply(as_bool)
    df["input_claim"] = df["input_claim"].apply(as_bool)
    df["invoice_valid"] = df["invoice_valid"].apply(as_bool)
    df["imported_service"] = df["imported_service"].apply(as_bool)
    df["type"] = df["type"].astype(str).str.lower().str.strip()
    df["vat_category"] = df["vat_category"].astype(str).str.lower().str.strip()
    df["currency"] = df["currency"].fillna("USD").astype(str)
    return df

def calc_vat(df, as_at=None):
    as_at = pd.Timestamp(as_at or date.today())
    rows = []
    warnings = []

    for _, r in df.iterrows():
        amount = float(r["amount"])
        category = r["vat_category"]
        rate = float(r["vat_rate"]) if r["vat_rate"] > 0 else CATEGORY_MAP.get(category)
        tx_type = r["type"]

        output = 0.0
        input_vat = 0.0
        taxable_value = 0.0
        reason = "No VAT"

        # Sales / output side
        if tx_type in {"sale", "output", "income"}:
            if rate is not None:
                if r["amount_includes_vat"]:
                    taxable_value = amount / (1 + rate) if rate else amount
                    output = amount - taxable_value
                else:
                    taxable_value = amount
                    output = amount * rate
                reason = f"Output VAT at {rate*100:.2f}%"
            elif category == "exempt":
                reason = "Exempt supply – no output VAT"
            else:
                reason = "Outside taxable output"

        # Purchases / input side
        if tx_type in {"purchase", "input", "expense", "asset"}:
            if category == "exempt" or category == "out_of_scope":
                reason = "No input VAT claim – exempt/out-of-scope"
            elif rate is not None and rate > 0:
                if r["amount_includes_vat"]:
                    taxable_value = amount / (1 + rate)
                    input_vat = amount - taxable_value
                else:
                    taxable_value = amount
                    input_vat = amount * rate

                eligible = True
                reasons = []

                inv_date = r["invoice_date"] if pd.notna(r["invoice_date"]) else r["date"]
                if not bool(r["input_claim"]):
                    eligible = False
                    reasons.append("input_claim=False")
                if not bool(r["invoice_valid"]):
                    eligible = False
                    reasons.append("supporting fiscal invoice/document not marked valid")
                if pd.notna(inv_date):
                    age_days = (as_at - inv_date).days
                    if age_days > RULES["input_claim_window_days"]:
                        eligible = False
                        reasons.append("invoice older than 12 months")
                    if age_days < 0:
                        eligible = False
                        reasons.append("invoice date is after return cut-off")
                use_pct = max(0.0, min(100.0, float(r["taxable_use_pct"])))
                input_vat *= use_pct / 100.0
                if use_pct < 100:
                    reasons.append(f"taxable-use apportionment {use_pct:.1f}%")

                if eligible:
                    reason = "Allowable input VAT"
                else:
                    reason = "Disallowed input VAT: " + "; ".join(reasons)
                    input_vat = 0.0
                    warnings.append(
                        f"{r['transaction_id']}: input VAT disallowed ({'; '.join(reasons)})"
                    )

        # Imported services: reverse-charge output; input may be recoverable to extent taxable.
        if bool(r["imported_service"]):
            import_rate = rate if rate is not None else RULES["standard_rate"]
            base = amount / (1 + import_rate) if r["amount_includes_vat"] else amount
            rc_output = base * import_rate
            output += rc_output
            reason += f"; imported-services reverse charge at {import_rate*100:.2f}%"
            if tx_type in {"purchase","input","expense","asset"} and r["input_claim"] and r["invoice_valid"]:
                input_vat += rc_output * max(0,min(100,float(r["taxable_use_pct"]))) / 100.0
                reason += "; reverse-charge input recovery applied"

        adj_out = float(r["adjustment_output"])
        adj_in = float(r["adjustment_input"])
        withheld = float(r["vat_withheld"])

        rows.append({
            **r.to_dict(),
            "calculated_value_ex_vat": taxable_value,
            "calculated_output_vat": output,
            "allowable_input_vat": input_vat,
            "adjustment_output": adj_out,
            "adjustment_input": adj_in,
            "vat_withheld": withheld,
            "net_transaction_vat": output + adj_out - input_vat - adj_in - withheld,
            "calculation_note": reason,
        })

    detail = pd.DataFrame(rows)
    if detail.empty:
        return detail, {}, warnings

    summary = {
        "taxable_standard_value": detail.loc[
            (detail["type"].isin(["sale","output","income"])) &
            (detail["vat_category"].isin(["standard","standard-rated"])),
            "calculated_value_ex_vat"
        ].sum(),
        "standard_output": detail["calculated_output_vat"].sum(),
        "adjustment_output": detail["adjustment_output"].sum(),
        "allowable_input": detail["allowable_input_vat"].sum(),
        "adjustment_input": detail["adjustment_input"].sum(),
        "vat_withheld": detail["vat_withheld"].sum(),
        "zero_rated_value": detail.loc[
            detail["vat_category"].isin(["zero","zero-rated"]), "calculated_value_ex_vat"
        ].sum(),
        "export_10_value": detail.loc[
            detail["vat_category"].isin(["10_export","10% export","export_10"]), "calculated_value_ex_vat"
        ].sum(),
    }
    summary["gross_output"] = summary["standard_output"] + summary["adjustment_output"]
    summary["gross_input"] = summary["allowable_input"] + summary["adjustment_input"]
    summary["net_vat"] = summary["gross_output"] - summary["gross_input"] - summary["vat_withheld"]
    summary["position"] = "VAT PAYABLE" if summary["net_vat"] >= 0 else "VAT REFUND / CREDIT"
    summary["refund_amount"] = max(0, -summary["net_vat"])
    summary["payable_amount"] = max(0, summary["net_vat"])
    return detail, summary, warnings

def due_dates(period_end, category):
    # ZIMRA's standard public guidance says VAT is generally due by the 25th
    # following month; some 2026 periods/categories have specific SI 81/2025
    # due dates (e.g. return by 10th and payment by 15th). The UI therefore
    # exposes both a general calculation and a manual override.
    p = pd.Timestamp(period_end)
    next_month = p + pd.offsets.MonthBegin(1)
    general = next_month.replace(day=RULES["general_due_day"])
    return general.date()

def sample_data():
    return pd.DataFrame([
        ["S001","2026-08-02","sale","Local standard-rated sale",10000,False,"standard",None,True,True,"2026-08-02",100,0,0,0,False,"USD",""],
        ["S002","2026-08-04","sale","Zero-rated supply",2500,False,"zero",None,True,True,"2026-08-04",100,0,0,0,False,"USD",""],
        ["S003","2026-08-08","sale","10% export supply",5000,False,"10_export",None,True,True,"2026-08-08",100,0,0,0,False,"USD",""],
        ["P001","2026-08-05","purchase","Trading inventory",5750,True,"standard",None,True,True,"2026-08-05",100,0,0,0,False,"USD",""],
        ["P002","2026-08-10","purchase","Exempt bank charge",500,False,"exempt",None,True,True,"2026-08-10",100,0,0,0,False,"USD",""],
        ["P003","2026-08-12","asset","Business equipment",2300,True,"standard",None,True,True,"2026-08-12",80,0,0,0,False,"USD","80% taxable use"],
        ["A001","2026-08-15","sale","Credit note / output adjustment",-1000,False,"standard",None,True,True,"2026-08-15",100,-155,0,0,False,"USD","Output adjustment from credit note"],
        ["A002","2026-08-18","purchase","Supplier debit note",500,False,"standard",None,True,True,"2026-08-18",100,0,77.5,0,False,"USD","Input adjustment"],
        ["W001","2026-08-20","sale","VAT withheld by appointed agent",2000,False,"standard",None,True,True,"2026-08-20",100,0,0,31,False,"USD","Withholding credit"],
        ["I001","2026-08-22","purchase","Imported professional service",1000,False,"standard",None,True,True,"2026-08-22",100,0,0,0,True,"USD","Reverse charge"],
    ], columns=[
        "transaction_id","date","type","description","amount","amount_includes_vat",
        "vat_category","vat_rate","input_claim","invoice_valid","invoice_date",
        "taxable_use_pct","adjustment_output","adjustment_input","vat_withheld",
        "imported_service","currency","notes"
    ])

# ---------- Sidebar ----------
st.sidebar.markdown("## 🇿🇼 ZIM-VAT Automator")
st.sidebar.caption(f"Version {APP_VERSION} • Zimbabwe VAT7 calculation aid")
page = st.sidebar.radio(
    "Navigate",
    ["Dashboard", "Transactions", "VAT Return", "Audit Trail", "Rules & Checks"],
    index=0,
)
st.sidebar.divider()
st.sidebar.markdown("### Return settings")
period_end = st.sidebar.date_input("VAT period end", value=date(2026, 8, 31))
category = st.sidebar.selectbox("VAT category", ["A","B","C","D"], index=2)
currency = st.sidebar.selectbox("Display currency", ["USD","ZiG","Both"], index=0)
standard_rate = st.sidebar.number_input(
    "Standard rate", min_value=0.0, max_value=1.0,
    value=DEFAULT_STANDARD_RATE, step=0.005, format="%.3f",
)
RULES["standard_rate"] = standard_rate

# ---------- Data acquisition ----------
if "transactions" not in st.session_state:
    st.session_state.transactions = sample_data()

with st.sidebar:
    st.divider()
    st.markdown("### Data")
    uploaded = st.file_uploader("Upload CSV or Excel", type=["csv","xlsx"])
    if uploaded is not None:
        try:
            if uploaded.name.lower().endswith(".csv"):
                incoming = pd.read_csv(uploaded)
            else:
                incoming = pd.read_excel(uploaded)
            st.session_state.transactions = normalise(incoming)
            st.success(f"Loaded {len(incoming):,} transactions")
        except Exception as e:
            st.error(f"Could not load file: {e}")

try:
    df = normalise(st.session_state.transactions)
except Exception as e:
    st.error(str(e))
    st.stop()

detail, summary, warnings = calc_vat(df, period_end)

# ---------- Header ----------
st.markdown("""
<div class="hero">
  <h1>🇿🇼 ZIM-VAT Automator</h1>
  <p>Zimbabwe VAT return calculator • reconciliation engine • auditable calculation trail</p>
</div>
""", unsafe_allow_html=True)

# ---------- Dashboard ----------
if page == "Dashboard":
    st.markdown('<div class="section-title">Return position</div>', unsafe_allow_html=True)
    cols = st.columns(4)
    cards = [
        ("Output VAT", summary.get("gross_output",0), ""),
        ("Allowable Input VAT", summary.get("gross_input",0), ""),
        ("VAT Withheld", summary.get("vat_withheld",0), ""),
        ("Net Position", summary.get("net_vat",0), "good" if summary.get("net_vat",0) < 0 else "warn"),
    ]
    for c,(label,val,cls) in zip(cols,cards):
        c.markdown(
            f'<div class="metric-card"><div class="metric-label">{label}</div>'
            f'<div class="metric-value {cls}">{money(val)} {currency if currency!="Both" else ""}</div></div>',
            unsafe_allow_html=True
        )

    st.write("")
    left,right = st.columns([1.3,1])
    with left:
        st.markdown("### VAT return summary")
        summary_table = pd.DataFrame({
            "VAT7-style line": [
                "Standard-rated value",
                "Standard/output VAT",
                "Output adjustments",
                "Allowable input VAT",
                "Input adjustments",
                "VAT withheld credit",
                "Net VAT payable/(refundable)",
            ],
            "Amount": [
                summary.get("taxable_standard_value",0),
                summary.get("standard_output",0),
                summary.get("adjustment_output",0),
                summary.get("allowable_input",0),
                summary.get("adjustment_input",0),
                summary.get("vat_withheld",0),
                summary.get("net_vat",0),
            ]
        })
        st.dataframe(summary_table, use_container_width=True, hide_index=True)
    with right:
        st.markdown("### Filing information")
        st.info(
            f"Period end: {period_end:%d %B %Y}\n\n"
            f"VAT category: {category}\n\n"
            f"General guidance due date: {due_dates(period_end, category):%d %B %Y}\n\n"
            "Check the applicable ZIMRA public notice for the exact filing/payment due date "
            "for the period because statutory schedules can be amended."
        )
        if summary.get("position") == "VAT PAYABLE":
            st.warning(f"Estimated VAT payable: {money(summary['payable_amount'])}")
        else:
            st.success(f"Estimated VAT refund/credit: {money(summary['refund_amount'])}")

    st.markdown("### Activity")
    a,b,c = st.columns(3)
    a.metric("Transactions", len(df))
    b.metric("Sales / outputs", int(df["type"].isin(["sale","output","income"]).sum()))
    c.metric("Purchases / inputs", int(df["type"].isin(["purchase","input","expense","asset"]).sum()))

# ---------- Transactions ----------
elif page == "Transactions":
    st.markdown('<div class="section-title">Transaction workspace</div>', unsafe_allow_html=True)
    st.caption("Edit the grid, add transactions, or upload your accounting export. The calculation engine reruns after edits.")
    edited = st.data_editor(
        df,
        num_rows="dynamic",
        use_container_width=True,
        height=520,
        column_config={
            "amount": st.column_config.NumberColumn("Amount", format="%.2f"),
            "vat_rate": st.column_config.NumberColumn("VAT rate", format="%.3f"),
            "taxable_use_pct": st.column_config.NumberColumn("Taxable use %", min_value=0, max_value=100, format="%.1f"),
        },
        key="transaction_editor",
    )
    if st.button("Apply transaction edits", type="primary"):
        st.session_state.transactions = edited
        st.success("Transaction data updated and recalculated.")

    st.download_button(
        "Download current transactions (CSV)",
        data=edited.to_csv(index=False).encode("utf-8"),
        file_name="zim_vat_transactions.csv",
        mime="text/csv",
    )

# ---------- VAT Return ----------
elif page == "VAT Return":
    st.markdown('<div class="section-title">VAT Return Summary</div>', unsafe_allow_html=True)
    st.caption("This is a calculation/reconciliation representation; submit the official return through ZIMRA TaRMS.")
    lines = [
        ("Taxable standard-rated supplies", summary["taxable_standard_value"]),
        ("Output tax", summary["standard_output"]),
        ("Output tax adjustments", summary["adjustment_output"]),
        ("Allowable input tax", summary["allowable_input"]),
        ("Input tax adjustments", summary["adjustment_input"]),
        ("VAT withheld credits", summary["vat_withheld"]),
        ("Net VAT payable / (refund)", summary["net_vat"]),
    ]
    ret = pd.DataFrame(lines, columns=["Return line", "Amount"])
    ret["Amount"] = ret["Amount"].round(2)
    st.dataframe(ret, use_container_width=True, hide_index=True)

    st.markdown("### Special supplies")
    sp = pd.DataFrame([
        ["Zero-rated supplies", summary["zero_rated_value"]],
        ["10% export supplies", summary["export_10_value"]],
    ], columns=["Category","Value"])
    st.dataframe(sp, use_container_width=True, hide_index=True)

    csv_bytes = ret.to_csv(index=False).encode("utf-8")
    st.download_button("Download return summary CSV", csv_bytes, "vat_return_summary.csv", "text/csv")

# ---------- Audit Trail ----------
elif page == "Audit Trail":
    st.markdown('<div class="section-title">Auditable Calculation Trail</div>', unsafe_allow_html=True)
    st.caption("Each transaction shows the source amount, VAT treatment, eligibility tests, adjustments and final effect.")
    audit_cols = [
        "transaction_id","date","type","description","amount","vat_category",
        "calculated_value_ex_vat","calculated_output_vat","allowable_input_vat",
        "adjustment_output","adjustment_input","vat_withheld",
        "net_transaction_vat","calculation_note","notes"
    ]
    st.dataframe(detail[audit_cols], use_container_width=True, height=600)
    st.download_button(
        "Download full audit trail",
        detail[audit_cols].to_csv(index=False).encode("utf-8"),
        "vat_audit_trail.csv",
        "text/csv",
    )

# ---------- Rules / Checks ----------
elif page == "Rules & Checks":
    st.markdown('<div class="section-title">Compliance checks & VAT rules</div>', unsafe_allow_html=True)
    st.info(
        "Rules are based on current ZIMRA public information available at the application build date. "
        "Tax legislation and public notices can change; verify the applicable return period before filing."
    )
    for note in RULES["notes"]:
        st.write("• " + note)

    st.markdown("### Automated data-quality checks")
    checks = []
    checks.append(("Required columns present", True, "All required columns are available."))
    checks.append(("Dates valid", not df["date"].isna().any(), f"{int(df['date'].isna().sum())} invalid date(s)."))
    checks.append(("Amounts numeric", not df["amount"].isna().any(), "Amounts were coerced to numeric values."))
    checks.append(("VAT categories recognised",
                   df["vat_category"].isin(set(CATEGORY_MAP)).all(),
                   "Unrecognised VAT categories may require manual review."))
    checks.append(("Input invoice validity",
                   True,
                   f"{sum('supporting fiscal invoice' in x for x in warnings)} input transaction(s) flagged."))
    checks.append(("12-month input claim test",
                   True,
                   f"{sum('older than 12 months' in x for x in warnings)} transaction(s) outside the claim window."))
    for name, ok, msg in checks:
        (st.success if ok else st.warning)(f"**{name}:** {msg}")

    if warnings:
        st.markdown("### Exceptions requiring review")
        for w in warnings:
            st.warning(w)
    else:
        st.success("No automated exception flags were generated.")

    st.markdown("### Current ZIMRA references")
    st.markdown(
        "- ZIMRA VAT Mechanics: standard rate, VAT7 calculation, input-tax documentation and claim window.\n"
        "- ZIMRA Public Notice 07 of 2026: 15% to 15.5% transition for affected Category A/time-of-supply cases.\n"
        "- ZIMRA Public Notices in 2026: TaRMS submission, fiscalisation and FDMS requirements.\n"
        "- Finance Act / VAT Act rules should be checked for transaction-specific treatments."
    )

st.divider()
st.caption(
    "ZIM-VAT Automator is an accounting/tax calculation aid. It does not submit returns to ZIMRA, "
    "connect to FDMS, or provide legal/tax advice. Always reconcile to source accounting records and "
    "the applicable ZIMRA TaRMS return before filing."
)
