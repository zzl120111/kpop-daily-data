#!/usr/bin/env python3
"""Locally decrypt the artist library and export the public dashboard JSON.
The passphrase is entered interactively and is never written to disk or sent anywhere.
"""
import gzip
import getpass
import hashlib
import json
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ROOT = Path(__file__).resolve().parents[1]
index_path = ROOT / "db" / "index.json"
index = json.loads(index_path.read_text("utf-8"))
filename = index.get("latest")
if not filename:
    raise SystemExit("db/index.json does not specify the latest encrypted package.")
package_path = ROOT / "db" / filename
package = package_path.read_bytes()
if package[:4] not in (b"KPD1", b"KPD2") or len(package) < 48:
    raise SystemExit("Unsupported or truncated encrypted package.")

password = getpass.getpass("Enter the existing artist-library passphrase (input hidden): ")
if not password:
    raise SystemExit("No passphrase supplied.")
salt = bytes.fromhex(index["salt"])
iterations = int(index.get("iter", 200000))
key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations, dklen=32)
aad = filename.removesuffix(".enc").encode("utf-8")
plaintext = AESGCM(key).decrypt(package[20:32], package[32:], aad)
if plaintext[:2] == b"\\x1f\\x8b":
    plaintext = gzip.decompress(plaintext)
database = json.loads(plaintext)
if not isinstance(database, dict) or not any(k in database for k in ("bk", "prof", "bio", "entity_registry")):
    raise SystemExit("Decrypted payload does not match the expected artist-library structure.")

out_dir = ROOT / "public"
out_dir.mkdir(exist_ok=True)
out_file = out_dir / "artist-library.json"
out_file.write_text(json.dumps(database, ensure_ascii=False, separators=(",", ":")) + "\\n", "utf-8")
summary = {name: len(value) for name, value in database.items() if isinstance(value, dict)}
print(json.dumps({"output": str(out_file), "tables": summary,
                  "total_records": sum(summary.values()),
                  "note": "This JSON is plaintext. Uploading it to the public data repository makes its contents publicly readable."},
                 ensure_ascii=False, indent=2))
