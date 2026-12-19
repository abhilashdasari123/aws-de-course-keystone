"""Build Finance inbox Excel samples. Run: python generate_finance_reports.py"""
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from plazas import PLAZAS

OUT = Path(__file__).resolve().parent / "finance-email-samples"
FILL = {
    "duplicate": PatternFill("solid", fgColor="FFF9C4"),
    "declined": PatternFill("solid", fgColor="FFE0B2"),
    "wrong_fee": PatternFill("solid", fgColor="FFCDD2"),
    "unknown": PatternFill("solid", fgColor="E1BEE7"),
    "header": PatternFill("solid", fgColor="CFD8DC"),
    "summary": PatternFill("solid", fgColor="E8EAF6"),
    "warn": PatternFill("solid", fgColor="FF8A80"),
    "ok": PatternFill("solid", fgColor="C8E6C9"),
}
DETAIL_HEADERS = [
    "receipt_id", "event_ts", "vehicle_class",
    "counter_amount", "transaction_amount", "tariff_amount",
    "tag_status", "payment_status", "mismatch_reason",
]


def tariff(pid, vehicle):
    for p in PLAZAS:
        if p[0] == pid:
            return {"Car": p[3], "Bus": p[4], "Truck": p[5]}[vehicle]
    return None


def style_header(ws, row, cols):
    for c in range(1, cols + 1):
        ws.cell(row, c).fill = FILL["header"]
        ws.cell(row, c).font = Font(bold=True)


def write_summary(ws, plaza, rows, detail_start):
    pid, city, state, car, bus, truck = plaza
    counter_total = sum(r[3] for r in rows)
    txn_total = sum(r[4] for r in rows)
    naive_paid_counter = sum(r[3] for r in rows if r[7] == "PAID")
    unique_ids = len({r[0] for r in rows})

    ws["A1"] = f"{city} ({pid}) — Morning shift close · 18 Dec 2026"
    ws["A1"].font = Font(bold=True, size=14)
    ws.merge_cells("A1:I1")

    labels = [
        ("Counter amount total (lane quote on every row)", counter_total),
        ("Transaction amount total (FASTag actually debited)", txn_total),
        ("Variance (counter − transaction)", counter_total - txn_total),
        ("Revenue in email subject (manager summed counter on PAID)", naive_paid_counter),
        ("Unique receipt IDs in detail below", unique_ids),
        ("Row count in attachment (includes duplicates)", len(rows)),
    ]
    for i, (label, value) in enumerate(labels, 3):
        ws.cell(i, 1, label)
        ws.cell(i, 1).fill = FILL["summary"]
        ws.cell(i, 2, value)
        if "Variance" in label and value != 0:
            ws.cell(i, 2).fill = FILL["warn"]
        if "email subject" in label:
            ws.cell(i, 2).fill = FILL["warn"]
            ws.cell(i, 2).comment = Comment(
                "Plaza often reports this number to Finance. It still ignores duplicates "
                "and wrong fees.", "Lab")

    ws["A9"] = (
        "Notes from plaza manager (pasted into email): "
        f"“Collected ₹{naive_paid_counter}. Counters match except a few tag issues.”"
    )
    ws.merge_cells("A9:I9")
    ws["A9"].alignment = Alignment(wrap_text=True)

    style_header(ws, detail_start, len(DETAIL_HEADERS))
    for c, name in enumerate(DETAIL_HEADERS, 1):
        ws.cell(detail_start, c, name)
    for col in range(1, len(DETAIL_HEADERS) + 1):
        ws.column_dimensions[get_column_letter(col)].width = 18
    ws.freeze_panes = f"A{detail_start + 1}"


def paint_row(ws, row_idx, kind):
    fill = FILL.get(kind)
    if not fill:
        return
    for c in range(1, len(DETAIL_HEADERS) + 1):
        ws.cell(row_idx, c).fill = fill


def append_detail(ws, start_row, rows):
    for offset, row in enumerate(rows):
        r = start_row + offset
        for c, val in enumerate(row, 1):
            ws.cell(r, c, val)


