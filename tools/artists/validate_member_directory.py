import argparse, datetime, json, re
from pathlib import Path
from urllib.parse import urlsplit
p=argparse.ArgumentParser();p.add_argument('file',type=Path);a=p.parse_args()
obj=json.loads(a.file.read_text('utf-8'))
if obj.get('schema')!='k-pulse-public-member-profiles.v1':raise SystemExit('Unexpected member-profile schema.')
stamp=datetime.date.fromisoformat(obj['updated'])
def official_url(url):
    result=urlsplit(url or '')
    return result.scheme=='https' and bool(result.hostname) and not (result.username or result.password)
seen=set()
for r in obj['records']:
    id,g=r['id'],r['group_id']
    if not re.fullmatch(r'[a-z0-9-]+',id) or not id.startswith(g+'-') or id in seen:raise SystemExit('Invalid member ID: '+id)
    seen.add(id)
    if g not in obj['groups'] or obj['groups'][g]['name']!=r['group']:raise SystemExit('Missing group: '+g)
    if not r['stage'] or not official_url(r['source']):raise SystemExit('Missing published identity source: '+id)
    if r.get('role') and not official_url(r.get('role_source')):raise SystemExit('Missing role source: '+id)
    if r.get('birthday') and datetime.date.fromisoformat(r['birthday'])>stamp:raise SystemExit('Future birthday: '+id)
for id,g in obj['groups'].items():
    if not re.fullmatch(r'artist-[a-z0-9-]+',g['anchor']) or not official_url(g['source']):raise SystemExit('Missing group source or link: '+id)
    if g.get('date_precision')=='day':datetime.date.fromisoformat(g['date'])
print('Unique public member profiles:',len(seen),'— named sources, stable group links and date validation passed.')
