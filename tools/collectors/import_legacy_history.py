#!/usr/bin/env python3
"""Recover rank and YouTube daily-view histories from archived K-PULSE daily reports.

Only imports values explicitly present in the archived report payloads. It does not
reconstruct unavailable audio stream counts or infer missing ranks.
"""
from __future__ import annotations
import argparse, hashlib, html.parser, json, re, sys, unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin

PLATFORM_MAP={"melon":"melon","genie":"genie","bugs":"bugs","flo":"flo","vibe":"vibe",
              "spotify_kr":"spotify_kr","apple_kr":"apple_music_kr"}
SOURCE="K-PULSE archived daily report (historical snapshot)"
SCHEMA="1.0.0"

class ScriptRefs(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(); self.refs=[]
    def handle_starttag(self,tag,attrs):
        if tag.lower()=="script":
            src=dict(attrs).get("src")
            if src:self.refs.append(src)

def norm(value):
    value=unicodedata.normalize("NFKC",str(value or "")).casefold()
    return re.sub(r"[^\w]+","",value,flags=re.UNICODE)

def stable_id(prefix,*parts):
    raw="|".join(norm(x) for x in parts)
    return prefix+"-"+hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]

def extract_payload(js):
    marker="const S = "
    pos=js.find(marker)
    if pos<0 or "window.S=S" not in js: return None
    start=js.find("{",pos+len(marker))
    if start<0:return None
    depth=0; quoted=False; escaped=False
    for i in range(start,len(js)):
        ch=js[i]
        if quoted:
            if escaped:escaped=False
            elif ch=="\\":escaped=True
            elif ch=='"':quoted=False
            continue
        if ch=='"':quoted=True
        elif ch=="{":depth+=1
        elif ch=="}":
            depth-=1
            if depth==0:
                try:return json.loads(js[start:i+1])
                except json.JSONDecodeError:return None
    return None

def load_report(html_path,board_root):
    parser=ScriptRefs(); parser.feed(html_path.read_text("utf-8",errors="replace"))
    for ref in parser.refs:
        name=Path(ref.split("?",1)[0]).name
        candidate=board_root/"siteassets"/"kp"/name
        if not candidate.is_file():continue
        try: payload=extract_payload(candidate.read_text("utf-8",errors="replace"))
        except OSError:continue
        if payload and payload.get("date"):return payload
    return None

def collected_time(payload):
    built=str(payload.get("built",""))
    for fmt in ("%Y-%m-%d %H:%M","%Y-%m-%d %H:%M:%S"):
        try:return datetime.strptime(built,fmt).replace(tzinfo=timezone(timedelta(hours=8))).isoformat()
        except ValueError:pass
    return datetime.now(timezone.utc).isoformat()

def make_observation(entity_id,entity_name,platform,metric,value,unit,event_date,when,report_date,source_url,confidence="medium"):
    key=f"legacy:{event_date}:{platform}:{metric}:{entity_id}"
    return {"observation_id":key,"entity_id":entity_id,"entity_name":entity_name,
            "platform_id":platform,"metric":metric,"value":value,"unit":unit,
            "event_date":event_date,"collected_at":when,"source":SOURCE,
            "source_url":source_url,"status":"verified","confidence":confidence,
            "timezone":"Asia/Shanghai","schema_version":SCHEMA}

def existing_ids(root):
    found=set()
    if not root.exists():return found
    for path in root.rglob("*.jsonl"):
        try:
            for line in path.read_text("utf-8").splitlines():
                if line.strip():found.add(json.loads(line).get("observation_id"))
        except (OSError,json.JSONDecodeError):continue
    return found

