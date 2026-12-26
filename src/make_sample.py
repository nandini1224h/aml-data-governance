"""Step 0 (optional): make a small sample in the IBM AML file layout.

Use this to try the pipeline without downloading anything. Every value is
invented. To use the IBM data instead, put its two files in data/source/ as
transactions.csv and accounts.csv and skip this step.
"""
import csv
import random
from datetime import datetime, timedelta

from config import SOURCE

N_ENTITIES, N_ACCOUNTS, N_TXNS = 2_000, 5_000, 100_000
CURRENCIES = {"US Dollar": 1.0, "Euro": 0.98, "UK Pound": 0.86, "Rupee": 79.8, "Yen": 140.0}
FORMATS = ["Cheque", "Credit Card", "ACH", "Cash", "Wire", "Reinvestment"]


def main():
    random.seed(42)
    SOURCE.mkdir(parents=True, exist_ok=True)
    if (SOURCE / "transactions.csv").exists():
        raise SystemExit("data/source/transactions.csv already exists. Remove it first to make a new sample.")

    accounts = []
    with open(SOURCE / "accounts.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Bank Name", "Bank ID", "Account Number", "Entity ID", "Entity Name"])
        for i in range(N_ACCOUNTS):
            bank = random.randint(1, 60)
            entity = random.randint(1, N_ENTITIES)
            kind = ["Corporation", "Sole Proprietorship", "Partnership"][entity % 3]
            number = f"8{i:08X}"
            # each account has a home currency and its own typical amount
            accounts.append((bank, number, random.choice(list(CURRENCIES)), random.lognormvariate(6, 1)))
            w.writerow([f"Sample Bank #{bank}", bank, number, f"E{entity:06d}", f"{kind} #{entity}"])

    with open(SOURCE / "transactions.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Timestamp", "From Bank", "Account", "To Bank", "Account", "Amount Received",
                    "Receiving Currency", "Amount Paid", "Payment Currency", "Payment Format", "Is Laundering"])
        for _ in range(N_TXNS):
            src, dst = random.choice(accounts), random.choice(accounts)
            when = datetime(2022, 9, 1) + timedelta(minutes=random.randrange(10 * 24 * 60))
            paid_cur = src[2]
            recv_cur = random.choice(list(CURRENCIES)) if random.random() < 0.05 else paid_cur
            paid = round(src[3] * random.lognormvariate(0, 1.2) * CURRENCIES[paid_cur], 2) + 0.01
            recv = paid if recv_cur == paid_cur else paid / CURRENCIES[paid_cur] * CURRENCIES[recv_cur]
            w.writerow([when.strftime("%Y/%m/%d %H:%M"), f"{src[0]:03d}", src[1], f"{dst[0]:03d}", dst[1],
                        f"{recv:.2f}", recv_cur, f"{paid:.2f}", paid_cur, random.choice(FORMATS),
                        int(random.random() < 0.001)])
    print(f"Sample written: {N_TXNS:,} transactions, {N_ACCOUNTS:,} accounts")


if __name__ == "__main__":
    main()