def plaza_shift_rows(plaza, *, rich=False):
    """One messy shift export — all issues in a single attachment."""
    pid, city, _state, car, bus, truck = plaza
    rows = [
        [f"{pid}-001", "2026-12-18T08:00:00+05:30", "Car", car, car, car,
         "Active", "PAID", ""],
        [f"{pid}-002", "2026-12-18T08:01:00+05:30", "Truck", truck, truck, truck,
         "Active", "PAID", ""],
        [f"{pid}-003", "2026-12-18T08:02:00+05:30", "Bus", bus, bus, bus,
         "Active", "PAID", ""],
    ]
    kinds = ["ok", "ok", "ok"]

    dup = rows[0][:]
    dup[1] = "2026-12-18T08:00:12+05:30"
    dup[8] = "Scanner retry — same receipt_id"
    rows.insert(1, dup)
    kinds.insert(1, "duplicate")

    rows.append([f"{pid}-004", "2026-12-18T08:04:00+05:30", "Car", car, 0, car,
                   "Active", "DECLINED", "Tag debit failed — counter shows quote only"])
    kinds.append("declined")

    wrong = car + 5
    rows.append([f"{pid}-005", "2026-12-18T08:05:00+05:30", "Car", wrong, wrong, car,
                 "Active", "PAID", f"Scanner ₹{wrong} vs tariff ₹{car}"])
    kinds.append("wrong_fee")

    if rich:
        rows.append([f"{pid}-006", "2026-12-18T08:06:00+05:30", "Bus", bus, 0, bus,
                     "Expired", "DECLINED", "Expired tag — no debit"])
        kinds.append("declined")
        rows.append(["P99-001", "2026-12-18T08:07:00+05:30", "Car", 80, 80, "",
                     "Active", "PAID", "Plaza code P99 not on HO tariff master"])
        kinds.append("unknown")

    return rows, kinds


def save_plaza_close(plaza, *, rich=False):
    pid, city, *_ = plaza
    folder = OUT / f"{pid}-{city.replace(' ', '_')}"
    folder.mkdir(parents=True, exist_ok=True)
    # Remove old 4-file teaching layout if present
    for old in folder.glob("0*_*.xlsx"):
        old.unlink()

    wb = Workbook()
    ws = wb.active
    ws.title = "Shift close"

    detail_start = 11
    rows, kinds = plaza_shift_rows(plaza, rich=rich)
    write_summary(ws, plaza, rows, detail_start)
    append_detail(ws, detail_start + 1, rows)

    for i, kind in enumerate(kinds):
        r = detail_start + 1 + i
        paint_row(ws, r, kind if kind != "ok" else None)
        if kind == "duplicate" and i == 1:
            ws.cell(r, 1).comment = Comment(
                "Two rows, one car. Finance must not add counter_amount twice.", "Lab")
        if kind == "declined":
            ws.cell(r, 5).comment = Comment(
                "transaction_amount is 0 — do not add counter_amount to cash in bank.", "Lab")
        if kind == "wrong_fee":
            ws.cell(r, 4).comment = Comment(
                "counter_amount ≠ tariff_amount even though PAID — needs review.", "Lab")

    fname = f"{pid}_{city.replace(' ', '_')}_MorningClose_18Dec2026.xlsx"
    wb.save(folder / fname)
    return fname


def save_ho_consolidation():
    """Regional Finance: one workbook, one sheet per plaza, each with summary + top issues."""
    wb = Workbook()
    wb.remove(wb.active)
    for plaza in PLAZAS[:5]:
        pid, city, state, *_ = plaza
        ws = wb.create_sheet(title=f"{pid} {city}"[:31])
        ws["A2"] = f"State: {state} · Pasted from plaza email attachment"
        ws["A2"].font = Font(italic=True)
        detail_start = 11
        rows, kinds = plaza_shift_rows(plaza, rich=(pid == "P01"))
        write_summary(ws, plaza, rows, detail_start)
        show = rows[:7] if pid == "P01" else rows[:5]
        show_kinds = kinds[: len(show)]
        append_detail(ws, detail_start + 1, show)
        for i, kind in enumerate(show_kinds):
            paint_row(ws, detail_start + 1 + i, kind if kind != "ok" else None)

    path = OUT / "HO_Finance_ConsolidatedInbox_18Dec2026.xlsx"
    wb.save(path)


