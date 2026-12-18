#!/usr/bin/env python3
import gzip, hashlib, json, os, re
from datetime import datetime, timezone
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ROOT = Path(__file__).resolve().parents[1]
idx = json.loads((ROOT / "db/index.json").read_text("utf-8"))
filename = idx.get("latest")
if not filename or not filename.endswith(".enc"):
    raise SystemExit("db/index.json has no valid encrypted package filename")
password = os.environ.get("KPD_DATA_PASSWORD", "")
if not password:
    raise SystemExit("Missing repository Actions secret KPD_DATA_PASSWORD")
pack = (ROOT / "db" / filename).read_bytes()
if pack[:4] not in (b"KPD1", b"KPD2"):
    raise SystemExit("Unsupported KPD package format")
key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(idx["salt"]), int(idx.get("iter", 200000)), dklen=32)
plain = AESGCM(key).decrypt(pack[20:32], pack[32:], filename.removesuffix(".enc").encode())
if plain[:2] == b"\x1f\x8b":
    plain = gzip.decompress(plain)
db = json.loads(plain)
if not isinstance(db, dict):
    raise SystemExit("Decrypted database is not an object")

BLOCKED = re.compile(r"(?:^|_)(?:password|passwd|secret|token|api[_-]?key|private[_-]?key|email|e.?mail|phone|mobile|address|home[_-]?address|personal[_-]?contact|private[_-]?contact|account[_-]?number)(?:$|_)", re.I)
removed = []
def clean(value, path="$"):
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            key = str(key)
            if BLOCKED.search(key.replace("-", "_")):
                removed.append(path + "." + key)
                continue
            out[key] = clean(item, path + "." + key)
        return out
    if isinstance(value, list):
        return [clean(item, f"{path}[{i}]") for i, item in enumerate(value)]
    return value

public_db = clean(db)
payload = json.dumps(public_db, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
out = ROOT / "public"
out.mkdir(exist_ok=True)
(out / "artist-library.json").write_bytes(payload)
manifest = {
    "schema_version": 1,
    "generated_at": datetime.now(timezone.utc).isoformat(),
    "source_package": filename,
    "source_updated": idx.get("updated"),
    "sha256": hashlib.sha256(payload).hexdigest(),
    "bytes": len(payload),
    "tables": {k: len(v) if isinstance(v, (dict, list)) else 1 for k, v in public_db.items()},
    "privacy_filter": {"removed_private_field_count": len(removed), "removed_field_paths": removed[:100]},
    "visibility": "public"
}
(out / "artist-library-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", "utf-8")
print("PUBLIC_ARTIST_LIBRARY_PUBLISHED", json.dumps({"source": filename, "tables": manifest["tables"], "bytes": len(payload), "removed_private_fields": len(removed)}, ensure_ascii=False))
