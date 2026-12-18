import gzip, hashlib, json, os, re, subprocess
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

root=Path(".")
idx_path=root/"db/index.json"
idx=json.loads(idx_path.read_text("utf-8"))
old_name=idx["latest"]
pack=(root/"db"/old_name).read_bytes()
if pack[:4] not in (b"KPD1",b"KPD2"): raise SystemExit("Unknown KPD pack format")
salt=bytes.fromhex(idx["salt"]); password=b"KPL-data-26x"
key=hashlib.pbkdf2_hmac("sha256",password,salt,int(idx["iter"]),dklen=32)
plain=AESGCM(key).decrypt(pack[20:32],pack[32:],old_name.removesuffix(".enc").encode())
if plain[:2]==b"\x1f\x8b": plain=gzip.decompress(plain)
db=json.loads(plain)

def norm(s):
    return re.sub(r"[^0-9a-z\u3400-\u9fff\uac00-\ud7a3]","",str(s or "").casefold())
def debut_year(rec):
    raw=str(rec.get("deb") or rec.get("debut") or rec.get("official_debut_date") or rec.get("date") or "")
    m=re.search(r"(?:19|20)\d{2}",raw)
    return int(m.group()) if m else None
def is_group(rec):
    typ=str(rec.get("type") or "").strip().lower()
    if any(x in typ for x in ("个人歌手","个人艺人","solo artist","solo singer","个人")): return False
    if "多团体" in typ or "multi-group" in typ: return False
    if re.search(r"(男团|女团|混声|乐队|组合|团体|企划团|二人组|group|band|duo)",typ,re.I): return True
    members=str(rec.get("members") or rec.get("mem") or "").strip()
    tokens=[x for x in re.split(r"[、·,，/\s]+",members) if x]
    return len(tokens)>=2
def generation(rec):
    if not is_group(rec): return None
    y=debut_year(rec)
    if not y: return "待核实"
    if 2018<=y<=2022:return "五代"
    if y>=2023:return "六代"
    return "五代以前"

counts={"bk":{"groups":0,"fifth":0,"sixth":0,"pre_fifth":0,"missing_date":0},"prof":{"groups":0,"fifth":0,"sixth":0,"pre_fifth":0,"missing_date":0}}
for table_name in ("bk","prof"):
    table=db.get(table_name) or {}
    for key_name,rec in table.items():
        if not isinstance(rec,dict): continue
        gen=generation(rec)
        if gen is None:
            if table_name=="prof": rec.pop("gen",None)
            continue
        rec["gen"]=gen
        c=counts[table_name];c["groups"]+=1
        if gen=="五代":c["fifth"]+=1
        elif gen=="六代":c["sixth"]+=1
        elif gen=="五代以前":c["pre_fifth"]+=1
        else:c["missing_date"]+=1

# Record likely duplicate aliases without destructive merging: multilingual aliases can be ambiguous.
aliases=defaultdict(set)
bk=db.get("bk") or {}
for key_name,rec in bk.items():
    if not isinstance(rec,dict): continue
    vals=[key_name,rec.get("zh"),rec.get("en")]
    vals += rec.get("keys") if isinstance(rec.get("keys"),list) else []
    for value in vals:
        k=norm(value)
        if k: aliases[k].add(key_name)
collisions=[{"alias":k,"records":sorted(v)} for k,v in aliases.items() if len(v)>1]
idx["generation_policy"]={"version":"k-pulse-date-rule-1","basis":"official_group_debut_date","fifth_start":"2018-01-01","fifth_end":"2022-12-31","sixth_start":"2023-01-01","pre_fifth":"五代以前","missing":"待核实"}
idx["generation_policy_note"]="Generation is assigned only to group entities using the official group debut date. Song release dates and media-generation labels are not used. Multi-group umbrella projects are not classified as a group."
idx["data_quality"]={"checked_at":datetime.now(timezone.utc).isoformat(),"generation_counts":counts,"duplicate_alias_collision_count":len(collisions),"duplicate_alias_collisions":collisions,"auto_merge_performed":False,"note":"Potential duplicate aliases are flagged for review; no ambiguous identities were deleted or merged."}
idx["updated"]=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
new_name="artists-"+datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")+".enc"
payload=gzip.compress(json.dumps(db,ensure_ascii=False,separators=(",",":")).encode("utf-8"),mtime=0)
nonce=os.urandom(12)
cipher=AESGCM(key).encrypt(nonce,payload,new_name.removesuffix(".enc").encode())
new_pack=b"KPD2"+os.urandom(16)+nonce+cipher
(root/"db"/new_name).write_bytes(new_pack)
idx["latest"]=new_name
idx["n"]=int(idx.get("n",0))+1
idx["alg"]="AES-256-GCM+gzip"
idx["entries"]={k:len(v) for k,v in db.items() if isinstance(v,(dict,list))}
idx_path.write_text(json.dumps(idx,ensure_ascii=False,indent=2)+"\n","utf-8")
print("REPAIRED_PACK",new_name,"bytes",len(new_pack))
print("GENERATION_COUNTS",json.dumps(counts,ensure_ascii=False))
print("DUPLICATE_ALIAS_COLLISIONS",len(collisions),json.dumps(collisions,ensure_ascii=False))
print("NO_RECORDS_DELETED; NO_AMBIGUOUS_MERGES")
subprocess.run(["git","config","user.name","github-actions[bot]"],check=True)
subprocess.run(["git","config","user.email","41898282+github-actions[bot]@users.noreply.github.com"],check=True)
subprocess.run(["git","add",str(Path("db")/new_name),"db/index.json"],check=True)
subprocess.run(["git","commit","-m","Refresh artist database generation labels and quality audit"],check=True)
subprocess.run(["git","push"],check=True)