def write_tariffs_csv():
    path = Path(__file__).resolve().parent / "tariffs.csv"
    lines = ["plaza_id,plaza_name,state,vehicle_class,expected_fee"]
    for pid, city, state, car, bus, truck in PLAZAS:
        for vehicle, fee in (("Car", car), ("Bus", bus), ("Truck", truck)):
            lines.append(f"{pid},{city},{state},{vehicle},{fee}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_index(files):
    sections = []
    for pid, city, state, *_ in PLAZAS:
        folder = f"{pid}-{city.replace(' ', '_')}"
        name = files.get(pid, "")
        link = f'<p><a href="{folder}/{name}">{name}</a></p>' if name else ""
        sections.append(
            f"<section><h2>{pid} · {city} <small>({state})</small></h2>"
            f"<p>One email, <strong>one attachment</strong> — end-of-shift close with "
            f"counter vs transaction totals at the top.</p>{link}</section>"
        )
    html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>Finance inbox samples</title>
<style>
body{{font-family:Segoe UI,sans-serif;max-width:760px;margin:2rem auto;padding:0 1rem;line-height:1.5}}
small{{color:#666}} section{{margin-bottom:1.5rem;padding-bottom:1rem;border-bottom:1px solid #ddd}}
.legend span{{display:inline-block;padding:.2rem .5rem;margin:.2rem .2rem 0 0;border-radius:4px;font-size:.9rem}}
</style></head><body>
<h1>What Finance actually gets</h1>
<p>Each plaza manager sends <strong>one Excel file per shift</strong> (not four). The file already
contains messy rows <em>and</em> a summary block with <strong>counter amount</strong> vs
<strong>transaction amount</strong>. Finance HQ also keeps a consolidated workbook.</p>
<p class="legend">
<span style="background:#FFF9C4">Duplicate receipt</span>
<span style="background:#FFE0B2">Declined — transaction ₹0</span>
<span style="background:#FFCDD2">Counter ≠ tariff</span>
<span style="background:#E1BEE7">Unknown plaza</span>
</p>
<p><a href="../finance-email-samples.zip">Download zip (all plazas)</a> ·
<a href="HO_Finance_ConsolidatedInbox_18Dec2026.xlsx">HO consolidated sample (5 cities)</a></p>
<h2>Column meanings</h2>
<ul>
<li><strong>counter_amount</strong> — quote shown at lane / on receipt export</li>
<li><strong>transaction_amount</strong> — rupees actually debited (0 if DECLINED)</li>
<li><strong>tariff_amount</strong> — official price from HO CSV</li>
<li><strong>mismatch_reason</strong> — free-text excuse from plaza (still not trusted)</li>
</ul>
{"".join(sections)}
</body></html>"""
    (OUT / "index.html").write_text(html, encoding="utf-8")


def zip_samples():
    zpath = OUT.parent / "finance-email-samples.zip"
    with ZipFile(zpath, "w", ZIP_DEFLATED) as zf:
        for path in OUT.rglob("*"):
            if path.is_file():
                zf.write(path, Path("finance-email-samples") / path.relative_to(OUT))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    write_tariffs_csv()
    saved = {}
    for plaza in PLAZAS:
        saved[plaza[0]] = save_plaza_close(plaza, rich=(plaza[0] == "P01"))
    save_ho_consolidation()
    write_index(saved)
    zip_samples()
    print(f"Wrote {len(PLAZAS)} shift-close workbooks + HO consolidation under {OUT}")


if __name__ == "__main__":
    main()