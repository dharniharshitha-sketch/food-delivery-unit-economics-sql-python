import sqlite3
import random
import math
import pandas as pd
import matplotlib.pyplot as plt

# ---------------------------------------------------------
# 1. BUILD RELATIONAL QUICK-COMMERCE DATABASE (SQLite)
# ---------------------------------------------------------
conn = sqlite3.connect("food_delivery_ops.db")
cursor = conn.cursor()

cursor.executescript("""
DROP TABLE IF EXISTS restaurants;
DROP TABLE IF EXISTS orders;

CREATE TABLE restaurants (
    restaurant_id TEXT PRIMARY KEY,
    name TEXT,
    zone TEXT,
    cuisine TEXT,
    prep_sla_mins INTEGER,
    commission_pct REAL
);

CREATE TABLE orders (
    order_id TEXT PRIMARY KEY,
    restaurant_id TEXT,
    order_hour INTEGER,
    rest_lat REAL,
    rest_lon REAL,
    cust_lat REAL,
    cust_lon REAL,
    order_value_inr REAL,
    delivery_fee_charged_inr REAL,
    rider_payout_inr REAL,
    promo_discount_inr REAL,
    actual_prep_mins INTEGER,
    transit_mins INTEGER,
    FOREIGN KEY (restaurant_id) REFERENCES restaurants(restaurant_id)
);
""")

# ---------------------------------------------------------
# 2. POPULATE REALISTIC HYDERABAD ZONE DATA (40 Restaurants, 1,200 Orders)
# ---------------------------------------------------------
random.seed(2026)

zone_coords = {
    "Hitech City": (17.4435, 78.3772),
    "Gachibowli": (17.4401, 78.3489),
    "Banjara Hills": (17.4156, 78.4347),
    "Kukatpally": (17.4948, 78.3996),
    "Secunderabad": (17.4399, 78.4983),
}
cuisines = ["Biryani & North Indian", "South Indian Tiffins", "Cloud Kitchen Bowls", "Burgers & Fast Food", "Desserts & Beverages"]

restaurants_data = []
rest_lookup = {}

for i in range(1, 41):
    rid = f"REST-{200 + i}"
    zone = random.choice(list(zone_coords.keys()))
    cuisine = random.choice(cuisines)
    name = f"{zone[:4].upper()}-{cuisine.split()[0]}-{i:02d}"
    prep_sla = random.choice([12, 15, 20])
    comm_pct = random.choice([18.0, 22.0, 25.0, 28.0])

    restaurants_data.append((rid, name, zone, cuisine, prep_sla, comm_pct))
    rest_lookup[rid] = (zone, prep_sla, comm_pct)

def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)

