import base64, gzip, hashlib, json, re, time, urllib.request
from collections import Counter, defaultdict
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ROOT="https://cdn.jsdelivr.net/gh/zzl120111/kpop-daily-data@main"
INDEX=json.load(urllib.request.urlopen(ROOT+"/db/index.json?t="+str(time.time())))
name=INDEX["latest"]
raw=urllib.request.urlopen(ROOT+"/db/"+name+"?t="+str(time.time())).read()
assert raw[:4] in (b"KPD1",b"KPD2"), "unknown encrypted format"
password=os.environ.get("KPD_DATA_PASSWORD","").encode()
if not password: raise SystemExit("KPD_DATA_PASSWORD secret is required; no hard-coded fallback is allowed.")
salt=bytes.fromhex(INDEX["salt"])
key=hashlib.pbkdf2_hmac("sha256",password,salt,INDEX["iter"],dklen=32)
plain=AESGCM(key).decrypt(raw[20:32],raw[32:],name.removesuffix(".enc").encode())
if plain[:2]==b"\x1f\x8b": plain=gzip.decompress(plain)
db=json.loads(plain)
print("PACK",name,"bytes",len(raw),"db_version",db.get("v"))
print("MANIFEST_GENERATION_POLICY",json.dumps(INDEX.get("generation_policy",{}),ensure_ascii=False))
print("MANIFEST_DATA_QUALITY",json.dumps(INDEX.get("data_quality",{}),ensure_ascii=False))
print("TOP_KEYS",sorted(db.keys()))
for k,v in db.items():
    if isinstance(v,dict): print("TABLE",k,"records",len(v),"sample_keys",list(v)[:3])
    elif isinstance(v,list): print("TABLE",k,"records",len(v),"sample",v[:1])
    else: print("FIELD",k,type(v).__name__,str(v)[:100])
bk=db.get("bk") or {}; prof=db.get("prof") or {}; bio=db.get("bio") or []
print("COUNTS","bk",len(bk),"prof",len(prof),"bio",len(bio),"membk",len(db.get("membk") or {}),"naver",len(db.get("naver") or {}))
def norm(s):
    return re.sub(r"[^0-9a-z\u3400-\u9fff\uac00-\ud7a3]","",str(s or "").casefold())
def is_group_record(v):
    typ=str(v.get("type") or "").strip().lower()
    if any(x in typ for x in ("个人歌手","个人艺人","solo artist","solo singer","个人")): return False
    if "多团体" in typ or "multi-group" in typ: return False
    if re.search(r"(男团|女团|混声|乐队|组合|团体|企划团|二人组|group|band|duo)",typ,re.I): return True
    members=str(v.get("members") or v.get("mem") or "").strip()
    return len([x for x in re.split(r"[、·,，/\\s]+",members) if x])>=2
for label,table in [("bk",bk),("prof",prof)]:
    groups=[]
    for k,v in table.items():
        if isinstance(v,dict) and is_group_record(v):
            groups.append((k,v))
    print("GROUP_CANDIDATES",label,len(groups))
    if label=="prof":
        fallback=[]
        for k,v in table.items():
            if not isinstance(v,dict): continue
            typ=str(v.get("type") or "").lower()
            members=str(v.get("members") or v.get("mem") or "")
            nmem=len([x for x in re.split(r"[、·,，/\\s]+",members) if x])
            if nmem>=2 and not any(x in typ for x in ("团","group","乐队","组合","band","duo")) and "多团体" not in typ and "个人" not in typ:
                fallback.append({"key":k,"type":v.get("type"),"debut":v.get("deb"),"members":members[:100]})
        print("GROUP_MEMBER_FALLBACK",json.dumps(fallback,ensure_ascii=False))
    aliases=defaultdict(list)
    for k,v in groups:
        for a in [k,v.get("zh"),v.get("en"),*(v.get("keys") or [])]:
            if a: aliases[norm(a)].append(k)
    dup={k:sorted(set(v)) for k,v in aliases.items() if k and len(set(v))>1}
    print("ALIAS_COLLISIONS",label,len(dup),json.dumps(list(dup.items())[:50],ensure_ascii=False))
    for alias, keys in dup.items():
        print("DUPLICATE_DETAIL", label, alias, json.dumps({k:table[k] for k in keys if k in table},ensure_ascii=False))
    dates=Counter(str(v.get("deb") or "")[:4] for _,v in groups)
    gens=Counter(str(v.get("gen") or "") for _,v in groups)
    print("DEBUT_YEARS",label,dates.most_common(30))
    print("LEGACY_GENERATIONS",label,gens.most_common(20))
    missing=[k for k,v in groups if not v.get("deb")]
    print("MISSING_DEBUT",label,len(missing),missing[:80])
    for k,v in groups:
        if v.get("deb") and (not re.match(r"^\d{4}([-/]\d{1,2})?([-/]\d{1,2})?$",str(v["deb"]).strip())):
            print("ODD_DEBUT",label,k,repr(v["deb"]))
print("QUALITY_INDEX",json.dumps(INDEX.get("data_quality",{}),ensure_ascii=False)[:5000])
print("SAMPLE_BK",json.dumps(list(bk.items())[:5],ensure_ascii=False)[:5000])
print("SAMPLE_PROF",json.dumps(list(prof.items())[:5],ensure_ascii=False)[:5000])
