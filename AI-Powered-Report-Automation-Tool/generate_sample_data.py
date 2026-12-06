"""Generate a messy sample sales dataset (CSV + SQLite) so the tool can be demoed."""
import sqlite3
import numpy as np
import pandas as pd

rng = np.random.default_rng(42)
products = {"Cotton Shirt": 799, "Denim Jeans": 1499, "Silk Saree": 3299,
            "Kurta Set": 1199, "Hoodie": 1399, "Leather Belt": 599}
regions = ["North", "South", "East", "West"]

n = 2500
end = pd.Timestamp.today().normalize()
dates = end - pd.to_timedelta(rng.integers(0, 42, n), unit="D")  # ~6 weeks
prod = rng.choice(list(products), n, p=[.22, .2, .08, .2, .18, .12])
df = pd.DataFrame({
    "order_id": np.arange(1001, 1001 + n),
    "date": dates.strftime("%Y-%m-%d"),
    "region": rng.choice(regions, n, p=[.25, .2, .15, .4]),
    "product": prod,
    "units": rng.integers(1, 6, n),
    "unit_price": [products[p] * rng.uniform(.9, 1.1) for p in prod],
    "customer_id": rng.integers(1, 700, n),
})
df["unit_price"] = df["unit_price"].round(2)
df["revenue"] = (df["units"] * df["unit_price"]).round(2)

# --- inject realistic mess ---
df.loc[rng.choice(n, 40, replace=False), "region"] = None
df.loc[rng.choice(n, 30, replace=False), "region"] = " west "
df.loc[rng.choice(n, 25, replace=False), "units"] = None
df.loc[rng.choice(n, 20, replace=False), "revenue"] = None
df = pd.concat([df, df.sample(35, random_state=1)])            # duplicates
df["revenue"] = df["revenue"].astype("object")
df.loc[df.sample(15, random_state=2).index[:15], "revenue"] = "N/A"  # text in numeric col

df.to_csv("sample_data/sales_sample.csv", index=False)
con = sqlite3.connect("sample_data/sales.db")
df.to_sql("sales", con, if_exists="replace", index=False)
con.close()
print("Created sample_data/sales_sample.csv and sample_data/sales.db with", len(df), "rows")
