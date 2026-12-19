"""Optional CloudShell driver: python3 stream.py YOUR_USERID 2 5"""
import argparse
import json

import boto3
from botocore.config import Config


def main():
    parser = argparse.ArgumentParser(description="Send consecutive synthetic toll runs.")
    parser.add_argument("userid")
    parser.add_argument("first", type=int, help="First run number")
    parser.add_argument("count", type=int, help="1 to 20 invocations")
    args = parser.parse_args()
    if not (1 <= args.count <= 20 and 1 <= args.first <= 1000 - args.count):
        parser.error("Use 1–20 invocations; run numbers must fit 1–999.")
    client = boto3.client("lambda", region_name="ap-south-1",
                          config=Config(read_timeout=75, retries={"total_max_attempts": 1}))
    for run in range(args.first, args.first + args.count):
        print("Starting", run, flush=True)
        response = client.invoke(
            FunctionName=f"{args.userid}-toll-producer",
            InvocationType="RequestResponse",
            Payload=json.dumps({"run": run}).encode(),
        )
        result = json.load(response["Payload"])
        if response.get("FunctionError") or not result.get("sent"):
            raise RuntimeError(f"Check producer logs before replaying run {run}.")
        print(result, flush=True)


if __name__ == "__main__":
    main()
