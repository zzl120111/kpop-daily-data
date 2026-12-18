#!/usr/bin/env python3
"""Import raw JSON snapshots from the public K-POP archive repository.

Values are imported only when present in the archived source files. Spotify
lifetime totals are stored separately as cumulative_streams; YouTube daily
views are stored as views. No stream/view values are inferred.
"""
from __future__ import annotations
import argparse, hashlib, json, re, unicodedata
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

PLATFORM_MAP={
 "melon":"melon","genie":"genie","bugs":"bugs","flo":"flo","vibe":"vibe",
 "spotify_kr":"spotify_kr","spotify_global":"spotify_global",
 "apple_kr":"apple_music_kr","circle_kr":"circle_chart",
 "circle_global":"circle_global"
}
SCHEMA="1.0.0"
def norm(v):
 return re.sub(r"[^\w]+","",unicodedata.normalize("NFKC",str(v or "")).casefold(),flags=re.UNICODE)
def hash32(raw):
 value=2166136261
 for char in raw:
  value ^= ord(char)
  value = (value * 16777619) & 0xffffffff
 return format(value,"08x")
def song_id(artist,title):
 return "archive-song-"+hash32(norm(artist)+"|"+norm(title))
def video_id(vid): return "youtube-video-"+str(vid)
def number(v):
 if isinstance(v,bool) or v is None:return None
 if isinstance(v,(int,float)):return v
 try:return int(str(v).replace(",","").replace(" ",""))
 except ValueError:return None
def make(oid,entity,name,platform,metric,value,unit,day,source,source_url,confidence="medium"):
 return {"observation_id":oid,"entity_id":entity,"entity_name":name,"platform_id":platform,
 "metric":metric,"value":value,"unit":unit,"event_date":day,
 "collected_at":datetime.fromisoformat(day).replace(tzinfo=timezone.utc).isoformat(),
 "source":source,"source_url":source_url,"status":"verified","confidence":confidence,
 "timezone":"UTC","schema_version":SCHEMA,"collected_at_precision":"archive_date_only"}
def read(path):
 try:return json.loads(path.read_text("utf-8"))
 except (OSError,json.JSONDecodeError):return None
def row_signature(record):
 return (record.get("entity_name"),record.get("value"),record.get("source_url"))

