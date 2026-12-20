# Executive Summary — Retail Sales Cleanup & Profit Recovery

**Client:** 4-store regional electronics & accessories retailer (Patna, Gaya, Ranchi, Muzaffarpur)  
**Period:** 2026-05-01 to 2026-10-31 (6 months)  
**Currency:** INR (₹)  
**Prepared on:** 2026-12-20  
**Data sources:** `sales_raw.csv`, `inventory_stock.csv` (cleaned outputs: `cleaned_sales.csv`, `duplicate_audit_log.csv`)  

## 1) Data Quality Cleanup (What Was Fixed)

- Raw sales rows processed: **975**
- Rows quarantined (duplicates / missing cost / invalid date): **110**
- Clean, analysis-ready rows: **865**
- Duplicate invoice rows identified: **65** (inflated gross revenue by ₹1,94,358)
- Normalized inconsistent SKU naming/casing (e.g., `iphone-15-cover`, `USB C Cable 1M` -> canonical names).
- Standardized mixed date formats (`DD-MM-YYYY`, `YYYY/MM/DD`, `MM-DD-YYYY`) to `YYYY-MM-DD`.
- Quarantined missing-cost and invalid-date rows into `duplicate_audit_log.csv` for owner review.

## 2) KPI Snapshot (Post-Cleanup)

| KPI | Value | Notes |
|---|---:|---|
| Gross Revenue (raw, includes duplicates) | ₹22,22,869 | Inflated by duplicate invoice exports |
| Deduplicated Net Revenue (clean) | ₹18,56,556 | After removing duplicates & quarantined bad rows; discounts applied |
| Revenue Leakage from Duplicate Invoices | ₹1,94,358 | Preventable reporting/invoicing leak |
| Total Cost (clean) | ₹8,46,010 | Based on unit cost x qty |
| Total Discount Given (clean) | ₹59,300 | Discount impact on margin |
| Net Profit (Revenue - Cost - Discount) | ₹10,10,546 | Absolute profit after cleanup |
| Net Profit Margin % | 54.43% | Net Profit / Deduplicated Net Revenue |

## 3) Top 10 SKUs by Net Profit

| Rank | SKU | Product | Category | Units Sold | Net Revenue | Net Profit | Margin % |
|---:|---|---|---|---:|---:|---:|---:|
| 1 | SKU-1012 | Smartwatch Lite | Wearables | 80 | ₹2,58,670 | ₹1,30,670 | 50.52% |
| 2 | SKU-1010 | Power Bank 10000mAh | Power | 118 | ₹2,08,782 | ₹1,08,482 | 51.96% |
| 3 | SKU-1011 | Power Bank 20000mAh | Power | 64 | ₹1,74,736 | ₹85,136 | 48.72% |
| 4 | SKU-1006 | 65W Laptop Charger | Chargers | 85 | ₹1,59,015 | ₹82,515 | 51.89% |
| 5 | SKU-1017 | Keyboard Combo | Computer Accessories | 88 | ₹1,38,062 | ₹76,462 | 55.38% |
| 6 | SKU-1007 | Wireless Earbuds Pro | Audio | 58 | ₹1,40,392 | ₹70,792 | 50.42% |
| 7 | SKU-1008 | Bluetooth Neckband | Audio | 80 | ₹1,16,820 | ₹64,820 | 55.49% |
| 8 | SKU-1016 | Wireless Mouse | Computer Accessories | 108 | ₹95,092 | ₹57,292 | 60.25% |
| 9 | SKU-1005 | 20W Fast Charger | Chargers | 102 | ₹89,848 | ₹54,148 | 60.27% |
| 10 | SKU-1015 | Laptop Sleeve 15 Inch | Laptop Accessories | 94 | ₹72,456 | ₹44,256 | 61.08% |

## 4) Store-by-Store Margin Comparison

| Store | Orders | Units Sold | Net Revenue | Cost | Net Profit | Margin % |
|---|---:|---:|---:|---:|---:|---:|
| Muzaffarpur | 212 | 427 | ₹5,28,673 | ₹2,43,190 | ₹2,85,483 | 54.00% |
| Gaya | 234 | 459 | ₹4,84,091 | ₹2,19,330 | ₹2,64,761 | 54.69% |
| Ranchi | 203 | 377 | ₹4,37,523 | ₹2,01,870 | ₹2,35,653 | 53.86% |
| Patna | 216 | 431 | ₹4,06,269 | ₹1,81,620 | ₹2,24,649 | 55.30% |

## 5) 45-Day Dead-Stock Clearance Table (Capital Tied Up)

**Rule:** Flag inventory as dead stock when `days_since_last_sale > 45` or no sale recorded.  
**Dead-stock lines:** 19  |  **Never-sold lines:** 2  |  **Total tied-up inventory value:** ₹3,08,210

