import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime, timedelta
import random

BASE_DIR = Path(__file__).resolve().parent
random.seed(42)
np.random.seed(42)

STORES = ["Patna", "Gaya", "Ranchi", "Muzaffarpur"]

# Canonical product catalog: sku_id, canonical_name, category, unit_cost, unit_price
CATALOG = [
    ("SKU-1001", "iPhone 15 Cover", "Mobile Accessories", 180, 499),
    ("SKU-1002", "Samsung S24 Cover", "Mobile Accessories", 160, 449),
    ("SKU-1003", "USB-C Cable 1m", "Cables", 90, 299),
    ("SKU-1004", "USB-C Cable 2m", "Cables", 130, 399),
    ("SKU-1005", "20W Fast Charger", "Chargers", 350, 899),
    ("SKU-1006", "65W Laptop Charger", "Chargers", 900, 1899),
    ("SKU-1007", "Wireless Earbuds Pro", "Audio", 1200, 2499),
    ("SKU-1008", "Bluetooth Neckband", "Audio", 650, 1499),
    ("SKU-1009", "Tempered Glass Guard", "Mobile Accessories", 40, 199),
    ("SKU-1010", "Power Bank 10000mAh", "Power", 850, 1799),
    ("SKU-1011", "Power Bank 20000mAh", "Power", 1400, 2799),
    ("SKU-1012", "Smartwatch Lite", "Wearables", 1600, 3299),
    ("SKU-1013", "Car Charger Dual Port", "Auto Accessories", 220, 599),
    ("SKU-1014", "Memory Card 64GB", "Storage", 420, 899),
    ("SKU-1015", "Laptop Sleeve 15 inch", "Laptop Accessories", 300, 799),
    ("SKU-1016", "Wireless Mouse", "Computer Accessories", 350, 899),
    ("SKU-1017", "Keyboard Combo", "Computer Accessories", 700, 1599),
    ("SKU-1018", "Screen Cleaning Kit", "Accessories", 70, 249),
]

NAME_VARIANTS = {
    "iPhone 15 Cover": ["iPhone 15 Cover", "iphone-15-cover", "IPHONE 15 COVER", " Iphone 15 cover "],
    "Samsung S24 Cover": ["Samsung S24 Cover", "samsung s24 cover", "SAMSUNG-S24-COVER"],
    "USB-C Cable 1m": ["USB-C Cable 1m", "usb c cable 1m", "USB C Cable 1M", "usb-c-cable-1m"],
    "USB-C Cable 2m": ["USB-C Cable 2m", "usb c cable 2m", "USB-C-CABLE-2M"],
    "20W Fast Charger": ["20W Fast Charger", "20w fast charger", "20W FAST CHARGER", "20w-fast-charger"],
    "65W Laptop Charger": ["65W Laptop Charger", "65w laptop charger", "65W-Laptop-Charger"],
    "Wireless Earbuds Pro": ["Wireless Earbuds Pro", "wireless earbuds pro", "WIRELESS-EARBUDS-PRO"],
    "Bluetooth Neckband": ["Bluetooth Neckband", "bluetooth neckband", "Bluetooth-Neckband"],
    "Tempered Glass Guard": ["Tempered Glass Guard", "tempered glass guard", "TEMPERED GLASS GUARD", "tempered-glass-guard"],
    "Power Bank 10000mAh": ["Power Bank 10000mAh", "power bank 10000mah", "POWER BANK 10000MAH"],
    "Power Bank 20000mAh": ["Power Bank 20000mAh", "power bank 20000mah", "PowerBank 20000mAh"],
    "Smartwatch Lite": ["Smartwatch Lite", "smartwatch lite", "SMARTWATCH-LITE"],
    "Car Charger Dual Port": ["Car Charger Dual Port", "car charger dual port", "CAR-CHARGER-DUAL-PORT"],
    "Memory Card 64GB": ["Memory Card 64GB", "memory card 64gb", "Memory-Card-64GB"],
    "Laptop Sleeve 15 inch": ["Laptop Sleeve 15 inch", "laptop sleeve 15 inch", "LAPTOP SLEEVE 15 INCH"],
    "Wireless Mouse": ["Wireless Mouse", "wireless mouse", "WIRELESS-MOUSE"],
    "Keyboard Combo": ["Keyboard Combo", "keyboard combo", "KEYBOARD-COMBO"],
    "Screen Cleaning Kit": ["Screen Cleaning Kit", "screen cleaning kit", "SCREEN-CLEANING-KIT"],
}