def chart_slot(ordinal, raw):
 identity = [ordinal, raw.get("title"), raw.get("artist"), raw.get("rank"), raw.get("index"), raw.get("streams")]
 return hashlib.sha256(json.dumps(identity,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()[:18]

def import_archive(root,existing_root):
 root=Path(root); out={}; chart_slots=defaultdict(dict)
 def emit_chart_slot(oid,row,ordinal,raw,week=None):
  # Only exact repeated source rows share a slot; a song can have more than one chart entry.
  fingerprint=chart_slot(0,raw)
  row["source_row"]=ordinal
  row["chart_entry_id"]=chart_slot(ordinal,raw)
  if week is not None:
   row["chart_period"]="weekly"
   row["chart_week"]=week
  chart_slots[oid].setdefault(fingerprint,row)
 for folder in sorted((root/"data").glob("20??-??-??")):
  day=folder.name
  for path in sorted(folder.glob("*.json")):
   stem=path.stem
   if stem in ("status","rev"):continue
   obj=read(path)
   if not isinstance(obj,dict):continue
   url=f"https://github.com/zzl120111/kpop-daily-archive-001/blob/main/data/{day}/{path.name}"
   source=f"Archived daily snapshot · {obj.get('chain') or obj.get('meta',{}).get('source') or stem}"
   platform=PLATFORM_MAP.get(stem)
   if platform:
    for ordinal,row in enumerate(obj.get("rows",[]),start=1):
     title=str(row.get("title") or "").strip();artist=str(row.get("artist") or "").strip()
     if not title:continue
     entity=song_id(artist,title);label=f"{title} — {artist}" if artist else title
     rank=number(row.get("rank"))
     if type(rank) is int and rank>0:
      oid=f"archive:{day}:{platform}:rank:{entity}"
      emit_chart_slot(oid,make(oid,entity,label,platform,"rank",rank,"chart_position",day,source,url),ordinal,row,obj.get("week"))
     streams=number(row.get("streams"))
     if streams is not None and stem.startswith("spotify_"):
      oid=f"archive:{day}:{platform}:cumulative_streams:{entity}"
      emit_chart_slot(oid,make(oid,entity,label,platform,"cumulative_streams",streams,"cumulative_total",day,source,url),ordinal,row,obj.get("week"))
     score=number(row.get("index"))
     if score is not None:
      oid=f"archive:{day}:{platform}:chart_score:{entity}"
      emit_chart_slot(oid,make(oid,entity,label,platform,"chart_score",score,"chart_index",day,source,url),ordinal,row,obj.get("week"))
   if stem=="youtube":
    for group,videos in obj.items():
     if not isinstance(videos,dict):continue
     for vid,v in videos.items():
      if not isinstance(v,dict) or not isinstance(v.get("daily"),dict):continue
      entity=video_id(vid);label=str(v.get("title") or group or vid)
      for event_day,value in v["daily"].items():
       val=number(value)
       if val is None:continue
       oid=f"archive:{event_day}:youtube:views:{entity}"
       out.setdefault(oid,make(oid,entity,label,"youtube","views",val,"views_per_day",event_day,source,url))
   if stem=="youtube_top":
    for vid,v in (obj.get("videos") or {}).items():
     if not isinstance(v,dict):continue
     entity=video_id(vid);label=str(v.get("title") or vid)
     rank=number(v.get("chartRank"))
     if rank is not None:
      oid=f"archive:{day}:youtube:rank:{entity}"
      out.setdefault(oid,make(oid,entity,label,"youtube","rank",rank,"chart_position",day,source,url))
     for event_day,value in (v.get("daily") or {}).items():
      val=number(value)
      if val is None:continue
      oid=f"archive:{event_day}:youtube:views:{entity}"
      out.setdefault(oid,make(oid,entity,label,"youtube","views",val,"views_per_day",event_day,source,url))
   if stem=="youtube_rank":
    for ordinal,row in enumerate(obj.get("rows",[]),start=1):
     title=str(row.get("title") or "").strip()
     if not title:continue
     artist=str(row.get("artist") or "").strip()
     entity=song_id(artist,title) if artist else "youtube-title-"+hash32(norm(title))
     label=f"{title} — {artist}" if artist else title
     rank=number(row.get("rank"))
     if type(rank) is int and rank>0:
      oid=f"archive:{day}:youtube_asia:rank:{entity}"
      emit_chart_slot(oid,make(oid,entity,label,"youtube_asia","rank",rank,"chart_position",day,source,url),ordinal,row)
     views=number(row.get("streams"))
     if views is not None:
      oid=f"archive:{day}:youtube_asia:views:{entity}"
      emit_chart_slot(oid,make(oid,entity,label,"youtube_asia","views",views,"views_per_day",day,source,url),ordinal,row)
 existing=set()
 anchor_values=defaultdict(set)
 for p in sorted(Path(existing_root).rglob("*.jsonl")) if Path(existing_root).exists() else []:
  for line in p.read_text("utf-8").splitlines():
   if not line.strip():continue
   record=json.loads(line)
   oid=record.get("observation_id")
   existing.add(oid)
   if oid in chart_slots:
    anchor_values[oid].add(row_signature(record))
 conflicts=[]
 for base, group in chart_slots.items():
  candidates=list(group.values())
  anchors=anchor_values.get(base,set())
  if anchors:
   matches=[row for row in candidates if row_signature(row) in anchors]
   if len(anchors)!=1 or not matches:
    conflicts.append(base)
    continue  # do not append a guessed replacement for a conflicting historical row
   anchor=matches[0]
  else:
   anchor=candidates[0]
  for row in candidates:
   oid=base if row is anchor else f"{base}:slot:{row['chart_entry_id']}"
   row["observation_id"]=oid
   out[oid]=row
 rows=[r for k,r in out.items() if k not in existing]
 stats={"archive_dates":len(list((root/"data").glob("20??-??-??"))),
 "candidate_observations":len(out),"new_observations":len(rows),
 "chart_anchor_conflicts":len(conflicts),"chart_anchor_conflict_ids":sorted(conflicts)[:20],
 "rank_anchor_conflicts":sum(":rank:" in base for base in conflicts),
 "platforms":sorted({r["platform_id"] for r in rows}),
 "rank_records":sum(r["metric"]=="rank" for r in rows),
 "daily_view_records":sum(r["metric"]=="views" for r in rows),
 "cumulative_stream_records":sum(r["metric"]=="cumulative_streams" for r in rows),
 "date_min":min((r["event_date"] for r in rows),default=None),
 "date_max":max((r["event_date"] for r in rows),default=None)}
 return rows,stats
def main():
 ap=argparse.ArgumentParser()
 ap.add_argument("--archive-root",required=True)
 ap.add_argument("--observations-root",default=str(Path(__file__).resolve().parents[2]/"observations"))
 ap.add_argument("--output",required=True)
 args=ap.parse_args()
 rows,stats=import_archive(args.archive_root,args.observations_root)
 Path(args.output).write_text(json.dumps(rows,ensure_ascii=False,indent=2)+"\n","utf-8")
 print(json.dumps(stats,ensure_ascii=False))
if __name__=="__main__":main()
