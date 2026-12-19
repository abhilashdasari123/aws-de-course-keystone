"""Create/update abhila toll producer Lambda and invoke once."""
from __future__ import annotations

import json

import producer
from deploy_abhila_toll_lab import (
    ACCOUNT,
    REGION,
    ROOT,
    USER,
    create_or_update_function,
    ensure_role,
    session,
    trust_lambda,
    zip_lambda,
)


def main():
    sqs = session().client("sqs")
    iam = session().client("iam")
    lam = session().client("lambda")

    queue_arn = f"arn:aws:sqs:{REGION}:{ACCOUNT}:{USER}-toll-receipts-queue"
    queue_url = sqs.get_queue_url(QueueName=f"{USER}-toll-receipts-queue")["QueueUrl"]

    prod_role = f"{USER}-toll-producer-role"
    print("=== producer IAM ===")
    ensure_role(iam, prod_role, trust_lambda(), [
        {"Effect": "Allow", "Action": "sqs:SendMessage", "Resource": queue_arn},
        {"Effect": "Allow", "Action": [
            "logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents",
        ], "Resource": f"arn:aws:logs:{REGION}:{ACCOUNT}:log-group:/aws/lambda/{USER}-toll-producer*"},
    ])

    prod_fn = f"{USER}-toll-producer"
    prod_zip = zip_lambda(ROOT / "producer.py")
    print("=== producer Lambda ===")
    create_or_update_function(lam, {
        "FunctionName": prod_fn,
        "Runtime": "python3.13",
        "Role": f"arn:aws:iam::{ACCOUNT}:role/{prod_role}",
        "Handler": "lambda_function.lambda_handler",
        "Timeout": 60,
        "MemorySize": 128,
        "Environment": {"Variables": {"QUEUE_URL": queue_url}},
        "Code": {"ZipFile": prod_zip},
    }, prod_zip)

    import time

    for _ in range(30):
        st = lam.get_function(FunctionName=prod_fn)["Configuration"]["State"]
        if st == "Active":
            break
        time.sleep(2)
    else:
        raise SystemExit("Producer Lambda did not become Active")

    payload = {"run": 1, "count": producer.DEFAULT_COUNT}
    print("=== invoke ===", payload)
    resp = lam.invoke(
        FunctionName=prod_fn,
        InvocationType="RequestResponse",
        Payload=json.dumps(payload).encode(),
    )
    body = json.loads(resp["Payload"].read())
    if resp.get("FunctionError"):
        raise SystemExit(f"Lambda error: {body}")
    print("result:", body)

    attrs = sqs.get_queue_attributes(
        QueueUrl=queue_url,
        AttributeNames=["ApproximateNumberOfMessages", "ApproximateNumberOfMessagesNotVisible"],
    )["Attributes"]
    print(
        "queue depth:",
        attrs.get("ApproximateNumberOfMessages"),
        "inflight:",
        attrs.get("ApproximateNumberOfMessagesNotVisible"),
    )


if __name__ == "__main__":
    main()