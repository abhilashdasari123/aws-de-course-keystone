"""SQS event source mapping must enable ReportBatchItemFailures."""
import json
import os
import re
from datetime import datetime, timedelta

import boto3

TEXT = {
    "receipt_id", "event_ts", "plaza_id", "vehicle_class", "tag_status",
    "payment_status", "tag_id", "driver_full_name", "driver_bank_account_num",
    "driver_home_address",
}


def validate(body):
    row = json.loads(body)
    if not isinstance(row, dict) or set(row) != TEXT | {"fee"}:
        raise ValueError("Wrong receipt shape")
    if not all(isinstance(row[k], str) and row[k].strip() for k in TEXT):
        raise ValueError("Missing text")
    if type(row["fee"]) is not int or not 0 < row["fee"] <= 100000:
        raise ValueError("Expected whole rupees")
    if not re.fullmatch(r"R\d{3}-\d{2,4}", row["receipt_id"]):
        raise ValueError("Bad receipt ID")
    if datetime.fromisoformat(row["event_ts"]).utcoffset() != timedelta(hours=5, minutes=30):
        raise ValueError("Expected local time with +05:30")
    if row["tag_status"] not in ("Active", "Invalid", "Expired"):
        raise ValueError("Bad tag status")
    if row["payment_status"] not in ("PAID", "DECLINED"):
        raise ValueError("Bad payment status")
    return row  # An unknown plaza is still valid JSON. Glue decides its fate.


def lambda_handler(event, context):
    s3 = boto3.client("s3")
    user = os.environ["USERID"]
    bucket = os.environ.get("TOLL_BUCKET", f"{user}-keystone-toll-lake")
    failures = []
    for message in event["Records"]:
        mid = message["messageId"]
        try:
            row = validate(message["body"])
            # SQS redelivery rewrites this key. A scanner retry has a new message ID.
            s3.put_object(
                Bucket=bucket, Key=f"raw/payments/{mid}.json",
                Body=(json.dumps(row) + "\n").encode(), ContentType="application/json",
            )
            print("landed", mid, row["receipt_id"])
        except Exception as exc:
            # Keep the message body (including synthetic private fields) out of logs.
            print("retry", mid, type(exc).__name__)
            failures.append({"itemIdentifier": mid})
    return {"batchItemFailures": failures}
