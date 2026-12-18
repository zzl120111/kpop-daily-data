#!/usr/bin/env python3
"""Audit public snapshots without asserting that a missing field or alias is false."""
import argparse, collections, datetime as dt, json, re, unicodedata
from pathlib import Path
from facts import rows,rosters,duplicate_keys,works,catalog_rosters
from urllib.parse import urlsplit
p=argparse.ArgumentParser();p.add_argument('input',type=Path);p.add_argument('out',type=Path);p.add_argument('--base-ref',default='02ca965eddf591818d9c4936932ac9177d7af0e3');a=p.parse_args()
a.out.mkdir(parents=True,exist_ok=True)
dupes={}
def load(k):
 hits=[]
 def hook(pairs):
  o={}
  for key,val in pairs:
   if key in o: hits.append(key)
   o[key]=val
  return o
 data=json.loads((a.input/(k+'.json')).read_text('utf-8'),object_pairs_hook=hook)
 if hits:dupes[k]=sorted(set(hits))
 return data
def norm(s):return ''.join(c for c in unicodedata.normalize('NFKC',str(s or '')).casefold() if c.isalnum())
def missing(table,fields):
 return {key:sum(not any(str(r.get(k) or '').strip() for k in variants) for r in table) for key,variants in fields.items()}
def dump(name,obj):
 (a.out/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n','utf-8')
m=load('manifest');d={k:load(k) for k in m['shards']}
assert len(d)==15 and m['visibility']=='public' and m['schema_version']==2
assert not dupes,dupes
member_ids=collections.defaultdict(list)
for key,r in d['membk'].items():
 if r.get('id'):member_ids[r['id']].append(key)
ids=lambda k,r:[x for x in [k,r.get('en'),r.get('zh'),*(r.get('keys') or [])] if isinstance(x,str)]
aliases=collections.defaultdict(set)
for table in ('bk','prof'):
 for k,v in d[table].items():
  for s in ids(k,v):
   if len(norm(s))>=2:aliases[norm(s)].add((table,k))
collisions=[]
for alias,t in sorted(aliases.items()):
 if any(sum(x[0]==k for x in t)>1 for k in ('bk','prof')):
  collisions.append({'alias_key':alias,'records':[list(x) for x in sorted(t)]})
date_conflicts=[] 
for alias,t in sorted(aliases.items()):
 matches=sorted(t)
 if len(matches)!=2 or matches[0][0]==matches[1][0]:continue
 dates=[d[table][k].get('deb') for table,k in matches]
 if all(isinstance(x,str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}',x) for x in dates) and dates[0]!=dates[1]:
  date_conflicts.append({'alias_key':alias,'records':[list(x) for x in matches],'dates':dates})
# Derive only catalog structural failures; artist fact corrections require public sources.
f={'company':('co','company'), 'debut':('deb','official_debut_date'), 'members':('mem','members'),'style':('style',),'source_label':('src',)}
profile=list(d['prof'].values()); group=[r for r in profile if r.get('gen_scope')=='kpop_group']
song=d['songs']; meta=song['meta']; rejected=[]
for key,rec in song['s'].items():
 invalid=0
 for h in rec.get('h',[]):
  if not isinstance(h,list) or len(h)<3 or not all(isinstance(v,int) and not isinstance(v,bool) for v in h[:3]) or not(0<=h[0]<len(meta['dates']) and 0<=h[1]<len(meta['plats']) and h[2]>0):invalid+=1
 if invalid:rejected.append({'id':key,'invalid_rows':invalid})
items=[]
for key,name,extra,kind,company,date,precision,work,sources,note in rows:
 if len(date)==10:dt.date.fromisoformat(date)
 else:assert len(date)==4 and date.isdigit()
 assert all(urlsplit(u).scheme=='https' and urlsplit(u).hostname and not urlsplit(u).username for u in sources)
 keys={norm(x) for x in [key,name,*extra]}
 matches={t:sorted(k for k,v in d[t].items() if any(norm(x) in keys for x in ids(k,v))) for t in ('bk','prof')}
 assert len(matches['prof'])<=1 and len(matches['bk'])<=1,(key,matches)
 year=int(date[:4])
 category='individual_artist' if key=='boa' else 'unverified' if key in {'nexz','먼데이 키즈','아샤트리','jinusean','1tym'} else 'kpop_group'
 g=next((b['number'] for b in m['generation_policy']['generations'] if year>=int(b['start'][:4]) and (not b['end'] or year<=int(b['end'][:4]))),None) if category=='kpop_group' else None
 items.append({'id':key,'display_name':name,'aliases':extra,'type':kind,'company_credit':company or None,'date':date,'date_precision':precision,'verified_work':work,'gen_scope':category,'generation':g,'sources':sources,'note':note,'profile_key':next(iter(matches['prof']),key),'bk_key':next(iter(matches['bk']),name),'existing':matches,'official_roster':catalog_rosters.get(key,{}).get('names',rosters.get(key,[])),'roster_source':catalog_rosters.get(key,{}).get('source'),'roster_label':catalog_rosters.get(key,{}).get('label'),'verified_works':works.get(key,[])})
assert len({x['profile_key'] for x in items})==len(items)
for item in items:
  seen=set()
  for work in item['verified_works']:
    assert work['source'] in item['sources'] and work['title'].strip()
    assert work['title'].casefold() not in seen
    seen.add(work['title'].casefold())
    if len(work['date'])==10:dt.date.fromisoformat(work['date'])
    else:assert len(work['date'])==4 and work['date'].isdigit()
  if item['roster_source']:assert item['roster_source'] in item['sources']

duplicates=[]
for primary,others,source in duplicate_keys:
 instances=[d['bk'][key] for key in [primary,*others]]
 content=[{k:v for k,v in row.items() if k!='keys'} for row in instances]
 assert all(x==content[0] for x in content[1:]), 'Do not auto-collapse nonidentical records'
 duplicates.append({'keep':primary,'aliases':others,'source':source})

report={'schema':'k-pulse-artist-integrity-audit.v1','base_ref':a.base_ref,'source_shards':len(d),'table_records':{'artist_profiles':len(profile),'encyclopedia_profiles':len(d['bk']),'group_profiles_marked_kpop':len(group),'member_encyclopedia':len(d['membk']),'song_records':len(song['s']),'bio_records':len(d['bio'])},'missing_fields_group_profiles':missing(group,f),'duplicate_json_keys':dupes,'duplicate_member_ids':{k:v for k,v in member_ids.items() if len(v)>1},'same_table_alias_candidates':collisions,'cross_table_exact_date_candidates':date_conflicts,'invalid_song_positions':rejected,'confirmed_duplicate_profile_rows':sum(len(z['aliases']) for z in duplicates),'covered_facts':len(items),'verified_catalog_works':sum(len(x['verified_works']) for x in items),'new_profile_rows':sum(not i['existing']['prof'] for i in items),'notes':['Checks cover all public shards. Findings are candidates, not automatic merges or case-by-case re-verification.','Only sourced records in the accompanying overlay are changed in the official report library.','Unconfirmed fields and same-name people remain separate.']}
dump('verified-artist-upgrades.json',{'schema':'k-pulse-verified-artist-upgrades.v1','base_ref':report['base_ref'],'records':items,'duplicate_profiles':duplicates})
dump('artist-integrity-audit.json', report)
print({k:v for k,v in report.items() if k not in {'same_table_alias_candidates','cross_table_exact_date_candidates','notes','invalid_song_positions'}})
print('review queues:',len(collisions),len(date_conflicts),len(rejected))
