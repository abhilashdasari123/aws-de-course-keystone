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
```

## Local preview

Open [index.html](index.html) in a browser, or serve this folder with any static file server.