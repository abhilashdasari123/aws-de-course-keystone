"""
Deploy Week 05 Day 03 + Day 04 toll lab for userid abhila.
Uses AWS profile [abhila] only. Run: python deploy_abhila_toll_lab.py
"""
from __future__ import annotations

import json
import os
import time
import zipfile
from io import BytesIO
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

import producer

USER = "abhila"
REGION = "ap-south-1"
ACCOUNT = "275214305800"
ROOT = Path(__file__).resolve().parent
BUCKET = f"{USER}-keystone-toll-lake"
BOUNDARY = f"arn:aws:iam::{ACCOUNT}:policy/keystone-boundary-{USER}"


def session():
    return boto3.Session(profile_name=USER, region_name=REGION)


def policy_doc(statements):
    return json.dumps({"Version": "2012-10-17", "Statement": statements})


def trust_lambda():
    return policy_doc([{
        "Effect": "Allow",
        "Principal": {"Service": "lambda.amazonaws.com"},
        "Action": "sts:AssumeRole",
    }])


def trust_glue():
    return policy_doc([{
        "Effect": "Allow",
        "Principal": {"Service": "glue.amazonaws.com"},
        "Action": "sts:AssumeRole",
    }])


def ensure_role(iam, role_name, trust, inline_statements):
    try:
        iam.get_role(RoleName=role_name)
        print(f"  role exists: {role_name}")
    except ClientError as e:
        if e.response["Error"]["Code"] != "NoSuchEntity":
            raise
        iam.create_role(
            RoleName=role_name,
            AssumeRolePolicyDocument=trust,
            PermissionsBoundary=BOUNDARY,
            Tags=[{"Key": "userid", "Value": USER}],
        )
        print(f"  created role: {role_name}")
        time.sleep(15)
    iam.put_role_policy(
        RoleName=role_name,
        PolicyName=f"{role_name}-access",
        PolicyDocument=policy_doc(inline_statements),
    )


def zip_lambda(py_path: Path) -> bytes:
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(py_path, "lambda_function.py")
    return buf.getvalue()


def create_or_update_function(lam, fn_kw: dict, zip_bytes: bytes):
    name = fn_kw["FunctionName"]
    try:
        lam.get_function(FunctionName=name)
        exists = True
    except ClientError as e:
        if e.response["Error"]["Code"] != "ResourceNotFoundException":
            raise
        exists = False
    if not exists:
        for attempt in range(8):
            try:
                lam.create_function(**fn_kw)
                print("  created", name)
                return
            except ClientError as e:
                code = e.response["Error"]["Code"]
                if code == "ResourceConflictException":
                    exists = True
                    break
                if code == "InvalidParameterValueException" and attempt < 7:
                    time.sleep(10)
                    continue
                raise
    lam.update_function_code(FunctionName=name, ZipFile=zip_bytes)
    for _ in range(30):
        st = lam.get_function(FunctionName=name)["Configuration"].get("LastUpdateStatus")
        if st == "Successful":
            break
        if st == "Failed":
            raise RuntimeError(f"Lambda update failed for {name}")
        time.sleep(2)
    cfg = {k: fn_kw[k] for k in ("Role", "Handler", "Timeout", "MemorySize", "Environment", "Runtime") if k in fn_kw}
    for _ in range(30):
        try:
            lam.update_function_configuration(FunctionName=name, **cfg)
            break
        except ClientError as e:
            if e.response["Error"]["Code"] == "ResourceConflictException":
                time.sleep(2)
                continue
            raise
    print("  updated", name)


