"""Deep exploratory profiling of all Zippto Night Owl raw files."""

import json
import os
import pandas as pd
import duckdb

RAW_DIR = "data/raw"
con = duckdb.connect()

print("=== FILE INVENTORY ===")
for fn in sorted(os.listdir(RAW_DIR)):
    path = os.path.join(RAW_DIR, fn)
    sz = os.path.getsize(path)
    print(f"  {fn:30s} {sz:>12,} bytes")

print("\n=== COST SHEET JSON ===")
with open(os.path.join(RAW_DIR, "cost_sheet.json")) as f:
    print(json.dumps(json.load(f), indent=2))

print("\n=== RIDER COST BY HOUR ===")
rider_cost = pd.read_csv(os.path.join(RAW_DIR, "cost_rider_by_hour.csv"))
print(rider_cost.to_string(index=False))

print("\n=== DIMENSIONS OVERVIEW ===")
for fn in ["customers.csv", "stores.csv", "riders.csv", "experiment_assignment.csv"]:
    df = pd.read_csv(os.path.join(RAW_DIR, fn))
    print(f"\n--- {fn} ---")
    print(f"Rows: {len(df):,}, Cols: {list(df.columns)}")
    print(f"Nulls:\n{df.isna().sum()[df.isna().sum() > 0]}")
    pk = df.columns[0]
    print(f"Unique {pk}: {df[pk].nunique():,} (dupes: {len(df) - df[pk].nunique():,})")
    if "city" in df.columns:
        print(f"City values: {df['city'].value_counts(dropna=False).to_dict()}")
    if "night_enabled" in df.columns:
        print(f"night_enabled by city:\n{pd.crosstab(df['city'], df['night_enabled'])}")
    if "experiment_group" in df.columns:
        print(f"experiment_group: {df['experiment_group'].value_counts(dropna=False).to_dict()}")
        print(f"assigned_at: {df['assigned_at'].value_counts(dropna=False).to_dict()}")
    if "signup_date" in df.columns:
        print(f"signup_date range: {df['signup_date'].min()} to {df['signup_date'].max()}")

print("\n=== ORDERS.CSV RAW PROFILE ===")
orders = pd.read_csv(os.path.join(RAW_DIR, "orders.csv"), dtype=str)
print(f"Raw rows: {len(orders):,}")
print(f"Columns: {list(orders.columns)}")
print("\nNull / empty counts:")
for c in orders.columns:
    n_null = orders[c].isna().sum() + (orders[c].fillna("").str.strip() == "").sum()
    if n_null > 0:
        print(f"  {c}: {n_null:,}")

print("\nExact duplicate rows (all columns):", orders.duplicated(keep=False).sum(), "extra rows:", orders.duplicated(keep="first").sum())
print("Duplicate order_id count (all dupes):", orders["order_id"].duplicated(keep=False).sum(), "extra rows:", orders["order_id"].duplicated(keep="first").sum())
print("Unique order_ids:", orders["order_id"].nunique())

print("\nCity raw value counts:")
for val, cnt in orders["city"].value_counts(dropna=False).items():
    print(f"  {repr(val)}: {cnt:,}")

print("\nsource_system value counts:")
print(orders["source_system"].value_counts(dropna=False).to_string())

print("\nstatus value counts:")
print(orders["status"].value_counts(dropna=False).to_string())

print("\nis_test value counts:")
print(orders["is_test"].value_counts(dropna=False).to_string())

print("\npromo_code value counts:")
print(orders["promo_code"].value_counts(dropna=False).to_string())

print("\ndelivery_fee value counts:")
print(orders["delivery_fee"].value_counts(dropna=False).to_string())

print("\npromised_minutes value counts:")
print(orders["promised_minutes"].value_counts(dropna=False).to_string())

print("\nCross-tab status x is_test:")
print(pd.crosstab(orders["status"].fillna("NULL"), orders["is_test"].fillna("NULL")))

print("\nCross-tab source_system x created_at ending in Z:")
has_z = orders["created_at"].fillna("").str.endswith("Z")
has_t = orders["created_at"].fillna("").str.contains("T")
print(pd.crosstab(orders["source_system"].fillna("NULL"), has_z, rownames=["source_system"], colnames=["ends_with_Z"]))
print(pd.crosstab(orders["source_system"].fillna("NULL"), has_t, rownames=["source_system"], colnames=["has_T"]))
print("Any +05:30 or +00:00 offsets:", orders["created_at"].fillna("").str.contains(r"\+").sum())
print("Sample created_at by source_system:")
for ss in orders["source_system"].dropna().unique():
    print(f"  {ss}: {orders.loc[orders['source_system'] == ss, 'created_at'].head(5).tolist()}")
    print(f"    ends_with_Z sample False: {orders.loc[(orders['source_system'] == ss) & (~has_z), 'created_at'].head(3).tolist()}")

