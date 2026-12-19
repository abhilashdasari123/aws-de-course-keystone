"""One-time: create IAM access key for abhila using current (trainer) credentials; write ~/.aws profile [abhila]."""
import os
import re
from pathlib import Path

import boto3

USER = "abhila"
CRED_PATH = Path(os.path.expanduser("~/.aws/credentials"))


def main():
    iam = boto3.client("iam")
    keys = iam.list_access_keys(UserName=USER)["AccessKeyMetadata"]
    if len(keys) >= 2:
        oldest = sorted(keys, key=lambda k: k["CreateDate"])[0]["AccessKeyId"]
        iam.delete_access_key(UserName=USER, AccessKeyId=oldest)
        print("deleted oldest access key to make room")

    resp = iam.create_access_key(UserName=USER)
    ak = resp["AccessKey"]["AccessKeyId"]
    sk = resp["AccessKey"]["SecretAccessKey"]

    text = CRED_PATH.read_text(encoding="utf-8") if CRED_PATH.exists() else ""
    text = re.sub(r"\n\[abhila\][\s\S]*?(?=\n\[|\Z)", "\n", text)
    text = text.rstrip() + f"\n\n[abhila]\naws_access_key_id = {ak}\naws_secret_access_key = {sk}\n"
    CRED_PATH.parent.mkdir(parents=True, exist_ok=True)
    CRED_PATH.write_text(text, encoding="utf-8")
    print("wrote [abhila] profile; AccessKeyId =", ak)

    session = boto3.Session(profile_name=USER, region_name="ap-south-1")
    print("verified:", session.client("sts").get_caller_identity()["Arn"])


if __name__ == "__main__":
    main()