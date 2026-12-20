import io
from datetime import datetime
from pathlib import Path

import altair as alt
import duckdb
import numpy as np
import pandas as pd
import streamlit as st

from analyze_retail import (
    SNAPSHOT_DATE,
    build_summary,
    compute_kpis,
    fmt_inr,
    normalize_sku_name,
    parse_mixed_date,
)

BASE_DIR = Path(__file__).resolve().parent
SALES_SAMPLE = BASE_DIR / "sales_raw.csv"
INVENTORY_SAMPLE = BASE_DIR / "inventory_stock.csv"

st.set_page_config(
    page_title="Retail sales cleanup dashboard",
    page_icon=":material/storefront:",
    layout="wide",
)


def read_uploaded(file):
    if file is None:
        return None
    name = file.name.lower()
    if name.endswith(".csv"):
        return pd.read_csv(file)
    if name.endswith(".xlsx"):
        return pd.read_excel(file)
    raise ValueError("Unsupported file type. Please upload a .csv or .xlsx file.")


@st.cache_data(show_spinner=False)
def load_local_samples():
    sales = pd.read_csv(SALES_SAMPLE, dtype={"invoice_id": str})
    inventory = pd.read_csv(INVENTORY_SAMPLE)
    return sales, inventory


def clean_sales_df(sales_df: pd.DataFrame):
    sales = sales_df.copy()
    if "invoice_id" not in sales.columns:
        raise ValueError("Sales file must contain an 'invoice_id' column.")
    sales["row_number"] = np.arange(1, len(sales) + 1)
    sales["invoice_id"] = sales["invoice_id"].astype(str).str.strip()
    sales["store"] = sales.get("store", "").astype(str).str.strip()
    sales["sku_id"] = sales.get("sku_id", "").astype(str).str.strip()
    sales["product_name_raw"] = sales.get("product_name", "")
    sales["product_name_clean"] = sales["product_name_raw"].apply(normalize_sku_name)
    sales["category"] = sales.get("category", "").astype(str).str.strip()
    sales["payment_mode"] = sales.get("payment_mode", "").astype(str).str.strip()

    sales_range = (datetime(2026, 5, 1), datetime(2026, 10, 31))
    sales["order_date"] = sales.get("date", "").apply(lambda v: parse_mixed_date(v, prefer_range=sales_range))
    sales["order_date_str"] = sales["order_date"].apply(lambda d: d.strftime("%Y-%m-%d") if pd.notna(d) else "")

    for col in ["qty", "unit_price_inr", "unit_cost_inr", "discount_inr", "gross_revenue_inr", "net_revenue_inr"]:
        if col in sales.columns:
            sales[col] = pd.to_numeric(sales[col], errors="coerce")
        else:
            sales[col] = np.nan

    sales["is_duplicate_invoice"] = sales.duplicated(subset=["invoice_id"], keep="first")
    sales["is_missing_cost"] = sales["unit_cost_inr"].isna()
    sales["is_missing_discount"] = sales["discount_inr"].isna()
    sales["is_missing_date"] = sales["order_date"].isna()

    def reason(row):
        reasons = []
        if row["is_duplicate_invoice"]:
            reasons.append("DUPLICATE_INVOICE_ID")
        if row["is_missing_cost"]:
            reasons.append("MISSING_UNIT_COST")
        if row["is_missing_date"]:
            reasons.append("MISSING_OR_INVALID_DATE")
        return "|".join(reasons)

    sales["quarantine_reason"] = sales.apply(reason, axis=1)
    sales["is_quarantined"] = sales["quarantine_reason"] != ""

    audit_cols = [
        "row_number", "invoice_id", "date", "order_date_str", "store", "sku_id",
        "product_name_raw", "product_name_clean", "qty", "unit_price_inr",
        "unit_cost_inr", "discount_inr", "gross_revenue_inr", "net_revenue_inr",
        "payment_mode", "quarantine_reason",
    ]
    for col in audit_cols:
        if col not in sales.columns:
            sales[col] = ""
    audit = sales[sales["is_quarantined"]][audit_cols].sort_values(["quarantine_reason", "invoice_id", "row_number"]).reset_index(drop=True)

    clean = sales[~sales["is_quarantined"]].copy()
    clean["discount_inr"] = clean["discount_inr"].fillna(0)
    clean["gross_revenue_inr"] = clean["unit_price_inr"] * clean["qty"]
    clean["net_revenue_inr"] = clean["gross_revenue_inr"] - clean["discount_inr"]
    clean["cost_inr"] = clean["unit_cost_inr"] * clean["qty"]
    clean["net_profit_inr"] = clean["net_revenue_inr"] - clean["cost_inr"]
    clean["net_profit_margin_pct"] = np.where(
        clean["net_revenue_inr"] != 0,
        (clean["net_profit_inr"] / clean["net_revenue_inr"]) * 100,
        0.0,
    )

    cleaned_export = clean[[
        "invoice_id", "order_date_str", "store", "sku_id", "product_name_clean",
        "category", "qty", "unit_price_inr", "unit_cost_inr", "discount_inr",
        "gross_revenue_inr", "net_revenue_inr", "cost_inr", "net_profit_inr",
        "net_profit_margin_pct", "payment_mode",
    ]].rename(columns={"order_date_str": "order_date", "product_name_clean": "product_name"})
    cleaned_export = cleaned_export.sort_values(["order_date", "store", "invoice_id"]).reset_index(drop=True)

    return sales, clean, audit, cleaned_export


