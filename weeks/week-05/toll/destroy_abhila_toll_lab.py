"""
Delete Week 05 toll-lake lab resources for userid abhila (profile [abhila]).
Follows Day 05 cleanup ordering; does not touch shared account defaults or other students.
"""
from __future__ import annotations

import time

import boto3
from botocore.exceptions import ClientError

from deploy_abhila_toll_lab import ACCOUNT, BUCKET, REGION, USER, session

CURATED_DB = f"de_{USER}_toll_curated"
RAW_DB = f"de_{USER}_toll_raw"
RESULTS_BUCKET = "aws-de-keystone-athena-results"
SILVER_ARN = f"arn:aws:s3:::{BUCKET}/curated/trip_receipts/"
FILTER_NAME = f"{USER}-toll-hyderabad-desk"

INGEST_FN = f"{USER}-toll-raw-ingest-lambda"
PROD_FN = f"{USER}-toll-producer"
QUEUE_MAIN = f"{USER}-toll-receipts-queue"
QUEUE_DLQ = f"{USER}-toll-receipts-dlq"
CRAWLER = f"{USER}-toll-raw-crawler"
JOB = f"{USER}-toll-curate-job"
WORKFLOW = f"{USER}-toll-close"

ROLES = [
    f"{USER}-toll-producer-role",
    f"{USER}-toll-ingest-role",
    f"{USER}-toll-glue-role",
    f"{USER}-lf-toll-role",
    f"{USER}-toll-analyst-role",
    f"{USER}-toll-support-role",
]

WORKGROUPS = [f"wg_{USER}_toll_analyst", f"wg_{USER}_toll_support"]

ANALYST_ARN = f"arn:aws:iam::{ACCOUNT}:role/{USER}-toll-analyst-role"
SUPPORT_ARN = f"arn:aws:iam::{ACCOUNT}:role/{USER}-toll-support-role"


def swallow(code: str | tuple[str, ...], fn, *a, **kw):
    try:
        fn(*a, **kw)
        return True
    except ClientError as e:
        c = e.response["Error"]["Code"]
        if c in (code if isinstance(code, tuple) else (code,)):
            return False
        raise


def wait_lf(fn, attempts=12, delay=5):
    for i in range(attempts):
        try:
            return fn()
        except ClientError as e:
            if e.response["Error"]["Code"] == "InvalidInputException" and i < attempts - 1:
                time.sleep(delay)
                continue
            raise


def empty_bucket(s3, bucket: str):
    try:
        s3.head_bucket(Bucket=bucket)
    except ClientError as e:
        if e.response["Error"]["Code"] in ("404", "NoSuchBucket", "403"):
            print(f"  bucket absent: {bucket}")
            return
    paginator = s3.get_paginator("list_object_versions")
    deleted = 0
    try:
        for page in paginator.paginate(Bucket=bucket):
            objs = []
            for ver in page.get("Versions", []):
                objs.append({"Key": ver["Key"], "VersionId": ver["VersionId"]})
            for marker in page.get("DeleteMarkers", []):
                objs.append({"Key": marker["Key"], "VersionId": marker["VersionId"]})
            if objs:
                s3.delete_objects(Bucket=bucket, Delete={"Objects": objs, "Quiet": True})
                deleted += len(objs)
    except ClientError as e:
        if e.response["Error"]["Code"] != "NoSuchBucket":
            # bucket may not have versioning
            pass
    paginator = s3.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket):
        objs = [{"Key": o["Key"]} for o in page.get("Contents", [])]
        if objs:
            s3.delete_objects(Bucket=bucket, Delete={"Objects": objs, "Quiet": True})
            deleted += len(objs)
    swallow("NoSuchBucket", s3.delete_bucket, Bucket=bucket)
    print(f"  emptied/deleted bucket {bucket} (~{deleted} objects)")


def empty_prefix(s3, bucket: str, prefix: str):
    paginator = s3.get_paginator("list_objects_v2")
    n = 0
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        objs = [{"Key": o["Key"]} for o in page.get("Contents", [])]
        if objs:
            s3.delete_objects(Bucket=bucket, Delete={"Objects": objs, "Quiet": True})
            n += len(objs)
    if n:
        print(f"  removed {n} objects under s3://{bucket}/{prefix}")


