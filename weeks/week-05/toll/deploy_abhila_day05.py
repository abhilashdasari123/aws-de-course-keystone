"""
Deploy Week 05 Day 05 toll governance for userid abhila (profile [abhila]).
Prerequisite: Day 03–04 deploy (Silver trip_receipts in lake bucket).
"""
from __future__ import annotations

import json
import time

import boto3
from botocore.exceptions import ClientError

from deploy_abhila_toll_lab import (
    ACCOUNT,
    BOUNDARY,
    BUCKET,
    REGION,
    USER,
    ensure_role,
    policy_doc,
    session,
)

CURATED_DB = f"de_{USER}_toll_curated"
SILVER_PREFIX = f"s3://{BUCKET}/curated/trip_receipts/"
SILVER_ARN = f"arn:aws:s3:::{BUCKET}/curated/trip_receipts/"
RESULTS_BUCKET = "aws-de-keystone-athena-results"
FILTER_NAME = f"{USER}-toll-hyderabad-desk"


def arn(service: str) -> str:
    return f"arn:aws:{service}:{REGION}:{ACCOUNT}"


def trust_lakeformation():
    return policy_doc([{
        "Effect": "Allow",
        "Principal": {"Service": "lakeformation.amazonaws.com"},
        "Action": "sts:AssumeRole",
    }])


def trust_user():
    return policy_doc([{
        "Effect": "Allow",
        "Principal": {"AWS": f"arn:aws:iam::{ACCOUNT}:user/{USER}"},
        "Action": "sts:AssumeRole",
    }])


def reader_policy(kind: str) -> list:
    lake = f"arn:aws:s3:::{BUCKET}"
    catalog = [
        f"{arn('glue')}:catalog",
        f"{arn('glue')}:database/{CURATED_DB}",
        f"{arn('glue')}:table/{CURATED_DB}/*",
    ]
    results = f"arn:aws:s3:::{RESULTS_BUCKET}"
    wg = f"{arn('athena')}:workgroup/wg_{USER}_toll_{kind}"
    allow = lambda action, resource: {"Effect": "Allow", "Action": action, "Resource": resource}
    return [
        allow([
            "athena:ListWorkGroups", "athena:ListDataCatalogs", "athena:GetDataCatalog",
            "athena:ListDatabases", "athena:GetDatabase", "athena:ListTableMetadata",
            "athena:GetTableMetadata", "athena:ListEngineVersions",
        ], "*"),
        allow([
            "athena:GetWorkGroup", "athena:StartQueryExecution", "athena:StopQueryExecution",
            "athena:GetQueryExecution", "athena:GetQueryResults", "athena:ListQueryExecutions",
        ], wg),
        allow([
            "glue:GetDatabase", "glue:GetDatabases", "glue:GetTable", "glue:GetTables",
            "glue:GetPartition", "glue:GetPartitions", "glue:BatchGetPartition",
        ], catalog),
        allow("lakeformation:GetDataAccess", "*"),
        allow(["s3:GetBucketLocation", "s3:ListBucket", "s3:ListBucketMultipartUploads"], results),
        allow([
            "s3:GetObject", "s3:PutObject", "s3:AbortMultipartUpload", "s3:ListMultipartUploadParts",
        ], f"{results}/query-results/{USER}/toll/{kind}/*"),
    ]


def location_policy() -> list:
    lake = f"arn:aws:s3:::{BUCKET}"
    prefix = "curated/trip_receipts"
    return [
        {"Effect": "Allow", "Action": "s3:GetBucketLocation", "Resource": lake},
        {
            "Effect": "Allow", "Action": "s3:ListBucket", "Resource": lake,
            "Condition": {"StringLike": {"s3:prefix": [prefix, f"{prefix}/*"]}},
        },
        {
            "Effect": "Allow",
            "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"],
            "Resource": f"{lake}/{prefix}/*",
        },
    ]