DATE_FORMATS = ["%d-%m-%Y", "%Y/%m/%d", "%m-%d-%Y"]


def messy_date(dt: datetime) -> str:
    fmt = random.choice(DATE_FORMATS)
    return dt.strftime(fmt)


def generate_sales():
    start = datetime(2026, 5, 1)
    end = datetime(2026, 10, 31)
    days = (end - start).days

    rows = []
    invoice_counter = 50000

    # Generate base sales
    for _ in range(900):
        sku_id, name, category, cost, price = random.choice(CATALOG)
        store = random.choice(STORES)
        sale_date = start + timedelta(days=random.randint(0, days))
        qty = random.choices([1, 2, 3, 4, 5], weights=[45, 30, 15, 7, 3])[0]
        discount = random.choices([0, 50, 100, 150, 200, 300], weights=[50, 15, 15, 10, 7, 3])[0]
        # occasional larger discount for premium items
        if price > 2000 and random.random() < 0.2:
            discount = random.choice([300, 500, 700])
        gross = price * qty
        net_revenue = gross - discount
        invoice_id = f"INV-{invoice_counter}"
        invoice_counter += 1

        rows.append({
            "invoice_id": invoice_id,
            "date": messy_date(sale_date),
            "store": store,
            "sku_id": sku_id,
            "product_name": random.choice(NAME_VARIANTS[name]),
            "category": category,
            "qty": qty,
            "unit_price_inr": price,
            "unit_cost_inr": cost,
            "discount_inr": discount,
            "gross_revenue_inr": gross,
            "net_revenue_inr": net_revenue,
            "payment_mode": random.choice(["UPI", "Cash", "Card", "UPI", "UPI"]),
        })

    df = pd.DataFrame(rows)

    # Inject missing cost/discount cells (realistic export gaps)
    missing_cost_idx = df.sample(n=35, random_state=1).index
    df.loc[missing_cost_idx, "unit_cost_inr"] = np.nan

    missing_discount_idx = df.sample(n=25, random_state=2).index
    df.loc[missing_discount_idx, "discount_inr"] = np.nan
    # When discount is missing, net_revenue in raw export is often unreliable; leave as is to simulate mess
    df.loc[missing_discount_idx, "net_revenue_inr"] = np.nan

    # Create duplicate invoice IDs inflating gross revenue
    # 1) Exact duplicate rows (same invoice repeated in export)
    dup_rows = df.sample(n=45, random_state=3).copy()
    df = pd.concat([df, dup_rows], ignore_index=True)

    # 2) Same invoice ID reused for another row (system glitch) - copy row but keep invoice_id
    glitch_source = df.sample(n=20, random_state=4).copy()
    glitch_source["product_name"] = glitch_source["product_name"].apply(lambda x: str(x).strip().upper())
    df = pd.concat([df, glitch_source], ignore_index=True)

    # Shuffle to mimic real export
    df = df.sample(frac=1.0, random_state=5).reset_index(drop=True)

    # Add a few rows with missing dates/costs that should be quarantined (extra mess)
    extra_bad = df.sample(n=10, random_state=6).copy()
    extra_bad["unit_cost_inr"] = np.nan
    extra_bad["invoice_id"] = [f"INV-{invoice_counter + i}" for i in range(len(extra_bad))]
    df = pd.concat([df, extra_bad], ignore_index=True)
    df = df.sample(frac=1.0, random_state=7).reset_index(drop=True)

    return df