def compute_aggregates(clean: pd.DataFrame):
    con = duckdb.connect(database=":memory:")
    con.register("clean_sales", clean)

    top_skus = con.execute("""
        SELECT
            sku_id,
            product_name_clean AS product_name,
            category,
            SUM(qty) AS units_sold,
            ROUND(SUM(gross_revenue_inr), 2) AS gross_revenue_inr,
            ROUND(SUM(discount_inr), 2) AS discount_inr,
            ROUND(SUM(cost_inr), 2) AS cost_inr,
            ROUND(SUM(net_revenue_inr), 2) AS net_revenue_inr,
            ROUND(SUM(net_profit_inr), 2) AS net_profit_inr,
            ROUND(SUM(net_profit_inr) / NULLIF(SUM(net_revenue_inr), 0) * 100, 2) AS margin_pct
        FROM clean_sales
        GROUP BY sku_id, product_name_clean, category
        ORDER BY net_profit_inr DESC
        LIMIT 10
    """).df()

    store_margin = con.execute("""
        SELECT
            store,
            COUNT(DISTINCT invoice_id) AS orders,
            SUM(qty) AS units_sold,
            ROUND(SUM(gross_revenue_inr), 2) AS gross_revenue_inr,
            ROUND(SUM(net_revenue_inr), 2) AS net_revenue_inr,
            ROUND(SUM(cost_inr), 2) AS cost_inr,
            ROUND(SUM(net_profit_inr), 2) AS net_profit_inr,
            ROUND(SUM(net_profit_inr) / NULLIF(SUM(net_revenue_inr), 0) * 100, 2) AS margin_pct
        FROM clean_sales
        GROUP BY store
        ORDER BY net_profit_inr DESC
    """).df()

    monthly = con.execute("""
        SELECT
            SUBSTR(order_date_str, 1, 7) AS month,
            ROUND(SUM(net_revenue_inr), 2) AS net_revenue_inr,
            ROUND(SUM(net_profit_inr), 2) AS net_profit_inr
        FROM clean_sales
        GROUP BY 1
        ORDER BY 1
    """).df()

    con.close()
    return top_skus, store_margin, monthly

