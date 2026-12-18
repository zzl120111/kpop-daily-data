#!/usr/bin/env python3
"""Publish an immutable daily chart snapshot for UNIVERSE from existing observed ranks."""
import argparse
from collections import defaultdict
from datetime import date, datetime, timezone
import json
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from tools.observation_pipeline import read_records, validate


def publish(root, day):
    day = date.fromisoformat(day).isoformat()
    index_path = root / "index.json"
    index = json.loads(index_path.read_text("utf-8"))
    target = root / "archive" / f"{day}.jsonl"
    relative = target.relative_to(root).as_posix()
    if target.exists():
        if not any(item["path"] == relative for item in index["files"]):
            raise ValueError(f"Existing archive is missing from the index: {day}")
        return {"date": day, "status": "already_published", "path": relative}

    platforms = defaultdict(lambda: defaultdict(list))
    for file in sorted((root / day[:4] / day[5:7]).glob("*.jsonl")):
        for row in read_records(file):
            if row.get("event_date") != day or row.get("metric") != "rank" or row.get("status") != "verified":
                continue
            if type(row.get("value")) is not int or row["value"] < 1:
                continue
            name = row.get("entity_name") or ""
            if " — " not in name or not all(part.strip() for part in name.rsplit(" — ", 1)):
                continue
            if urlsplit(row.get("source_url") or "").scheme not in {"https", "http"}:
                continue
            ts = datetime.fromisoformat(row["collected_at"].replace("Z", "+00:00"))
            if ts.tzinfo is None:
                raise ValueError("Collection timestamps need a timezone")
            # Prefer the latest coherent published batch for each platform. Never stitch
            # mismatched observations into a chart that was never published.
            key = (ts.astimezone(timezone.utc), row["source"])
            platforms[row["platform_id"]][key].append(row)

    records = []
    for platform, batches in sorted(platforms.items()):
        selected = batches[max(batches)]
        if len({r["entity_id"] for r in selected}) != len(selected):
            raise ValueError(f"Conflicting ranked entries in one {platform} batch on {day}")
        records.extend(sorted(selected, key=lambda r: (r["value"], r["entity_id"])))
    if not records:
        return {"date": day, "status": "no_verified_ranks"}

    errors = validate(records)
    if errors:
        raise ValueError("; ".join(errors))
    if any(item["path"] == relative for item in index["files"]):
        raise ValueError(f"Archive is registered but its file is missing: {day}")
    index["files"].append({"path": relative, "platform_id": "archive_snapshot",
        "records": len(records), "min_date": day, "max_date": day,
        "metrics": ["rank"], "entity_count": len({r["entity_id"] for r in records})})
    index["files"].sort(key=lambda item:(item["max_date"], item["platform_id"]), reverse=True)
    index["updated_at"] = datetime.now(timezone.utc).isoformat()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n"
                              for r in records), encoding="utf-8")
    index_path.write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"date": day, "status": "published", "records": len(records), "platforms": sorted(platforms),
            "path": relative}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1] / "observations")
    parser.add_argument("--date", default=datetime.now(ZoneInfo("Asia/Singapore")).date().isoformat())
    args = parser.parse_args()
    print(json.dumps(publish(args.root, args.date), ensure_ascii=False))
