"""Read-only, checksum-verified inactive-driver quote audit."""
import csv
from collections import defaultdict
from datetime import datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path

from scripts import phase7
from src import fantasy_market as market


def captures(roots):
    found = defaultdict(list)
    seen = set()
    for label, workspace in roots.items():
        root = market.archive_root(workspace)
        for path in sorted((root / "captures").glob("*_official_202[456]_*/manifest.json")):
            manifest = json.loads(path.read_bytes())
            folder = market._capture_folder(root, manifest)
            if folder != path.parent.resolve():
                raise ValueError("Misdirected capture")
            raw = (folder / "raw.json").read_bytes()
            digest = sha256(raw).hexdigest()
            if digest != manifest["raw_sha256"]:
                raise ValueError("Invalid raw capture")
            rows = market._capture_rows(root, manifest)
            instant = datetime.fromisoformat(manifest["captured_at"])
            if not instant.tzinfo or len(rows) != manifest["row_count"]:
                raise ValueError("Incomplete capture")
            _, y, n = manifest["key"].split("_")
            key = (int(y), int(n))
            if (key, instant, digest) in seen:
                continue
            seen.add((key, instant, digest))
            for r in rows:
                if (r["source"] != "official" or (int(r["season"]), int(r["round"])) != key
                        or r["captured_at"] != manifest["captured_at"]):
                    raise ValueError("Inconsistent metadata")
                if r["asset_type"] == "driver":
                    found[key].append((instant, label, digest, r))
    return found


def quotes(records, event):
    start = event["start_times"]
    proxy = datetime.fromisoformat(start["sprint" if event["sprint"] else "qualifying"]) - timedelta(minutes=15)
    race = datetime.fromisoformat(start["race"])
    return proxy, sorted(((t, source, digest, r) for t, source, digest, r in records
                         if proxy - timedelta(days=7) <= t < proxy and r["event"] == event["name"]
                         and datetime.fromisoformat(r["race_start"]) == race
                         and r["points_status"] == "unavailable"), key=lambda item: item[0])


def exits(before, current):
    last = {a["asset_id"]: a for a in before if a["asset_type"] == "driver" and a["is_active"] == "true"}
    for a in current:
        if a["asset_type"] == "driver" and a["asset_id"] in last and a["is_active"] == "false":
            yield last[a["asset_id"]], a


def run():
    out = Path("outputs/phase8")
    roots = {"main": Path.cwd(), "desktop": Path.home() / "AppData/Local/RaceWorkbench",
             "recovery": Path.home() / "OneDrive/Documents/GitHub/f1-sim"}
    archive = captures(roots)
    _, pins = phase7.engine.u.archive(phase7.eb55.ADAPTIVE)
    records, covered = [], []
    for year, count in [(2024,24), (2025,24), (2026,23)]:
        raw, markets, source = phase7.engine.d.read_market(Path.cwd(), year)
        if source != pins[str(year)] or len(raw["races"]) != count:
            raise ValueError("Market drift")
        for n, event in enumerate(raw["races"], 1):
            if int(event["roundNumber"]) != n:
                raise ValueError("Out-of-order rounds")
            proxy, rows = quotes(archive[year,n], event)
            if rows:
                covered.append(f"{year} R{n}")
            for prev, a in exits(markets.get(n-1, []), markets[n]):
                code = a["code"]
                history = [v for v in rows if v[3]["code"] == code]
                if len({v[3]["asset_id"] for v in history}) > 1:
                    raise ValueError("Ambiguous driver ID")
                latest = history[-1] if history else None
                inactive = [v for v in history if v[3]["is_active"].lower() == "false"]
                verified = latest and latest in inactive
                value = float(latest[3]["price"]) if verified else ""
                records.append(dict(year=year, round=n, event=event["name"], asset=a["asset_id"],
                                    original=prev["price"], archive=a["price"],
                                    continuity=round(prev["price"]+prev["price_change"],1),
                                    proxy=proxy.isoformat(), official_inactive=value,
                                    inactive_captures=len(inactive), captured=latest[0].isoformat() if latest else "",
                                    latest_active=latest[3]["is_active"] if latest else "",
                                    latest_price=latest[3]["price"] if latest else "",
                                    official_team=latest[3]["team"] if latest else "",
                                    source=latest[1] if latest else "", raw_sha256=latest[2] if latest else ""))
    with (out / "prices.csv").open("w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f,fieldnames=list(records[0]))
        w.writeheader()
        w.writerows(records)
    lines = ["# Inactive driver prices", "",
             "Read-only scan of main, RaceWorkbench desktop and recovery market archives. The comparison uses stable seat identifiers for the prior active round and the current inactive listing. Official feed comparisons require a unique driver identity within the event, an exact race timestamp and matching event name. The latest quote in the seven days before the proxy must show the driver inactive. The proxy is 15 minutes before Sprint or qualifying. Capture and row checksums are verified. A listing cannot prove the proceeds of a completed transfer.", "",
             f"Across 71 weekends the archive contains eligible official driver captures for {len(covered)} weekends ({', '.join(covered)}).",
             f"Of {len(records)} active-to-inactive transitions, {sum(r['archive'] == r['continuity'] for r in records)} retrospective quotes equal the previous price plus its change. The values can share a source.", "",
             "| Round | Asset | Last active | Archive | Continuity | Inactive feed | Captures |",
             "|---|---|---:|---:|---:|---:|---:|"]
    for r in records:
        lines.append(f"| {r['year']} R{r['round']} | {r['asset']} | {r['original']} | {r['archive']} | {r['continuity']} | {r['official_inactive'] or 'unknown'} | {r['inactive_captures']} |")
    lines.extend(["", "## Activity conflicts", ""])
    for r in records:
        if r["latest_active"].lower() == "true":
            lines.append(f"- {r['year']} R{r['round']} {r['asset']} was still active at {r['latest_price']}M at {r['captured']}. The retrospective inactive flag cannot be assumed at lock.")
    (out / "prices.md").write_text("\n".join(lines)+"\n",encoding="utf8")


if __name__ == "__main__":
    run()