def compute_dead_stock(inventory_df: pd.DataFrame, threshold_days: int):
    inv = inventory_df.copy()
    inv["sku_id"] = inv.get("sku_id", "").astype(str).str.strip()
    inv["store"] = inv.get("store", "").astype(str).str.strip()
    inv["product_name_clean"] = inv.get("product_name", "").apply(normalize_sku_name)
    inv["on_hand_units"] = pd.to_numeric(inv.get("on_hand_units", 0), errors="coerce").fillna(0).astype(int)
    inv["unit_cost_inr"] = pd.to_numeric(inv.get("unit_cost_inr", 0), errors="coerce").fillna(0)
    inv["unit_price_inr"] = pd.to_numeric(inv.get("unit_price_inr", 0), errors="coerce").fillna(0)

    inv_range = (datetime(2025, 1, 1), SNAPSHOT_DATE)
    inv["last_sale_dt"] = inv.get("last_sale_date", "").apply(lambda v: parse_mixed_date(v, prefer_range=inv_range))
    inv["days_since_last_sale_calc"] = inv["last_sale_dt"].apply(
        lambda d: (SNAPSHOT_DATE - d).days if pd.notna(d) else np.nan
    )

    inv = inv.sort_values(["store", "sku_id", "last_sale_dt"], ascending=[True, True, False])
    inv = inv.drop_duplicates(subset=["store", "sku_id"], keep="first")

    inv["tied_up_value_inr"] = inv["on_hand_units"] * inv["unit_cost_inr"]
    dead = inv[(inv["days_since_last_sale_calc"] > threshold_days) | (inv["days_since_last_sale_calc"].isna())].copy()

    def suggested_discount(row):
        days = row["days_since_last_sale_calc"]
        if pd.isna(days) or days > 120:
            return 25
        if days > 90:
            return 20
        if days > 60:
            return 15
        return 10

    def action(row):
        days = row["days_since_last_sale_calc"]
        if pd.isna(days):
            return "Never sold - bundle with fast movers / flash clearance"
        if days > 120:
            return "Aged dead stock - aggressive clearance + stop reorder"
        if days > 90:
            return "Clearance bundle + front-of-store placement"
        if days > 60:
            return "Limited-time discount + WhatsApp promo to repeat buyers"
        return "Markdown 10% and monitor weekly"

    dead["suggested_clearance_discount_pct"] = dead.apply(suggested_discount, axis=1)
    dead["recommended_action"] = dead.apply(action, axis=1)
    dead["days_since_last_sale_display"] = dead["days_since_last_sale_calc"].apply(
        lambda x: "Never sold" if pd.isna(x) else str(int(x))
    )
    dead["last_sale_date_display"] = dead["last_sale_dt"].apply(
        lambda d: d.strftime("%Y-%m-%d") if pd.notna(d) else "No sale recorded"
    )
    dead = dead.sort_values(["tied_up_value_inr", "days_since_last_sale_calc"], ascending=[False, False]).reset_index(drop=True)
    return dead


def to_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8")


def build_summary_for_ui(kpis, top_skus, store_margin, monthly, dead_stock, threshold_days):
    # Reuse the report builder but inject threshold note by building a small wrapper.
    # build_summary uses DEAD_STOCK_DAYS constant internally for text; we generate our own header line in UI report.
    summary = build_summary(kpis, top_skus, store_margin, monthly, dead_stock)
    summary = summary.replace(
        f"**Rule:** Flag inventory as dead stock when `days_since_last_sale > {45}` or no sale recorded.",
        f"**Rule:** Flag inventory as dead stock when `days_since_last_sale > {threshold_days}` or no sale recorded.",
    )
    return summary


# -----------------------------
# Sidebar
# -----------------------------
with st.sidebar:
    st.header("Data inputs")
    st.caption("Upload your exports, or use the built-in sample data for an instant demo.")

    sales_file = st.file_uploader("Sales export", type=["csv", "xlsx"], key="sales_upload")
    inventory_file = st.file_uploader("Inventory stock", type=["csv", "xlsx"], key="inventory_upload")

    load_sample = st.button("Load sample store data", icon=":material/database:", width="stretch")
    threshold_days = st.slider("Dead-stock threshold (days)", min_value=15, max_value=120, value=45, step=5)

    st.divider()
    st.caption("Tip: the dashboard auto-loads local sample files on first launch for demo use.")

# Determine data source
use_sample = False
if sales_file is None and inventory_file is None:
    use_sample = True
elif load_sample:
    use_sample = True

if use_sample:
    if SALES_SAMPLE.exists() and INVENTORY_SAMPLE.exists():
        sales_df, inventory_df = load_local_samples()
        data_source_label = "Sample store data (local demo files)"
    else:
        sales_df, inventory_df = None, None
        data_source_label = "No data loaded"
else:
    try:
        sales_df = read_uploaded(sales_file) if sales_file is not None else load_local_samples()[0]
        inventory_df = read_uploaded(inventory_file) if inventory_file is not None else load_local_samples()[1]
        data_source_label = "Uploaded files (with sample fallback for any missing file)"
    except Exception as e:
        st.error(f"Could not read uploaded files: {e}")
        st.stop()

# -----------------------------
# Header
# -----------------------------
st.title("Retail sales cleanup dashboard")
st.caption(
    "Cleans messy multi-store sales exports, quarantines bad rows, and surfaces profit and dead-stock actions."
)
st.markdown(f"**Data source:** {data_source_label}  ")
st.markdown(f"**Dead-stock rule:** last sale older than **{threshold_days} days** (or never sold)")

