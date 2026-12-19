# Food Delivery Unit Economics & Rider SLA Pipeline (SQL + Python)

An end-to-end Operations & Marketplace Analytics pipeline built with **SQLite (SQL)** and **Python (Pandas, Math, Matplotlib)**. Modeling 1,200 orders across 40 restaurants in five Hyderabad zones, the project calculates geospatial Haversine distances, order-level **Contribution Margin**, and kitchen preparation SLA bottlenecks.

## Analytical Methodology
1. **Geospatial Haversine Distance in SQL:** Registers a custom `HAVERSINE_KM()` scalar function in SQLite to compute exact point-to-point delivery distances between restaurant and customer coordinates.
2. **Order-Level Unit Economics:** Computes net contribution per order:
   $$\text{Contribution Margin} = (\text{Order Value} \times \text{Commission \%}) + \text{Delivery Fee} - \text{Rider Payout} - \text{Promo Discount}$$
3. **Kitchen Bottleneck Ranking (SQL Window Functions):** Uses `DENSE_RANK() OVER (PARTITION BY zone ORDER BY prep_breach_pct DESC)` to isolate the top two SLA-breaching kitchens in each delivery zone.

## Key Business Insights
- **Small-Order Margin Drag:** Baskets under `INR 250` exhibit negative or near-zero contribution margins once peak rider payouts and promo discounts are deducted. *Recommendation:* Introduce minimum cart thresholds (`INR 199+`) for free-delivery promos.
- **Kitchen Prep Bottlenecks:** High-breach kitchens add 6–10 minutes of upstream delay before rider dispatch; adjusting rider assignment triggers to kitchen readiness reduces idle rider wait time.

## Tech Stack
- **SQL (SQLite3):** Custom Python-registered scalar UDFs, multi-CTE queries, `DENSE_RANK() OVER (PARTITION BY ...)` window functions, and `JOIN` aggregations.
- **Python (Pandas, Math, Matplotlib):** Geospatial trigonometry, unit economics modeling, automated CSV reporting, and executive charts.

## How to Run
```bash
pip install pandas matplotlib
python delivery_economics_pipeline.py