def main():
    sts = session().client("sts")
    print("caller", sts.get_caller_identity()["Arn"])
    assert USER in sts.get_caller_identity()["Arn"]

    s3 = session().client("s3")
    sqs = session().client("sqs")
    iam = session().client("iam")
    lam = session().client("lambda")
    glue = session().client("glue")
    athena = session().client("athena")

    queue_arn = f"arn:aws:sqs:{REGION}:{ACCOUNT}:{USER}-toll-receipts-queue"
    dlq_arn = f"arn:aws:sqs:{REGION}:{ACCOUNT}:{USER}-toll-receipts-dlq"
    lake_arn = f"arn:aws:s3:::{BUCKET}"
    lake_prefix = f"{lake_arn}/*"

    # --- Day 3 A: bucket + tariffs ---
    print("\n=== Day 3 A: S3 ===")
    try:
        s3.create_bucket(
            Bucket=BUCKET,
            CreateBucketConfiguration={"LocationConstraint": REGION},
        )
        print("  created bucket", BUCKET)
    except ClientError as e:
        if e.response["Error"]["Code"] not in ("BucketAlreadyOwnedByYou", "BucketAlreadyExists"):
            raise
        print("  bucket ok", BUCKET)
    tariffs = ROOT / "tariffs.csv"
    s3.upload_file(str(tariffs), BUCKET, "refdata/tariffs.csv")
    print("  uploaded refdata/tariffs.csv")

    # --- Day 3 B: SQS ---
    print("\n=== Day 3 B: SQS ===")
    try:
        sqs.create_queue(
            QueueName=f"{USER}-toll-receipts-dlq",
            Attributes={"MessageRetentionPeriod": "1209600"},
        )
    except ClientError:
        pass
    dlq_url = sqs.get_queue_url(QueueName=f"{USER}-toll-receipts-dlq")["QueueUrl"]
    redrive = json.dumps({"deadLetterTargetArn": dlq_arn, "maxReceiveCount": "5"})
    try:
        sqs.create_queue(
            QueueName=f"{USER}-toll-receipts-queue",
            Attributes={"VisibilityTimeout": "90", "RedrivePolicy": redrive},
        )
    except ClientError:
        sqs.set_queue_attributes(
            QueueUrl=sqs.get_queue_url(QueueName=f"{USER}-toll-receipts-queue")["QueueUrl"],
            Attributes={"VisibilityTimeout": "90", "RedrivePolicy": redrive},
        )
    queue_url = sqs.get_queue_url(QueueName=f"{USER}-toll-receipts-queue")["QueueUrl"]
    print("  queue_url", queue_url)

    # --- Day 3 C: producer ---
    print("\n=== Day 3 C: producer ===")
    prod_role = f"{USER}-toll-producer-role"
    ensure_role(iam, prod_role, trust_lambda(), [
        {"Effect": "Allow", "Action": "sqs:SendMessage", "Resource": queue_arn},
        {"Effect": "Allow", "Action": ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"],
         "Resource": f"arn:aws:logs:{REGION}:{ACCOUNT}:log-group:/aws/lambda/{USER}-toll-producer*"},
    ])
    prod_fn = f"{USER}-toll-producer"
    prod_zip = zip_lambda(ROOT / "producer.py")
    prod_kw = dict(
        FunctionName=prod_fn,
        Runtime="python3.13",
        Role=f"arn:aws:iam::{ACCOUNT}:role/{prod_role}",
        Handler="lambda_function.lambda_handler",
        Timeout=60,
        MemorySize=128,
        Environment={"Variables": {"QUEUE_URL": queue_url}},
        Code={"ZipFile": prod_zip},
    )
    create_or_update_function(lam, prod_kw, prod_zip)

    # --- Day 3 D: ingest ---
    print("\n=== Day 3 D: ingest ===")
    ing_role = f"{USER}-toll-ingest-role"
    ensure_role(iam, ing_role, trust_lambda(), [
        {"Effect": "Allow",
         "Action": ["sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:GetQueueAttributes"],
         "Resource": queue_arn},
        {"Effect": "Allow", "Action": "s3:PutObject",
         "Resource": f"{lake_arn}/raw/payments/*"},
        {"Effect": "Allow", "Action": ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"],
         "Resource": f"arn:aws:logs:{REGION}:{ACCOUNT}:log-group:/aws/lambda/{USER}-toll-raw-ingest-lambda*"},
    ])
    ing_fn = f"{USER}-toll-raw-ingest-lambda"
    ing_zip = zip_lambda(ROOT / "ingest.py")
    ing_kw = dict(
        FunctionName=ing_fn,
        Runtime="python3.13",
        Role=f"arn:aws:iam::{ACCOUNT}:role/{ing_role}",
        Handler="lambda_function.lambda_handler",
        Timeout=15,
        MemorySize=128,
        Environment={"Variables": {"USERID": USER, "TOLL_BUCKET": BUCKET}},
        Code={"ZipFile": ing_zip},
    )
    create_or_update_function(lam, ing_kw, ing_zip)

    mappings = lam.list_event_source_mappings(FunctionName=ing_fn).get("EventSourceMappings", [])
    if not any(m.get("EventSourceArn") == queue_arn for m in mappings):
        for attempt in range(8):
            try:
                lam.create_event_source_mapping(
                    EventSourceArn=queue_arn,
                    FunctionName=ing_fn,
                    BatchSize=5,
                    MaximumBatchingWindowInSeconds=0,
                    FunctionResponseTypes=["ReportBatchItemFailures"],
                    Enabled=True,
                )
                print("  event source mapping created")
                break
            except ClientError as e:
                if e.response["Error"]["Code"] == "InvalidParameterValueException" and attempt < 7:
                    time.sleep(10)
                    continue
                raise
    else:
        print("  event source mapping exists")

    # purge queue then invoke producer fresh
    attrs = sqs.get_queue_attributes(QueueUrl=queue_url, AttributeNames=["ApproximateNumberOfMessages"])
    if int(attrs["Attributes"].get("ApproximateNumberOfMessages", 0)):
        sqs.purge_queue(QueueUrl=queue_url)
        print("  purged queue; waiting 60s…")
        time.sleep(60)
    prod_payload = {"run": 1, "count": producer.DEFAULT_COUNT}
    print(f"  invoking producer run=1 count={producer.DEFAULT_COUNT} (batched SQS)…")
    lam.invoke(
        FunctionName=prod_fn,
        InvocationType="Event",
        Payload=json.dumps(prod_payload).encode(),
    )
    expect_bronze = producer.DEFAULT_COUNT + 1
    for i in range(40):
        time.sleep(5)
        q = sqs.get_queue_attributes(
            QueueUrl=queue_url,
            AttributeNames=["ApproximateNumberOfMessages", "ApproximateNumberOfMessagesNotVisible"],
        )["Attributes"]
        visible = int(q.get("ApproximateNumberOfMessages", 0))
        inflight = int(q.get("ApproximateNumberOfMessagesNotVisible", 0))
        objs = s3.list_objects_v2(Bucket=BUCKET, Prefix="raw/payments/").get("KeyCount", 0)
        print(f"  wait {i*5}s queue={visible} inflight={inflight} s3_objects={objs}")
        if visible == 0 and inflight == 0 and objs >= expect_bronze:
            break
    objs = s3.list_objects_v2(Bucket=BUCKET, Prefix="raw/payments/").get("KeyCount", 0)
    print(f"  bronze object count: {objs}")

    # --- Day 4: catalog ---
    print("\n=== Day 4: Glue catalog ===")
    for db in (f"de_{USER}_toll_raw", f"de_{USER}_toll_curated"):
        try:
            glue.create_database(DatabaseInput={"Name": db})
            print("  created db", db)
        except ClientError as e:
            if e.response["Error"]["Code"] != "AlreadyExistsException":
                raise
            print("  db ok", db)

    glue_role = f"{USER}-toll-glue-role"
    raw_cat = [
        f"arn:aws:glue:{REGION}:{ACCOUNT}:catalog",
        f"arn:aws:glue:{REGION}:{ACCOUNT}:database/de_{USER}_toll_raw",
        f"arn:aws:glue:{REGION}:{ACCOUNT}:table/de_{USER}_toll_raw/*",
    ]
    write_dirs = ["raw", "refdata", "stage", "curated", "analytics", "review", "temp", "scripts"]
    ensure_role(iam, glue_role, trust_glue(), [
        {"Effect": "Allow", "Action": ["s3:ListBucket", "s3:GetBucketLocation", "s3:ListBucketMultipartUploads"],
         "Resource": lake_arn},
        {"Effect": "Allow", "Action": "s3:GetObject", "Resource": lake_prefix},
        {"Effect": "Allow",
         "Action": ["s3:PutObject", "s3:DeleteObject", "s3:AbortMultipartUpload", "s3:ListMultipartUploadParts"],
         "Resource": [f"{lake_arn}/{d}/*" for d in write_dirs]},
        {"Effect": "Allow",
         "Action": ["glue:GetDatabase", "glue:GetTable", "glue:GetTables", "glue:GetPartitions",
                    "glue:GetPartition", "glue:BatchGetPartition", "glue:CreateTable", "glue:UpdateTable",
                    "glue:CreatePartition", "glue:BatchCreatePartition", "glue:UpdatePartition",
                    "glue:BatchUpdatePartition"],
         "Resource": raw_cat},
        {"Effect": "Allow",
         "Action": ["glue:GetJob", "glue:GetJobRun", "glue:GetJobBookmark"],
         "Resource": f"arn:aws:glue:{REGION}:{ACCOUNT}:job/{USER}-toll-curate-job"},
        {"Effect": "Allow", "Action": ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"],
         "Resource": [
             f"arn:aws:logs:{REGION}:{ACCOUNT}:log-group:/aws-glue/{USER}-toll*",
             f"arn:aws:logs:{REGION}:{ACCOUNT}:log-group:/aws-glue/crawlers*",
         ]},
    ])

    tariffs_table = {
            "Name": "tariffs",
            "StorageDescriptor": {
                "Columns": [
                    {"Name": "plaza_id", "Type": "string"},
                    {"Name": "plaza_name", "Type": "string"},
                    {"Name": "state", "Type": "string"},
                    {"Name": "vehicle_class", "Type": "string"},
                    {"Name": "expected_fee", "Type": "bigint"},
                ],
                "Location": f"s3://{BUCKET}/refdata/",
                "InputFormat": "org.apache.hadoop.mapred.TextInputFormat",
                "OutputFormat": "org.apache.hadoop.hive.ql.io.HiveIgnoreKeyTextOutputFormat",
                "SerdeInfo": {
                    "SerializationLibrary": "org.apache.hadoop.hive.serde2.lazy.LazySimpleSerDe",
                    "Parameters": {"field.delim": ","},
                },
            },
            "TableType": "EXTERNAL_TABLE",
            "Parameters": {"skip.header.line.count": "1", "classification": "csv"},
        }
    try:
        glue.create_table(DatabaseName=f"de_{USER}_toll_raw", TableInput=tariffs_table)
    except ClientError as e:
        if e.response["Error"]["Code"] != "AlreadyExistsException":
            raise
        glue.update_table(DatabaseName=f"de_{USER}_toll_raw", TableInput=tariffs_table)
    print("  table tariffs")

    crawler = f"{USER}-toll-raw-crawler"
    try:
        glue.create_crawler(
            Name=crawler,
            Role=f"arn:aws:iam::{ACCOUNT}:role/{glue_role}",
            DatabaseName=f"de_{USER}_toll_raw",
            Targets={"S3Targets": [{"Path": f"s3://{BUCKET}/raw/payments/"}]},
        )
        print("  created crawler")
    except ClientError as e:
        if e.response["Error"]["Code"] != "AlreadyExistsException":
            raise
        glue.update_crawler(
            Name=crawler,
            Role=f"arn:aws:iam::{ACCOUNT}:role/{glue_role}",
            DatabaseName=f"de_{USER}_toll_raw",
            Targets={"S3Targets": [{"Path": f"s3://{BUCKET}/raw/payments/"}]},
        )
        print("  updated crawler")
    glue.start_crawler(Name=crawler)
    print("  crawler started; waiting…")
    for _ in range(30):
        time.sleep(10)
        st = glue.get_crawler(Name=crawler)["Crawler"]["State"]
        last = glue.get_crawler(Name=crawler)["Crawler"].get("LastCrawl", {}).get("Status")
        print("  crawler", st, last)
        if st == "READY" and last in ("SUCCEEDED", "COMPLETED", None):
            break

    # payments table fallback if crawler named differently
    try:
        glue.get_table(DatabaseName=f"de_{USER}_toll_raw", Name="payments")
    except ClientError:
        glue.create_table(
            DatabaseName=f"de_{USER}_toll_raw",
            TableInput={
                "Name": "payments",
                "StorageDescriptor": {
                    "Columns": [
                        {"Name": "receipt_id", "Type": "string"},
                        {"Name": "event_ts", "Type": "string"},
                        {"Name": "plaza_id", "Type": "string"},
                        {"Name": "vehicle_class", "Type": "string"},
                        {"Name": "fee", "Type": "bigint"},
                        {"Name": "tag_status", "Type": "string"},
                        {"Name": "payment_status", "Type": "string"},
                        {"Name": "tag_id", "Type": "string"},
                        {"Name": "driver_full_name", "Type": "string"},
                        {"Name": "driver_bank_account_num", "Type": "string"},
                        {"Name": "driver_home_address", "Type": "string"},
                    ],
                    "Location": f"s3://{BUCKET}/raw/payments/",
                    "InputFormat": "org.apache.hadoop.mapred.TextInputFormat",
                    "OutputFormat": "org.apache.hadoop.hive.ql.io.HiveIgnoreKeyTextOutputFormat",
                    "SerdeInfo": {"SerializationLibrary": "org.openx.data.jsonserde.JsonSerDe"},
                },
                "TableType": "EXTERNAL_TABLE",
                "Parameters": {"classification": "json"},
            },
        )
        print("  created payments table manually")

    # upload curate script + glue job
    print("\n=== Day 4: Glue job ===")
    s3.upload_file(str(ROOT / "curate.py"), BUCKET, "scripts/curate.py")
    job_name = f"{USER}-toll-curate-job"
    job_def = {
        "Role": f"arn:aws:iam::{ACCOUNT}:role/{glue_role}",
        "Command": {
            "Name": "glueetl",
            "ScriptLocation": f"s3://{BUCKET}/scripts/curate.py",
            "PythonVersion": "3",
        },
        "DefaultArguments": {
            "--job-language": "python",
            "--enable-job-insights": "false",
            "--enable-continuous-cloudwatch-log": "true",
            "--job-bookmark-option": "job-bookmark-enable",
            "--userid": USER,
            "--custom-logGroup-prefix": f"/aws-glue/{USER}-toll",
            "--TempDir": f"s3://{BUCKET}/temp/",
        },
        "GlueVersion": "5.0",
        "NumberOfWorkers": 2,
        "WorkerType": "G.1X",
        "Timeout": 10,
        "MaxRetries": 0,
        "ExecutionProperty": {"MaxConcurrentRuns": 1},
    }
    try:
        glue.create_job(Name=job_name, **job_def)
        print("  created job")
    except ClientError as e:
        if e.response["Error"]["Code"] != "AlreadyExistsException":
            raise
        glue.update_job(JobName=job_name, JobUpdate=job_def)
        print("  updated job")

    run = glue.start_job_run(JobName=job_name)
    run_id = run["JobRunId"]
    print("  job run", run_id)
    for _ in range(60):
        time.sleep(15)
        jr = glue.get_job_run(JobName=job_name, RunId=run_id)["JobRun"]
        print("  job", jr["JobRunState"])
        if jr["JobRunState"] in ("SUCCEEDED", "FAILED", "STOPPED", "TIMEOUT"):
            if jr["JobRunState"] != "SUCCEEDED":
                raise SystemExit(f"Glue job failed: {jr.get('ErrorMessage')}")
            break

    # curated tables (Glue API - Athena MSCK can be separate)
    for name, spec in [
        ("trip_receipts", {
            "Location": f"s3://{BUCKET}/curated/trip_receipts/",
            "Cols": [
                ("receipt_id", "string"), ("event_ts", "string"), ("plaza_name", "string"),
                ("vehicle_class", "string"), ("fee", "bigint"), ("payment_status", "string"),
                ("tag_status", "string"), ("tag_id", "string"), ("driver_full_name", "string"),
                ("driver_bank_account_num", "string"), ("driver_home_address", "string"),
            ],
            "Parts": [("year", "string"), ("month", "string"), ("day", "string"), ("plaza_id", "string")],
            "Format": "parquet",
        }),
        ("payment_review", {
            "Location": f"s3://{BUCKET}/review/",
            "Cols": [
                ("receipt_id", "string"), ("event_ts", "string"), ("plaza_id", "string"),
                ("vehicle_class", "string"), ("fee", "bigint"), ("expected_fee", "bigint"),
                ("payment_status", "string"), ("tag_status", "string"), ("decision", "string"),
            ],
            "Parts": [],
            "Format": "parquet",
        }),
        ("daily_totals", {
            "Location": f"s3://{BUCKET}/analytics/daily_totals/",
            "Cols": [
                ("business_date", "string"), ("plaza_id", "string"), ("vehicle_class", "string"),
                ("passes", "bigint"), ("paid_count", "bigint"), ("collected", "bigint"),
            ],
            "Parts": [],
            "Format": "parquet",
        }),
    ]:
        db = f"de_{USER}_toll_curated"
        sd = {
            "Columns": [{"Name": n, "Type": t} for n, t in spec["Cols"]],
            "Location": spec["Location"],
            "InputFormat": "org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat",
            "OutputFormat": "org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat",
            "SerdeInfo": {"SerializationLibrary": "org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe"},
        }
        inp = {"Name": name, "TableType": "EXTERNAL_TABLE", "StorageDescriptor": sd,
               "Parameters": {"classification": "parquet"}}
        if spec["Parts"]:
            inp["PartitionKeys"] = [{"Name": n, "Type": t} for n, t in spec["Parts"]]
        try:
            glue.create_table(DatabaseName=db, TableInput=inp)
        except ClientError as e:
            if e.response["Error"]["Code"] != "AlreadyExistsException":
                raise
            glue.update_table(DatabaseName=db, TableInput={**inp, "Name": name})
        print("  curated table", name)

    print("\n=== DONE ===")
    print(f"Bucket s3://{BUCKET}/")
    print(f"Bronze count:", s3.list_objects_v2(Bucket=BUCKET, Prefix="raw/payments/").get("KeyCount", 0))


if __name__ == "__main__":
    main()