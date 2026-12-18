#!/usr/bin/env python3
"""Collect first-party chart evidence into a new review-only snapshot, never an archive replacement."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date,datetime,timedelta
from email.utils import parsedate_to_datetime
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlencode, urlsplit
from urllib.request import Request,urlopen
from zoneinfo import ZoneInfo


KST=ZoneInfo("Asia/Seoul")
SGT=ZoneInfo("Asia/Singapore")
HOSTS={"www.melon.com","www.genie.co.kr","www.music-flo.com","apis.naver.com",
       "rss.applemarketingtools.com","rss.marketingtools.apple.com","circlechart.kr"}
MELON="https://www.melon.com/chart/index.htm"
GENIE="https://www.genie.co.kr/chart/top200"
FLO="https://www.music-flo.com/api/display/v1/browser/chart/1/track/list"
VIBE="https://apis.naver.com/vibeWeb/musicapiweb/vibe/v1/chart/track/total"
APPLE="https://rss.applemarketingtools.com/api/v2/{market}/music/most-played/100/songs.json"
CIRCLE="https://circlechart.kr"
OUT_OF_SCOPE={
 "bugs":"同口徑官方榜未取得；不採用歷史片段",
 "spotify_global":"同口徑官方榜未取得；不採用第三方榜",
 "spotify_kr":"同口徑官方榜未取得；不採用第三方榜",
 "youtube_asia":"亞洲即時來源未證實為 YouTube 官方同口徑榜",
}

def read(url, fields=None):
    if urlsplit(url).hostname not in HOSTS:raise ValueError("unapproved source host")
    req=Request(url,data=urlencode(fields).encode() if fields is not None else None,
                headers={"User-Agent":"Mozilla/5.0","Accept":"application/json,text/html,*/*"})
    with urlopen(req,timeout=14) as r:
        if urlsplit(r.geturl()).hostname not in HOSTS:
            raise ValueError("source redirected outside official hosts")
        raw=r.read(3_000_001)
    if len(raw)>3_000_000:
        raise ValueError("source response is too large")
    return raw

def first(xs):
    if not xs: raise ValueError("required chart metadata is missing")
    return xs[0]

def tx(node):
    return " ".join(node.text_content().split())

def extract_text(dom,xp):
    return tx(first(dom.xpath(xp)))

def no_future(stamp):
    if stamp.tzinfo is None or stamp>datetime.now(KST):
        raise ValueError("provider timestamp missing timezone or in the future")
    return stamp.isoformat()

def as_kst(date_s,hour):
    return no_future(datetime.strptime(date_s+" "+hour,"%Y.%m.%d %H:%M").replace(tzinfo=KST))

def rank_int(v):
    if type(v) is int: return v
    if not isinstance(v,str) or not re.fullmatch(r"\d+",v.strip()):raise ValueError("invalid rank")
    return int(v)

def row(rank,title,artist,track_id=None,score=None):
    return {"rank":rank_int(rank),"title":str(title or "").strip(),"artist":str(artist or "").strip() or None,
            "source_track_id":str(track_id) if track_id else None,"chart_score":score}

def chart(rows,expected,kind,source,**scope):
    positions=sorted(r["rank"] for r in rows)
    if not rows or positions!=list(range(1,expected+1)) or not all(r["title"] for r in rows):
        raise ValueError(f"expected exactly {expected} named rows with unique positions")
    return {"status":"official","source":source,"period_kind":kind,"scope":scope,"expected":expected,
            "rows":sorted(rows,key=lambda r:r["rank"])}

def melon(fetch):
    from lxml import html
    doc=html.fromstring(fetch(MELON).decode("utf-8"))
    day=extract_text(doc,'//*[@class="yyyymmdd"]')
    hour=extract_text(doc,'//*[@class="hhmm"]')
    rows=[]
    for t in doc.xpath('//tr[@data-song-no]'):
        rank=extract_text(t,'.//span[normalize-space(@class)="rank"]')
        title=extract_text(t,'.//div[contains(@class,"rank01")]//a')
        links=t.xpath('.//div[contains(@class,"rank02")]/a') or t.xpath('.//span[contains(@class,"checkEllipsis")]/a')
        rows.append(row(re.sub(r"\s*위$","",rank),title,", ".join(dict.fromkeys(map(tx,links))),t.get("data-song-no")))
    return chart(rows,100,"intraday",MELON,as_of=as_kst(day,hour))

def genie(fetch):
    from lxml import html
    def page(fields):
        return html.fromstring(fetch(GENIE+"?"+urlencode(fields)).decode("utf-8"))
    def header(dom):
        day=first(dom.xpath('//*[@id="curDateComma"]/@value'))
        hour=first(dom.xpath('//*[@id="strHH"]/@value'))
        mode=extract_text(dom,'//*[contains(@class,"select-term")]//a[contains(@class,"current")]')
        if mode!="실시간":raise ValueError("provider did not return realtime mode")
        return day,hour
    p1=html.fromstring(fetch(GENIE).decode("utf-8"))
    day,hour=header(p1)
    stamp=as_kst(day,hour+":00")
    rows=[]
    for page_index in range(1,5):
        dom=p1 if page_index==1 else page({"ditc":"D","rtm":"Y","ymd":day.replace(".",""),"hh":hour,"pg":page_index})
        if header(dom)!=(day,hour):raise ValueError("Genie page capture crossed a chart update")
        for r in dom.xpath('//tr[contains(@class,"list")]'):
            rank_cell=first(r.xpath('./td[contains(@class,"number")]'))
            explicit=re.match(r"^\s*(\d+)(?:\s|$)",rank_cell.text or "")
            if explicit is None:raise ValueError("Genie rank cell has no leading position")
            rows.append(row(explicit[1],
                            extract_text(r,'.//a[contains(@class,"title")]'),
                            extract_text(r,'.//a[contains(@class,"artist")]'),r.get("songid")))
    return chart(rows,200,"intraday",GENIE,as_of=stamp)

def flo(fetch):
    raw=json.loads(fetch(FLO))
    if str(raw.get("code"))!="2000000":raise ValueError("FLO chart response is not successful")
    data=raw["data"]
    if data.get("type")!="RANK_CHART":raise ValueError("FLO response is not ranked")
    rows=[row(i,t["name"],", ".join(a["name"] for a in t.get("artistList",[])),t["id"])
          for i,t in enumerate(data["trackList"],1)]
    return chart(rows,100,"rolling_24h",FLO,as_of=None,provider_label=data.get("basedOnUpdate"),
                 note="The provider does not expose an explicit chart collection timestamp.")

def vibe(fetch):
    c=json.loads(fetch(VIBE))["response"]["result"]["chart"]
    if c.get("code")!="daily" or c.get("duration")!="1d":raise ValueError("VIBE is not a daily chart")
    timestamp=datetime.fromtimestamp(c["date"]/1000,KST)
    day=(timestamp-timedelta(days=1)).date().isoformat()
    rows=[row(t["rank"]["currentRank"],t["trackTitle"],", ".join(x["artistName"] for x in t["artists"]),t["trackId"])
          for t in c["items"]["tracks"]]
    return chart(rows,100,"daily",VIBE,as_of=no_future(timestamp),period_start=day,period_end=day)

def apple(fetch,market):
    url=APPLE.format(market=market)
    feed=json.loads(fetch(url))["feed"]
    if feed.get("country")!=market:raise ValueError("Apple storefront mismatch")
    rows=[row(i,t["name"],t["artistName"],t["id"]) for i,t in enumerate(feed["results"],1)]
    if len({r["source_track_id"] for r in rows})!=100 or not all(r["source_track_id"] for r in rows):
        raise ValueError("Apple provider track IDs are not complete or unique")
    return chart(rows,100,"top_songs_feed",url,as_of=no_future(parsedate_to_datetime(feed["updated"])),storefront=market)

def mapping_values(obj):
    if obj.get("ResultStatus")!="OK":raise ValueError("Circle source response is not successful")
    values=obj["List"]
    return list(values.values()) if isinstance(values,dict) else values

def circle_dates(v):
    p=re.split(r"[.~]",v)
    if len(p)!=6:raise ValueError("Circle week format changed")
    return "-".join(p[:3]),"-".join(p[3:])

def circle(fetch,global_):
    scope="global" if global_ else "onoff"
    fields={"termGbn":"week"}
    if not global_:fields.update(yearTime="3",serviceGbn="ALL")
    options=mapping_values(json.loads(fetch(f"{CIRCLE}/data/api/chart_func/{scope}/datelist",fields)))
    if global_:
        selected=max(options,key=lambda t:t["WeekStart"])
        start,end=(datetime.strptime(selected[k],"%Y%m%d").date().isoformat() for k in ("WeekStart","WeekEnd"))
        week=str(selected["WeekNum"]).zfill(2)
        req={"termGbn":"week","yyyymmdd":selected["WeekStart"]}
        source=f"{CIRCLE}/page_chart/global.circle?"+urlencode(req)
    else:
        selected=max(options,key=lambda t:t["TimeKey"])
        start,end=circle_dates(selected["strTimes"])
        week=selected["TimeKey"][-2:]
        req={**fields,"nationGbn":"T","hitYear":selected["TimeKey"][:4],"targetTime":week}
        source=f"{CIRCLE}/page_chart/onoff.circle?"+urlencode(req)
        req["curUrl"]=source.removeprefix("https://")
    if date.fromisoformat(end)>=datetime.now(KST).date() or (date.fromisoformat(end)-date.fromisoformat(start)).days!=6:
        raise ValueError("Circle period not fully closed or invalid")
    data=json.loads(fetch(f"{CIRCLE}/data/api/chart/{scope}",req))
    returned=data.get("FormToMap",{})
    check_fields=("yyyymmdd","termGbn") if global_ else ("hitYear","targetTime","termGbn")
    if any(str(returned.get(k))!=str(req[k]) for k in check_fields):raise ValueError("Circle response does not match requested period")
    values=mapping_values(data)
    if global_:
        rows=[row(r["Rank"],r["Title"],r["Artist"],r.get("Seq_Mom")) for r in values]
    else:
        rows=[row(r["SERVICE_RANKING"],r["SONG_NAME"],r["ARTIST_NAME"],r.get("SEQ_MOM"),
                  rank_int(r["ROW_CNT"]) if r.get("ROW_CNT") else None) for r in values]
    return chart(rows,200,"weekly",source,week=week,period_start=start,period_end=end)

FETCHERS={
 "melon":melon,"genie":genie,"flo":flo,"vibe":vibe,
 "apple_music_kr":lambda f:apple(f,"kr"),"apple_music":lambda f:apple(f,"us"),
 "circle_chart":lambda f:circle(f,False),"circle_global":lambda f:circle(f,True),
}

def collect(fetch=read):
    def run(item):
        name,fn=item
        try:
            data=fn(fetch)
        except Exception as error:
            # No alternate ranking provider or archived values are copied into this run.
            return name,{"status":"unavailable","reason":type(error).__name__+": "+str(error)[:180],"rows":[]}
        return name,data
    with ThreadPoolExecutor(max_workers=6) as pool:
        data=dict(pool.map(run,FETCHERS.items()))
    data.update({k:{"status":"unavailable","reason":why,"rows":[]} for k,why in OUT_OF_SCOPE.items()})
    captured=datetime.now(SGT)
    return {"schema":"k-pulse-first-party-preview.v1","capture_date":captured.date().isoformat(),
            "captured_at":captured.isoformat(),"release_status":"preview_only","platforms":data}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",required=True,type=Path)
    args=p.parse_args()
    data=collect()
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with args.out.open("x",encoding="utf-8") as f:json.dump(data,f,ensure_ascii=False,indent=2);f.write("\n")
    print(hashlib.sha256(args.out.read_bytes()).hexdigest())
    for k,v in data["platforms"].items():
        print(k,len(v["rows"]),v.get("scope",v.get("reason")))
    return not any(v["rows"] for v in data["platforms"].values())
if __name__=="__main__":
    raise SystemExit(main())
