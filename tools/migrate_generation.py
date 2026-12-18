#!/usr/bin/env python3
"""Non-destructive migration: add ordinal generation fields while preserving legacy labels."""
import gzip, hashlib, json, os, re, secrets
from datetime import datetime, timezone
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ROOT=Path(__file__).resolve().parents[1]
idx_path=ROOT/"db/index.json"
idx=json.loads(idx_path.read_text("utf-8"))
old_password=os.environ.get("KPD_OLD_PASSWORD")
new_password=os.environ.get("KPD_NEW_PASSWORD")
if not old_password or not new_password or old_password==new_password:
    raise SystemExit("Set distinct KPD_OLD_PASSWORD and KPD_NEW_PASSWORD Actions secrets; no hard-coded fallback is allowed.")
old_name=idx.get("latest")
if not old_name: raise SystemExit("db/index.json has no latest package")
old_path=ROOT/"db"/old_name
pack=old_path.read_bytes()
if pack[:4] not in (b"KPD1",b"KPD2") or len(pack)<48: raise SystemExit("Unsupported or truncated KPD package")
salt=bytes.fromhex(idx["salt"]); iterations=int(idx.get("iter",200000))
old_key=hashlib.pbkdf2_hmac("sha256",old_password.encode(),salt,iterations,dklen=32)
plain=AESGCM(old_key).decrypt(pack[20:32],pack[32:],old_name.removesuffix(".enc").encode())
if plain[:2]==b"\x1f\x8b": plain=gzip.decompress(plain)
db=json.loads(plain)

policy=json.loads((ROOT/"schemas/generation-policy.json").read_text("utf-8"))
def is_group(rec):
    typ=str(rec.get("type") or "").strip().lower()
    if any(x in typ for x in ("个人歌手","个人艺人","solo artist","solo singer","个人")): return False
    if "多团体" in typ or "multi-group" in typ or "厂牌" in typ: return False
    if re.search(r"(男团|女团|混声|乐队|组合|团体|企划团|二人组|group|band|duo)",typ,re.I): return True
    members=str(rec.get("members") or rec.get("mem") or "").strip()
    return len([x for x in re.split(r"[、·,，/\s]+",members) if x])>=2
def debut_year(rec):
    raw=str(rec.get("official_debut_date") or rec.get("deb") or rec.get("debut") or "").strip()
    match=re.search(r"(?:19|20)\d{2}",raw)
    if not match:return None,None
    precision="year" if re.fullmatch(r"(?:19|20)\d{2}(?:年)?",raw) else ("day" if re.search(r"\d{4}[-/.年]\d{1,2}[-/.月]\d{1,2}",raw) else "month")
    return int(match.group()),precision
def classify(rec):
    if not is_group(rec): return {"generation_number":None,"generation_label":None,"generation_status":"not_applicable","generation_date_precision":None}
    year,precision=debut_year(rec)
    if year is None:return {"generation_number":None,"generation_label":None,"generation_status":"unverified","generation_date_precision":None}
    hit=next((g for g in policy["generations"] if g.get("start") and year>=int(g["start"][:4]) and (not g.get("end") or year<=int(g["end"][:4]))),None)
    if not hit:return {"generation_number":None,"generation_label":"待划分","generation_status":"unverified","generation_date_precision":precision}
    return {"generation_number":hit["number"],"generation_label":hit["label_zh"],"generation_status":"assigned","generation_date_precision":precision}
counts={}
for table_name in ("bk","prof"):
    table=db.get(table_name) or {}; stats={"records":0,"assigned":0,"unverified":0,"not_applicable":0,"pre_generation":0}
    for rec in table.values():
        if not isinstance(rec,dict): continue
        # Preserve the former fifth/sixth field for traceability and old clients.
        if "gen" in rec and "legacy_generation_label" not in rec: rec["legacy_generation_label"]=rec.get("gen")
        rec.update(classify(rec))
        rec["generation_policy_id"]=policy["policy_id"]
        status=rec["generation_status"];stats["records"]+=1
        if status in stats:stats[status]+=1
    counts[table_name]=stats

stamp=datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
new_name=f"artists-ordinal-{stamp}.enc"
payload=gzip.compress(json.dumps(db,ensure_ascii=False,separators=(",",":")).encode("utf-8"),mtime=0)
new_salt=secrets.token_bytes(16)
new_key=hashlib.pbkdf2_hmac("sha256",new_password.encode(),new_salt,iterations,dklen=32)
nonce=secrets.token_bytes(12)
cipher=AESGCM(new_key).encrypt(nonce,payload,new_name.removesuffix(".enc").encode())
new_pack=pack[:20]+nonce+cipher
(ROOT/"db"/new_name).write_bytes(new_pack)
idx["legacy_encryption"]={"algorithm":idx.get("alg","AES-256-GCM+gzip"),"kdf":idx.get("kdf","PBKDF2-SHA256"),"salt":idx["salt"],"iterations":iterations,"previous_latest":old_name,"note":"Historical encrypted packages remain under the previous key; retain the old passphrase securely for archival recovery."}
idx["salt"]=new_salt.hex()
idx["latest"]=new_name
idx["updated"]=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
idx["ordinal_generation_policy"]=policy
idx.setdefault("legacy_generation_policy",idx.get("generation_policy"))
idx["generation_migration"]={"from":old_name,"to":new_name,"migrated_at":idx["updated"],"counts":counts,"legacy_fields_preserved":True}
idx_path.write_text(json.dumps(idx,ensure_ascii=False,indent=2)+"\n","utf-8")
print(json.dumps({"from":old_name,"to":new_name,"counts":counts},ensure_ascii=False,indent=2))
