// Local lesson utilities. Nothing is submitted to AWS by these pages.
(() => {
  const student = new URLSearchParams(location.search).get("student");
  const id = /^[a-z][a-z0-9_]{0,30}$/.test(student || "") ? student : "STUDENT";
  const form = document.querySelector("form");
  if (id !== "STUDENT" && form) {
    form.elements.student.value = id;
    document.querySelectorAll('a[href^="Week05_Day0"]').forEach(link => {
      if (/Day0[345]_/.test(link.href)) link.search = `?student=${id}`;
    });
  }
  const account = "275214305800";
  const arn = service => `arn:aws:${service}:ap-south-1:${account}`;
  const lake = `arn:aws:s3:::${id}-keystone-toll-lake`;
  const lakeObjs = `${lake}/*`;
  const queue = `${arn("sqs")}:${id}-toll-receipts-queue`;
  const dlq = `${arn("sqs")}:${id}-toll-receipts-dlq`;
  const allow = (Action, Resource) => ({Effect:"Allow", Action, Resource});
  const logs = group => allow(
    ["logs:CreateLogGroup","logs:CreateLogStream","logs:PutLogEvents"],
    `${arn("logs")}:log-group:${group}*`
  );
  const list = (bucket, prefix) => ({
    ...allow("s3:ListBucket", bucket),
    Condition:{StringLike:{"s3:prefix":[prefix, `${prefix}/*`]}}
  });
  const catalog = suffix => [
    `${arn("glue")}:catalog`,
    `${arn("glue")}:database/de_${id}_toll_${suffix}`,
    `${arn("glue")}:table/de_${id}_toll_${suffix}/*`
  ];
  const results = "arn:aws:s3:::aws-de-keystone-athena-results";
  const readers = name => [
    allow(["athena:ListWorkGroups","athena:ListDataCatalogs","athena:GetDataCatalog",
      "athena:ListDatabases","athena:GetDatabase","athena:ListTableMetadata",
      "athena:GetTableMetadata","athena:ListEngineVersions"], "*"),
    allow(["athena:GetWorkGroup","athena:StartQueryExecution","athena:StopQueryExecution",
      "athena:GetQueryExecution","athena:GetQueryResults","athena:ListQueryExecutions"],
      `${arn("athena")}:workgroup/wg_${id}_toll_${name}`),
    allow(["glue:GetDatabase","glue:GetDatabases","glue:GetTable","glue:GetTables",
      "glue:GetPartition","glue:GetPartitions","glue:BatchGetPartition"], catalog("curated")),
    allow("lakeformation:GetDataAccess", "*"),
    allow(["s3:GetBucketLocation","s3:ListBucket","s3:ListBucketMultipartUploads"], results),
    allow(["s3:GetObject","s3:PutObject","s3:AbortMultipartUpload","s3:ListMultipartUploadParts"],
      `${results}/query-results/${id}/toll/${name}/*`)
  ];
  const roles = {
    producer: ["toll-producer-role","lambda",[
      allow("sqs:SendMessage", queue), logs(`/aws/lambda/${id}-toll-producer`)
    ]],
    ingest: ["toll-ingest-role","lambda",[
      allow(["sqs:ReceiveMessage","sqs:DeleteMessage","sqs:GetQueueAttributes"], queue),
      allow("s3:PutObject", `${lake}/raw/payments/*`), logs(`/aws/lambda/${id}-toll-raw-ingest-lambda`)
    ]],
    glue: ["toll-glue-role","glue",[
      allow(["s3:ListBucket","s3:GetBucketLocation","s3:ListBucketMultipartUploads"], lake),
      allow("s3:GetObject", lakeObjs),
      allow(["s3:PutObject","s3:DeleteObject","s3:AbortMultipartUpload","s3:ListMultipartUploadParts"],
        ["raw","refdata","stage","curated","analytics","review","temp","scripts"].map(dir => `${lake}/${dir}/*`)),
      allow(["glue:GetDatabase","glue:GetTable","glue:GetTables","glue:GetPartitions",
        "glue:GetPartition","glue:BatchGetPartition","glue:CreateTable","glue:UpdateTable",
        "glue:CreatePartition","glue:BatchCreatePartition","glue:UpdatePartition",
        "glue:BatchUpdatePartition"], catalog("raw")),
      allow(["glue:GetJob","glue:GetJobRun","glue:GetJobBookmark"], `${arn("glue")}:job/${id}-toll-curate-job`),
      logs(`/aws-glue/${id}-toll`), logs("/aws-glue/crawlers")
    ]],
    location: ["lf-toll-role","lakeformation",[
      allow("s3:GetBucketLocation", lake), list(lake, "curated/trip_receipts"),
      allow(["s3:GetObject","s3:PutObject","s3:DeleteObject"], `${lake}/curated/trip_receipts/*`)
    ]],
    analyst: ["toll-analyst-role",null,readers("analyst")],
    support: ["toll-support-role",null,readers("support")]
  };
  const policy = statements => JSON.stringify({Version:"2012-10-17", Statement:statements}, null, 2);
  const trustLambda = policy([{
    Effect:"Allow", Principal:{Service:"lambda.amazonaws.com"}, Action:"sts:AssumeRole"
  }]);

  document.querySelectorAll("[data-role]").forEach(block => {
    const [suffix, service, statements] = roles[block.dataset.role];
    const role = `${id}-${suffix}`;
    const principal = service ? {Service:`${service}.amazonaws.com`} : {AWS:`arn:aws:iam::${account}:user/${id}`};
    const trust = policy([{Effect:"Allow",Principal:principal,Action:"sts:AssumeRole"}]);
    block.textContent = `aws iam create-role --role-name ${role} \\
  --permissions-boundary arn:aws:iam::${account}:policy/keystone-boundary-${id} \\
  --tags Key=userid,Value=${id} \\
  --assume-role-policy-document '${trust}' &&
aws iam put-role-policy --role-name ${role} \\
  --policy-name ${role}-access \\
  --policy-document '${policy(statements)}'`;
  });

  document.querySelectorAll("[data-iam-trust]").forEach(block => {
    block.textContent = trustLambda;
  });

  document.querySelectorAll("[data-iam-policy]").forEach(block => {
    const [, , statements] = roles[block.dataset.iamPolicy];
    block.textContent = policy(statements);
  });

  document.querySelectorAll("[data-role-meta]").forEach(block => {
    const [suffix] = roles[block.dataset.roleMeta];
    block.textContent =
`Role name: ${id}-${suffix}
Trusted entity: AWS service → Lambda
Permissions boundary: arn:aws:iam::${account}:policy/keystone-boundary-${id}
Tag (optional): Key userid, Value ${id}
Inline policy name (suggestion): ${id}-${suffix}-access`;
  });

  document.querySelectorAll("[data-sqs-sheet]").forEach(block => {
    const redrive = JSON.stringify({
      deadLetterTargetArn: dlq,
      maxReceiveCount: "5"
    }, null, 2);
    block.textContent =
`Step 1 — DLQ (create first)
Queue type: Standard
Name: ${id}-toll-receipts-dlq
Message retention period: 14 days (1,209,600 seconds)

Step 2 — Main queue
Queue type: Standard
Name: ${id}-toll-receipts-queue
Visibility timeout: 90 seconds
Dead-letter queue: Enabled
Choose DLQ: ${id}-toll-receipts-dlq
Maximum receives: 5

Redrive policy JSON (console → main queue → Dead-letter queue → Edit, if needed):
${redrive}

Expected ARNs after create (verify in queue details):
DLQ_ARN=${dlq}
QUEUE_ARN=${queue}
QUEUE_URL=https://sqs.ap-south-1.amazonaws.com/${account}/${id}-toll-receipts-queue`;
  });

  document.querySelectorAll("[data-lambda-settings]").forEach(block => {
    const key = block.dataset.lambdaSettings;
    const sheets = {
      producer:
`Function name: ${id}-toll-producer
Runtime: Python 3.13
Architecture: x86_64
Handler: lambda_function.lambda_handler
Execution role: ${id}-toll-producer-role
Timeout: 1 min 0 sec (60)
Memory: 128 MB

Environment variables (Configuration → Environment variables):
QUEUE_URL=<paste QUEUE_URL from SQS main queue>

Test event name: run1
Test event JSON (Test tab → Configure test event):`,
      ingest:
`Function name: ${id}-toll-raw-ingest-lambda
Runtime: Python 3.13
Architecture: x86_64
Handler: lambda_function.lambda_handler
Execution role: ${id}-toll-ingest-role
Timeout: 15 sec
Memory: 128 MB

Environment variables:
USERID=${id}
TOLL_BUCKET=${id}-keystone-toll-lake

SQS trigger (Function overview → Add trigger):
Source: SQS
Queue: ${id}-toll-receipts-queue
Batch size: 5
Batch window: 0
Report batch item failures: Enabled`,
    };
    block.textContent = sheets[key] || "";
  });

  document.querySelectorAll("[data-test-event]").forEach(block => {
    block.textContent = block.dataset.testEvent === "producer"
      ? '{\n  "run": 1\n}\n\n// Optional volume (100–200, default 150):\n// {"run": 1, "count": 120}'
      : "";
  });

  document.querySelectorAll("pre.lambda-inline").forEach(block => {
    block.textContent = block.textContent
      .replaceAll("&lt;", "<")
      .replaceAll("&gt;", ">");
  });

  const nodes = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (nodes.nextNode()) {
    const node = nodes.currentNode;
    if (!node.parentElement.closest("script,form")) node.data = node.data.replaceAll("STUDENT", id);
  }

  document.querySelectorAll("pre").forEach(pre => {
    const button = document.createElement("button");
    button.className = "copy";
    button.type = "button";
    button.textContent = "Copy";
    button.onclick = async () => {
      try {
        await navigator.clipboard.writeText(pre.textContent);
        button.textContent = "Copied";
      } catch {
        const range = document.createRange();
        range.selectNodeContents(pre);
        getSelection().removeAllRanges();
        getSelection().addRange(range);
        button.textContent = "Selected · Ctrl+C";
      }
      setTimeout(() => button.textContent = "Copy", 2000);
    };
    pre.before(button);
  });

  const boxes = [...document.querySelectorAll(".check input")];
  const progress = () => {
    const span = document.querySelector("nav span");
    if (span) span.textContent = `${boxes.filter(box => box.checked).length}/${boxes.length} checks`;
  };
  boxes.forEach((box, index) => {
    const key = `toll:${id}:${location.pathname}:${index}`;
    try { box.checked = localStorage.getItem(key) === "yes"; } catch {}
    box.onchange = () => {
      try { localStorage.setItem(key, box.checked ? "yes" : "no"); } catch {}
      progress();
    };
  });
  progress();
  const closed = [...document.querySelectorAll("details:not([open])")];
  addEventListener("beforeprint", () => closed.forEach(el => el.open = true));
  addEventListener("afterprint", () => closed.forEach(el => el.open = false));
})();