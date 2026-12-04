import boto3

REGION = "ap-south-1"
BUCKET = "aws-de-keystone-datasets"
sts = boto3.client("sts", region_name=REGION)
me = sts.get_caller_identity()
userid = me["Arn"].rsplit("/", 1)[-1]
prefix = "workspace/%s/" % userid
role = "arn:aws:iam::%s:role/%s-glue-role" % (me["Account"], userid)

print("1 user:", me["Arn"])
user_s3 = boto3.client("s3", region_name=REGION)
page = user_s3.list_objects_v2(Bucket=BUCKET, Prefix=prefix, MaxKeys=3)
print("   list:", [o["Key"] for o in page.get("Contents", [])])

creds = sts.assume_role(
    RoleArn=role, RoleSessionName="etl-run", DurationSeconds=900,
)["Credentials"]
print("2 key:", creds["AccessKeyId"], "expires", creds["Expiration"])

role_sts = boto3.client(
    "sts", region_name=REGION,
    aws_access_key_id=creds["AccessKeyId"],
    aws_secret_access_key=creds["SecretAccessKey"],
    aws_session_token=creds["SessionToken"],
)
print("3 role:", role_sts.get_caller_identity()["Arn"])

role_s3 = boto3.client(
    "s3", region_name=REGION,
    aws_access_key_id=creds["AccessKeyId"],
    aws_secret_access_key=creds["SecretAccessKey"],
    aws_session_token=creds["SessionToken"],
)
page = role_s3.list_objects_v2(Bucket=BUCKET, Prefix=prefix, MaxKeys=3)
print("4 list:", [o["Key"] for o in page.get("Contents", [])])