# Check duplicates deeply
dup_oids = orders[orders["order_id"].duplicated(keep=False)].sort_values("order_id")
print(f"\n=== DUPLICATE ORDER_ID DEEP DIVE ===")
print(f"Rows sharing an order_id: {len(dup_oids):,}, distinct duplicated order_ids: {dup_oids['order_id'].nunique():,}")
exact_extra = orders.duplicated(keep="first").sum()
oid_extra = orders["order_id"].duplicated(keep="first").sum()
print(f"Exact extra duplicate rows: {exact_extra:,}")
print(f"Extra duplicate order_id rows: {oid_extra:,}")
print(f"Difference (near-duplicate order_ids with differing cols): {oid_extra - exact_extra:,}")

if oid_extra - exact_extra > 0:
    # find order_ids where rows differ
    non_exact_oids = []
    for oid, grp in dup_oids.groupby("order_id"):
        if grp.drop_duplicates().shape[0] > 1:
            non_exact_oids.append(oid)
    print(f"Distinct order_ids with differing column values: {len(non_exact_oids):,}")
    if non_exact_oids:
        print("Sample non-exact duplicate order_ids:")
        print(dup_oids[dup_oids["order_id"].isin(non_exact_oids[:10])].to_string())

# Check duplicates by status & is_test
dup_extra_df = orders[orders["order_id"].duplicated(keep="first")]
print("\nExtra duplicate rows by status x is_test:")
print(pd.crosstab(dup_extra_df["status"].fillna("NULL"), dup_extra_df["is_test"].fillna("NULL")))
print("Extra duplicate rows by source_system:")
print(dup_extra_df["source_system"].value_counts(dropna=False).to_dict())
print("Extra duplicate rows ending with Z:", dup_extra_df["created_at"].fillna("").str.endswith("Z").sum())

# Check near duplicates: same customer, store, created_at, gmv but different order_id?
print("\n=== NEAR DUPLICATES (different order_id, same customer+store+created_at+gmv) ===")
dedup_oid = orders.drop_duplicates(subset=["order_id"], keep="first")
nd_mask = dedup_oid.duplicated(subset=["customer_id", "store_id", "created_at", "gmv"], keep=False)
print(f"Rows matching customer+store+created_at+gmv with different order_id: {nd_mask.sum():,}")
if nd_mask.sum() > 0:
    print(dedup_oid[nd_mask].sort_values(["customer_id", "created_at"]).head(10).to_string())

# Numeric checks
print("\n=== NUMERIC CHECKS (on raw orders) ===")
for col in ["gmv", "discount", "delivery_fee", "promised_minutes", "delivered_minutes"]:
    s = pd.to_numeric(orders[col], errors="coerce")
    bad = orders[col].notna() & (orders[col].str.strip() != "") & s.isna()
    print(f"  {col}: min={s.min()}, max={s.max()}, median={s.median()}, neg={(s<0).sum():,}, zero={(s==0).sum():,}, unparseable={bad.sum():,}")

print("\nGMV sign by status:")
gmv_num = pd.to_numeric(orders["gmv"], errors="coerce")
print(pd.crosstab(orders["status"].fillna("NULL"), pd.cut(gmv_num, bins=[-1e9, -0.001, 0, 1e9], labels=["neg", "zero", "pos"])))

print("\nRefund order_id pattern check:")
ref = orders[orders["status"] == "REFUNDED"]
print(f"Total REFUNDED rows: {len(ref):,}")
print("Sample REFUNDED order_ids:", ref["order_id"].head(10).tolist())
print("REFUNDED ending with -R:", ref["order_id"].str.endswith("-R").sum())
print("Non-REFUNDED ending with -R:", orders[(orders["status"] != "REFUNDED") & orders["order_id"].str.endswith("-R")].shape[0])
# check if every refund links to a DELIVERED base order
base_ids = set(orders[orders["status"] == "DELIVERED"]["order_id"])
ref_base = ref["order_id"].str.replace(r"-R$", "", regex=True)
print("REFUNDED linking to a DELIVERED order_id:", ref_base.isin(base_ids).sum(), "of", len(ref))
print("REFUNDED with duplicate order_id:", ref["order_id"].duplicated(keep="first").sum())
print("REFUNDED with is_test==True:", (ref["is_test"] == "True").sum())
print("REFUNDED rows matching UTC:", ref["created_at"].fillna("").str.endswith("Z").sum())

