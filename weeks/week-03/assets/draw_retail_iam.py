"""Retail-lake IAM diagram for the Day 3 lesson.

Official AWS icons via mingrammer/diagrams (Graphviz). Four separate lanes so
a job can only reach the S3 prefix on its own arrow.
"""

import os

os.environ["PATH"] = r"C:\Program Files\Graphviz\bin;" + os.environ.get("PATH", "")

from diagrams import Cluster, Diagram, Edge
from diagrams.aws.analytics import Glue
from diagrams.aws.general import User
from diagrams.aws.security import IAMRole
from diagrams.aws.storage import S3

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "iam_day03_retail_roles")

graph_attr = {
    "bgcolor": "#f8fafc",
    "pad": "0.45",
    "nodesep": "0.45",
    "ranksep": "0.55",
    "fontname": "Segoe UI",
    "fontsize": "20",
    "fontcolor": "#0f172a",
    "labelloc": "t",
    "splines": "ortho",
    "dpi": "144",
    "compound": "true",
}
node_attr = {
    "fontname": "Segoe UI",
    "fontsize": "11",
    "fontcolor": "#0f172a",
}
edge_attr = {
    "fontname": "Segoe UI",
    "fontsize": "10",
    "fontcolor": "#334155",
}

assume = Edge(label="sts:AssumeRole", color="#6d28d9")
get = Edge(label="s3:GetObject", color="#0f766e")
put = Edge(label="s3:PutObject", color="#b45309")

lane = {
    "bgcolor": "#ffffff",
    "pencolor": "#cbd5e1",
    "fontname": "Segoe UI",
    "fontsize": "13",
    "fontcolor": "#0f172a",
    "style": "rounded",
    "margin": "18",
}


with Diagram(
    "Retail lake  ·  one job, one role, one path",
    filename=OUT,
    show=False,
    direction="TB",
    outformat="png",
    graph_attr=graph_attr,
    node_attr=node_attr,
    edge_attr=edge_attr,
):
    with Cluster("1   Nightly ingest", graph_attr=lane):
        ingest_job = Glue("Glue job\norders ingest")
        ingest_role = IAMRole("retail-orders-ingest-role\ntrust: glue.amazonaws.com")
        ingest_s3 = S3("retail-lake\nraw/orders/*")
        ingest_job >> assume >> ingest_role >> put >> ingest_s3

    with Cluster("2   Curate orders", graph_attr=lane):
        curate_job = Glue("Glue job\ncurate orders")
        curate_role = IAMRole("retail-orders-curate-role\nno payments path")
        curate_raw = S3("retail-lake\nraw/orders/*")
        curate_out = S3("retail-lake\ncurated/orders/*")
        curate_job >> assume >> curate_role
        curate_role >> get >> curate_raw
        curate_role >> put >> curate_out

    with Cluster("3   Store analyst", graph_attr=lane):
        analyst = User("Store analyst")
        analyst_role = IAMRole("retail-analytics-role")
        analyst_s3 = S3("retail-lake\ncurated/orders/*")
        analyst >> assume >> analyst_role >> get >> analyst_s3

    with Cluster("4   Payments team", graph_attr=lane):
        payments = User("Payments team")
        payments_role = IAMRole("retail-payments-role\norders roles excluded")
        payments_s3 = S3("retail-lake\nraw/payments/*")
        payments >> assume >> payments_role
        payments_role >> Edge(label="s3:GetObject\ns3:PutObject", color="#b45309") >> payments_s3
