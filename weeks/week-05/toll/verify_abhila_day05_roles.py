"""Assume analyst/support roles and run Day 05 section 07 checks."""
from __future__ import annotations

import time

import boto3

from deploy_abhila_toll_lab import ACCOUNT, REGION, USER, session

CURATED_DB = f"de_{USER}_toll_curated"
RESULTS_BUCKET = "aws-de-keystone-athena-results"


def athena_for_role(role_arn: str, kind: str):
    sts = session().client("sts")
    creds = sts.assume_role(RoleArn=role_arn, RoleSessionName="day05-verify")["Credentials"]
    return boto3.Session(
        aws_access_key_id=creds["AccessKeyId"],
        aws_secret_access_key=creds["SecretAccessKey"],
        aws_session_token=creds["SessionToken"],
        region_name=REGION,
    ).client("athena"), f"wg_{USER}_toll_{kind}", f"s3://{RESULTS_BUCKET}/query-results/{USER}/toll/{kind}/"


def run_query(athena, sql: str, wg: str, out: str) -> tuple[str, str, str]:
    qid = athena.start_query_execution(
        QueryString=sql,
        WorkGroup=wg,
        QueryExecutionContext={"Database": CURATED_DB, "Catalog": "AwsDataCatalog"},
        ResultConfiguration={"OutputLocation": out},
    )["QueryExecutionId"]
    state, reason = "RUNNING", ""
    for _ in range(45):
        st = athena.get_query_execution(QueryExecutionId=qid)["QueryExecution"]["Status"]
        state = st["State"]
        reason = st.get("StateChangeReason", "")
        if state in ("SUCCEEDED", "FAILED", "CANCELLED"):
            break
        time.sleep(2)
    return state, reason, qid


def data_rows(athena, qid: str) -> list[list[str]]:
    rows = athena.get_query_results(QueryExecutionId=qid)["ResultSet"]["Rows"][1:]
    return [[c.get("VarCharValue", "") for c in row["Data"]] for row in rows]


def main():
    analyst_arn = f"arn:aws:iam::{ACCOUNT}:role/{USER}-toll-analyst-role"
    support_arn = f"arn:aws:iam::{ACCOUNT}:role/{USER}-toll-support-role"

    analyst, wg_a, out_a = athena_for_role(analyst_arn, "analyst")
    support, wg_s, out_s = athena_for_role(support_arn, "support")

    sql_plazas = f"""SELECT plaza_id, count(*) AS trips
FROM {CURATED_DB}.trip_receipts
GROUP BY plaza_id ORDER BY plaza_id"""

    st, reason, qid = run_query(analyst, sql_plazas, wg_a, out_a)
    print("analyst plaza counts:", st, data_rows(analyst, qid) if st == "SUCCEEDED" else reason)

    sql_priv = f"""SELECT count(driver_bank_account_num) AS bank_fields,
       count(driver_home_address) AS address_fields
FROM {CURATED_DB}.trip_receipts"""
    st, reason, qid = run_query(analyst, sql_priv, wg_a, out_a)
    print("analyst private cols:", st, data_rows(analyst, qid) if st == "SUCCEEDED" else reason)

    st, reason, qid = run_query(support, sql_plazas, wg_s, out_s)
    print("support plaza counts:", st, data_rows(support, qid) if st == "SUCCEEDED" else reason)

    for label, sql in (
        ("bank field", f"SELECT driver_bank_account_num FROM {CURATED_DB}.trip_receipts LIMIT 1"),
        ("address field", f"SELECT driver_home_address FROM {CURATED_DB}.trip_receipts LIMIT 1"),
        ("R001-02 count", f"SELECT count(*) AS other_plaza FROM {CURATED_DB}.trip_receipts WHERE receipt_id = 'R001-02'"),
    ):
        st, reason, qid = run_query(support, sql, wg_s, out_s)
        if st == "SUCCEEDED":
            print(f"support {label}:", st, data_rows(support, qid))
        else:
            print(f"support {label}:", st, reason[:240])


if __name__ == "__main__":
    main()