"""Read-only Workbench season comparisons and independent pre-lock scoring."""
import json
from pathlib import Path

from src.app_services.fantasy_strategy import EXAMPLE

REPORT = EXAMPLE.with_name("season_comparison.json")


def validation(root):
    from scripts.p10_track import aggregate, score

    workspace = Path(root).resolve()
    folder = workspace / "outputs/phase10"
    index = folder / "validation/pairs.json"
    if not index.is_file():
        return {"status":"pending", "rounds":0, "scores":[]}
    try:
        pairs = json.loads(index.read_bytes())
        if not isinstance(pairs, list) or not 1 <= len(pairs) <= 30:
            raise ValueError("Invalid trial index")
        ledger, rounds = [], set()
        for pair in pairs:
            snapshot = (index.parent / pair["snapshot"]).resolve()
            result = (index.parent / pair["result"]).resolve()
            if (snapshot.parent != folder / "snapshots" or result.name != "manifest.json"
                    or result.parent.parent != workspace / "data/fantasy_market/captures"):
                raise ValueError("Unexpected source")
            observations = score(snapshot, result)
            event = observations[0]
            if event["year"] != 2027 or event["round"] in rounds or event["synthetic"]:
                raise ValueError("Invalid trial cohort")
            rounds.add(event["round"])
            ledger.extend(observations)
        return {"status":"verified", "rounds":len(rounds),
                "scores":list(aggregate(ledger,["market","scope"]))}
    except (OSError, ValueError, KeyError, TypeError, IndexError, OverflowError):
        return {"status":"invalid", "rounds":0, "scores":[]}


def comparison(workspace):
    payload = json.loads(REPORT.read_bytes())
    payload["live"] = validation(workspace)
    return payload
