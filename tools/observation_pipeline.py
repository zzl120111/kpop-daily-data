#!/usr/bin/env python3
"""Validate and append normalized K-POP platform observations without silent deduplication."""
import argparse, json, re, sys
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

ROOT=Path(__file__).resolve().parents[1]
ALLOWED_METRICS={"rank","streams","views","likes","comments","followers","subscribers","reposts","replies","shares","video_views","hashtag_views","community_members","sales","downloads","listeners","chart_score","popularity","cumulative_streams","engagement_rate","other"}
ALLOWED_STATUS={"verified","estimated","not_published","unavailable","failed","disputed"}
ALLOWED_CONFIDENCE={"high","medium","low",None}
REQUIRED={"observation_id","entity_id","platform_id","metric","event_date","collected_at","status","schema_version"}

def read_records(path):
    raw=Path(path).read_text("utf-8")
    if not raw.strip(): return []
    if path.suffix.lower()==".jsonl":
        return [json.loads(line) for line in raw.splitlines() if line.strip()]
    obj=json.loads(raw)
    return obj if isinstance(obj,list) else obj.get("observations",[])

def validate(records):
    errors=[]; seen=set()
    for i,r in enumerate(records):
        label=f"record[{i}]"
        if not isinstance(r,dict):
            errors.append(f"{label}: expected object");continue
        missing=REQUIRED-r.keys()
        if missing: errors.append(f"{label}: missing {','.join(sorted(missing))}")
        oid=r.get("observation_id")
        if oid in seen: errors.append(f"{label}: duplicate observation_id within input: {oid}")
        if oid: seen.add(oid)
        if r.get("metric") not in ALLOWED_METRICS: errors.append(f"{label}: invalid metric")
        if r.get("status") not in ALLOWED_STATUS: errors.append(f"{label}: invalid status")
        if r.get("confidence") not in ALLOWED_CONFIDENCE: errors.append(f"{label}: invalid confidence")
        if "value" in r and r["value"] is not None and (isinstance(r["value"],bool) or not isinstance(r["value"],(int,float))): errors.append(f"{label}: value must be number or null")
        try: date.fromisoformat(str(r.get("event_date","")))
        except ValueError: errors.append(f"{label}: event_date must be YYYY-MM-DD")
        try:
            ts=datetime.fromisoformat(str(r.get("collected_at","")).replace("Z","+00:00"))
            if ts.tzinfo is None: errors.append(f"{label}: collected_at must include timezone")
        except ValueError: errors.append(f"{label}: collected_at must be ISO-8601")
        url=r.get("source_url")
        if url and urlparse(str(url)).scheme not in ("http","https"): errors.append(f"{label}: source_url must be http(s)")
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}",str(r.get("platform_id",""))): errors.append(f"{label}: unsafe platform_id")
    return errors

def ingest(input_path, output_root, dry_run=False, skip_existing=False):
    records=read_records(Path(input_path))
    input_count=len(records)
    errors=validate(records)
    if errors: raise ValueError("\n".join(errors))
    buckets={}
    for r in records:
        bucket=Path(output_root)/r["event_date"][:4]/r["event_date"][5:7]/(r["platform_id"]+".jsonl")
        buckets.setdefault(bucket,[]).append(r)
    existing=set()
    for path,items in buckets.items():
        if path.exists():
            for line in path.read_text("utf-8").splitlines():
                if line.strip(): existing.add(json.loads(line).get("observation_id"))
        overlap=existing.intersection(x["observation_id"] for x in items)
        if overlap and not skip_existing: raise ValueError(f"Existing observation IDs; refusing silent overwrite: {sorted(overlap)[:10]}")
        if skip_existing:
            buckets[path]=[x for x in items if x["observation_id"] not in existing]
    buckets={path:items for path,items in buckets.items() if items}
    if not dry_run and buckets:
        for path,items in buckets.items():
            path.parent.mkdir(parents=True,exist_ok=True)
            with path.open("a",encoding="utf-8") as f:
                for item in items: f.write(json.dumps(item,ensure_ascii=False,separators=(",",":"))+"\n")
        manifest_path=Path(output_root)/"index.json"
        manifest=json.loads(manifest_path.read_text("utf-8")) if manifest_path.exists() else {"schema_version":"1.0.0","files":[]}
        by_path={x["path"]:x for x in manifest.get("files",[])}
        for path in buckets:
            rows=[json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]
            rel=path.relative_to(Path(output_root)).as_posix()
            by_path[rel]={"path":rel,"platform_id":path.stem,"records":len(rows),"min_date":min(x["event_date"] for x in rows),"max_date":max(x["event_date"] for x in rows),"metrics":sorted({x["metric"] for x in rows}),"entity_count":len({x["entity_id"] for x in rows})}
        manifest["files"]=sorted(by_path.values(),key=lambda x:(x["max_date"],x["platform_id"]),reverse=True)
        manifest["updated_at"]=datetime.now(timezone.utc).isoformat()
        manifest_path.parent.mkdir(parents=True,exist_ok=True)
        manifest_path.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n","utf-8")
    return {"records":sum(len(items) for items in buckets.values()),"input_records":input_count,"partitions":len(buckets),"dry_run":dry_run}

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("input",help="JSON array/object or JSONL with normalized observations")
    ap.add_argument("--output-root",default=str(ROOT/"observations"))
    ap.add_argument("--dry-run",action="store_true")
    ap.add_argument("--skip-existing",action="store_true",help="ignore already-ingested observation IDs")
    args=ap.parse_args()
    try: print(json.dumps(ingest(args.input,args.output_root,args.dry_run,args.skip_existing),ensure_ascii=False))
    except Exception as e: print(str(e),file=sys.stderr);return 1
    return 0
if __name__=="__main__": raise SystemExit(main())