def generate_inventory(sales_df: pd.DataFrame):
    """Generate inventory snapshot. Includes dead stock (>45 days since last sale) tying up capital."""
    snapshot_date = datetime(2026, 11, 15)  # inventory snapshot date
    rows = []

    # Build last sale date per sku/store from sales (using a normalized parse for realism)
    # We'll approximate by parsing loosely for generation purposes.
    def parse_any(d):
        for fmt in DATE_FORMATS:
            try:
                return datetime.strptime(str(d), fmt)
            except Exception:
                continue
        return pd.NaT

    sales_tmp = sales_df.copy()
    sales_tmp["parsed_date"] = sales_tmp["date"].apply(parse_any)
    sales_tmp = sales_tmp.dropna(subset=["parsed_date"])

    for store in STORES:
        for sku_id, name, category, cost, price in CATALOG:
            # base stock
            on_hand = int(np.random.randint(5, 60))
            reorder_point = random.choice([5, 10, 15])
            store_sales = sales_tmp[(sales_tmp["store"] == store) & (sales_tmp["sku_id"] == sku_id)]
            if not store_sales.empty:
                last_sale = store_sales["parsed_date"].max()
            else:
                last_sale = pd.NaT

            # Make some items dead stock (>45 days since last sale) by forcing old last_sale / no sale
            # Target: create a handful of clear dead stock cases
            force_dead = False
            if sku_id in ["SKU-1015", "SKU-1017", "SKU-1018"] and store in ["Gaya", "Muzaffarpur"]:
                force_dead = True
            if sku_id in ["SKU-1012"] and store == "Ranchi":
                force_dead = True
            if sku_id in ["SKU-1004"] and store == "Patna":
                force_dead = True

            if force_dead:
                last_sale = snapshot_date - timedelta(days=int(np.random.randint(60, 140)))
                on_hand = int(np.random.randint(15, 55))  # capital tied up

            # Some items never sold in that store
            never_sold = False
            if sku_id == "SKU-1014" and store == "Gaya":
                never_sold = True
            if sku_id == "SKU-1011" and store == "Muzaffarpur":
                never_sold = True
            if never_sold:
                last_sale = pd.NaT
                on_hand = int(np.random.randint(10, 30))

            days_since_last_sale = None
            last_sale_str = ""
            if pd.isna(last_sale):
                days_since_last_sale = ""
                last_sale_str = ""
            else:
                days_since_last_sale = (snapshot_date - last_sale).days
                # inventory export uses mixed formats too
                last_sale_str = random.choice([
                    last_sale.strftime("%d-%m-%Y"),
                    last_sale.strftime("%Y/%m/%d"),
                ])

            # Messy product name in inventory too
            inv_name = random.choice(NAME_VARIANTS[name])

            rows.append({
                "snapshot_date": snapshot_date.strftime("%Y-%m-%d"),
                "store": store,
                "sku_id": sku_id,
                "product_name": inv_name,
                "category": category,
                "on_hand_units": on_hand,
                "unit_cost_inr": cost,
                "unit_price_inr": price,
                "reorder_point": reorder_point,
                "last_sale_date": last_sale_str,
                "days_since_last_sale": days_since_last_sale,
            })

    inv = pd.DataFrame(rows)

    # Add a couple of duplicate inventory rows (export glitch)
    dup_inv = inv.sample(n=4, random_state=8).copy()
    inv = pd.concat([inv, dup_inv], ignore_index=True)
    inv = inv.sample(frac=1.0, random_state=9).reset_index(drop=True)
    return inv


def main():
    sales = generate_sales()
    inventory = generate_inventory(sales)

    sales_path = BASE_DIR / "sales_raw.csv"
    inv_path = BASE_DIR / "inventory_stock.csv"
    sales.to_csv(sales_path, index=False)
    inventory.to_csv(inv_path, index=False)

    print(f"Generated: {sales_path} ({len(sales)} rows)")
    print(f"Generated: {inv_path} ({len(inventory)} rows)")
    print(f"Stores: {', '.join(STORES)}")
    print(f"Date range: 2026-05-01 to 2026-10-31 (6 months)")
    print(f"Duplicate invoice_id rows (by count): {sales['invoice_id'].duplicated().sum()}")
    print(f"Missing unit_cost_inr: {sales['unit_cost_inr'].isna().sum()}")
    print(f"Missing discount_inr: {sales['discount_inr'].isna().sum()}")


if __name__ == "__main__":
    main()
