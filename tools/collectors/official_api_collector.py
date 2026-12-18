#!/usr/bin/env python3
"""Collect K-pop chart/engagement observations from official APIs only.

Supported:
- Apple Music catalog song chart ranks (Apple Music developer token required).
- YouTube video views/likes/comments for explicitly mapped official videos (YouTube API key required).
- Spotify track popularity (not streams) for explicitly mapped tracks (client credentials required).

No HTML scraping, login automation, token bypass, or inferred play counts.
"""
from __future__ import annotations
import base64, hashlib, json, os, sys, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
CATALOG=ROOT/"catalog"
OUT=ROOT/"_collector_output.json"
UA="KPopDailyOfficialCollector/1.0 (+https://github.com/zzl120111/kpop-daily-data)"
TODAY=datetime.now(timezone.utc).date().isoformat()
NOW=datetime.now(timezone.utc).isoformat()
SCHEMA="1.0.0"

def request_json(url, headers=None, data=None):
    req=urllib.request.Request(url,headers={"User-Agent":UA,**(headers or {})},data=data)
    with urllib.request.urlopen(req,timeout=25) as response:
        return json.loads(response.read().decode("utf-8"))

def observation(entity_id,platform,metric,value,unit,source,source_url):
    return {"observation_id":f"{platform}:{entity_id}:{metric}:{TODAY}:{hashlib.sha256(source_url.encode()).hexdigest()[:10]}:{str(value)}",
            "entity_id":entity_id,"platform_id":platform,"metric":metric,"value":value,
            "unit":unit,"event_date":TODAY,"collected_at":NOW,"source":source,
            "source_url":source_url,"status":"verified","confidence":"high",
            "timezone":"UTC","schema_version":SCHEMA}

def load_json(path, key):
    if not path.exists(): return []
    obj=json.loads(path.read_text("utf-8"))
    rows=obj.get(key,[])
    if not isinstance(rows,list): raise ValueError(f"{path}: {key} must be a list")
    return rows

def apple_music(records):
    token=os.getenv("APPLE_MUSIC_DEVELOPER_TOKEN")
    if not token: return [],"APPLE_MUSIC_DEVELOPER_TOKEN not configured"
    storefront=os.getenv("APPLE_MUSIC_STOREFRONT","us")
    url=f"https://api.music.apple.com/v1/catalog/{urllib.parse.quote(storefront)}/charts?types=songs&limit=200"
    payload=request_json(url,{"Authorization":f"Bearer {token}"})
    by_isrc={str(x.get("isrc","")).upper():x["entity_id"] for x in records if x.get("isrc") and x.get("entity_id")}
    output=[]
    for chart in payload.get("results",{}).get("songs",[]):
        for rank,item in enumerate(chart.get("data",[]),start=1):
            attrs=item.get("attributes",{})
            isrc=str(attrs.get("isrc","")).upper()
            entity=by_isrc.get(isrc)
            if not entity: continue
            output.append(observation(entity,"apple_music","rank",rank,"position","Apple Music Catalog API",attrs.get("url") or url))
    return output,f"Apple Music chart rows matched: {len(output)}"

def youtube(records):
    key=os.getenv("YOUTUBE_API_KEY")
    if not key: return [],"YOUTUBE_API_KEY not configured"
    videos=load_json(CATALOG/"youtube-videos.json","videos")
    by_id={str(x["video_id"]):x for x in videos if x.get("video_id") and x.get("entity_id")}
    ids=list(by_id)
    output=[]
    for start in range(0,len(ids),50):
        batch=ids[start:start+50]
        query=urllib.parse.urlencode({"part":"snippet,statistics","id":",".join(batch),"key":key})
        url="https://www.googleapis.com/youtube/v3/videos?"+query
        payload=request_json(url)
        for item in payload.get("items",[]):
            video_id=item["id"]; mapping=by_id.get(video_id)
            if not mapping: continue
            stats=item.get("statistics",{})
            canonical=f"https://www.youtube.com/watch?v={video_id}"
            for field,metric in (("viewCount","views"),("likeCount","likes"),("commentCount","comments")):
                if field in stats:
                    output.append(observation(mapping["entity_id"],"youtube",metric,int(stats[field]),"count","YouTube Data API",canonical))
    return output,f"YouTube mapped video rows: {len(output)}"

def spotify(records):
    client=os.getenv("SPOTIFY_CLIENT_ID"); secret=os.getenv("SPOTIFY_CLIENT_SECRET")
    if not client or not secret: return [],"SPOTIFY_CLIENT_ID / SPOTIFY_CLIENT_SECRET not configured"
    raw=base64.b64encode(f"{client}:{secret}".encode()).decode()
    token_data=request_json("https://accounts.spotify.com/api/token",{"Authorization":"Basic "+raw,"Content-Type":"application/x-www-form-urlencoded"},b"grant_type=client_credentials")
    token=token_data["access_token"]
    output=[]
    for row in records:
        track_id=row.get("spotify_track_id"); entity=row.get("entity_id")
        if not track_id or not entity: continue
        url="https://api.spotify.com/v1/tracks/"+urllib.parse.quote(str(track_id))
        item=request_json(url,{"Authorization":"Bearer "+token})
        # Popularity is a 0-100 platform index; it is NOT a stream count.
        if isinstance(item.get("popularity"),int):
            output.append(observation(entity,"spotify","popularity",item["popularity"],"index_0_100","Spotify Web API",item.get("external_urls",{}).get("spotify",url)))
    return output,f"Spotify popularity rows: {len(output)} (not streams)"

def main():
    records=load_json(CATALOG/"tracks.json","tracks")
    observations=[]; messages=[]
    for name,fn,args in (("apple_music",apple_music,(records,)),("youtube",youtube,(records,)),("spotify",spotify,(records,))):
        try:
            rows,msg=fn(*args); observations.extend(rows); messages.append(name+": "+msg)
        except urllib.error.HTTPError as e:
            messages.append(name+f": HTTP {e.code} (check API access, token scope and quota)")
        except Exception as e:
            messages.append(name+": ERROR "+str(e))
    OUT.write_text(json.dumps({"observations":observations,"messages":messages},ensure_ascii=False,indent=2)+"\n","utf-8")
    print("\n".join(messages))
    print(f"Total normalized observations: {len(observations)}")
    return 0
if __name__=="__main__": raise SystemExit(main())
