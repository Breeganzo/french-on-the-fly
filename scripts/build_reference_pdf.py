"""Build a printable reference PDF of the curriculum.

Reference material for the course author — deliberately NOT wired into the app.
Renders HTML straight from the lesson JSON (no Markdown step, so pandoc's
list/`$` quirks can't mangle the French), then prints it with headless Chrome.

    python scripts/build_reference_pdf.py                 # 216-day overview
    python scripts/build_reference_pdf.py --mode full 30  # full content, days 1-30
"""
import argparse
import html
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.content import all_lessons  # noqa: E402

CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
]

CSS = """
@page { size: A4; margin: 14mm 13mm 16mm 13mm; }
* { box-sizing: border-box; }
body { font-family: -apple-system, 'Segoe UI', Roboto, Helvetica, sans-serif;
       color: #16202e; font-size: 10.4pt; line-height: 1.5; margin: 0; }
h1.cover { font-size: 30pt; margin: 0 0 6px; color: #1d4ed8; letter-spacing: -.5px; }
.cover-wrap { text-align: center; padding-top: 78mm; page-break-after: always; }
.cover-sub { font-size: 12pt; color: #475569; }
.cover-meta { margin-top: 26px; font-size: 10pt; color: #64748b; }
.toc { page-break-after: always; }
.toc h2 { color: #1d4ed8; border-bottom: 2px solid #dbeafe; padding-bottom: 5px; }
.toc ol { columns: 2; column-gap: 26px; padding-left: 18px; font-size: 9.4pt; }
.toc li { margin-bottom: 3px; break-inside: avoid; }
.day { page-break-before: always; }
.day-head { border-left: 5px solid #1d4ed8; padding: 2px 0 2px 11px; margin-bottom: 10px; }
.day-no { font-size: 8.6pt; letter-spacing: .11em; text-transform: uppercase; color: #1d4ed8;
          font-weight: 700; }
.day-title { font-size: 15.5pt; font-weight: 700; margin: 2px 0 4px; }
.day-theme { font-size: 9.4pt; color: #64748b; font-style: italic; }
.pills { margin: 7px 0 0; }
.pill { display: inline-block; background: #eff6ff; color: #1e40af; border: 1px solid #bfdbfe;
        border-radius: 999px; padding: 1px 9px; font-size: 8.2pt; margin-right: 5px; }
h3.sec { font-size: 10.6pt; color: #1d4ed8; margin: 15px 0 6px;
         border-bottom: 1px solid #e2e8f0; padding-bottom: 3px; }
table { width: 100%; border-collapse: collapse; margin: 5px 0 2px; }
td { border: 1px solid #e2e8f0; padding: 4.5px 8px; vertical-align: top; font-size: 9.7pt; }
td.fr { width: 45%; font-weight: 600; color: #0f2557; }
td.en { color: #475569; }
tr { break-inside: avoid; }
.note { background: #f8fafc; border-left: 3px solid #cbd5e1; padding: 7px 11px;
        margin: 6px 0; font-size: 9.6pt; break-inside: avoid; }
.mission { background: #fffbeb; border-left: 3px solid #f59e0b; padding: 7px 11px;
           margin: 9px 0 0; font-size: 9.6pt; break-inside: avoid; }
.speaker { font-weight: 700; color: #1d4ed8; }
.dlg { margin: 3px 0; padding-left: 10px; border-left: 2px solid #e2e8f0; break-inside: avoid; }
.dlg .en { color: #64748b; font-size: 9pt; }

/* ---- overview mode ---- */
.month { page-break-before: always; }
.month-head { background: #1d4ed8; color: #fff; padding: 7px 12px; border-radius: 7px;
              margin-bottom: 10px; }
.month-no { font-size: 8.4pt; letter-spacing: .12em; text-transform: uppercase;
            opacity: .82; font-weight: 700; }
.month-title { font-size: 14pt; font-weight: 700; }
.week-band { font-size: 9.2pt; font-weight: 700; color: #1d4ed8; margin: 11px 0 3px;
             background: #eff6ff; padding: 3px 9px; border-radius: 5px; break-after: avoid; }
table.ov { width: 100%; border-collapse: collapse; margin-bottom: 3px; }
table.ov th { background: #f1f5f9; color: #334155; font-size: 8.2pt; text-align: left;
              padding: 4px 7px; border: 1px solid #e2e8f0; text-transform: uppercase;
              letter-spacing: .05em; }
table.ov td { border: 1px solid #e2e8f0; padding: 4px 7px; font-size: 9pt;
              vertical-align: top; }
table.ov td.d { width: 34px; text-align: center; font-weight: 700; color: #1d4ed8; }
table.ov td.t { font-weight: 600; color: #0f2557; }
table.ov td.k { width: 62px; color: #64748b; font-size: 8.4pt; }
table.ov td.c { width: 92px; color: #475569; font-size: 8.2pt; }
.legend { font-size: 8.6pt; color: #64748b; margin-top: 5px; }
"""


