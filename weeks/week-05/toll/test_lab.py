"""Instructor smoke test: python -B test_lab.py (boto3 + duckdb; no AWS calls)."""
import csv
import io
import json
import os
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

import duckdb

import curate
import ingest
import producer


def sqs_bodies(mock_client):
    out = []
    for call in mock_client.send_message_batch.call_args_list:
        for entry in call.kwargs["Entries"]:
            out.append(entry["MessageBody"])
    return out


class TollLab(unittest.TestCase):
    def test_multi_run(self):
        context = Mock()
        context.get_remaining_time_in_millis.return_value = 60000
        count = producer.MIN_COUNT
        with patch("boto3.client") as client, patch.dict(os.environ, QUEUE_URL="mock"):
            summary = producer.lambda_handler({"run": 2, "runs": 3, "count": count}, context)
            self.assertEqual(summary["sent"], 3 * (count + 1))
            self.assertEqual(summary["unique"], 3 * count)
            ids = {json.loads(b)["receipt_id"] for b in sqs_bodies(client.return_value)}
            self.assertEqual(len(ids), 3 * count)

    def test_queue_to_bronze(self):
        client = Mock()
        context = Mock()
        context.get_remaining_time_in_millis.return_value = 60000
        with (patch("boto3.client", return_value=client), redirect_stdout(io.StringIO()) as logs,
              patch.dict(os.environ, QUEUE_URL="mock", USERID="learner")):
            summary = producer.lambda_handler({"run": 1, "count": 100}, context)
            self.assertEqual(summary["sent"], 101)
            bodies = sqs_bodies(client)
            self.assertEqual(bodies[0], bodies[-1])
            batch = [{"messageId": str(i), "body": b} for i, b in enumerate(bodies)]
            batch.insert(1, {"messageId": "broken", "body": "{}"})
            result = ingest.lambda_handler({"Records": batch}, context)
            self.assertEqual(result, {"batchItemFailures": [{"itemIdentifier": "broken"}]})
            self.assertEqual(client.put_object.call_count, 101)
            self.assertNotIn("DEMO-BANK", logs.getvalue())

    def test_deterministic(self):
        self.assertEqual(producer.receipts(3, 120), producer.receipts(3, 120))

    def test_reconciliation(self):
        with duckdb.connect() as db:
            with Path(__file__).with_name("tariffs.csv").open(encoding="utf-8-sig") as file:
                rates = list(csv.reader(file))[1:]
            db.execute(
                "CREATE TABLE tariffs(plaza_id varchar, plaza_name varchar, "
                "vehicle_class varchar, expected_fee bigint)"
            )
            db.executemany(
                "INSERT INTO tariffs VALUES (?,?,?,?)",
                [(r[0], r[1], r[3], int(r[4])) for r in rates],
            )
            rows = producer.receipts(1, 100)
            cols = [k + (" bigint" if k == "fee" else " varchar") for k in rows[0]]
            db.execute("CREATE TABLE bronze (" + ",".join(cols) + ")")
            db.execute("CREATE VIEW passes AS SELECT DISTINCT * FROM bronze")
            for name, sql in (
                ("classified", curate.CLASSIFY),
                ("silver", curate.SILVER),
                ("review", curate.REVIEW),
                ("gold", curate.GOLD),
            ):
                db.execute(f"CREATE VIEW {name} AS {sql}")
            records = [ingest.validate(json.dumps(r)) for r in rows]
            db.executemany(
                "INSERT INTO bronze VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                [list(r.values()) for r in records],
            )
            unique = len({r["receipt_id"] for r in rows})
            silver = db.execute("SELECT count(*) FROM silver").fetchone()[0]
            review = db.execute("SELECT count(*) FROM review").fetchone()[0]
            self.assertEqual(silver + review, unique)
            self.assertEqual(
                db.execute("SELECT count(*) FROM review WHERE plaza_id = 'P99'").fetchone()[0],
                1,
            )


if __name__ == "__main__":
    unittest.main()