if sales_df is None or inventory_df is None:
    st.warning("No data available. Upload sales and inventory files, or place `sales_raw.csv` and `inventory_stock.csv` in this folder.")
    st.stop()

# -----------------------------
# Processing
# -----------------------------
try:
    sales_raw, clean, audit, cleaned_export = clean_sales_df(sales_df)
    kpis = compute_kpis(sales_raw, clean)
    top_skus, store_margin, monthly = compute_aggregates(clean)
    dead_stock = compute_dead_stock(inventory_df, threshold_days)
except Exception as e:
    st.error(f"Analysis failed: {e}")
    st.exception(e)
    st.stop()

total_tied_up = float(dead_stock["tied_up_value_inr"].sum()) if not dead_stock.empty else 0.0

# -----------------------------
# KPI row
# -----------------------------
with st.container(horizontal=True):
    st.metric("Deduplicated net revenue", fmt_inr(kpis["deduped_net_revenue"]), border=True)
    st.metric("Duplicate leakage caught", fmt_inr(kpis["duplicate_revenue_leakage"]), border=True)
    st.metric("Net profit margin", f"{kpis['net_profit_margin_pct']:.2f}%", border=True)
    st.metric("Tied-up dead stock", fmt_inr(total_tied_up), border=True)

# -----------------------------
# Charts
# -----------------------------
chart_left, chart_right = st.columns(2)

with chart_left:
    with st.container(border=True):
        st.subheader("Monthly net revenue vs. net profit trend")
        monthly_chart_df = monthly.melt(
            id_vars=["month"],
            value_vars=["net_revenue_inr", "net_profit_inr"],
            var_name="metric",
            value_name="amount_inr",
        )
        metric_labels = {
            "net_revenue_inr": "Net revenue",
            "net_profit_inr": "Net profit",
        }
        monthly_chart_df["metric"] = monthly_chart_df["metric"].map(metric_labels)
        trend_chart = (
            alt.Chart(monthly_chart_df)
            .mark_line(point=True)
            .encode(
                x=alt.X("month:N", title="Month"),
                y=alt.Y("amount_inr:Q", title="Amount (INR)"),
                color=alt.Color("metric:N", title="Metric"),
                tooltip=[
                    alt.Tooltip("month:N", title="Month"),
                    alt.Tooltip("metric:N", title="Metric"),
                    alt.Tooltip("amount_inr:Q", title="Amount (INR)", format=",.0f"),
                ],
            )
            .properties(height=340)
        )
        st.altair_chart(trend_chart, width="stretch", alt="Monthly net revenue and net profit trend")

with chart_right:
    with st.container(border=True):
        st.subheader("Store-by-store margin comparison")
        store_chart = (
            alt.Chart(store_margin)
            .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
            .encode(
                x=alt.X("store:N", title="Store", sort="-y"),
                y=alt.Y("margin_pct:Q", title="Net profit margin (%)"),
                color=alt.Color("store:N", legend=None),
                tooltip=[
                    alt.Tooltip("store:N", title="Store"),
                    alt.Tooltip("net_revenue_inr:Q", title="Net revenue (INR)", format=",.0f"),
                    alt.Tooltip("net_profit_inr:Q", title="Net profit (INR)", format=",.0f"),
                    alt.Tooltip("margin_pct:Q", title="Margin (%)", format=".2f"),
                ],
            )
            .properties(height=340)
        )
        st.altair_chart(store_chart, width="stretch", alt="Store-by-store net profit margin comparison")

# -----------------------------
# Tabs
# -----------------------------
tab_dead, tab_skus, tab_audit = st.tabs([
    "Dead-stock clearance action table",
    "Top SKUs and store breakdown",
    "Data quarantine audit log",
])

