"""Writes the dashboard (HTML) and the data dictionary (Markdown) from the results."""
from html import escape

CSS = """
:root{color-scheme:light dark;--bg:#fff;--ink:#191919;--muted:#666;--line:#e4e4e4;--bar:#257de0}
@media(prefers-color-scheme:dark){:root{--bg:#191919;--ink:#efefef;--muted:#9c9c9c;--line:#383838;--bar:#338ced}}
*{box-sizing:border-box}
body{margin:0 auto;max-width:1000px;padding:32px 20px 64px;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,sans-serif}
h1{font-size:26px;line-height:1.2;margin:0 0 4px}h2{font-size:18px;margin:40px 0 4px}p{margin:0 0 14px;color:var(--muted);max-width:70ch}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:20px;margin:24px 0;padding:18px 0;border-block:1px solid var(--line)}
.tiles b{display:block;font-size:26px;font-weight:600}.tiles span{color:var(--muted)}
.row{display:grid;grid-template-columns:minmax(130px,290px) 1fr;gap:14px;align-items:center;padding:5px 0}
.row:hover{background:color-mix(in srgb,var(--bar) 9%,transparent)}
.track{display:flex;align-items:center;gap:8px;padding-right:64px}.bar{height:16px;min-width:2px;background:var(--bar);border-radius:0 4px 4px 0}
.track span{font-variant-numeric:tabular-nums;margin-right:-64px;white-space:nowrap}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px}
th,td{text-align:left;padding:8px 12px 8px 0;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--muted);font-weight:500}.n{text-align:right;font-variant-numeric:tabular-nums}
"""


def bars(rows):
    """rows: (label, value, text shown, tooltip)"""
    top = max((r[1] for r in rows), default=0) or 1
    return "".join(f'<div class="row" title="{escape(tip)}"><div>{escape(label)}</div><div class="track">'
                   f'<div class="bar" style="width:{100 * v / top:.1f}%"></div><span>{escape(text)}</span></div></div>'
                   for label, v, text, tip in rows)


def table(headers, rows):
    def cell(v, tag="td"):
        num = isinstance(v, (int, float))
        text = f"{v:,}" if isinstance(v, int) else f"{v:.2f}" if num else str(v)
        return f'<{tag}{" class=n" if num else ""}>{escape(text)}</{tag}>'
    first = rows[0] if rows else [""] * len(headers)
    head = "".join(f'<th{" class=n" if isinstance(v, (int, float)) else ""}>{escape(h)}</th>' for h, v in zip(headers, first))
    body = "".join("<tr>" + "".join(cell(v) for v in r) + "</tr>" for r in rows)
    return f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def write_dashboard(con, tests, noise, path):
    q = lambda sql: con.execute(sql).fetchall()
    raw, fact, quar, review = q("""SELECT (SELECT count(*) FROM raw_transactions), (SELECT count(*) FROM fct_transaction),
        (SELECT count(*) FROM quarantine_transactions), (SELECT count(review_flags) FROM fct_transaction)""")[0]
    results = q("SELECT * FROM dq_results ORDER BY rows_failed DESC, check_id")
    found = q("SELECT * FROM dq_detection ORDER BY recall DESC, error_type")
    planted, caught = sum(r[2] for r in found), sum(r[3] for r in found)
    issues = q("""SELECT issue_id, severity, rows_affected, owner, next_step, status FROM dq_issue_log
                  ORDER BY CASE severity WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END, rows_affected DESC""")
    tiles = [(f"{raw:,}", "raw rows received"), (f"{100 * fact / raw:.2f}%", f"report-ready ({fact:,} rows)"),
             (f"{quar:,}", "rows quarantined"), (f"{review:,}", "report-ready rows to review"), (f"{len(issues)}", "open issues")]
    html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>AML data quality dashboard</title><style>{CSS}</style></head><body>
<h1>AML data quality dashboard</h1><p>Can this month's transactions be trusted for financial crime reporting? The data is synthetic, with errors planted on purpose.</p>
<div class="tiles">{"".join(f"<div><b>{a}</b><span>{escape(b)}</span></div>" for a, b in tiles)}</div>
<h2>Rows failing each check</h2><p>One row can fail more than one check.</p>
{bars([(r[2], r[5], f"{r[5]:,}", f"{r[0]} {r[1]}: {r[6]:.2f}% pass, target {r[7]}%, action: {r[3]}") for r in results])}
<h2>Share of planted errors caught</h2><p>The checks caught {caught:,} of {planted:,} planted errors ({100 * caught / max(planted, 1):.1f}%). Cleaning also repaired {noise[1]:,} of {noise[0]:,} rows with untidy text.</p>
{bars([(r[0].replace("_", " ").capitalize(), r[4] or 0, f"{r[4] or 0:.1f}%", f"{r[1]}: caught {r[3]:,} of {r[2]:,}") for r in found])}
<h2>Issue log</h2><p>A check that falls below its target opens an issue with an owner.</p>
{table(["Issue", "Severity", "Rows", "Owner", "Next step", "Status"], issues)}
<h2>All check results</h2>
{table(["Check", "Dimension", "Rule", "Action", "Failed", "Pass %", "Target %", "Status"], [(r[0], r[1], r[2], r[3], r[5], r[6], r[7], r[8]) for r in sorted(results)])}
<h2>Detection detail</h2><p>"Not planted" means the check flagged a row we did not damage. It may be a real oddity or a false alarm.</p>
{table(["Planted error", "Check", "Planted", "Caught", "Caught %", "Flagged, not planted"], found)}
<h2>Model tests passed</h2><ul>{"".join(f"<li>{escape(t)}</li>" for t in tests)}</ul>
</body></html>"""
    path.write_text(html, encoding="utf-8")


def write_dictionary(rows, path):
    out = ["# Data dictionary and column lineage", "",
           "Generated by `src/pipeline.py` from `metadata/data_dictionary.csv`. Edit the CSV, not this file.", ""]
    current = None
    for r in rows:
        if r["table"] != current:
            current = r["table"]
            out += ["", f"## {current}", "", "| Column | Type | Meaning | Sensitivity | Comes from | How it is made |",
                    "|---|---|---|---|---|---|"]
        out.append(f"| {r['column']} | {r['type']} | {r['description']} | {r['sensitivity']} | {r['source']} | {r['transformation']} |")
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
