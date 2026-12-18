#!/usr/bin/env python3
"""Decrypt the private source package in Actions and publish public, sharded JSON.

Visitors never decrypt anything. Only this trusted backend job reads KPD_DATA_PASSWORD.
"""
import gzip
import hashlib
import json
import os
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ROOT = Path(__file__).resolve().parents[1]
INDEX = json.loads((ROOT / "db/index.json").read_text("utf-8"))
FILENAME = INDEX.get("latest")
if not FILENAME or not FILENAME.endswith(".enc"):
    raise SystemExit("db/index.json has no valid encrypted package filename")
PASSWORD = os.environ.get("KPD_DATA_PASSWORD", "")
if not PASSWORD:
    raise SystemExit("Missing repository Actions secret KPD_DATA_PASSWORD; visitor access is unaffected")

KEY = hashlib.pbkdf2_hmac(
    "sha256", PASSWORD.encode("utf-8"), bytes.fromhex(INDEX["salt"]),
    int(INDEX.get("iter", 200000)), dklen=32
)
DECRYPTED = []
for candidate_path in sorted((ROOT / "db").glob("artists-*.enc")):
    candidate_name = candidate_path.name
    try:
        pack = candidate_path.read_bytes()
        if pack[:4] not in (b"KPD1", b"KPD2"):
            continue
        plain = AESGCM(KEY).decrypt(
            pack[20:32], pack[32:], candidate_name.removesuffix(".enc").encode("utf-8")
        )
        if plain[:2] == b"\x1f\x8b":
            plain = gzip.decompress(plain)
        candidate_data = json.loads(plain)
        if isinstance(candidate_data, dict):
            DECRYPTED.append((int(candidate_data.get("v") or 0),
                              str(candidate_data.get("updated") or ""),
                              candidate_name, candidate_data))
    except Exception:
        # Different/obsolete package parameters are ignored; no plaintext is logged.
        continue
if not DECRYPTED:
    raise SystemExit("No decryptable artists-*.enc package found with the configured backend key")
_, _, FILENAME, SOURCE = max(DECRYPTED, key=lambda x: (x[0], x[1], x[2]))
if not isinstance(SOURCE, dict):
    raise SystemExit("Decrypted database is not an object")

# Never replace a newer public snapshot with an older encrypted package.
CURRENT_MANIFEST = ROOT / "public/artist-library.json"
if CURRENT_MANIFEST.is_file():
    try:
        CURRENT = json.loads(CURRENT_MANIFEST.read_text("utf-8"))
        current_version = int(CURRENT.get("source_version") or 0)
        source_version = int(SOURCE.get("v") or 0)
        current_updated = str(CURRENT.get("source_updated") or "")
        source_updated = str(SOURCE.get("updated") or "")
        if current_version > source_version or (
            current_version == source_version and current_updated and source_updated
            and current_updated >= source_updated
        ):
            print("PUBLIC_ARTIST_LIBRARY_SKIPPED_NOT_NEWER_SOURCE", json.dumps({
                "current_version": current_version,
                "source_version": source_version,
                "current_updated": current_updated,
                "source_updated": source_updated,
                "source_package": FILENAME,
            }, ensure_ascii=False))
            raise SystemExit(0)
    except (ValueError, json.JSONDecodeError):
        pass

BLOCKED = re.compile(
    r"(?:^|[_-])(?:password|passwd|secret|token|api[_-]?key|private[_-]?key|"
    r"email|e.?mail|phone|mobile|address|home[_-]?address|personal[_-]?contact|"
    r"private[_-]?contact|account[_-]?number)(?:$|[_-])", re.I
)
REMOVED = []


def clean(value, path="$"):
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            key = str(key)
            if BLOCKED.search(key.replace("-", "_")):
                REMOVED.append(path + "." + key)
                continue
            out[key] = clean(item, path + "." + key)
        return out
    if isinstance(value, list):
        return [clean(item, f"{path}[{i}]") for i, item in enumerate(value)]
    return value


def norm(value):
    value = unicodedata.normalize("NFKC", str(value or "")).lower()
    return re.sub(r"[^0-9a-z\u3400-\u9fff\uac00-\ud7a3]", "", value)


def is_group(record):
    kind = str(record.get("type", "")).lower()
    if re.search(r"个人|solo|歌手", kind) and not re.search(r"组合|团体", kind):
        return False
    if re.search(r"多团体|厂牌|label", kind):
        return False
    return bool(re.search(r"男团|女团|混声|乐队|组合|团体|二人组|group|band|duo", kind))