def esc(v) -> str:
    return html.escape(str(v if v is not None else "")).replace("\n", "<br/>")


def pair_table(items) -> str:
    """Render [{fr,en}] — or plain strings — as a two-column table."""
    rows = []
    for it in items or []:
        if isinstance(it, dict):
            fr = it.get("fr") or it.get("french") or it.get("q") or ""
            en = it.get("en") or it.get("english") or it.get("a") or ""
        else:
            fr, en = it, ""
        if not (fr or en):
            continue
        rows.append(f'<tr><td class="fr">{esc(fr)}</td><td class="en">{esc(en)}</td></tr>')
    return f"<table>{''.join(rows)}</table>" if rows else ""


def render_grammar(g) -> str:
    if not g:
        return ""
    if isinstance(g, str):
        return f'<h3 class="sec">Grammar</h3><div class="note">{esc(g)}</div>'
    out = [f'<h3 class="sec">Grammar — {esc(g.get("title", ""))}</h3>']
    if g.get("explain"):
        out.append(f'<div class="note">{esc(g["explain"])}</div>')
    out.append(pair_table(g.get("examples")))
    return "".join(out)


def render_dialogue(d) -> str:
    lines = d.get("lines") if isinstance(d, dict) else d
    if not lines:
        return ""
    title = d.get("title", "") if isinstance(d, dict) else ""
    out = [f'<h3 class="sec">Dialogue{" — " + esc(title) if title else ""}</h3>']
    for ln in lines:
        if isinstance(ln, dict):
            who = ln.get("who") or ln.get("speaker") or ""
            fr = ln.get("fr") or ln.get("text") or ""
            en = ln.get("en") or ""
            out.append(
                f'<div class="dlg"><span class="speaker">{esc(who)}</span> {esc(fr)}'
                + (f'<br/><span class="en">{esc(en)}</span>' if en else "")
                + "</div>"
            )
        else:
            out.append(f'<div class="dlg">{esc(ln)}</div>')
    return "".join(out)


def render_free(label, val) -> str:
    if not val:
        return ""
    if isinstance(val, dict):
        body = "".join(
            f"<div class='note'><b>{esc(k)}</b><br/>{esc(v)}</div>"
            if not isinstance(v, list) else pair_table(v)
            for k, v in val.items()
        )
    elif isinstance(val, list):
        body = pair_table(val) or "".join(f"<div class='note'>{esc(v)}</div>" for v in val)
    else:
        body = f"<div class='note'>{esc(val)}</div>"
    return f'<h3 class="sec">{esc(label)}</h3>{body}'


def build_html(lessons) -> str:
    parts = [
        "<!doctype html><html><head><meta charset='utf-8'>",
        f"<title>French on the Fly — reference</title><style>{CSS}</style></head><body>",
        "<div class='cover-wrap'>",
        "<h1 class='cover'>French on the Fly</h1>",
        f"<div class='cover-sub'>Curriculum reference — days 1 to {len(lessons)}</div>",
        "<div class='cover-meta'>Author reference copy · not distributed in the app</div>",
        "</div>",
        "<div class='toc'><h2>Contents</h2><ol>",
    ]
    for ls in lessons:
        parts.append(f"<li>Day {ls['day']} — {esc(ls.get('title', ''))}</li>")
    parts.append("</ol></div>")

    for ls in lessons:
        parts.append("<div class='day'><div class='day-head'>")
        parts.append(f"<div class='day-no'>Day {ls['day']}</div>")
        parts.append(f"<div class='day-title'>{esc(ls.get('title', ''))}</div>")
        if ls.get("theme"):
            parts.append(f"<div class='day-theme'>{esc(ls['theme'])}</div>")
        parts.append("<div class='pills'>")
        for lbl, key in (("Week", "week"), ("Month", "month"), ("CEFR", "cefr"),
                         ("Type", "kind")):
            if ls.get(key):
                parts.append(f"<span class='pill'>{lbl} {esc(ls[key])}</span>")
        parts.append("</div></div>")

        parts.append(render_grammar(ls.get("grammar")))
        if ls.get("vocab"):
            parts.append(f'<h3 class="sec">Vocabulary</h3>{pair_table(ls["vocab"])}')
        if ls.get("phrases"):
            parts.append(f'<h3 class="sec">Phrases</h3>{pair_table(ls["phrases"])}')
        parts.append(render_dialogue(ls.get("dialogue")))
        parts.append(render_free("Culture", ls.get("culture")))
        parts.append(render_free("Scenario hint", ls.get("scenario_hint")))
        parts.append(render_free("Checkpoint", ls.get("checkpoint")))
        if ls.get("mission"):
            parts.append(f"<div class='mission'><b>Mission</b><br/>{esc(ls['mission'])}</div>")
        parts.append("</div>")

    parts.append("</body></html>")
    return "".join(parts)


