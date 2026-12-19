# AWS Data Engineering — KeystoneEduTech

Static interactive masterclass pages for the AWS Data Engineering course. No build step: open HTML in a browser or use GitHub Pages.

## View online (GitHub Pages)

Published from branch **`main`**, site root. Open:

**https://abhilashdasari123.github.io/aws-de-course-keystone/**

### Navigation

| Level | Path |
|-------|------|
| **Course home (all weeks)** | [index.html](index.html) |
| Week 1 index | [weeks/week-01/index.html](weeks/week-01/index.html) |
| Week 2 index | [weeks/week-02/index.html](weeks/week-02/index.html) |
| Week 3 index | [weeks/week-03/index.html](weeks/week-03/index.html) |
| Week 4 index | [weeks/week-04/index.html](weeks/week-04/index.html) |
| Week 5 index | [weeks/week-05/index.html](weeks/week-05/index.html) |

Each week index links to day pages; each day page links back to its week index and **Course home** (`../../index.html` from a day file).

### Week 1 — Foundations & SQL (Athena / Olist)

| Day | Lesson |
|-----|--------|
| 0 | [Orientation](weeks/week-01/Day_00_Orientation.html) |
| 1 | [What is Data Engineering?](weeks/week-01/Day_01_What_is_Data_Engineering.html) |
| 2 | [Cloud & Architecture](weeks/week-01/Day_02_Cloud_and_Architecture.html) |
| 3 | [Git & GitHub lab](weeks/week-01/Day_03_GitHub_Repo_Setup_Lab.html) |
| 4 | [SQL Refresher (Athena + Olist)](weeks/week-01/Day_04_SQL_Refresher.html) |
| 5 | [Window functions & CTE patterns](weeks/week-01/Day_05_SQL_Window_Functions.html) |
| 6 | [CTEs & optimisation architecture](weeks/week-01/Day_06_SQL_CTEs_and_Optimisation.html) |
| 7 | [Production SQL patterns on the lakehouse](weeks/week-01/Day_07_SQL_Production_Patterns.html) |

### Week 2 — Python for Data Engineers

Five-day mini-project: clean orders locally (Days 1–3), logging & error handling (Day 4), Parquet to S3 for Athena (Day 5).

| Day | Lesson |
|-----|--------|
| 1 | [Python setup, syntax & data structures](weeks/week-02/Day_01_Python_Setup_and_Structures.html) |

### Week 3 — IAM for data engineers, then Amazon S3

| Day | Lesson |
|-----|--------|
| 1 | [IAM foundations, JSON policies, and least privilege](weeks/week-03/Day_01_IAM_Foundations_and_Policies.html) |
| 2 | [Trust policy and the IAM role](weeks/week-03/Day_02_IAM_Roles_and_Service_Execution.html) |
| 3 | [Policy simulator, IAM habits, and a retail day](weeks/week-03/Day_03_IAM_Simulator_Best_Practices_and_S3_Intro.html) |
| 4 | [S3 architecture, storage classes, and lifecycle](weeks/week-03/Day_04_S3_Architecture_Storage_Classes_and_Lifecycle.html) |
| 5 | [S3 events, lakehouse tables, and security](weeks/week-03/Day_05_S3_Events_Lakehouse_Tables_and_Security.html) |
| 6 | [S3 boto3 end-to-end pipeline lab](weeks/week-03/Day_06_S3_Boto3_End_to_End_Pipeline.html) |

### Week 4 — Event-driven pipelines (SQS, Lambda, and Glue)

| Day | Lesson |
|-----|--------|
| 1 | [Amazon SQS architecture and S3 event buffer](weeks/week-04/Day_01_SQS_Architecture_and_S3_Buffer.html) |
| 2 | [Lambda architecture, triggers, and Python handlers](weeks/week-04/Day_02_Lambda_Architecture_Triggers_and_Python.html) |
| 3 | [S3 → SQS → Lambda pipeline, batch failures, and errors](weeks/week-04/Day_03_SQS_Lambda_Pipeline_Batch_Failures_and_Errors.html) |
| 4 | [Glue architecture, Data Catalog, and crawlers](weeks/week-04/Day_04_Glue_Architecture_Catalog_and_Crawlers.html) |
| 5 | [GlueContext, DynamicFrames, and job bookmarks](weeks/week-04/Day_05_Glue_PySpark_DynamicFrames_and_Bookmarks.html) |
| 6 | [Glue workflows, triggers, and DPU cost](weeks/week-04/Day_06_Glue_Workflows_Triggers_and_Cost.html) |

### Week 5 — Toll lake capstone (access, ingestion, reconciliation, governance)

| Day | Lesson |
|-----|--------|
| 1 | [Access troubleshooting and service icons](weeks/week-05/Week05_Day01_Access_Troubleshooting_and_Icons.html) |
| 2 | [Lake Formation governance](weeks/week-05/Week05_Day02_AWS_Lake_Formation_Governance.html) |
| 3 | [Toll payment ingestion (SQS → Lambda → Bronze)](weeks/week-05/Week05_Day03_Toll_Payment_Ingestion.html) |
| 4 | [Toll reconciliation (Glue job &amp; Gold)](weeks/week-05/Week05_Day04_Toll_Reconciliation.html) |
| 5 | [Toll governance (Lake Formation filters &amp; Athena roles)](weeks/week-05/Week05_Day05_Toll_Governance.html) |

### Companion code repo (Week 2 labs)

Runnable stdlib Python scripts for Pipeline Day 1 and smoke checks:

**https://github.com/abhilashdasari123/aws-de-keystone-python**

## Repository structure

```
index.html                    # Course landing — links to every week index
weeks/
  week-01/
    index.html                  # Week 1 day list (+ link to course home)
    Day_*.html
    Day_04_sql_queries.sql
    assets/
    images/
  week-02/
    index.html                  # Week 2 day list (+ link to course home)
    Day_01_Python_Setup_and_Structures.html
    assets/                     # Day 1 diagrams
  week-03/
    index.html                  # Week 3 day list (+ link to course home)
    Day_01_IAM_Foundations_and_Policies.html
    Day_02_IAM_Roles_and_Service_Execution.html
    Day_03_IAM_Simulator_Best_Practices_and_S3_Intro.html
    Day_04_S3_Architecture_Storage_Classes_and_Lifecycle.html
    Day_05_S3_Events_Lakehouse_Tables_and_Security.html
    Day_06_S3_Boto3_End_to_End_Pipeline.html
    assets/                     # IAM and S3 diagrams
  week-04/
    index.html                  # Week 4 day list (+ link to course home)
    Day_01_SQS_Architecture_and_S3_Buffer.html
    Day_02_Lambda_Architecture_Triggers_and_Python.html
    Day_03_SQS_Lambda_Pipeline_Batch_Failures_and_Errors.html
    Day_04_Glue_Architecture_Catalog_and_Crawlers.html
    Day_05_Glue_PySpark_DynamicFrames_and_Bookmarks.html
    Day_06_Glue_Workflows_Triggers_and_Cost.html
    assets/                     # Lambda and Glue diagrams
```

## Local preview

Open [index.html](index.html) in a browser, or serve this folder with any static file server.