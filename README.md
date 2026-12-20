# Retail Sales Cleanup & Profit Recovery Dashboard

![Dashboard Preview](assets/dashboard_preview.png)

## Business Problem
Multi-store retail sales exports often suffer from duplicate invoice rows, missing unit costs, invalid dates, and unmonitored slow-moving inventory. These data quality issues distort revenue reporting, hide margin leakage, and leave working capital tied up in dead stock.

This Streamlit dashboard ingests raw sales and inventory exports (CSV/XLSX), automatically quarantines bad or duplicate rows, and surfaces actionable profit and dead-stock clearance insights.

## Key Post-Cleanup KPIs (Sample Store Data)
- **Deduplicated Net Revenue:** `₹18,56,556`
- **Duplicate Leakage Caught:** `₹1,94,358` (65 duplicate invoice rows quarantined)
- **Tied-Up Dead Stock Identified:** `₹3,08,210` (19 SKUs with no sales in >45 days)
- **Net Profit Margin:** `54.43%`

## Project Structure
```text
retail_sales_cleanup_project/
├── app.py                     # Main Streamlit dashboard application
├── requirements.txt           # Python dependencies
├── LICENSE                    # MIT License
├── .gitignore                 # Git ignore rules
├── .streamlit/config.toml     # Dark theme configuration
├── assets/
│   └── dashboard_preview.png  # Dashboard screenshot
├── sales_raw.csv              # Sample raw sales export
└── inventory_stock.csv        # Sample inventory stock export
```

## Quickstart
```powershell
pip install -r requirements.txt
streamlit run app.py
```

The dashboard auto-loads `sales_raw.csv` and `inventory_stock.csv` for an instant demo, and supports custom CSV/XLSX uploads and a configurable dead-stock threshold slider in the sidebar.