def ensure_workgroup(athena, name: str, output_prefix: str):
    loc = f"s3://{RESULTS_BUCKET}/{output_prefix}"
    conf = {
        "ResultConfiguration": {"OutputLocation": loc},
        "EnforceWorkGroupConfiguration": True,
        "PublishCloudWatchMetricsEnabled": True,
        "BytesScannedCutoffPerQuery": 100_000_000,
    }
    try:
        athena.create_work_group(
            Name=name,
            Configuration=conf,
            Description=f"Toll lab {name}",
        )
        print("  created workgroup", name)
        return
    except ClientError as e:
        if "already created" not in e.response["Error"].get("Message", "").lower():
            raise
    athena.update_work_group(
        WorkGroup=name,
        ConfigurationUpdates={
            "ResultConfigurationUpdates": {"OutputLocation": loc},
            "EnforceWorkGroupConfiguration": True,
            "BytesScannedCutoffPerQuery": 100_000_000,
        },
    )
    print("  updated workgroup", name)


def run_athena(athena, sql: str, wg: str, database: str) -> str:
    out = f"s3://{RESULTS_BUCKET}/query-results/{USER}/toll/builder/"
    q = athena.start_query_execution(
        QueryString=sql,
        WorkGroup=wg,
        QueryExecutionContext={"Database": database, "Catalog": "AwsDataCatalog"},
        ResultConfiguration={"OutputLocation": out},
    )["QueryExecutionId"]
    for _ in range(60):
        st = athena.get_query_execution(QueryExecutionId=q)["QueryExecution"]["Status"]["State"]
        if st in ("SUCCEEDED", "FAILED", "CANCELLED"):
            break
        time.sleep(2)
    if st != "SUCCEEDED":
        reason = athena.get_query_execution(QueryExecutionId=q)["QueryExecution"]["Status"].get("StateChangeReason")
        raise SystemExit(f"Athena failed: {sql[:60]}... — {reason}")
    return q