def generation(record):
    if not is_group(record):
        return {"gen_scope": record.get("gen_scope", "not_applicable"),
                "gen": "不适用", "generation_label": "不适用",
                "generation_status": "not_applicable"}
    scope = record.get("gen_scope")
    if scope in ("non_kpop", "project_parent"):
        return {"gen_scope": scope, "gen": "不适用",
                "generation_label": "不适用", "generation_status": "not_applicable"}
    if scope != "kpop_group":
        return {"gen_scope": "unverified", "gen": "待核实",
                "generation_label": "待核实", "generation_status": "unverified"}
    date = str(record.get("official_debut_date") or record.get("deb") or record.get("debut") or "")
    match = re.search(r"(?:19|20)\d{2}", date)
    if not match:
        return {"gen_scope": "kpop_group", "gen": "待核实",
                "generation_label": "待核实", "generation_status": "unverified"}
    year = int(match.group(0))
    ranges = [
        (1996, 2002, "一代"), (2003, 2011, "二代"),
        (2012, 2017, "三代"), (2018, 2022, "四代"),
        (2023, 9999, "五代"),
    ]
    for start, end, label in ranges:
        if start <= year <= end:
            return {"gen_scope": "kpop_group", "gen": label,
                    "generation_label": label, "generation_status": "assigned"}
    return {"gen_scope": "kpop_group", "gen": "早期 / 待核实",
            "generation_label": "早期 / 待核实", "generation_status": "unverified"}


PUBLIC = clean(SOURCE)
OVERRIDE_DOC = json.loads((ROOT / "schemas/group-overrides.json").read_text("utf-8"))
OVERRIDES = OVERRIDE_DOC.get("overrides", [])
PUBLIC["group_overrides"] = OVERRIDE_DOC

def apply_group_overrides(table):
    for key, record in table.items():
        if not isinstance(record, dict):
            continue
        aliases = {norm(key), norm(record.get("name")), norm(record.get("zh")),
                   norm(record.get("en")), norm(record.get("aka")),
                   *(norm(x) for x in record.get("keys", []) if x)}
        for override in OVERRIDES:
            targets = {norm(override.get("entity_id"))}
            targets.update(norm(x) for x in override.get("aliases", []))
            if not aliases.intersection(targets):
                continue
            scope = override.get("gen_scope", "unverified")
            label = override.get("generation", "待核实")
            record["gen_scope"] = scope
            record["gen"] = label
            record["generation_label"] = label
            record["generation_status"] = "assigned" if scope == "kpop_group" and label != "待核实" else "unverified"
            record["deb"] = override.get("official_debut_date") or record.get("deb")
            record["gen_note"] = override.get("reason", "")
            record["gen_override_status"] = override.get("status", "review_required")
            record["gen_sources"] = override.get("sources", [])

PROFILES = PUBLIC.get("prof", {})
for record in PROFILES.values():
    if isinstance(record, dict):
        record.update(generation(record))
apply_group_overrides(PROFILES)

# Propagate K-pop scope to BK records only when a unique profile alias match exists.
PROFILE_SCOPE = {}
for key, record in PROFILES.items():
    if not isinstance(record, dict):
        continue
    for alias in {norm(key), norm(record.get("name")), norm(record.get("zh")),
                  norm(record.get("en")), *(norm(x) for x in record.get("keys", []) if x)}:
        if alias:
            PROFILE_SCOPE.setdefault(alias, set()).add(record.get("gen_scope", "unverified"))
AMBIGUOUS_ALIASES = {norm(x) for x in (PUBLIC.get("ambig", {}) or {}).keys()}
for alias, canonical in (PUBLIC.get("alias", {}) or {}).items():
    alias_key, canonical_key = norm(alias), norm(canonical)
    if not alias_key or not canonical_key or alias_key in AMBIGUOUS_ALIASES or canonical_key in AMBIGUOUS_ALIASES:
        continue
    scopes = PROFILE_SCOPE.get(canonical_key)
    if scopes:
        PROFILE_SCOPE.setdefault(alias_key, set()).update(scopes)

for key, record in (PUBLIC.get("bk", {}) or {}).items():
    if not isinstance(record, dict):
        continue
    aliases = {norm(key), norm(record.get("name")), norm(record.get("zh")),
               norm(record.get("en")), *(norm(x) for x in record.get("keys", []) if x)}
    scopes = set().union(*(PROFILE_SCOPE.get(alias, set()) for alias in aliases if alias))
    if len(scopes) == 1:
        record.update(generation({
            "type": record.get("type", ""),
            "deb": record.get("deb") or record.get("debut"),
            "gen_scope": next(iter(scopes)),
        }))
    else:
        if is_group(record):
            record.update({"gen_scope": "unverified", "gen": "待核实",
                           "generation_label": "待核实",
                           "generation_status": "unverified"})
        else:
            record.update({"gen_scope": "not_applicable", "gen": "不适用",
                           "generation_label": "不适用",
                           "generation_status": "not_applicable"})

apply_group_overrides(PUBLIC.get("bk", {}) or {})

