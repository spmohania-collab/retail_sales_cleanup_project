import pandas as pd
import numpy as np
import duckdb
from pathlib import Path
from datetime import datetime
import re

BASE_DIR = Path(__file__).resolve().parent
SALES_PATH = BASE_DIR / "sales_raw.csv"
INVENTORY_PATH = BASE_DIR / "inventory_stock.csv"
CLEANED_SALES_PATH = BASE_DIR / "cleaned_sales.csv"
AUDIT_LOG_PATH = BASE_DIR / "duplicate_audit_log.csv"
SUMMARY_PATH = BASE_DIR / "EXECUTIVE_SUMMARY.md"

SNAPSHOT_DATE = datetime(2026, 11, 15)
DEAD_STOCK_DAYS = 45


def normalize_sku_name(name: str) -> str:
    """Normalize messy SKU names to a canonical, human-readable label."""
    if pd.isna(name):
        return "UNKNOWN PRODUCT"
    # trim, lower, replace non-alphanumeric with space, collapse whitespace
    s = str(name).strip().lower()
    s = s.replace("&", " and ")
    s = re.sub(r"[^a-z0-9]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    # title-case but keep common tokens nice
    tokens = s.split()
    upper_tokens = {"usb", "c", "mah", "gb", "w", "s24"}
    fixed = []
    for t in tokens:
        if t in upper_tokens:
            fixed.append(t.upper() if t != "c" else "C")
        elif t == "iphone":
            fixed.append("iPhone")
        elif re.fullmatch(r"\d+w", t):
            fixed.append(t.upper())
        elif re.fullmatch(r"\d+mah", t):
            fixed.append(t.upper())
        elif re.fullmatch(r"\d+gb", t):
            fixed.append(t.upper())
        elif re.fullmatch(r"\d+m", t):
            fixed.append(t.lower())
        elif t == "inch":
            fixed.append("Inch")
        else:
            fixed.append(t.capitalize())
    # Special-case a few for clean display
    name_map = {
        "Iphone 15 Cover": "iPhone 15 Cover",
        "Usb C Cable 1M": "USB-C Cable 1m",
        "Usb C Cable 2M": "USB-C Cable 2m",
        "20W Fast Charger": "20W Fast Charger",
        "65W Laptop Charger": "65W Laptop Charger",
        "Power Bank 10000MAH": "Power Bank 10000mAh",
        "Power Bank 20000MAH": "Power Bank 20000mAh",
        "Memory Card 64GB": "Memory Card 64GB",
        "Laptop Sleeve 15 Inch": "Laptop Sleeve 15 Inch",
        "Car Charger Dual Port": "Car Charger Dual Port",
        "Tempered Glass Guard": "Tempered Glass Guard",
        "Wireless Earbuds Pro": "Wireless Earbuds Pro",
        "Bluetooth Neckband": "Bluetooth Neckband",
        "Smartwatch Lite": "Smartwatch Lite",
        "Screen Cleaning Kit": "Screen Cleaning Kit",
        "Wireless Mouse": "Wireless Mouse",
        "Keyboard Combo": "Keyboard Combo",
        "Samsung S24 Cover": "Samsung S24 Cover",
    }
    out = " ".join(fixed)
    return name_map.get(out, out)


def parse_mixed_date(value, prefer_range=None):
    """Parse mixed date formats: DD-MM-YYYY, YYYY/MM/DD, MM-DD-YYYY.
    If prefer_range (start, end) is provided, prefer a parsed date within that range.
    """
    if pd.isna(value) or str(value).strip() == "":
        return pd.NaT
    s = str(value).strip()
    formats = ["%d-%m-%Y", "%Y/%m/%d", "%m-%d-%Y", "%Y-%m-%d", "%d/%m/%Y"]
    candidates = []
    for fmt in formats:
        try:
            dt = datetime.strptime(s, fmt)
            candidates.append(dt)
        except ValueError:
            continue
    if not candidates:
        try:
            dt = pd.to_datetime(s, dayfirst=True, errors="coerce")
            return dt.to_pydatetime() if pd.notna(dt) else pd.NaT
        except Exception:
            return pd.NaT
    if prefer_range:
        start, end = prefer_range
        in_range = [d for d in candidates if start <= d <= end]
        if in_range:
            # prefer DD-MM-YYYY style when ambiguous but both in range? keep first in-range
            return in_range[0]
    # default: prefer DD-MM-YYYY first, then others (stable)
    return candidates[0]


def fmt_inr(amount: float) -> str:
    """Format number as INR with Indian grouping."""
    if pd.isna(amount):
        return "₹0"
    negative = amount < 0
    amt = abs(float(amount))
    whole = int(round(amt))
    s = str(whole)
    if len(s) <= 3:
        grouped = s
    else:
        last3 = s[-3:]
        rest = s[:-3]
        # group rest in pairs from right
        parts = []
        while len(rest) > 2:
            parts.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            parts.insert(0, rest)
        grouped = ",".join(parts) + "," + last3
    prefix = "-" if negative else ""
    return f"₹{prefix}{grouped}"


def load_and_clean_sales():
    sales = pd.read_csv(SALES_PATH, dtype={"invoice_id": str})
    sales["row_number"] = np.arange(1, len(sales) + 1)

    # Normalize fields
    sales["invoice_id"] = sales["invoice_id"].astype(str).str.strip()
    sales["store"] = sales["store"].astype(str).str.strip()
    sales["sku_id"] = sales["sku_id"].astype(str).str.strip()
    sales["product_name_raw"] = sales["product_name"]
    sales["product_name_clean"] = sales["product_name"].apply(normalize_sku_name)
    sales["category"] = sales["category"].astype(str).str.strip()
    sales["payment_mode"] = sales["payment_mode"].astype(str).str.strip()

    # Parse dates (prefer expected 6-month window to resolve DD/MM vs MM/DD ambiguity)
    sales_range = (datetime(2026, 5, 1), datetime(2026, 10, 31))
    sales["order_date"] = sales["date"].apply(lambda v: parse_mixed_date(v, prefer_range=sales_range))
    sales["order_date_str"] = sales["order_date"].apply(lambda d: d.strftime("%Y-%m-%d") if pd.notna(d) else "")

    # Numeric coercion
    for col in ["qty", "unit_price_inr", "unit_cost_inr", "discount_inr", "gross_revenue_inr", "net_revenue_inr"]:
        sales[col] = pd.to_numeric(sales[col], errors="coerce")

    # Identify issues
    sales["is_duplicate_invoice"] = sales.duplicated(subset=["invoice_id"], keep="first")
    sales["is_missing_cost"] = sales["unit_cost_inr"].isna()
    sales["is_missing_discount"] = sales["discount_inr"].isna()
    sales["is_missing_date"] = sales["order_date"].isna()

    # Build quarantine reason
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

    # Audit log includes duplicates and missing-cost rows (per spec) + invalid date rows (data quality)
    audit = sales[sales["is_quarantined"]].copy()
    audit_cols = [
        "row_number", "invoice_id", "date", "order_date_str", "store", "sku_id",
        "product_name_raw", "product_name_clean", "qty", "unit_price_inr",
        "unit_cost_inr", "discount_inr", "gross_revenue_inr", "net_revenue_inr",
        "payment_mode", "quarantine_reason"
    ]
    audit = audit[audit_cols].sort_values(["quarantine_reason", "invoice_id", "row_number"])
    audit.to_csv(AUDIT_LOG_PATH, index=False)

    # Cleaned sales: exclude quarantined rows
    clean = sales[~sales["is_quarantined"]].copy()

    # Fill missing discount with 0 (business rule: no discount recorded => 0) only if any slipped through
    clean["discount_inr"] = clean["discount_inr"].fillna(0)

    # Recompute revenue/profit fields for consistency
    clean["gross_revenue_inr"] = clean["unit_price_inr"] * clean["qty"]
    clean["net_revenue_inr"] = clean["gross_revenue_inr"] - clean["discount_inr"]
    clean["cost_inr"] = clean["unit_cost_inr"] * clean["qty"]
    clean["net_profit_inr"] = clean["net_revenue_inr"] - clean["cost_inr"]
    clean["net_profit_margin_pct"] = np.where(
        clean["net_revenue_inr"] != 0,
        (clean["net_profit_inr"] / clean["net_revenue_inr"]) * 100,
        0.0
    )

    cleaned_export = clean[[
        "invoice_id", "order_date_str", "store", "sku_id", "product_name_clean",
        "category", "qty", "unit_price_inr", "unit_cost_inr", "discount_inr",
        "gross_revenue_inr", "net_revenue_inr", "cost_inr", "net_profit_inr",
        "net_profit_margin_pct", "payment_mode"
    ]].rename(columns={"order_date_str": "order_date", "product_name_clean": "product_name"})
    cleaned_export = cleaned_export.sort_values(["order_date", "store", "invoice_id"]).reset_index(drop=True)
    cleaned_export.to_csv(CLEANED_SALES_PATH, index=False)

    return sales, clean, audit


def compute_kpis(sales_raw: pd.DataFrame, clean: pd.DataFrame):
    # Gross revenue from raw (includes duplicates) - use gross_revenue_inr where available, else compute
    raw_gross = sales_raw["gross_revenue_inr"].fillna(sales_raw["unit_price_inr"] * sales_raw["qty"])
    gross_revenue_raw = float(raw_gross.sum())

    deduped_revenue = float(clean["net_revenue_inr"].sum())
    deduped_gross = float(clean["gross_revenue_inr"].sum())
    total_cost = float(clean["cost_inr"].sum())
    total_discount = float(clean["discount_inr"].sum())
    net_profit = float(clean["net_profit_inr"].sum())
    net_profit_margin_pct = (net_profit / deduped_revenue * 100) if deduped_revenue else 0.0

    duplicate_rows = int(sales_raw["is_duplicate_invoice"].sum())
    duplicate_revenue_leakage = float(raw_gross[sales_raw["is_duplicate_invoice"]].sum())

    kpis = {
        "gross_revenue_raw": gross_revenue_raw,
        "deduped_gross_revenue": deduped_gross,
        "deduped_net_revenue": deduped_revenue,
        "total_cost": total_cost,
        "total_discount": total_discount,
        "net_profit": net_profit,
        "net_profit_margin_pct": net_profit_margin_pct,
        "duplicate_rows": duplicate_rows,
        "duplicate_revenue_leakage": duplicate_revenue_leakage,
        "raw_row_count": len(sales_raw),
        "clean_row_count": len(clean),
        "quarantined_row_count": int(sales_raw["is_quarantined"].sum()),
    }
    return kpis


def compute_with_duckdb(clean: pd.DataFrame):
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


def compute_dead_stock(inventory: pd.DataFrame):
    inv = inventory.copy()
    inv["sku_id"] = inv["sku_id"].astype(str).str.strip()
    inv["store"] = inv["store"].astype(str).str.strip()
    inv["product_name_clean"] = inv["product_name"].apply(normalize_sku_name)
    inv["on_hand_units"] = pd.to_numeric(inv["on_hand_units"], errors="coerce").fillna(0).astype(int)
    inv["unit_cost_inr"] = pd.to_numeric(inv["unit_cost_inr"], errors="coerce").fillna(0)
    inv["unit_price_inr"] = pd.to_numeric(inv["unit_price_inr"], errors="coerce").fillna(0)

    # Parse last sale date
    inv_range = (datetime(2025, 1, 1), SNAPSHOT_DATE)
    inv["last_sale_dt"] = inv["last_sale_date"].apply(lambda v: parse_mixed_date(v, prefer_range=inv_range))

    # Compute days since last sale relative to snapshot
    inv["days_since_last_sale_calc"] = inv["last_sale_dt"].apply(
        lambda d: (SNAPSHOT_DATE - d).days if pd.notna(d) else np.nan
    )

    # Deduplicate inventory rows (export glitch) - keep the row with latest last_sale_dt per store+sku
    inv = inv.sort_values(["store", "sku_id", "last_sale_dt"], ascending=[True, True, False])
    inv = inv.drop_duplicates(subset=["store", "sku_id"], keep="first")

    inv["tied_up_value_inr"] = inv["on_hand_units"] * inv["unit_cost_inr"]

    # Dead stock: last sale > 45 days ago OR never sold
    dead = inv[(inv["days_since_last_sale_calc"] > DEAD_STOCK_DAYS) | (inv["days_since_last_sale_calc"].isna())].copy()

    def suggested_discount(row):
        days = row["days_since_last_sale_calc"]
        value = row["tied_up_value_inr"]
        never_sold = pd.isna(days)
        if never_sold or days > 120:
            return 25
        if days > 90:
            return 20
        if days > 60:
            return 15
        return 10  # 46-60 days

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

    dead = dead.sort_values(["tied_up_value_inr", "days_since_last_sale_calc"], ascending=[False, False])
    return dead, inv


def build_summary(kpis, top_skus, store_margin, monthly, dead_stock):
    lines = []
    lines.append("# Executive Summary — Retail Sales Cleanup & Profit Recovery")
    lines.append("")
    lines.append("**Client:** 4-store regional electronics & accessories retailer (Patna, Gaya, Ranchi, Muzaffarpur)  ")
    lines.append("**Period:** 2026-05-01 to 2026-10-31 (6 months)  ")
    lines.append("**Currency:** INR (₹)  ")
    lines.append(f"**Prepared on:** {datetime.now().strftime('%Y-%m-%d')}  ")
    lines.append(f"**Data sources:** `sales_raw.csv`, `inventory_stock.csv` (cleaned outputs: `cleaned_sales.csv`, `duplicate_audit_log.csv`)  ")
    lines.append("")

    lines.append("## 1) Data Quality Cleanup (What Was Fixed)")
    lines.append("")
    lines.append(f"- Raw sales rows processed: **{kpis['raw_row_count']}**")
    lines.append(f"- Rows quarantined (duplicates / missing cost / invalid date): **{kpis['quarantined_row_count']}**")
    lines.append(f"- Clean, analysis-ready rows: **{kpis['clean_row_count']}**")
    lines.append(f"- Duplicate invoice rows identified: **{kpis['duplicate_rows']}** (inflated gross revenue by {fmt_inr(kpis['duplicate_revenue_leakage'])})")
    lines.append("- Normalized inconsistent SKU naming/casing (e.g., `iphone-15-cover`, `USB C Cable 1M` -> canonical names).")
    lines.append("- Standardized mixed date formats (`DD-MM-YYYY`, `YYYY/MM/DD`, `MM-DD-YYYY`) to `YYYY-MM-DD`.")
    lines.append("- Quarantined missing-cost and invalid-date rows into `duplicate_audit_log.csv` for owner review.")
    lines.append("")

    lines.append("## 2) KPI Snapshot (Post-Cleanup)")
    lines.append("")
    gross = kpis["gross_revenue_raw"]
    deduped_net = kpis["deduped_net_revenue"]
    net_profit = kpis["net_profit"]
    margin = kpis["net_profit_margin_pct"]
    leakage = kpis["duplicate_revenue_leakage"]
    lines.append("| KPI | Value | Notes |")
    lines.append("|---|---:|---|")
    lines.append(f"| Gross Revenue (raw, includes duplicates) | {fmt_inr(gross)} | Inflated by duplicate invoice exports |")
    lines.append(f"| Deduplicated Net Revenue (clean) | {fmt_inr(deduped_net)} | After removing duplicates & quarantined bad rows; discounts applied |")
    lines.append(f"| Revenue Leakage from Duplicate Invoices | {fmt_inr(leakage)} | Preventable reporting/invoicing leak |")
    lines.append(f"| Total Cost (clean) | {fmt_inr(kpis['total_cost'])} | Based on unit cost x qty |")
    lines.append(f"| Total Discount Given (clean) | {fmt_inr(kpis['total_discount'])} | Discount impact on margin |")
    lines.append(f"| Net Profit (Revenue - Cost - Discount) | {fmt_inr(net_profit)} | Absolute profit after cleanup |")
    lines.append(f"| Net Profit Margin % | {margin:.2f}% | Net Profit / Deduplicated Net Revenue |")
    lines.append("")

    lines.append("## 3) Top 10 SKUs by Net Profit")
    lines.append("")
    lines.append("| Rank | SKU | Product | Category | Units Sold | Net Revenue | Net Profit | Margin % |")
    lines.append("|---:|---|---|---|---:|---:|---:|---:|")
    for i, row in enumerate(top_skus.itertuples(index=False), start=1):
        lines.append(
            f"| {i} | {row.sku_id} | {row.product_name} | {row.category} | {int(row.units_sold)} | "
            f"{fmt_inr(row.gross_revenue_inr - row.discount_inr)} | {fmt_inr(row.net_profit_inr)} | {row.margin_pct:.2f}% |"
        )
    lines.append("")

    lines.append("## 4) Store-by-Store Margin Comparison")
    lines.append("")
    lines.append("| Store | Orders | Units Sold | Net Revenue | Cost | Net Profit | Margin % |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|")
    for row in store_margin.itertuples(index=False):
        lines.append(
            f"| {row.store} | {int(row.orders)} | {int(row.units_sold)} | {fmt_inr(row.net_revenue_inr)} | "
            f"{fmt_inr(row.cost_inr)} | {fmt_inr(row.net_profit_inr)} | {row.margin_pct:.2f}% |"
        )
    lines.append("")

    # Dead stock summary
    total_tied_up = float(dead_stock["tied_up_value_inr"].sum())
    dead_count = len(dead_stock)
    never_sold_count = int((dead_stock["days_since_last_sale_calc"].isna()).sum())
    lines.append("## 5) 45-Day Dead-Stock Clearance Table (Capital Tied Up)")
    lines.append("")
    lines.append(f"**Rule:** Flag inventory as dead stock when `days_since_last_sale > {DEAD_STOCK_DAYS}` or no sale recorded.  ")
    lines.append(f"**Dead-stock lines:** {dead_count}  |  **Never-sold lines:** {never_sold_count}  |  **Total tied-up inventory value:** {fmt_inr(total_tied_up)}")
    lines.append("")
    lines.append("| Store | SKU | Product | On-Hand Units | Unit Cost | Tied-Up Value (₹) | Last Sale | Days Since Last Sale | Suggested Clearance Discount % | Recommended Action |")
    lines.append("|---|---|---|---:|---:|---:|---|---:|---:|---|")
    for row in dead_stock.itertuples(index=False):
        lines.append(
            f"| {row.store} | {row.sku_id} | {row.product_name_clean} | {int(row.on_hand_units)} | {fmt_inr(row.unit_cost_inr)} | "
            f"{fmt_inr(row.tied_up_value_inr)} | {row.last_sale_date_display} | {row.days_since_last_sale_display} | "
            f"{int(row.suggested_clearance_discount_pct)}% | {row.recommended_action} |"
        )
    lines.append("")

    lines.append("## 6) Monthly Trend (Cleaned)")
    lines.append("")
    lines.append("| Month | Net Revenue | Net Profit |")
    lines.append("|---|---:|---:|")
    for row in monthly.itertuples(index=False):
        lines.append(f"| {row.month} | {fmt_inr(row.net_revenue_inr)} | {fmt_inr(row.net_profit_inr)} |")
    lines.append("")

    # Recommendations (5 concrete, high-ROI)
    # Pick top store and bottom store for specific recommendation
    best_margin_store = store_margin.loc[store_margin["margin_pct"].idxmax()]
    worst_margin_store = store_margin.loc[store_margin["margin_pct"].idxmin()]
    top_dead = dead_stock.head(3)
    top_dead_value = float(top_dead["tied_up_value_inr"].sum()) if not top_dead.empty else 0.0

    lines.append("## 7) 5 Concrete, High-ROI Recommendations")
    lines.append("")
    lines.append(
        f"1. **Stop duplicate-invoice revenue leakage (recover {fmt_inr(leakage)} reporting accuracy).** "
        "Enforce a POS/export rule that `invoice_id` is unique at source, add a daily duplicate-check script (this pipeline), and reconcile daily totals before closing. "
        "This prevents inflated sales reporting and bad purchase decisions."
    )
    lines.append(
        f"2. **Run a 14-day dead-stock clearance to free {fmt_inr(total_tied_up)} tied-up cash.** "
        f"Prioritize the top dead-stock lines first (top 3 lines tie up {fmt_inr(top_dead_value)}). "
        "Use the suggested discounts (10-25%), bundle slow movers with fast sellers (e.g., cable/guard with chargers), and cap reorder until stock drops below reorder point."
    )
    lines.append(
        f"3. **Protect margin at {worst_margin_store.store} (lowest margin: {worst_margin_store.margin_pct:.2f}%).** "
        f"Replicate {best_margin_store.store}'s mix/discipline (best margin: {best_margin_store.margin_pct:.2f}%): tighten discount approvals above ₹200, push high-margin accessories at checkout, and review store-level discount-to-revenue ratio weekly."
    )
    lines.append(
        "4. **Standardize SKU master data and POS inputs.** "
        "Lock product names to a SKU master list (single canonical name per `sku_id`), enforce mandatory cost/discount fields, and use ISO date format (`YYYY-MM-DD`) in exports. "
        "This removes manual cleaning time and prevents margin miscalculations."
    )
    lines.append(
        "5. **Institute a weekly profit dashboard (not just revenue).** "
        "Track Net Revenue, Net Profit, Margin %, duplicate count, and dead-stock value per store every week using this script. "
        "Set action triggers: margin < 20% = discount audit; dead stock > 60 days = markdown; missing cost rows > 0 = block report until fixed."
    )
    lines.append("")

    lines.append("## 8) Deliverables Generated")
    lines.append("")
    lines.append("- `sales_raw.csv` — raw messy 6-month export (input)")
    lines.append("- `inventory_stock.csv` — inventory snapshot (input)")
    lines.append("- `cleaned_sales.csv` — normalized, deduped, analysis-ready sales")
    lines.append("- `duplicate_audit_log.csv` — quarantined duplicates/missing-cost/invalid-date rows")
    lines.append("- `EXECUTIVE_SUMMARY.md` — this report")
    lines.append("")

    return "\n".join(lines)


def main():
    sales_raw, clean, audit = load_and_clean_sales()
    kpis = compute_kpis(sales_raw, clean)
    top_skus, store_margin, monthly = compute_with_duckdb(clean)

    inventory = pd.read_csv(INVENTORY_PATH)
    dead_stock, inv_clean = compute_dead_stock(inventory)

    summary = build_summary(kpis, top_skus, store_margin, monthly, dead_stock)
    SUMMARY_PATH.write_text(summary, encoding="utf-8")

    # Console verification
    print("=== Analysis Complete ===")
    print(f"Raw rows: {kpis['raw_row_count']}")
    print(f"Clean rows: {kpis['clean_row_count']}")
    print(f"Quarantined rows: {kpis['quarantined_row_count']}")
    print(f"Duplicate rows: {kpis['duplicate_rows']}")
    print(f"Gross revenue (raw): {fmt_inr(kpis['gross_revenue_raw'])}")
    print(f"Deduped net revenue: {fmt_inr(kpis['deduped_net_revenue'])}")
    print(f"Net profit: {fmt_inr(kpis['net_profit'])}")
    print(f"Net profit margin: {kpis['net_profit_margin_pct']:.2f}%")
    print(f"Dead stock lines (>45 days / never sold): {len(dead_stock)}")
    print(f"Tied-up dead stock value: {fmt_inr(float(dead_stock['tied_up_value_inr'].sum()))}")
    print(f"Outputs written: {CLEANED_SALES_PATH.name}, {AUDIT_LOG_PATH.name}, {SUMMARY_PATH.name}")
    print()
    print(summary)


if __name__ == "__main__":
    main()
