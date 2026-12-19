"""Synthetic toll scanner. Test event: {"run": 1} or {"run": 1, "count": 150}."""
import json
import os
import random
from datetime import datetime, timedelta, timezone

import boto3

# (plaza, car, bus, truck) — same numbers as refdata/tariffs.csv
_PLAZAS = (
    ("P01", 80, 150, 200), ("P02", 90, 160, 210), ("P03", 70, 140, 180),
    ("P04", 85, 155, 205), ("P05", 75, 145, 190), ("P06", 72, 142, 185),
    ("P07", 78, 148, 195), ("P08", 82, 152, 202), ("P09", 88, 158, 208),
    ("P10", 92, 162, 215), ("P11", 76, 146, 188), ("P12", 74, 144, 186),
    ("P13", 86, 156, 203), ("P14", 79, 149, 196), ("P15", 81, 151, 201),
)
_VEHICLES = ("Car", "Bus", "Truck")
TARIFF = [(p, v, f) for p, a, b, c in _PLAZAS for v, f in zip(_VEHICLES, (a, b, c))]

DEFAULT_COUNT = 150
MIN_COUNT, MAX_COUNT = 100, 200

# Run 1 only: first dozen teaching receipts (then random traffic through P15).
RUN1_HEAD = [
    ("P01", "Car", 80, "Active", "PAID"),
    ("P02", "Truck", 210, "Active", "PAID"),
    ("P01", "Bus", 150, "Expired", "DECLINED"),
    ("P03", "Car", 70, "Active", "PAID"),
    ("P02", "Car", 90, "Invalid", "DECLINED"),
    ("P01", "Truck", 200, "Active", "PAID"),
    ("P02", "Bus", 160, "Active", "PAID"),
    ("P03", "Truck", 180, "Active", "PAID"),
    ("P03", "Bus", 140, "Active", "DECLINED"),
    ("P01", "Car", 80, "Active", "PAID"),
    ("P99", "Car", 80, "Active", "PAID"),
    ("P02", "Car", 95, "Active", "PAID"),
]


def receipts(run, count=DEFAULT_COUNT):
    if type(run) is not int or not 1 <= run <= 999:
        raise ValueError("run must be 1..999")
    if type(count) is not int or not MIN_COUNT <= count <= MAX_COUNT:
        raise ValueError(f"count must be {MIN_COUNT}..{MAX_COUNT}")
    rng = random.Random(run)
    ist = timezone(timedelta(hours=5, minutes=30))
    start = datetime(2026, 12, 18, 8, tzinfo=ist) + timedelta(seconds=45 * (run - 1))
    rows = []
    for n in range(1, count + 1):
        if run == 1 and n <= len(RUN1_HEAD):
            plaza, vehicle, fee, tag, payment = RUN1_HEAD[n - 1]
        else:
            plaza, vehicle, fee = rng.choice(TARIFF)
            tag = rng.choice(("Active", "Active", "Active", "Expired", "Invalid"))
            payment = rng.choice(("PAID", "PAID", "DECLINED"))
            if rng.random() < 0.05:
                fee += rng.choice((-5, 5, 10))
        rows.append({
            "receipt_id": f"R{run:03d}-{n:04d}",
            "event_ts": (start + timedelta(seconds=n - 1)).isoformat(),
            "plaza_id": plaza,
            "vehicle_class": vehicle,
            "fee": fee,
            "tag_status": tag,
            "payment_status": payment,
            "tag_id": f"DEMO-TAG-{n:04d}",
            "driver_full_name": f"Demo Driver {n:04d}",
            "driver_bank_account_num": f"DEMO-BANK-{n:04d}",
            "driver_home_address": f"Unit {n} Example Street",
        })
    return rows + [rows[0]]


def lambda_handler(event, context):
    run = event["run"]
    count = event.get("count", DEFAULT_COUNT)
    runs = event.get("runs", 1)
    if type(runs) is not int or not 1 <= runs <= 3:
        raise ValueError("runs must be 1, 2 or 3")

    rows = []
    for offset in range(runs):
        rows.extend(receipts(run + offset, count))

    sqs = boto3.client("sqs")
    url = os.environ["QUEUE_URL"]
    batch = []
    for i, row in enumerate(rows):
        print("send", i + 1, row["receipt_id"])
        batch.append({"Id": str(i), "MessageBody": json.dumps(row)})
        if len(batch) == 10:
            sqs.send_message_batch(QueueUrl=url, Entries=batch)
            batch = []
        if context.get_remaining_time_in_millis() < 5000:
            raise TimeoutError("Partial run — replay the same event.")
    if batch:
        sqs.send_message_batch(QueueUrl=url, Entries=batch)

    return {"run": run, "count": count, "sent": len(rows), "unique": runs * count}