def contains(ls) -> str:
    """One-line summary of what a day actually holds."""
    bits = []
    if ls.get("grammar"):
        bits.append("grammar")
    if ls.get("vocab"):
        bits.append(f"{len(ls['vocab'])} words")
    if ls.get("phrases"):
        bits.append(f"{len(ls['phrases'])} phrases")
    if ls.get("dialogue"):
        bits.append("dialogue")
    if ls.get("culture"):
        bits.append("culture")
    if ls.get("checkpoint"):
        bits.append("checkpoint")
    return ", ".join(bits)


def build_overview_html(lessons) -> str:
    """A day-by-day map of the whole course: what is taught, when."""
    days = [l["day"] for l in lessons]
    months, order = {}, []
    for ls in lessons:
        m = ls.get("month") or 0
        if m not in months:
            months[m] = []
            order.append(m)
        months[m].append(ls)

    parts = [
        "<!doctype html><html><head><meta charset='utf-8'>",
        f"<title>French on the Fly — {len(lessons)}-day overview</title>",
        f"<style>{CSS}</style></head><body>",
        "<div class='cover-wrap'>",
        "<h1 class='cover'>French on the Fly</h1>",
        f"<div class='cover-sub'>Curriculum overview — what is taught on each of "
        f"the {len(lessons)} days</div>",
        f"<div class='cover-meta'>Days {min(days)}–{max(days)} · {len(order)} months"
        f" · author reference copy, not distributed in the app</div>",
        "</div>",
    ]

    for m in order:
        group = months[m]
        cefrs = sorted({l.get("cefr") for l in group if l.get("cefr")})
        themes = [l.get("theme") for l in group if l.get("theme")]
        parts.append("<div class='month'><div class='month-head'>")
        parts.append(
            f"<div class='month-no'>Month {m} · days {group[0]['day']}–{group[-1]['day']}"
            f" · {' / '.join(cefrs)}</div>"
        )
        parts.append(f"<div class='month-title'>{esc(themes[0] if themes else '')}</div>")
        parts.append("</div>")

        weeks, worder = {}, []
        for ls in group:
            w = ls.get("week") or 0
            if w not in weeks:
                weeks[w] = []
                worder.append(w)
            weeks[w].append(ls)

        for w in worder:
            wk = weeks[w]
            theme = next((l.get("theme") for l in wk if l.get("theme")), "")
            parts.append(
                f"<div class='week-band'>Week {w} — {esc(theme)}</div>"
                "<table class='ov'><tr><th>Day</th><th>Topic taught</th>"
                "<th>Type</th><th>Contains</th></tr>"
            )
            for ls in wk:
                parts.append(
                    f"<tr><td class='d'>{ls['day']}</td>"
                    f"<td class='t'>{esc(ls.get('title', ''))}</td>"
                    f"<td class='k'>{esc(ls.get('kind', ''))}</td>"
                    f"<td class='c'>{esc(contains(ls))}</td></tr>"
                )
            parts.append("</table>")
        parts.append("</div>")

    parts.append("</body></html>")
    return "".join(parts)


def find_chrome() -> str:
    for c in CHROME_CANDIDATES:
        if Path(c).exists():
            return c
    found = shutil.which("google-chrome") or shutil.which("chromium")
    if not found:
        raise SystemExit("Chrome/Chromium not found — install one or pass --html-only.")
    return found


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("days", nargs="?", type=int, default=0,
                    help="how many days to include (default: the whole course)")
    ap.add_argument("--mode", choices=("overview", "full"), default="overview",
                    help="overview = one line per day; full = every lesson in detail")
    ap.add_argument("-o", "--out", default=None)
    ap.add_argument("--html-only", action="store_true")
    args = ap.parse_args()

    by_day = {l["day"]: l for l in all_lessons() if l.get("day")}
    if not by_day:
        raise SystemExit("No lessons found.")
    last = args.days or max(by_day)
    lessons = [by_day[d] for d in range(1, last + 1) if d in by_day]

    if args.out:
        out = Path(args.out)
    else:
        stem = ("overview" if args.mode == "overview" else "full")
        out = ROOT / "reference" / f"french-{stem}-days-1-{last}.pdf"
    out.parent.mkdir(parents=True, exist_ok=True)

    doc = (build_overview_html(lessons) if args.mode == "overview"
           else build_html(lessons))
    html_path = Path(tempfile.mkdtemp()) / "reference.html"
    html_path.write_text(doc, encoding="utf-8")
    print(f"HTML  {html_path}  ({html_path.stat().st_size/1024:.0f} KB, "
          f"{len(lessons)} days, mode={args.mode})")
    if args.html_only:
        return

    subprocess.run(
        [find_chrome(), "--headless=new", "--disable-gpu", "--no-sandbox",
         "--no-pdf-header-footer", "--virtual-time-budget=20000",
         f"--print-to-pdf={out}", html_path.as_uri()],
        check=True, capture_output=True,
    )
    import re
    data = out.read_bytes()
    counts = [int(m[1]) for m in re.finditer(rb"/Count\s+(\d+)", data)]
    pages = max(counts) if counts else 0
    print(f"PDF   {out}  ({len(data)/1024:.0f} KB, ~{pages} pages)")


if __name__ == "__main__":
    main()
