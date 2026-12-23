"""Consolidated Phase 13 dashboard with single-intervention diagnostics."""
from pathlib import Path
from unittest.mock import patch
from html import escape

import pandas as pd

from scripts import p11_audit, p12_fantasy, p12_report

ROOT = Path("outputs/phase13")


def diagnostic(kind):
    transfers = kind == "transfers"
    rows = pd.read_csv(ROOT/kind/"summary.csv", keep_default_na=False)
    table = []
    for r in rows.itertuples():
        change = ("Keep " + r.outgoing if transfers else
                  "Spend Triple Boost" if r.alternative else "Hold " + r.baseline.replace("_", " "))
        later = r.future if transfers else r.downstream
        total = r.total if transfers else r.score
        if r.immediate + later != r.delta or 6101 + r.delta != total:
            raise ValueError("Counterfactual drift")
        cells = [r.event.removesuffix(" Grand Prix"), change, f"{r.immediate:+.0f}", f"{later:+.0f}",
                 f"{r.delta:+.0f}", f"{total:,.0f}"]
        table.append("<tr>" + "".join("<td>" + escape(x) + "</td>" for x in cells) + "</tr>")
    return """<div class="box"><table><thead><tr><th>Weekend</th><th>Change</th><th>Immediate</th>
    <th>Subsequent</th><th>Net change</th><th>Season</th></tr></thead><tbody>""" + "".join(table) + "</tbody></table></div>"


def run():
    blocks = []
    for name in ("r1", "r2", "boost", "reserve", "persistence"):
        folder = ROOT/name
        p12_fantasy.audit(folder)
        frame = pd.read_csv(folder/"verified.csv", keep_default_na=False)
        if blocks:
            p11_audit.check_control(frame, blocks[0])
            frame = frame[frame.arm != "recent"]
        blocks.append(frame)
    full = pd.concat(blocks, ignore_index=True)
    p11_audit.check_coverage(full, full.arm.unique())
    out = ROOT/"comparison"
    out.mkdir(exist_ok=True)
    full.to_csv(out/"verified.csv", index=False)
    with patch.object(p11_audit, "TARGET", 6201):
        scores = p11_audit.summarize(full)
    scores.to_csv(out/"leaderboard.csv")
    html = p12_report.HTML.replace("Phase 12","Phase 13").replace("PHASE 12","PHASE 13")
    html = html.replace("r.arm==='timed_discount'", "r.arm==='persistent'")
    html = html.replace("const names={", """const names={persistent:'Keep boost · 10 pts', persistent_5:'Keep boost · 5 pts',
 persistent_8:'Keep boost · 8 pts',persistent_12:'Keep boost · 12 pts',spendable:'Protect cash reserve',
 constructor_half:'Constructor · 5 pts',stable:'Boost without reserve correction',driver_half:'Half driver blend',
 driver_full:'Full driver replacement',stable_only:'Boost only',tight:'Tight boost margin',""")
    html = html.replace("<h2>Strategy rankings", """<p>Three passing thresholds lead to the same season scores.
    At Monza, keeping Mercedes and doubling Antonelli added 112 points. Without that weekend, the top strategy
    would miss the target. These are exploratory historical results.</p><h2>Strategy rankings""")
    extra = """<h2>What if we changed one decision?</h2>
    <p>Each row starts with the same resources as the reference, changes one decision and replans through Abu Dhabi.
    These separate simulations cannot be added together. Reference score 6,101 at last-active prices.</p>
    <h3>Chip timing</h3>""" + diagnostic("chip_paths") + "<h3>Transfer holds</h3>" + diagnostic("transfers")
    html = html.replace("<footer>", extra + "<footer>")
    html = html.replace("Other weekends rely on fallback estimates.",
                        "Some strategies blend pre-lock driver forecasts in Bahrain and Abu Dhabi with fallback constructor estimates.")
    with patch.object(p12_report, "HTML", html):
        p12_report.report(out)
    print(len(full), "audited decisions across", full.arm.nunique(), "strategies")


if __name__ == "__main__":
    run()
