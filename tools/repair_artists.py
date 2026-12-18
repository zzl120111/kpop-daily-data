import gzip, hashlib, json, os, os, re, subprocess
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
salt=bytes.fromhex(idx["salt"]); password=os.environ.get("KPD_DATA_PASSWORD","").encode()
if not password: raise SystemExit("KPD_DATA_PASSWORD secret is required; no hard-coded fallback is allowed.")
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

# Synchronize shared entity fields between the encyclopedia (bk) and profile (prof)
# tables before classification. Only exact normalized aliases are used; ambiguous
# multi-profile matches are reported and left untouched.
bk=db.get("bk") or {}; prof=db.get("prof") or {}
profile_aliases=defaultdict(set)
for pk,p in prof.items():
    if not isinstance(p,dict): continue
    for alias in [pk,p.get("name"),p.get("zh"),p.get("en"),*(p.get("keys") or [])]:
        n=norm(alias)
        if n: profile_aliases[n].add(pk)
synced_fields=0
cross_table_conflicts=[]
for bk_key,rec in bk.items():
    if not isinstance(rec,dict): continue
    matches=set()
    for alias in [bk_key,rec.get("name"),rec.get("zh"),rec.get("en"),*(rec.get("keys") or [])]:
        n=norm(alias)
        if n: matches.update(profile_aliases.get(n,set()))
    if len(matches)!=1: 
        if len(matches)>1: cross_table_conflicts.append({"bk":bk_key,"profiles":sorted(matches),"reason":"ambiguous alias match"})
        continue
    pk=next(iter(matches)); p=prof[pk]
    for field in ("deb","type","co","mem","style","site"):
        if not rec.get(field) and p.get(field):
            rec[field]=p[field]; synced_fields+=1
        elif rec.get(field) and p.get(field) and str(rec[field]).strip()!=str(p[field]).strip() and field in ("deb","type","co"):
            cross_table_conflicts.append({"bk":bk_key,"profile":pk,"field":field,"bk_value":str(rec[field]),"profile_value":str(p[field])})

counts={"bk":{"groups":0,"fifth":0,"sixth":0,"pre_fifth":0,"missing_date":0},"prof":{"groups":0,"fifth":0,"sixth":0,"pre_fifth":0,"missing_date":0}}
missing_group_dates={"bk":[],"prof":[]}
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
        else:
            c["missing_date"]+=1
            missing_group_dates[table_name].append(key_name)

# Merge only unambiguous same-person duplicate records that share an explicit alias.
# Keep all source aliases and non-conflicting fields; preserve conflicting values in audit metadata.
def merge_duplicate_bk(table):
    alias_to_keys=defaultdict(set)
    for key_name,rec in table.items():
        if not isinstance(rec,dict): continue
        vals=[key_name,rec.get("zh"),rec.get("en")]
        vals += rec.get("keys") if isinstance(rec.get("keys"),list) else []
        for value in vals:
            k=norm(value)
            if k: alias_to_keys[k].add(key_name)
    parent={k:k for k in table}
    def find(x):
        while parent[x]!=x:
            parent[x]=parent[parent[x]];x=parent[x]
        return x
    def union(x,y):
        rx,ry=find(x),find(y)
        if rx!=ry: parent[ry]=rx
    collisions=[(alias,sorted(keys)) for alias,keys in alias_to_keys.items() if len(keys)>1]
    for alias,keys in collisions:
        for other in keys[1:]: union(keys[0],other)
    components=defaultdict(list)
    for key_name in table: components[find(key_name)].append(key_name)
    merged=[];conflicts=[]
    for keys in components.values():
        if len(keys)<2: continue
        records=[(k,table[k]) for k in keys]
        canonical=max(keys,key=lambda k:(bool(re.search(r"[A-Za-z]",k)),sum(bool(v) for v in table[k].values()),len(k)))
        ordered=sorted(records,key=lambda kv:sum(bool(v) for v in kv[1].values()),reverse=True)
        result=dict(ordered[0][1]); all_aliases=[]
        for old_key,rec in records:
            all_aliases.append(old_key)
            if isinstance(rec.get("keys"),list): all_aliases.extend(rec["keys"])
            for f in ("zh","en","aka"):
                if rec.get(f): all_aliases.append(rec[f])
            for field,value in rec.items():
                if field in ("keys","aka"): continue
                if result.get(field) in (None,"",[],{}): result[field]=value
                elif value not in (None,"",[],{}) and result.get(field)!=value:
                    conflicts.append({"canonical":canonical,"field":field,"kept":str(result.get(field))[:120],"alternate":str(value)[:120],"source":old_key})
        result["keys"]=list(dict.fromkeys(x for x in all_aliases if x))
        aka_values=[]
        for _,rec in records:
            if rec.get("aka"): aka_values.extend(re.split(r"[/、,，;；]+",str(rec["aka"])))
        aka_values=list(dict.fromkeys(x.strip() for x in aka_values if x.strip()))
        if aka_values: result["aka"]=" / ".join(aka_values)
        table[canonical]=result
        for old_key in keys:
            if old_key!=canonical: table.pop(old_key,None)
        merged.append({"canonical":canonical,"merged_keys":sorted(keys)})
    return merged,conflicts
# Alias collisions are audit-only: never merge records on alias similarity alone.
merged_duplicates=[]
merge_conflicts=[]

aliases=defaultdict(set)
for key_name,rec in (db.get("bk") or {}).items():
    if not isinstance(rec,dict): continue
    vals=[key_name,rec.get("zh"),rec.get("en")]
    vals += rec.get("keys") if isinstance(rec.get("keys"),list) else []
    for value in vals:
        k=norm(value)
        if k: aliases[k].add(key_name)
