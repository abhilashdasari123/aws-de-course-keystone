const fs = require('fs');
const html = fs.readFileSync('c:/Users/DELL/Desktop/AWS DE/Week_05/Week05_Day02_AWS_Lake_Formation_Governance.html', 'utf8');
const m = html.match(/<script>\s*(\(function \(\) \{[\s\S]*?\}\)\(\);)\s*<\/script>/);
if (!m) {
  console.error('no script');
  process.exit(1);
}
let src = m[1].replace(/^\(function \(\) \{\r?\n/, '');
const cut = src.indexOf('const GOLD');
src = src.slice(0, cut);
const fn = new Function(src + '\nreturn {CLI_STEP1, CLI_STEP2, CLI_COLUMNS, JSON_FILTER, CLI_REGISTER, SQL_SPECTRUM, SQL_ATHENA};');
const out = fn();

function bashDoubleQuotedPayload(line) {
  const q = line.indexOf('"');
  if (q < 0) return null;
  let i = q + 1;
  let acc = '';
  while (i < line.length) {
    const ch = line[i];
    if (ch === '\\' && line[i + 1] === '"') {
      acc += '"';
      i += 2;
      continue;
    }
    if (ch === '"') break;
    acc += ch;
    i += 1;
  }
  return acc.replace(/\$\{ACCOUNT_ID\}/g, '111122223333').replace(/<userid>/g, 'abhila');
}

function check(label, line) {
  const payload = bashDoubleQuotedPayload(line);
  console.log('\n== ' + label + ' ==');
  if (!payload) {
    console.log('NO QUOTED PAYLOAD');
    console.log(line.slice(0, 180));
    return;
  }
  try {
    const parsed = JSON.parse(payload);
    console.log('JSON OK', payload.length);
    console.log(JSON.stringify(parsed, null, 2).slice(0, 1200));
  } catch (e) {
    console.log('JSON FAIL', e.message);
    console.log(payload);
  }
}

function heredocs(cmd) {
  const re = /cat > (\S+) << '?(EOF)'?\n([\s\S]*?)\nEOF/g;
  let mm;
  while ((mm = re.exec(cmd))) {
    const body = mm[3].replace(/\$\{ACCOUNT_ID\}/g, '111122223333').replace(/<userid>/g, 'abhila');
    if (!mm[1].endsWith('.json')) continue;
    try {
      JSON.parse(body);
      console.log('HEREDOC OK', mm[1]);
    } catch (e) {
      console.log('HEREDOC FAIL', mm[1], e.message);
      console.log(body);
    }
  }
}
heredocs(out.CLI_STEP1);
heredocs(out.CLI_STEP2);

for (const line of out.CLI_STEP1.split('\n')) {
  if (line.includes('assume-role-policy-document')) check('trust', line);
  if (line.includes('--policy-document')) check('s3 policy', line);
  if (line.includes('--table-input')) check('table', line);
}
for (const line of out.CLI_STEP2.split('\n')) {
  if (line.includes('DataCellsFilter')) check('grant filter', line);
}

try {
  JSON.parse(out.JSON_FILTER);
  console.log('\nlecture JSON OK');
} catch (e) {
  console.log('\nlecture JSON FAIL', e.message);
  console.log(out.JSON_FILTER);
}

console.log('\nSQL', out.SQL_ATHENA);
console.log('modules would be 7');
