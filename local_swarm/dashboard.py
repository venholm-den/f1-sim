"""HTML snapshot of the queue. No server, JavaScript or third-party assets."""
from collections import Counter
from datetime import datetime, timezone
from html import escape
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

STATES = ("running", "needs_review", "failed", "queued", "completed", "reviewed")

STYLE = """
*{box-sizing:border-box}
body{margin:0;background:#0e141b;color:#edf2f7;font:15px/1.5 system-ui,sans-serif}
main{width:min(1240px,94%);margin:auto;padding:36px 0}
header,section,article{display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap}
header{border-top:3px solid #ee6152;padding-top:20px}
h1,h2,p{margin:0}h1{font-size:32px;letter-spacing:-1px}h2{font-size:20px;margin:30px 0 12px}
small,time,.metric{color:#adc0d3;font:13px/1.6 Consolas,monospace}
label,.status{font-size:11px;letter-spacing:1px;text-transform:uppercase;font-weight:700}
label{color:#f88d77}
section{margin:22px 0 12px}
section div{min-width:115px;flex:1;background:#1a2532;padding:14px 20px;border-radius:9px}
strong{display:block;font-size:26px;font-variant-numeric:tabular-nums}
aside{padding:15px 20px;background:#252621;border-left:3px solid #e8bf78;margin-top:20px}
article{padding:16px 10px;border-top:1px solid #2b394b;overflow-wrap:anywhere}
article div{min-width:0;flex:1 1 145px}article div:first-child{flex:2 1 250px}
.status{display:inline-block;padding:4px 9px;border-radius:5px;background:#253142;color:#b7c7dc}
.running{color:#79c8ff;background:#123553}.failed{color:#ff988c;background:#45252c}
.needs_review{color:#ffd180;background:#443623}.completed,.reviewed{color:#7ae3bf;background:#143d36}
a{color:#84dbf7;text-underline-offset:4px}a:hover{color:white}
.error{color:#ffaaa2}footer{margin-top:32px;border-top:1px solid #344158;padding:16px 0}
@media(max-width:640px){article div:first-child{flex-basis:100%}main{padding:18px 0}}
"""


def _link(folder, key):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", key):
        return ""
    file = folder / "answers" / f"{key}.txt"
    if file.is_file() and file.resolve() == file.absolute():
        return f'<a href="./answers/{key}.txt">Read answer ↗</a>'
    return ""


def _row(folder, job):
    def field(key):
        return escape(str(job.get(key) or ""))

    status = job.get("status")
    badge = status if status in STATES else "unknown"
    elapsed = job.get("elapsed_s")
    duration = f"{elapsed:.1f}s" if isinstance(elapsed, (float, int)) else "—"
    tokens = job.get("tokens")
    usage = f"{tokens:,} tokens" if isinstance(tokens, int) else "Tokens unavailable"
    stamp = next((field(k) for k in ("finished", "started", "created") if job.get(k)), "")
    return f"""<article>
<div><label>{field('kind')}</label><p><b>{field('title')}</b></p>
<small>{field('id')}</small></div>
<div><span class="status {badge}">{badge.replace('_', ' ')}</span>
<p>{field('check')}</p><p class="error">{field('error')}</p></div>
<div><p>{field('model')}</p><span class="metric">{duration} · {usage}</span></div>
<div><time>{stamp}</time><p>{_link(folder, str(job['id']))}</p></div></article>"""


def render(folder: Path, jobs: list[dict]) -> Path:
    """Publish a complete snapshot atomically, with active jobs first."""
    folder.mkdir(parents=True, exist_ok=True)
    folder = folder.resolve()
    jobs = [dict(job, status="reviewed", check=f"{job['status']} · {job['note']}") if job.get("note") else job
            for job in jobs]
    counts = Counter(job.get("status") for job in jobs)
    active = counts["queued"] + counts["running"]
    refresh = '<meta http-equiv="refresh" content="5">' if active else ""
    clock = datetime.now(timezone.utc).strftime("%d %b %Y · %H:%M:%S UTC")
    claude = sum("claude" in str(j.get("model")).lower() for j in jobs)
    cards = "".join(f"<div><small>{state.replace('_', ' ').title()}</small><strong>{counts[state]}</strong></div>"
                    for state in STATES)
    pending = counts["failed"] + counts["needs_review"]
    handoff = (f"<aside><b>{pending} awaiting attention.</b> Check the flagged jobs and their answers "
               "before retrying or handing off to Claude.</aside>" if pending else "")
    priority = dict(zip(STATES, range(len(STATES))))
    ordered = sorted(reversed(jobs), key=lambda j: priority.get(j.get("status"), 5))
    rows = "".join(_row(folder, j) for j in ordered) or "<p>No tasks submitted yet.</p>"
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">{refresh}
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">
<title>Local swarm · Activity</title><style>{STYLE}</style></head>
<body><main><header><div><label>Race Workbench / Engineering</label><h1>Local swarm</h1></div>
<div><time>{clock}</time><p>{'Refreshes every 5 seconds' if active else 'Queue idle · Refresh after adding work'}</p></div>
</header><section>{cards}</section><p>Local models · {len(jobs)-claude} &nbsp; / &nbsp; Claude · {claude} &nbsp; / &nbsp; Total jobs · {len(jobs)}</p>
{handoff}<h2>Task activity</h2>{rows}<footer><small>Times show the latest recorded event for each task.
Review model answers before applying changes. Token counts reflect reported usage per job.</small></footer>
</main></body></html>"""
    target = folder / "dashboard.html"
    with NamedTemporaryFile(mode="w", dir=folder, encoding="utf-8", delete=False) as temp:
        temp.write(page)
    Path(temp.name).replace(target)
    return target
