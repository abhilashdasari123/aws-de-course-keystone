"""AWS Glue Spark job. Set --userid and enable job bookmarks."""
import sys

# Keep the transformations as SQL so the same business rules can be tested offline.
CLASSIFY = """
SELECT p.*, t.plaza_name, t.expected_fee,
       CASE WHEN t.plaza_id IS NULL THEN 'NO_TARIFF'
            WHEN p.fee <> t.expected_fee THEN 'FEE_MISMATCH'
            ELSE 'OK' END AS decision
FROM passes p LEFT JOIN tariffs t
  ON p.plaza_id = t.plaza_id AND p.vehicle_class = t.vehicle_class
"""
SILVER = """
SELECT receipt_id, event_ts, plaza_id, plaza_name, vehicle_class, fee,
       payment_status, tag_status, tag_id, driver_full_name,
       driver_bank_account_num, driver_home_address,
       substr(event_ts, 1, 4) AS year, substr(event_ts, 6, 2) AS month,
       substr(event_ts, 9, 2) AS day
FROM classified WHERE decision = 'OK'
"""
REVIEW = """
SELECT receipt_id, event_ts, plaza_id, vehicle_class, fee,
       expected_fee, payment_status, tag_status, decision
FROM classified WHERE decision <> 'OK'
"""
GOLD = """
SELECT substr(event_ts, 1, 10) AS business_date, plaza_id, vehicle_class,
       count(*) AS passes,
       sum(CASE WHEN payment_status = 'PAID' THEN 1 ELSE 0 END) AS paid_count,
       sum(CASE WHEN payment_status = 'PAID' THEN fee ELSE 0 END) AS collected
FROM silver GROUP BY substr(event_ts, 1, 10), plaza_id, vehicle_class
"""


def main():
    from awsglue.context import GlueContext
    from awsglue.job import Job
    from awsglue.utils import getResolvedOptions
    from pyspark.context import SparkContext

    args = getResolvedOptions(sys.argv, ["JOB_NAME", "userid"])
    user = args["userid"]
    root = f"s3://{user}-keystone-toll-lake/"
    glue = GlueContext(SparkContext.getOrCreate())
    spark = glue.spark_session
    job = Job(glue)
    job.init(args["JOB_NAME"], args)

    # 1. Read the entire small reference snapshot on every run, without a bookmark.
    rates = (spark.read.option("header", True).option("mode", "FAILFAST")
             .csv(root + "refdata/tariffs.csv")
             .selectExpr("plaza_id", "plaza_name", "vehicle_class",
                         "cast(expected_fee as bigint) as expected_fee"))
    keys = rates.select("plaza_id", "vehicle_class").distinct().count()
    n = rates.count()
    if (n != keys or rates.dropna().count() != n or n < 30
            or rates.filter("expected_fee <= 0").count()):
        raise ValueError("Restore the full tariffs.csv — unique positive plaza+class keys")
    rates.createOrReplaceTempView("tariffs")

    # 2. Bookmark only the Bronze source. Persist new rows so yesterday is not lost.
    new = glue.create_dynamic_frame.from_catalog(
        database=f"de_{user}_toll_raw", table_name="payments",
        transformation_ctx="payments_v1",
    )
    n = new.count()
    print("new_bronze_rows", n)
    if n:
        batch = new.toDF().selectExpr(
            "receipt_id", "event_ts", "plaza_id", "vehicle_class",
            "cast(fee as bigint) as fee", "payment_status", "tag_status", "tag_id",
            "driver_full_name", "driver_bank_account_num", "driver_home_address",
        )
        if batch.dropna().count() != n:
            raise ValueError("Check the Bronze schema before publishing")
        batch.coalesce(1).write.mode("append").parquet(root + "stage/")

    # 3. Collapse exact copies, including replays after a failed commit.
    # A conflicting version of an immutable receipt must not silently win.
    passes = spark.read.parquet(root + "stage/").distinct().cache()
    if passes.groupBy("receipt_id").count().filter("count > 1").count():
        raise ValueError("Conflicting receipt IDs: investigate before publishing")
    passes.createOrReplaceTempView("passes")
    classified = spark.sql(CLASSIFY).cache()
    classified.createOrReplaceTempView("classified")
    silver = spark.sql(SILVER)
    silver.createOrReplaceTempView("silver")
    review = spark.sql(REVIEW)
    gold = spark.sql(GOLD)
    print("unique", passes.count(), "silver", silver.count(), "review", review.count())
    gold.agg({"collected": "sum"}).show()

    # 4. Rebuild three tiny snapshots from all staged history, never just the delta.
    # One writer only; readers must wait until all three writes have succeeded.
    (silver.coalesce(1).write.mode("overwrite").option("compression", "snappy")
     .partitionBy("year", "month", "day", "plaza_id")
     .parquet(root + "curated/trip_receipts/"))
    review.coalesce(1).write.mode("overwrite").parquet(root + "review/")
    gold.coalesce(1).write.mode("overwrite").parquet(root + "analytics/daily_totals/")
    job.commit()


if __name__ == "__main__":
    main()