orders_data = []
for oid in range(1, 1201):
    order_id = f"ORD-{50000 + oid}"
    rid = random.choice(list(rest_lookup.keys()))
    zone, prep_sla, _ = rest_lookup[rid]
    base_lat, base_lon = zone_coords[zone]

    # Restaurant & customer coordinates within ~0.5 km to ~7.5 km radius
    r_lat = base_lat + random.uniform(-0.015, 0.015)
    r_lon = base_lon + random.uniform(-0.015, 0.015)
    c_lat = r_lat + random.uniform(-0.045, 0.045)
    c_lon = r_lon + random.uniform(-0.045, 0.045)
    dist_km = haversine_km(r_lat, r_lon, c_lat, c_lon)

    hour = random.choices(
        [9, 13, 14, 17, 20, 21, 22],
        weights=[0.10, 0.22, 0.12, 0.08, 0.24, 0.16, 0.08]
    )[0]

    order_val = round(random.uniform(140, 950), 2)
    del_fee = 0.0 if order_val >= 399 else random.choice([25.0, 35.0, 45.0])
    promo = random.choice([0.0, 0.0, 40.0, 75.0]) if order_val >= 250 else 0.0

    # Rider payout scales with distance + peak dinner surge (8 PM - 10 PM)
    surge = 15.0 if hour in [20, 21] else 0.0
    rider_pay = round(22.0 + (dist_km * 7.5) + surge, 2)

    # Prep time & transit time (peak hours add kitchen & traffic delays)
    peak_delay = random.randint(4, 12) if hour in [13, 20, 21] else random.randint(0, 4)
    actual_prep = max(6, prep_sla + random.randint(-3, 6) + (peak_delay // 2))
    transit_mins = max(5, int(dist_km * 4.2) + peak_delay)

    orders_data.append((
        order_id, rid, hour, round(r_lat, 5), round(r_lon, 5),
        round(c_lat, 5), round(c_lon, 5), order_val, del_fee,
        rider_pay, promo, actual_prep, transit_mins
    ))

cursor.executemany("INSERT INTO restaurants VALUES (?, ?, ?, ?, ?, ?);", restaurants_data)
cursor.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);", orders_data)
conn.commit()

# ---------------------------------------------------------
# 3. ANALYTICAL SQL QUERIES (Unit Economics, Window Ranks, SLA)
# ---------------------------------------------------------
# Register custom Haversine distance function inside SQLite
conn.create_function("HAVERSINE_KM", 4, haversine_km)

# Query A: Zone-Level Unit Economics & Contribution Margin
query_zone_economics = """
WITH OrderEconomics AS (
    SELECT 
        r.zone,
        o.order_id,
        o.order_value_inr,
        HAVERSINE_KM(o.rest_lat, o.rest_lon, o.cust_lat, o.cust_lon) AS distance_km,
        (o.actual_prep_mins + o.transit_mins) AS total_delivery_mins,
        ROUND((o.order_value_inr * r.commission_pct / 100.0) + o.delivery_fee_charged_inr, 2) AS gross_take_inr,
        ROUND(o.rider_payout_inr + o.promo_discount_inr, 2) AS direct_cost_inr
    FROM orders o
    JOIN restaurants r ON o.restaurant_id = r.restaurant_id
)
SELECT 
    zone AS Zone,
    COUNT(order_id) AS Total_Orders,
    ROUND(AVG(order_value_inr), 1) AS Avg_Order_Value,
    ROUND(AVG(distance_km), 2) AS Avg_Dist_KM,
    ROUND(AVG(total_delivery_mins), 1) AS Avg_Delivery_Mins,
    ROUND(AVG(gross_take_inr - direct_cost_inr), 2) AS Contribution_Margin_Per_Order,
    ROUND(SUM(gross_take_inr - direct_cost_inr), 2) AS Total_Net_Contribution_INR
FROM OrderEconomics
GROUP BY zone
ORDER BY Contribution_Margin_Per_Order DESC;
"""

# Query B: Top & Bottom Performing Restaurants per Zone (Window DENSE_RANK)
query_kitchen_bottlenecks = """
WITH KitchenStats AS (
    SELECT 
        r.zone,
        r.restaurant_id,
        r.name AS restaurant_name,
        r.cuisine,
        r.prep_sla_mins,
        COUNT(o.order_id) AS orders_handled,
        ROUND(AVG(o.actual_prep_mins), 1) AS avg_actual_prep,
        ROUND(AVG(CASE WHEN o.actual_prep_mins > r.prep_sla_mins THEN 1.0 ELSE 0.0 END) * 100, 1) AS prep_breach_pct
    FROM restaurants r
    JOIN orders o ON r.restaurant_id = o.restaurant_id
    GROUP BY r.restaurant_id
),
RankedKitchens AS (
    SELECT 
        *,
        DENSE_RANK() OVER (PARTITION BY zone ORDER BY prep_breach_pct DESC) AS delay_rank_in_zone
    FROM KitchenStats
)
SELECT 
    zone AS Zone,
    restaurant_id,
    restaurant_name,
    cuisine,
    orders_handled,
    prep_sla_mins AS SLA_Mins,
    avg_actual_prep AS Actual_Prep_Mins,
    prep_breach_pct AS SLA_Breach_Pct
FROM RankedKitchens
WHERE delay_rank_in_zone <= 2
ORDER BY Zone, SLA_Breach_Pct DESC;
"""

# Query C: Order Value vs. Profitability Tier Analysis
query_margin_tiers = """
WITH Margins AS (
    SELECT 
        CASE 
            WHEN o.order_value_inr < 250 THEN '1. Small Basket (< INR 250)'
            WHEN o.order_value_inr <= 500 THEN '2. Mid Basket (INR 250-500)'
            ELSE '3. Large Basket (> INR 500)'
        END AS basket_tier,
        (o.order_value_inr * r.commission_pct / 100.0) + o.delivery_fee_charged_inr - o.rider_payout_inr - o.promo_discount_inr AS net_margin
    FROM orders o
    JOIN restaurants r ON o.restaurant_id = r.restaurant_id
)
SELECT 
    basket_tier AS Basket_Size_Tier,
    COUNT(*) AS Order_Count,
    ROUND(AVG(net_margin), 2) AS Avg_Contribution_Margin_INR,
    ROUND(AVG(CASE WHEN net_margin < 0 THEN 1.0 ELSE 0.0 END) * 100, 1) AS Loss_Making_Orders_Pct
FROM Margins
GROUP BY basket_tier
ORDER BY basket_tier;
"""

df_zones = pd.read_sql_query(query_zone_economics, conn)
df_kitchens = pd.read_sql_query(query_kitchen_bottlenecks, conn)
df_baskets = pd.read_sql_query(query_margin_tiers, conn)
conn.close()

print("=== 1. ZONE-LEVEL UNIT ECONOMICS & CONTRIBUTION MARGIN (SQL + HAVERSINE) ===")
print(df_zones.to_string(index=False))

print("\n=== 2. BASKET SIZE VS. ORDER PROFITABILITY ===")
print(df_baskets.to_string(index=False))

print("\n=== 3. TOP 2 KITCHEN SLA BOTTLENECKS PER ZONE (SQL DENSE_RANK) ===")
print(df_kitchens.to_string(index=False))

# ---------------------------------------------------------
# 4. EXPORT REPORTS & EXECUTIVE VISUALIZATION
# ---------------------------------------------------------
df_zones.to_csv("zone_unit_economics.csv", index=False)
df_kitchens.to_csv("kitchen_sla_bottlenecks.csv", index=False)
df_baskets.to_csv("basket_margin_analysis.csv", index=False)

fig, axes = plt.subplots(1, 2, figsize=(13, 5))

# Chart 1: Contribution Margin per Order by Zone
colors_zone = ["#1e8449" if val >= 0 else "#c0392b" for val in df_zones["Contribution_Margin_Per_Order"]]
axes[0].bar(df_zones["Zone"], df_zones["Contribution_Margin_Per_Order"], color=colors_zone, edgecolor="black")
axes[0].axhline(0, color="black", linewidth=0.9)
axes[0].set_title("Net Contribution Margin per Order (INR) by Zone")
axes[0].set_ylabel("Margin per Order (INR)")
axes[0].tick_params(axis="x", rotation=15)

# Chart 2: Average Margin & Loss-Making % by Basket Size
axes[1].bar(
    ["Small Basket\n(< INR 250)", "Mid Basket\n(INR 250-500)", "Large Basket\n(> INR 500)"],
    df_baskets["Avg_Contribution_Margin_INR"],
    color=["#c0392b", "#f39c12", "#27ae60"],
    edgecolor="black"
)
axes[1].axhline(0, color="black", linewidth=0.9)
axes[1].set_title("Average Contribution Margin (INR) by Basket Size")
axes[1].set_ylabel("Avg Net Margin (INR)")

plt.tight_layout()
plt.savefig("food_delivery_unit_economics.png", dpi=150)
print("\nGenerated SQLite DB, 3 CSV reports, and 'food_delivery_unit_economics.png'.")