| Store | SKU | Product | On-Hand Units | Unit Cost | Tied-Up Value (₹) | Last Sale | Days Since Last Sale | Suggested Clearance Discount % | Recommended Action |
|---|---|---|---:|---:|---:|---|---:|---:|---|
| Gaya | SKU-1011 | Powerbank 20000MAH | 29 | ₹1,400 | ₹40,600 | 2026-05-12 | 187 | 25% | Aged dead stock - aggressive clearance + stop reorder |
| Patna | SKU-1017 | Keyboard Combo | 57 | ₹700 | ₹39,900 | 2026-09-11 | 65 | 15% | Limited-time discount + WhatsApp promo to repeat buyers |
| Muzaffarpur | SKU-1017 | Keyboard Combo | 54 | ₹700 | ₹37,800 | 2026-07-17 | 121 | 25% | Aged dead stock - aggressive clearance + stop reorder |
| Ranchi | SKU-1012 | Smartwatch Lite | 22 | ₹1,600 | ₹35,200 | 2026-08-04 | 103 | 20% | Clearance bundle + front-of-store placement |
| Patna | SKU-1007 | Wireless Earbuds Pro | 27 | ₹1,200 | ₹32,400 | 2026-06-05 | 163 | 25% | Aged dead stock - aggressive clearance + stop reorder |
| Muzaffarpur | SKU-1011 | Power Bank 20000mAh | 21 | ₹1,400 | ₹29,400 | No sale recorded | Never sold | 25% | Never sold - bundle with fast movers / flash clearance |
| Gaya | SKU-1017 | Keyboard Combo | 35 | ₹700 | ₹24,500 | 2026-09-10 | 66 | 15% | Limited-time discount + WhatsApp promo to repeat buyers |
| Gaya | SKU-1016 | Wireless Mouse | 41 | ₹350 | ₹14,350 | 2026-09-17 | 59 | 10% | Markdown 10% and monitor weekly |
| Gaya | SKU-1014 | Memory Card 64GB | 25 | ₹420 | ₹10,500 | No sale recorded | Never sold | 25% | Never sold - bundle with fast movers / flash clearance |
| Gaya | SKU-1008 | Bluetooth Neckband | 16 | ₹650 | ₹10,400 | 2026-07-12 | 126 | 25% | Aged dead stock - aggressive clearance + stop reorder |
| Muzaffarpur | SKU-1015 | Laptop Sleeve 15 Inch | 29 | ₹300 | ₹8,700 | 2026-07-31 | 107 | 20% | Clearance bundle + front-of-store placement |
| Gaya | SKU-1015 | Laptop Sleeve 15 Inch | 17 | ₹300 | ₹5,100 | 2026-07-17 | 121 | 25% | Aged dead stock - aggressive clearance + stop reorder |
| Ranchi | SKU-1005 | 20W Fast Charger | 13 | ₹350 | ₹4,550 | 2026-05-12 | 187 | 25% | Aged dead stock - aggressive clearance + stop reorder |
| Patna | SKU-1004 | USB C Cable 2m | 35 | ₹130 | ₹4,550 | 2026-07-07 | 131 | 25% | Aged dead stock - aggressive clearance + stop reorder |
| Muzaffarpur | SKU-1013 | Car Charger Dual Port | 14 | ₹220 | ₹3,080 | 2026-09-12 | 64 | 15% | Limited-time discount + WhatsApp promo to repeat buyers |
| Muzaffarpur | SKU-1018 | Screen Cleaning Kit | 32 | ₹70 | ₹2,240 | 2026-06-29 | 139 | 25% | Aged dead stock - aggressive clearance + stop reorder |
| Gaya | SKU-1018 | Screen Cleaning Kit | 32 | ₹70 | ₹2,240 | 2026-08-09 | 98 | 20% | Clearance bundle + front-of-store placement |
| Gaya | SKU-1005 | 20W Fast Charger | 6 | ₹350 | ₹2,100 | 2026-07-23 | 115 | 20% | Clearance bundle + front-of-store placement |
| Patna | SKU-1009 | Tempered Glass Guard | 15 | ₹40 | ₹600 | 2026-05-12 | 187 | 25% | Aged dead stock - aggressive clearance + stop reorder |

## 6) Monthly Trend (Cleaned)

| Month | Net Revenue | Net Profit |
|---|---:|---:|
| 2026-05 | ₹2,98,355 | ₹1,64,735 |
| 2026-06 | ₹2,70,153 | ₹1,48,003 |
| 2026-07 | ₹3,18,577 | ₹1,72,967 |
| 2026-08 | ₹3,63,165 | ₹1,96,425 |
| 2026-09 | ₹2,47,162 | ₹1,34,262 |
| 2026-10 | ₹3,59,144 | ₹1,94,154 |

## 7) 5 Concrete, High-ROI Recommendations

1. **Stop duplicate-invoice revenue leakage (recover ₹1,94,358 reporting accuracy).** Enforce a POS/export rule that `invoice_id` is unique at source, add a daily duplicate-check script (this pipeline), and reconcile daily totals before closing. This prevents inflated sales reporting and bad purchase decisions.
2. **Run a 14-day dead-stock clearance to free ₹3,08,210 tied-up cash.** Prioritize the top dead-stock lines first (top 3 lines tie up ₹1,18,300). Use the suggested discounts (10-25%), bundle slow movers with fast sellers (e.g., cable/guard with chargers), and cap reorder until stock drops below reorder point.
3. **Protect margin at Ranchi (lowest margin: 53.86%).** Replicate Patna's mix/discipline (best margin: 55.30%): tighten discount approvals above ₹200, push high-margin accessories at checkout, and review store-level discount-to-revenue ratio weekly.
4. **Standardize SKU master data and POS inputs.** Lock product names to a SKU master list (single canonical name per `sku_id`), enforce mandatory cost/discount fields, and use ISO date format (`YYYY-MM-DD`) in exports. This removes manual cleaning time and prevents margin miscalculations.
5. **Institute a weekly profit dashboard (not just revenue).** Track Net Revenue, Net Profit, Margin %, duplicate count, and dead-stock value per store every week using this script. Set action triggers: margin < 20% = discount audit; dead stock > 60 days = markdown; missing cost rows > 0 = block report until fixed.

## 8) Deliverables Generated

- `sales_raw.csv` — raw messy 6-month export (input)
- `inventory_stock.csv` — inventory snapshot (input)
- `cleaned_sales.csv` — normalized, deduped, analysis-ready sales
- `duplicate_audit_log.csv` — quarantined duplicates/missing-cost/invalid-date rows
- `EXECUTIVE_SUMMARY.md` — this report
