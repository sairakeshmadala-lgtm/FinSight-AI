import pandas as pd
import matplotlib.pyplot as plt

import sqlite3

DB_PATH = "finsight.db"

with sqlite3.connect(DB_PATH) as conn:
    df = pd.read_sql_query("SELECT * FROM transactions", conn)

print("\nFINANCIAL TRANSACTION DATA")
print(df)

print("\nDATASET INFORMATION")
df.info()

print("\nTRANSACTION SUMMARY")
print(df.describe())
print("\nDATA CLEANING")

df["date"] = pd.to_datetime(df["date"])

print("\nMissing Values:")
print(df.isnull().sum())

print("\nDuplicate Transactions:")
print(df.duplicated().sum())

print("\nCleaned Data Types:")
print(df.dtypes)
print("\nFINANCIAL ANALYTICS")

total_credit = df[df["transaction_type"] == "Credit"]["amount"].sum()
total_debit = df[df["transaction_type"] == "Debit"]["amount"].sum()

net_balance = total_credit - total_debit

print("Total Credit:", total_credit)
print("Total Debit:", total_debit)
print("Net Balance:", net_balance)

print("\nCATEGORY-WISE SPENDING")
print(
    df[df["transaction_type"] == "Debit"]
    .groupby("category")["amount"]
    .sum()
    .sort_values(ascending=False)
)
print("\nDAILY FINANCIAL TRENDS")

daily_summary = df.groupby(
    ["date", "transaction_type"]
)["amount"].sum().unstack(fill_value=0)

print(daily_summary)
print("\nGENERATING DAILY FINANCIAL CHART")

daily_summary[["Credit", "Debit"]].plot(
    kind="bar",
    figsize=(10, 5),
    title="Daily Credit vs Debit"
)

plt.xlabel("Transaction Date")
plt.ylabel("Amount (INR)")
plt.xticks(rotation=45)
plt.tight_layout()
plt.savefig("outputs/daily_credit_vs_debit.png", dpi=150, bbox_inches="tight")
plt.close()
print("\nCATEGORY-WISE SPENDING CHART")

category_spending = df[df["transaction_type"] == "Debit"].groupby("category")["amount"].sum()

category_spending.plot(
    kind="pie",
    autopct="%1.1f%%",
    figsize=(8, 8),
    title="Category-wise Spending"
)

plt.ylabel("")
plt.tight_layout()
plt.savefig("outputs/category_spending.png", dpi=150, bbox_inches="tight")
plt.close()
df["day_of_week"] = df["date"].dt.day_of_week

customer_summary = df.groupby(
    ["customer_id", "transaction_type"]
)["amount"].sum().unstack(fill_value=0)

print(customer_summary)