def recover(board_root,observations_root):
    board_root=Path(board_root); daily=board_root/"daily"
    if not daily.is_dir():raise FileNotFoundError(f"daily report folder not found: {daily}")
    reports=[]; skipped=[]
    for html_path in sorted(daily.glob("*.html")):
        payload=load_report(html_path,board_root)
        if payload:reports.append((html_path,payload))
        else:skipped.append(html_path.name)
    # Prefer the latest built report when overlapping YouTube daily values disagree.
    yt_latest={}
    candidates=[]
    for html_path,payload in reports:
        report_date=str(payload.get("date") or html_path.stem)
        source_url=f"https://zzl120111.github.io/kpop-daily-board/daily/{html_path.name}"
        when=collected_time(payload)
        matrix_map={}
        for artist in payload.get("matrix",[]):
            titles=artist.get("titles") or {}
            first=next((v for v in titles.values() if v),None)
            if not first:continue
            sid=stable_id("legacy-song",artist.get("name",""),first)
            for platform,title in titles.items():
                if title:matrix_map[(platform,norm(title))]=(sid,f"{title} — {artist.get('name','')}")
        for tab in payload.get("tabs",[]):
            platform=PLATFORM_MAP.get(tab.get("id"))
            if not platform:continue
            for row in tab.get("rows",[]):
                title=str(row.get("title") or "").strip()
                artist=str(row.get("artist") or "").strip()
                if not title or not artist:continue
                mapped=matrix_map.get((tab.get("id"),norm(title)))
                if mapped:sid,label=mapped
                else:
                    sid=stable_id("legacy-song",artist,title)
                    label=f"{title} — {artist}"
                rank=row.get("rank")
                if isinstance(rank,int) and not isinstance(rank,bool):
                    candidates.append(make_observation(sid,label,platform,"rank",rank,"chart_position",report_date,when,report_date,source_url))
                streams=row.get("streams")
                if isinstance(streams,(int,float)) and not isinstance(streams,bool):
                    candidates.append(make_observation(sid,label,platform,"streams",streams,"streams",report_date,when,report_date,source_url))
                score=row.get("index")
                if isinstance(score,(int,float)) and not isinstance(score,bool):
                    candidates.append(make_observation(sid,label,platform,"chart_score",score,"index",report_date,when,report_date,source_url))
        for row in payload.get("circle",[]):
            title=str(row.get("title") or "").strip();artist=str(row.get("artist") or "").strip();rank=row.get("rank")
            if title and artist and isinstance(rank,int):
                sid=stable_id("legacy-song",artist,title)
                candidates.append(make_observation(sid,f"{title} — {artist}","circle_chart","rank",rank,"chart_position",report_date,when,report_date,source_url))
        for row in payload.get("circleGl",[]):
            title=str(row.get("title") or "").strip();artist=str(row.get("artist") or "").strip();rank=row.get("rank")
            if title and artist and isinstance(rank,int):
                sid=stable_id("legacy-song",artist,title)
                candidates.append(make_observation(sid,f"{title} — {artist}","circle_global","rank",rank,"chart_position",report_date,when,report_date,source_url))
        for video in payload.get("yt",[]):
            vid=str(video.get("vid") or "").strip()
            if not vid:continue
            entity="youtube-video-"+vid
            label=str(video.get("title") or video.get("group") or vid)
            dates=video.get("dates") or []; values=video.get("vals") or []
            for day,value in zip(dates,values):
                if isinstance(value,(int,float)) and not isinstance(value,bool):
                    obs=make_observation(entity,label,"youtube","views",value,"views_per_day",str(day),when,report_date,source_url)
                    # Keep the most recently published archived report for each video/day.
                    yt_latest[(vid,str(day))]=(report_date,obs)
    candidates.extend(x[1] for x in yt_latest.values())
    seen=existing_ids(Path(observations_root))
    unique=[]; local=set()
    for row in candidates:
        oid=row["observation_id"]
        if oid in seen or oid in local:continue
        local.add(oid);unique.append(row)
    stats={"reports_parsed":len(reports),"reports_skipped":skipped,
           "new_observations":len(unique),"rank_observations":sum(x["metric"]=="rank" for x in unique),
           "daily_view_observations":sum(x["metric"]=="views" for x in unique),
           "date_min":min((x["event_date"] for x in unique),default=None),
           "date_max":max((x["event_date"] for x in unique),default=None)}
    return unique,stats

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--board-root",required=True)
    ap.add_argument("--observations-root",default=str(Path(__file__).resolve().parents[2]/"observations"))
    ap.add_argument("--output",required=True)
    args=ap.parse_args()
    rows,stats=recover(args.board_root,args.observations_root)
    Path(args.output).write_text(json.dumps(rows,ensure_ascii=False,indent=2)+"\n","utf-8")
    print(json.dumps(stats,ensure_ascii=False))
    return 0
if __name__=="__main__":raise SystemExit(main())