def delete_role(iam, name: str):
    swallow("NoSuchEntity", iam.delete_role_policy, RoleName=name, PolicyName=f"{name}-access")
    swallow("NoSuchEntity", iam.delete_role, RoleName=name)
    print(f"  role removed (or absent): {name}")


def main():
    print("caller", session().client("sts").get_caller_identity()["Arn"])
    lam = session().client("lambda")
    sqs = session().client("sqs")
    glue = session().client("glue")
    iam = session().client("iam")
    lf = session().client("lakeformation")
    athena = session().client("athena")
    s3 = session().client("s3")
    logs = session().client("logs")

    queue_arn = f"arn:aws:sqs:{REGION}:{ACCOUNT}:{QUEUE_MAIN}"

    print("\n=== 1: stop ingestion ===")
    for m in lam.list_event_source_mappings(FunctionName=INGEST_FN).get("EventSourceMappings", []):
        uuid = m["UUID"]
        if not m.get("State") == "Disabled":
            lam.update_event_source_mapping(UUID=uuid, Enabled=False)
            print("  disabled mapping", uuid)
    time.sleep(5)
    try:
        url = sqs.get_queue_url(QueueName=QUEUE_MAIN)["QueueUrl"]
        for _ in range(24):
            a = sqs.get_queue_attributes(
                QueueUrl=url,
                AttributeNames=["ApproximateNumberOfMessages", "ApproximateNumberOfMessagesNotVisible"],
            )["Attributes"]
            if int(a.get("ApproximateNumberOfMessages", 0)) == 0 and int(
                a.get("ApproximateNumberOfMessagesNotVisible", 0)
            ) == 0:
                break
            time.sleep(5)
    except ClientError:
        pass

    print("\n=== 2: Lambda + SQS ===")
    for m in lam.list_event_source_mappings(FunctionName=INGEST_FN).get("EventSourceMappings", []):
        uuid = m["UUID"]
        for attempt in range(24):
            try:
                lam.delete_event_source_mapping(UUID=uuid)
                print("  deleted mapping", uuid)
                break
            except ClientError as e:
                code = e.response["Error"]["Code"]
                if code == "ResourceNotFoundException":
                    break
                if code == "ResourceInUseException" and attempt < 23:
                    time.sleep(5)
                    continue
                raise
    for fn in (INGEST_FN, PROD_FN):
        swallow("ResourceNotFoundException", lam.delete_function, FunctionName=fn)
        print("  lambda removed:", fn)
    for qname in (QUEUE_MAIN, QUEUE_DLQ):
        try:
            url = sqs.get_queue_url(QueueName=qname)["QueueUrl"]
            sqs.delete_queue(QueueUrl=url)
            print("  queue deleted:", qname)
        except ClientError as e:
            if e.response["Error"]["Code"] != "AWS.SimpleQueueService.NonExistentQueue":
                raise
            print("  queue absent:", qname)

    print("\n=== 3: Glue workflow (if any) ===")
    try:
        wf = glue.get_workflow(Name=WORKFLOW)
        for trig in wf.get("Workflow", {}).get("Triggers", []) or []:
            swallow("EntityNotFoundException", glue.delete_trigger, Name=trig["Name"])
            print("  trigger deleted:", trig["Name"])
    except ClientError as e:
        if e.response["Error"]["Code"] != "EntityNotFoundException":
            raise
    swallow("EntityNotFoundException", glue.delete_workflow, Name=WORKFLOW)
    print("  workflow removed or absent:", WORKFLOW)

    print("\n=== 4: stop Glue job / crawler ===")
    try:
        runs = glue.get_job_runs(JobName=JOB, MaxResults=5).get("JobRuns", [])
        for r in runs:
            if r["JobRunState"] in ("RUNNING", "STARTING", "STOPPING"):
                glue.batch_stop_job_run(JobName=JOB, JobRunIds=[r["Id"]])
                print("  stopped job run", r["Id"])
    except ClientError:
        pass
    try:
        glue.stop_crawler(Name=CRAWLER)
    except ClientError:
        pass
    for _ in range(18):
        try:
            st = glue.get_crawler(Name=CRAWLER)["Crawler"]["State"]
            if st == "READY":
                break
        except ClientError:
            break
        time.sleep(5)

    print("\n=== 5: Lake Formation ===")
    for principal, resource, perms in (
        (SUPPORT_ARN, {"DataCellsFilter": {
            "TableCatalogId": ACCOUNT, "DatabaseName": CURATED_DB,
            "TableName": "trip_receipts", "Name": FILTER_NAME,
        }}, ["SELECT"]),
        (ANALYST_ARN, {"Table": {
            "CatalogId": ACCOUNT, "DatabaseName": CURATED_DB, "Name": "trip_receipts",
        }}, ["SELECT"]),
        (ANALYST_ARN, {"Database": {"CatalogId": ACCOUNT, "Name": CURATED_DB}}, ["DESCRIBE"]),
        (SUPPORT_ARN, {"Database": {"CatalogId": ACCOUNT, "Name": CURATED_DB}}, ["DESCRIBE"]),
    ):
        swallow(
            ("EntityNotFoundException", "InvalidInputException"),
            lf.revoke_permissions,
            Principal={"DataLakePrincipalIdentifier": principal},
            Resource=resource,
            Permissions=perms,
        )
    swallow(
        ("EntityNotFoundException", "InvalidInputException"),
        lf.delete_data_cells_filter,
        TableCatalogId=ACCOUNT,
        DatabaseName=CURATED_DB,
        TableName="trip_receipts",
        Name=FILTER_NAME,
    )
    print("  LF grants/filter revoked or absent")
    if swallow(
        ("InvalidInputException", "EntityNotFoundException"),
        lf.deregister_resource,
        ResourceArn=SILVER_ARN,
    ):
        print("  deregistered Silver location")
    else:
        print("  Silver location already deregistered or absent")

    print("\n=== 6: Glue job, crawler, tables, databases ===")
    swallow("EntityNotFoundException", glue.delete_job, JobName=JOB)
    print("  job removed:", JOB)
    swallow("EntityNotFoundException", glue.delete_crawler, Name=CRAWLER)
    print("  crawler removed:", CRAWLER)

    for db in (CURATED_DB, RAW_DB):
        try:
            for t in glue.get_tables(DatabaseName=db).get("TableList", []):
                swallow("EntityNotFoundException", glue.delete_table, DatabaseName=db, Name=t["Name"])
                print(f"  table deleted {db}.{t['Name']}")
        except ClientError as e:
            if e.response["Error"]["Code"] != "EntityNotFoundException":
                print(f"  skip tables {db}:", e.response["Error"]["Code"])
        if swallow(
            ("EntityNotFoundException", "AccessDeniedException"),
            glue.delete_database,
            Name=db,
        ):
            print("  database removed:", db)
        else:
            print(f"  database {db}: empty tables removed; DeleteDatabase denied (trainer cleanup)")

    print("\n=== 7: Athena workgroups ===")
    for wg in WORKGROUPS:
        swallow(
            ("InvalidRequestException", "ResourceNotFoundException"),
            athena.delete_work_group,
            WorkGroup=wg,
            RecursiveDeleteOption=True,
        )
        print("  workgroup removed or absent:", wg)

    print("\n=== 8: S3 lake + query results prefix ===")
    empty_bucket(s3, BUCKET)
    empty_prefix(s3, RESULTS_BUCKET, f"query-results/{USER}/toll/")

    print("\n=== 9: CloudWatch log groups ===")
    for lg in (
        f"/aws/lambda/{PROD_FN}",
        f"/aws/lambda/{INGEST_FN}",
        f"/aws-glue/{USER}-toll",
    ):
        swallow("ResourceNotFoundException", logs.delete_log_group, logGroupName=lg)
    # crawler logs may be shared; delete only student-prefixed if present
    for resp in logs.describe_log_groups(logGroupNamePrefix=f"/aws-glue/crawlers/{CRAWLER}").get("logGroups", []):
        swallow("ResourceNotFoundException", logs.delete_log_group, logGroupName=resp["logGroupName"])
    print("  lambda/glue log groups cleaned (best effort)")

    print("\n=== 10: IAM roles ===")
    time.sleep(10)
    for role in ROLES:
        delete_role(iam, role)

    print("\n=== DONE: toll-lake teardown for", USER, "===")


if __name__ == "__main__":
    main()