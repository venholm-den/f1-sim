"""Build a portable read-only comparison from verified historical paths."""
import csv
import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import mean

LEDGER = Path("outputs/phase9/r2/verified.csv")
PIN = "c45eb1f48bcf78be49c935a9a4b9038ec0303616fa76fa6fb73fbf6f26b85df7"
OUT = Path("outputs/phase10")
WEB = Path("portable_app/web/season_comparison.json")
LABELS = {"recent":"Recent error", "coverage":"Forecast coverage", "reserve":"Cash reserve",
          "local_yield_flex":"Flexible value", "local_yield":"Value draft", "recent_chip":"Recent error + chip model"}


def read_rows(path):
    with path.open(encoding="utf-8-sig",newline="") as stream:
        return list(csv.DictReader(stream))


def paired_error(pairs):
    """Two-lag Bartlett standard error with no covariance across seasons or gaps."""
    avg = mean(pairs.values())
    n = len(pairs)
    variance = sum((d-avg)**2 for d in pairs.values())
    for lag in (1,2):
        covariance = sum((d-avg)*(pairs[y,r-lag]-avg) for (y,r),d in pairs.items() if (y,r-lag) in pairs)
        variance += 2*(1-lag/3)*covariance
    return math.sqrt(max(0., variance))/n


def metrics(rows):
    grouped = defaultdict(dict)
    for row in rows:
        if not int(row["n"]):
            continue
        key = int(row["year"]),int(row["round"])
        pair = float(row["baseline"]),float(row["challenger"])
        samples = grouped[row["target"]]
        if key in samples or not all(math.isfinite(x) and x>=0 for x in pair):
            raise ValueError("Invalid paired errors")
        samples[key] = pair
    result = []
    for target, samples in grouped.items():
        for year in (0,2024,2025,2026):
            group = {k:v for k,v in samples.items() if not year or year==k[0]}
            if not group:
                continue
            delta = {k:b-a for k,(a,b) in group.items()}
            result.append(dict(year=year,target=target,rounds=len(group),
                               baseline=mean(x[0] for x in group.values()),
                               candidate=mean(x[1] for x in group.values()),
                               delta=mean(delta.values()),se=paired_error(delta),
                               wins=sum(d<0 for d in delta.values())))
    return result


def paths():
    if hashlib.sha256(LEDGER.read_bytes()).hexdigest() != PIN:
        raise ValueError("Phase 9 ledger drift")
    records = defaultdict(dict)
    events = {}
    for row in read_rows(LEDGER):
        arm = row["arm"]
        if arm not in LABELS:
            continue
        y,n = int(row["year"]), int(row["round"])
        mode = row["scenario"] + ("_shared" if row["common"]=="True" else "")
        key = f"{y}_{mode}"
        event = [row["event"].removesuffix(" Grand Prix"),row["timing"]]
        if events.setdefault((y,n),event) != event:
            raise ValueError("Inconsistent event")
        path = records[key].setdefault(arm, [])
        if len(path)+1 != n:
            raise ValueError("Out-of-order weekend")
        path.append([int(row["net"]), row["chip"],row["boost"],row["triple"],row["team"]])
    for year,size in ((2024,24),(2025,24),(2026,23)):
        for mode in ("original","archive","continuity"):
            for suffix in (("","_shared") if year==2026 else ("",)):
                for arm in LABELS:
                    if len(records[f"{year}_{mode}{suffix}"][arm]) != size:
                        raise ValueError("Missing weekend")
    return dict(labels=LABELS,paths=records,source=PIN,
                events={y:[events[y,n] for n in range(1,size+1)] for y,size in [(2024,24),(2025,24),(2026,23)]})


def run():
    data = paths()
    source = OUT/"accuracy.csv"
    data["accuracy"] = metrics(read_rows(source))
    data["accuracy_source"] = hashlib.sha256(source.read_bytes()).hexdigest()
    with (OUT/"paired.csv").open("w",encoding="utf8",newline="") as stream:
        writer = csv.DictWriter(stream,fieldnames=data["accuracy"][0])
        writer.writeheader()
        writer.writerows(data["accuracy"])
    WEB.write_text(json.dumps(data,allow_nan=False,separators=(",",":")),encoding="utf8")


if __name__ == "__main__":
    run()