def main():
    sts = session().client("sts")
    print("caller", sts.get_caller_identity()["Arn"])
    iam = session().client("iam")
    athena = session().client("athena")
    lf = session().client("lakeformation")
    glue = session().client("glue")

    lf_role = f"{USER}-lf-toll-role"
    analyst_role = f"{USER}-toll-analyst-role"
    support_role = f"{USER}-toll-support-role"
    analyst_arn = f"arn:aws:iam::{ACCOUNT}:role/{analyst_role}"
    support_arn = f"arn:aws:iam::{ACCOUNT}:role/{support_role}"
    lf_role_arn = f"arn:aws:iam::{ACCOUNT}:role/{lf_role}"

    print("\n=== Day 5: IAM roles ===")
    ensure_role(iam, lf_role, trust_lakeformation(), location_policy())
    ensure_role(iam, analyst_role, trust_user(), reader_policy("analyst"))
    ensure_role(iam, support_role, trust_user(), reader_policy("support"))

    print("\n=== Day 5: Athena workgroups ===")
    ensure_workgroup(athena, f"wg_{USER}_toll_analyst", f"query-results/{USER}/toll/analyst/")
    ensure_workgroup(athena, f"wg_{USER}_toll_support", f"query-results/{USER}/toll/support/")

    print("\n=== Day 5: repair Silver partitions (builder) ===")
    builder_wg = f"wg_{USER}"
    try:
        athena.get_work_group(WorkGroup=builder_wg)
    except ClientError:
        builder_wg = "primary"
    run_athena(athena, f"MSCK REPAIR TABLE {CURATED_DB}.trip_receipts", builder_wg, CURATED_DB)

    print("\n=== Day 5: Lake Formation register + filter + grants ===")
    try:
        lf.register_resource(ResourceArn=SILVER_ARN, RoleArn=lf_role_arn, UseServiceLinkedRole=False)
        print("  registered", SILVER_PREFIX)
    except ClientError as e:
        if e.response["Error"]["Code"] not in ("AlreadyExistsException", "ResourceAlreadyExistsException"):
            # try update if already registered with same role
            if "already registered" not in e.response["Error"].get("Message", "").lower():
                print("  register note:", e.response["Error"]["Code"], e.response["Error"].get("Message", "")[:120])

    try:
        lf.revoke_permissions(
            Principal={"DataLakePrincipalIdentifier": "IAM_ALLOWED_PRINCIPALS"},
            Resource={"Table": {"CatalogId": ACCOUNT, "DatabaseName": CURATED_DB, "Name": "trip_receipts"}},
            Permissions=["ALL"],
        )
        print("  revoked IAM_ALLOWED_PRINCIPALS on trip_receipts")
    except ClientError as e:
        print("  revoke super (may be absent):", e.response["Error"]["Code"])

    table_data = {
        "TableCatalogId": ACCOUNT,
        "DatabaseName": CURATED_DB,
        "TableName": "trip_receipts",
        "Name": FILTER_NAME,
        "RowFilter": {"FilterExpression": "plaza_id = 'P01'"},
        # Partition keys are excluded from ColumnNames (API still applies row filter on plaza_id).
        "ColumnNames": [
            "receipt_id", "event_ts", "vehicle_class", "fee",
            "tag_status", "payment_status",
        ],
    }
    try:
        lf.create_data_cells_filter(TableData=table_data)
        print("  created data filter", FILTER_NAME)
    except ClientError as e:
        if e.response["Error"]["Code"] != "AlreadyExistsException":
            lf.delete_data_cells_filter(
                TableCatalogId=table_data["TableCatalogId"],
                DatabaseName=table_data["DatabaseName"],
                TableName=table_data["TableName"],
                Name=table_data["Name"],
            )
            lf.create_data_cells_filter(TableData=table_data)
            print("  recreated data filter", FILTER_NAME)
        else:
            print("  filter exists", FILTER_NAME)

    for role_arn, label in ((analyst_arn, "analyst"), (support_arn, "support")):
        lf.grant_permissions(
            Principal={"DataLakePrincipalIdentifier": role_arn},
            Resource={"Database": {"CatalogId": ACCOUNT, "Name": CURATED_DB}},
            Permissions=["DESCRIBE"],
        )
        print(f"  DESCRIBE database -> {label}")

    lf.grant_permissions(
        Principal={"DataLakePrincipalIdentifier": analyst_arn},
        Resource={"Table": {"CatalogId": ACCOUNT, "DatabaseName": CURATED_DB, "Name": "trip_receipts"}},
        Permissions=["SELECT"],
    )
    print("  SELECT table -> analyst")

    lf.grant_permissions(
        Principal={"DataLakePrincipalIdentifier": support_arn},
        Permissions=["SELECT"],
        Resource={
            "DataCellsFilter": {
                "TableCatalogId": ACCOUNT,
                "DatabaseName": CURATED_DB,
                "TableName": "trip_receipts",
                "Name": FILTER_NAME,
            }
        },
    )
    print("  SELECT filter -> support")

    print("\n=== Day 5: baseline checks (builder wg) ===")
    q1 = run_athena(
        athena,
        f"""SELECT plaza_id, count(*) AS trips
FROM {CURATED_DB}.trip_receipts
GROUP BY plaza_id ORDER BY plaza_id""",
        builder_wg,
        CURATED_DB,
    )
    rows = athena.get_query_results(QueryExecutionId=q1)["ResultSet"]["Rows"][1:]
    print("  trip counts by plaza:", [[c.get("VarCharValue") for c in r["Data"]] for r in rows])

    print("\n=== DONE Day 5 ===")
    print("Switch to analyst/support roles in console to run privacy tests (Day 05 section 07).")
    print(f"Location role: {lf_role_arn}")
    print(f"Filter: {FILTER_NAME}")


if __name__ == "__main__":
    main()