collisions=[{"alias":k,"records":sorted(v)} for k,v in aliases.items() if len(v)>1]
# Build a non-destructive cross-table identity registry. Only one-to-one exact
# normalized alias matches create links; ambiguous matches remain separate.
bk=db.get("bk") or {}; prof=db.get("prof") or {}
def aliases_for(key,rec):
    vals=[key,rec.get("name"),rec.get("zh"),rec.get("en")]
    if isinstance(rec.get("keys"),list): vals += rec["keys"]
    if rec.get("aka"): vals += re.split(r"[/、,，;；]+",str(rec["aka"]))
    return sorted({norm(x) for x in vals if norm(x)})
bk_alias={k:set(aliases_for(k,v)) for k,v in bk.items() if isinstance(v,dict)}
prof_alias={k:set(aliases_for(k,v)) for k,v in prof.items() if isinstance(v,dict)}
prof_by_alias=defaultdict(set); bk_by_alias=defaultdict(set)
for k,als in prof_alias.items():
    for a in als: prof_by_alias[a].add(k)
for k,als in bk_alias.items():
    for a in als: bk_by_alias[a].add(k)
bk_to_prof={}; prof_to_bk={}
for bk_key,als in bk_alias.items():
    matches=set().union(*(prof_by_alias.get(a,set()) for a in als)) if als else set()
    if len(matches)==1:
        pk=next(iter(matches))
        reverse=set().union(*(bk_by_alias.get(a,set()) for a in prof_alias.get(pk,set()))) if prof_alias.get(pk) else set()
        if len(reverse)==1: bk_to_prof[bk_key]=pk; prof_to_bk[pk]=bk_key
def stable_id(prefix,key):
    slug=norm(key) or hashlib.sha1(str(key).encode()).hexdigest()[:12]
    return "kp:"+prefix+":"+slug
registry=[]; id_map={}
for table_name,table in (("bk",bk),("prof",prof)):
    for key_name,rec in table.items():
        if not isinstance(rec,dict): continue
        linked=bk_to_prof.get(key_name) if table_name=="bk" else prof_to_bk.get(key_name)
        canonical=(key_name if table_name=="bk" else linked) if linked else key_name
        eid=stable_id("artist",canonical) if linked else stable_id(table_name,key_name)
        id_map[(table_name,key_name)]=eid
        registry.append({"entity_id":eid,"source_table":table_name,"source_key":key_name,
          "canonical_key":canonical,"aliases":sorted(aliases_for(key_name,rec)),
          "name":str(rec.get("name") or rec.get("en") or rec.get("zh") or key_name),
          "type":rec.get("type"),"debut":rec.get("deb") or rec.get("debut") or rec.get("official_debut_date"),
          "generation":rec.get("gen")})
db["entity_registry"]={"version":1,"id_policy":"one-to-one exact normalized alias crosswalk; no destructive merge",
 "records":registry,"links":[{"entity_id":id_map[("bk",bk_key)],"bk":bk_key,"prof":pk}
 for bk_key,pk in bk_to_prof.items()]}
idx["generation_policy"]={"version":"k-pulse-date-rule-1","basis":"official_group_debut_date","fifth_start":"2018-01-01","fifth_end":"2022-12-31","sixth_start":"2023-01-01","pre_fifth":"五代以前","missing":"待核实"}
idx["generation_policy_note"]="Generation is assigned only to group entities using the official group debut date. Song release dates and media-generation labels are not used. Multi-group umbrella projects are not classified as a group."
idx["data_quality"]={"checked_at":datetime.now(timezone.utc).isoformat(),"generation_counts":counts,"missing_group_debut_dates":missing_group_dates,"cross_table_fields_synced":synced_fields,"cross_table_conflicts":cross_table_conflicts,"duplicate_alias_collision_count":len(collisions),"duplicate_alias_collisions":collisions,"auto_merge_performed":False,"merged_duplicate_groups":merged_duplicates,"merge_field_conflicts":merge_conflicts,"note":"Alias collisions are audit-only. No source rows are automatically merged or deleted; only strict one-to-one cross-table alias links receive a shared entity ID."}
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
idx["entries"]={k:(len(v.get("records",[])) if k=="entity_registry" and isinstance(v,dict) else len(v)) for k,v in db.items() if isinstance(v,(dict,list))}
idx_path.write_text(json.dumps(idx,ensure_ascii=False,indent=2)+"\n","utf-8")
print("REPAIRED_PACK",new_name,"bytes",len(new_pack))
print("GENERATION_COUNTS",json.dumps(counts,ensure_ascii=False))
print("CROSS_TABLE_FIELDS_SYNCED",synced_fields,"CROSS_TABLE_CONFLICTS",json.dumps(cross_table_conflicts,ensure_ascii=False))
print("MISSING_GROUP_DATES",json.dumps(missing_group_dates,ensure_ascii=False))
print("DUPLICATE_ALIAS_COLLISIONS",len(collisions),json.dumps(collisions,ensure_ascii=False))
print("MERGED_DUPLICATE_GROUPS",json.dumps(merged_duplicates,ensure_ascii=False))
print("MERGE_FIELD_CONFLICTS",json.dumps(merge_conflicts,ensure_ascii=False))
print("REMAINING_ALIAS_COLLISIONS",len(collisions))
subprocess.run(["git","config","user.name","github-actions[bot]"],check=True)
subprocess.run(["git","config","user.email","41898282+github-actions[bot]@users.noreply.github.com"],check=True)
subprocess.run(["git","add",str(Path("db")/new_name),"db/index.json"],check=True)
subprocess.run(["git","commit","-m","Refresh artist database generation labels and quality audit"],check=True)
subprocess.run(["git","push"],check=True)