with tab_dead:
    st.markdown(
        f"**{len(dead_stock)}** dead-stock lines flagged (>{threshold_days} days since last sale or never sold). "
        f"**Tied-up value:** {fmt_inr(total_tied_up)}."
    )
    if dead_stock.empty:
        st.success("No dead stock found for the selected threshold.")
    else:
        display_dead = dead_stock[[
            "store", "sku_id", "product_name_clean", "on_hand_units", "unit_cost_inr",
            "tied_up_value_inr", "last_sale_date_display", "days_since_last_sale_display",
            "suggested_clearance_discount_pct", "recommended_action",
        ]].rename(columns={
            "product_name_clean": "product",
            "on_hand_units": "on_hand_units",
            "unit_cost_inr": "unit_cost_inr",
            "tied_up_value_inr": "tied_up_value_inr",
            "last_sale_date_display": "last_sale_date",
            "days_since_last_sale_display": "days_since_last_sale",
            "suggested_clearance_discount_pct": "suggested_discount_pct",
            "recommended_action": "recommended_action",
        })
        st.dataframe(
            display_dead,
            width="stretch",
            hide_index=True,
            alt="Dead-stock clearance action table",
            column_config={
                "unit_cost_inr": st.column_config.NumberColumn("Unit cost (INR)", format="₹%d"),
                "tied_up_value_inr": st.column_config.NumberColumn("Tied-up value (INR)", format="₹%d"),
                "suggested_discount_pct": st.column_config.NumberColumn("Suggested discount (%)", format="%d%%"),
                "on_hand_units": st.column_config.NumberColumn("On-hand units", format="%d"),
            },
        )

with tab_skus:
    st.subheader("Top 10 SKUs by net profit")
    st.dataframe(
        top_skus,
        width="stretch",
        hide_index=True,
        alt="Top 10 SKUs by net profit",
        column_config={
            "gross_revenue_inr": st.column_config.NumberColumn("Gross revenue (INR)", format="₹%.0f"),
            "discount_inr": st.column_config.NumberColumn("Discount (INR)", format="₹%.0f"),
            "cost_inr": st.column_config.NumberColumn("Cost (INR)", format="₹%.0f"),
            "net_revenue_inr": st.column_config.NumberColumn("Net revenue (INR)", format="₹%.0f"),
            "net_profit_inr": st.column_config.NumberColumn("Net profit (INR)", format="₹%.0f"),
            "margin_pct": st.column_config.NumberColumn("Margin (%)", format="%.2f%%"),
            "units_sold": st.column_config.NumberColumn("Units sold", format="%d"),
        },
    )

    st.subheader("Store-by-store breakdown")
    st.dataframe(
        store_margin,
        width="stretch",
        hide_index=True,
        alt="Store-by-store margin breakdown",
        column_config={
            "gross_revenue_inr": st.column_config.NumberColumn("Gross revenue (INR)", format="₹%.0f"),
            "net_revenue_inr": st.column_config.NumberColumn("Net revenue (INR)", format="₹%.0f"),
            "cost_inr": st.column_config.NumberColumn("Cost (INR)", format="₹%.0f"),
            "net_profit_inr": st.column_config.NumberColumn("Net profit (INR)", format="₹%.0f"),
            "margin_pct": st.column_config.NumberColumn("Margin (%)", format="%.2f%%"),
            "units_sold": st.column_config.NumberColumn("Units sold", format="%d"),
            "orders": st.column_config.NumberColumn("Orders", format="%d"),
        },
    )

with tab_audit:
    st.markdown(
        f"**{len(audit)}** rows quarantined from **{len(sales_raw)}** raw rows "
        f"({kpis['duplicate_rows']} duplicate invoice rows; missing-cost/invalid-date rows also quarantined)."
    )
    st.dataframe(
        audit,
        width="stretch",
        hide_index=True,
        alt="Data quarantine audit log",
    )

# -----------------------------
# Downloads
# -----------------------------
summary_md = build_summary_for_ui(kpis, top_skus, store_margin, monthly, dead_stock, threshold_days)

st.divider()
st.subheader("Export outputs")
dl1, dl2, dl3 = st.columns(3)
with dl1:
    st.download_button(
        "Download cleaned_sales.csv",
        data=to_csv_bytes(cleaned_export),
        file_name="cleaned_sales.csv",
        mime="text/csv",
        icon=":material/download:",
        width="stretch",
    )
with dl2:
    st.download_button(
        "Download duplicate_audit_log.csv",
        data=to_csv_bytes(audit),
        file_name="duplicate_audit_log.csv",
        mime="text/csv",
        icon=":material/download:",
        width="stretch",
    )
with dl3:
    st.download_button(
        "Download EXECUTIVE_SUMMARY.md",
        data=summary_md.encode("utf-8"),
        file_name="EXECUTIVE_SUMMARY.md",
        mime="text/markdown",
        icon=":material/download:",
        width="stretch",
    )

st.caption("Built with Streamlit, pandas, and duckdb. Cleaning logic reuses `analyze_retail.py`.")