# Orphan foreign keys
print("\n=== FOREIGN KEY INTEGRITY ===")
cust = set(pd.read_csv(os.path.join(RAW_DIR, "customers.csv"))["customer_id"])
stores = set(pd.read_csv(os.path.join(RAW_DIR, "stores.csv"))["store_id"])
riders = set(pd.read_csv(os.path.join(RAW_DIR, "riders.csv"))["rider_id"])
exp = set(pd.read_csv(os.path.join(RAW_DIR, "experiment_assignment.csv"))["customer_id"])
print(f"Orphan customer_id: {(~orders['customer_id'].isin(cust)).sum():,}")
print(f"Orphan customer_id values (sample): {orders.loc[~orders['customer_id'].isin(cust), 'customer_id'].value_counts().head(10).to_dict()}")
print(f"Orphan store_id: {(~orders['store_id'].isin(stores)).sum():,}")
print(f"Orphan rider_id: {(~orders['rider_id'].isin(riders)).sum():,}")
print(f"Customer in orders but not experiment_assignment: {(~orders['customer_id'].isin(exp)).sum():,}")
print(f"Customer in customers.csv not in experiment_assignment: {len(cust - exp):,}")
print(f"Customer in experiment_assignment not in customers.csv: {len(exp - cust):,}")

# Test orders deep dive
test_df = orders[orders["is_test"] == "True"]
print(f"\n=== TEST ORDERS DEEP DIVE ===")
print(f"is_test == True rows: {len(test_df):,}")
print("Test customer_ids sample:", test_df["customer_id"].value_counts().head(10).to_dict())
print("Test order_ids sample:", test_df["order_id"].head(10).tolist())
print("Any non-is_test rows with TEST/QA/INTERNAL in order_id or customer_id:")
sus_oid = orders[(orders["is_test"] != "True") & orders["order_id"].str.contains("TEST|QA|INT|DUMMY", case=False, na=False)]
sus_cid = orders[(orders["is_test"] != "True") & orders["customer_id"].str.contains("TEST|QA|INT|DUMMY", case=False, na=False)]
print(f"  order_id match: {len(sus_oid):,}, customer_id match: {len(sus_cid):,}")
if len(sus_oid) > 0: print(sus_oid.head(5))
if len(sus_cid) > 0: print(sus_cid.head(5))

# Timestamps & IST conversion
print("\n=== TIMESTAMP & IST BOUNDARY CHECKS ===")
dt_utc_mask = orders["created_at"].fillna("").str.endswith("Z")
raw_utc_count = dt_utc_mask.sum()
print(f"Raw rows with created_at ending in 'Z': {raw_utc_count:,}")
print(f"Raw rows with source_system == 'legacy_pos': {(orders['source_system'] == 'legacy_pos').sum():,}")

ts_utc = pd.to_datetime(orders.loc[dt_utc_mask, "created_at"], utc=True)
ts_ist_from_utc = ts_utc.dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
ts_ist_app = pd.to_datetime(orders.loc[~dt_utc_mask, "created_at"])

ts_ist = pd.Series(pd.NaT, index=orders.index, dtype="datetime64[ns]")
ts_ist.loc[dt_utc_mask] = ts_ist_from_utc
ts_ist.loc[~dt_utc_mask] = ts_ist_app

print(f"Unparseable timestamps: {ts_ist.isna().sum():,}")
print(f"IST timestamp range: {ts_ist.min()} to {ts_ist.max()}")

# Weekly counts
print("\nWeekly delivered (dedup, non-test) row counts:")
clean_mask = (orders["status"] == "DELIVERED") & (orders["is_test"] != "True")
clean_idx = orders[clean_mask].drop_duplicates(subset=["order_id"], keep="first").index
clean_ts = ts_ist.loc[clean_idx]
wk = ((clean_ts - pd.Timestamp("2026-08-03")).dt.days // 7) + 1
print(wk.value_counts().sort_index().to_string())

# Exact boundary checks around 00:00:00 and 04:00:00 IST
print("\nHour distribution (cleaned delivered, all 16 weeks):")
print(clean_ts.dt.hour.value_counts().sort_index().to_string())
print("\nHour distribution (cleaned delivered, since 2026-09-28):")
since_ts = clean_ts[clean_ts >= pd.Timestamp("2026-09-28")]
print(since_ts.dt.hour.value_counts().sort_index().to_string())
exact_04 = since_ts[(since_ts.dt.hour == 4) & (since_ts.dt.minute == 0) & (since_ts.dt.second == 0)]
exact_00 = since_ts[(since_ts.dt.hour == 0) & (since_ts.dt.minute == 0) & (since_ts.dt.second == 0)]
print(f"Exact 00:00:00 IST orders since launch: {len(exact_00):,}")
print(f"Exact 04:00:00 IST orders since launch: {len(exact_04):,}")
print(f"Pre-launch night orders (00:00-04:00 before 2026-09-28): {((clean_ts < pd.Timestamp('2026-09-28')) & (clean_ts.dt.hour < 4)).sum():,}")

