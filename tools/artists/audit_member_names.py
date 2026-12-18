#!/usr/bin/env python3
"""Audit member-name quality and build a review queue; never rewrites source records."""
import argparse, collections, json, re, unicodedata
from pathlib import Path
from urllib.parse import urlsplit

def norm(s):
    return "".join(c for c in unicodedata.normalize("NFKC", str(s or "")).casefold() if c.isalnum())

def non_latin(s):
    return bool(re.search(r"[\u3040-\u9fff\uac00-\ud7af]", s))

def source(u):
    if not isinstance(u, str):
        return False
    x = urlsplit(u)
    return x.scheme == "https" and bool(x.hostname) and not (x.username or x.password)

def audit(raw, overlay):
    if overlay.get("schema") != "k-pulse-member-fix.v1":
        raise ValueError("Unsupported member fix document")
    identities, matched = {}, set()
    for id, fix in overlay["fix"].items():
        g, stage = fix["group"], fix["stage_name"]
        if not id.endswith("@" + g) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9 .'-]*", stage) or not source(fix.get("source")):
            raise ValueError("Invalid official member rule: " + id)
        if id in raw:
            if raw[id].get("g") != g:
                raise ValueError("Source member group changed for " + id)
            matched.add(id)
        key = (norm(g), norm(stage))
        if key in identities:
            raise ValueError("Duplicate verified stage name within group: " + id)
        identities[key] = id
    for group, roster in overlay.get("group_rosters", {}).items():
        names = roster["names"]
        if not source(roster.get("source")) or len({norm(n) for n in names}) != len(names):
            raise ValueError("Invalid roster: " + group)
        if any((norm(group), norm(n)) not in identities for n in names):
            raise ValueError("Roster entry without a matched official rule: " + group)

    same_group = collections.defaultdict(set)
    across_groups = collections.defaultdict(set)
    legacy_mixed, missing_display, missing_id = [], [], []
    for id, row in raw.items():
        g = norm(row.get("g"))
        f = str(row.get("info", {}).get("外文名") or "")
        if not row.get("id"):
            missing_id.append(id)
        if not str(row.get("disp") or "").strip():
            missing_display.append(id)
        if non_latin(f) and re.search(r"[A-Za-z]", f):
            legacy_mixed.append(id)
        stage = row.get("info", {}).get("艺名") or row.get("disp")
        n = norm(stage)
        if g and len(n) >= 3:
            same_group[(g, n)].add(id)
            across_groups[n].add(g)
    out = {
        "schema": "k-pulse-member-review-queue.v1",
        "scanned": len(raw),
        "confirmed_display_rules": len(identities),
        "official_rosters": len(overlay.get("group_rosters", {})),
        "mixed_script_in_legacy_foreign_name": len(legacy_mixed),
        "still_unreviewed_mixed_script": sorted(set(legacy_mixed) - matched),
        "missing_stable_id": sorted(missing_id),
        "missing_display_name": sorted(missing_display),
        "same_group_alias_candidates": [
            {"group": g, "alias": n, "ids": sorted(ids)}
            for (g, n), ids in sorted(same_group.items()) if len(ids) > 1
        ],
        "cross_group_same_names_do_not_merge": [
            {"alias": n, "groups": sorted(gs)}
            for n, gs in sorted(across_groups.items()) if len(gs) > 1
        ],
        "note": "Mixed scripts and same names are review signals, not errors by themselves. No record is modified."
    }
    return out

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("member_shard", type=Path)
    p.add_argument("verified_fixes", type=Path)
    p.add_argument("report", type=Path)
    a = p.parse_args()
    raw, fixes = [json.loads(k.read_text("utf-8")) for k in (a.member_shard, a.verified_fixes)]
    result = audit(raw, fixes)
    a.report.parent.mkdir(parents=True, exist_ok=True)
    a.report.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print(f"Scanned {result['scanned']} name records; {result['confirmed_display_rules']} confirmed rules; {len(result['same_group_alias_candidates'])} same-group alias candidates; {len(result['cross_group_same_names_do_not_merge'])} cross-group same-name signals.")