POLICY = {
    "basis": "official_group_debut_date",
    "scope": "K-pop groups only; gen_scope=kpop_group",
    "non_kpop": "不适用",
    "individual_artist": "不适用",
    "project_parent": "不适用",
    "uncertain": "待核实",
    "generations": [
        {"number": 1, "label": "一代", "start": "1996-01-01", "end": "2002-12-31"},
        {"number": 2, "label": "二代", "start": "2003-01-01", "end": "2011-12-31"},
        {"number": 3, "label": "三代", "start": "2012-01-01", "end": "2017-12-31"},
        {"number": 4, "label": "四代", "start": "2018-01-01", "end": "2022-12-31"},
        {"number": 5, "label": "五代", "start": "2023-01-01", "end": None},
    ],
    "note": "粉丝圈与行业常见工作划分，并非官方统一标准；不建立尚无稳定共识的第六代。",
}
PUBLIC["generation_policy"] = POLICY
PUBLIC["generation_rules"] = {
    "version": "fan-consensus-2026-12",
    "date_basis": POLICY["basis"],
    "scope": POLICY["scope"],
    "generations": POLICY["generations"],
    "excluded": ["non_kpop", "solo_artist", "fictional_act", "project_parent"],
    "unknown": "待核实",
    "override_file": POLICY["override_file"],
    "override_precedence": POLICY["override_precedence"],
    "note": POLICY["note"],
}

# Keep the existing audit trail, but make its policy reference current.
AUDIT = PUBLIC.get("audit", {})
if isinstance(AUDIT, dict):
    KPOP_PROFILES = [r for r in PROFILES.values() if isinstance(r, dict) and r.get("gen_scope") == "kpop_group"]
    GENERATION_LABELS = ("一代", "二代", "三代", "四代", "五代")
    AUDIT["updated"] = datetime.now(timezone.utc).date().isoformat()
    AUDIT["generation_rule"] = "kpop-generation-fan-consensus-v1"
    AUDIT["generation_policy_source"] = "schemas/generation-policy.json"
    AUDIT["group_profiles"] = len(KPOP_PROFILES)
    AUDIT["generation_reclassified"] = len(KPOP_PROFILES)
    AUDIT["generation_counts"] = {
        label: sum(1 for r in KPOP_PROFILES if r.get("gen") == label)
        for label in GENERATION_LABELS
    }
    AUDIT["generation_counts"]["待核实"] = sum(1 for r in KPOP_PROFILES if r.get("gen") == "待核实")
    AUDIT["group_dates_classified"] = sum(AUDIT["generation_counts"][label] for label in GENERATION_LABELS)
    AUDIT["group_date_pending"] = [
        str(r.get("zh") or r.get("name") or key)
        for key, r in PROFILES.items()
        if isinstance(r, dict) and r.get("gen_scope") == "kpop_group" and r.get("gen") == "待核实"
    ]
    AUDIT["non_kpop_excluded"] = sum(1 for r in PROFILES.values() if isinstance(r, dict) and r.get("gen_scope") == "non_kpop")
    AUDIT["note"] = POLICY["note"]
    AUDIT["group_override_count"] = len(OVERRIDES)
    AUDIT["review_required_groups"] = [o.get("entity_id") for o in OVERRIDES if o.get("status") == "review_required"]
    PUBLIC["audit"] = AUDIT

TABLES = [
    "bio", "prof", "ex", "memx", "bk", "naver", "membk", "mchg",
    "songs", "ambig", "alias", "generation_rules", "generation_policy",
    "audit", "entity_registry", "group_overrides",
]
SHARDS = {}
TABLE_COUNTS = {}
OUT = ROOT / "public"
SHARD_DIR = OUT / "artist-library"
SHARD_DIR.mkdir(parents=True, exist_ok=True)
for table in TABLES:
    if table not in PUBLIC:
        continue
    path = f"public/artist-library/{table}.json"
    SHARDS[table] = path
    value = PUBLIC[table]
    if table == "songs" and isinstance(value, dict) and isinstance(value.get("s"), dict):
        TABLE_COUNTS[table] = len(value["s"])
    else:
        TABLE_COUNTS[table] = len(value) if isinstance(value, (dict, list)) else 1
    (ROOT / path).write_text(
        json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n", "utf-8"
    )

MANIFEST = {
    "schema_version": 2,
    "generated_at": datetime.now(timezone.utc).isoformat(),
    "source_version": PUBLIC.get("v"),
    "source_updated": PUBLIC.get("updated") or INDEX.get("updated"),
    "source_package": FILENAME,
    "visibility": "public",
    "tables": TABLE_COUNTS,
    "shards": SHARDS,
    "generation_policy": POLICY,
    "privacy_filter": {"removed_private_fields": len(REMOVED)},
}
(OUT / "artist-library.json").write_text(
    json.dumps(MANIFEST, ensure_ascii=False, indent=2) + "\n", "utf-8"
)
SUMMARY = {
    "schema_version": 2,
    "generated_at": MANIFEST["generated_at"],
    "source_version": MANIFEST["source_version"],
    "source_updated": MANIFEST["source_updated"],
    "tables": TABLE_COUNTS,
    "privacy_filter": MANIFEST["privacy_filter"],
    "generation_policy": POLICY,
}
(OUT / "artist-library-manifest.json").write_text(
    json.dumps(SUMMARY, ensure_ascii=False, indent=2) + "\n", "utf-8"
)
print("PUBLIC_ARTIST_LIBRARY_PUBLISHED", json.dumps({
    "source": FILENAME, "tables": TABLE_COUNTS,
    "shards": len(SHARDS), "removed_private_fields": len(REMOVED),
}, ensure_ascii=False))
