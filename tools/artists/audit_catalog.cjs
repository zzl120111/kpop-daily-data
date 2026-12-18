#!/usr/bin/env node
/* Read-only census of the effective public catalog; queues gaps without inventing facts. */
const fs=require("node:fs"),path=require("node:path"),crypto=require("node:crypto");
const [dataRoot,loaderPath,out]=process.argv.slice(2);
if(!out)throw Error("Usage: node audit_catalog.cjs <data-checkout> <board-artist-public-js> <out.json>");
const sha=x=>crypto.createHash("sha256").update(x).digest("hex");
const manifestPath="public/artist-library.json", hashes={};
const read=f=>{const b=fs.readFileSync(path.join(dataRoot,f)); hashes[f]=sha(b);return JSON.parse(b);};
const m=read(manifestPath);
const overlay=read("public/artist-library/verified-artist-upgrades.json");
const people=read("public/artist-library/member-profiles.json");
const memberFix=read("baike/member_fix.json");
const db={};
for(const [name,file] of Object.entries(m.shards))db[name]=read(file);
const {apply,memberNames,REF}=require(path.resolve(loaderPath));
const result=apply(db,overlay); const fixed=memberNames(result.db,memberFix);
const D=result.db;
const exact=s=>typeof s==="string"?s.normalize("NFKC").trim().toLocaleLowerCase("en").replace(/\s+/g," "):"";
const compact=s=>exact(s).replace(/[^\p{L}\p{N}]+/gu,"");
const vals=(...x)=>[...new Set(x.flat(Infinity).filter(a=>typeof a==="string"&&a.trim()))];
const keyed=(xs,key)=>xs.reduce((map,v)=>(map.set(key(v),[...(map.get(key(v))||[]),v]),map),new Map());
const official=new Map(overlay.records.map(x=>[x.profile_key,x]));
const matchedBk=new Set(),matchedBio=new Set();
const bk=Object.entries(D.bk).map(([id,d])=>({id,d,names:vals(id,d.en,d.zh,d.keys)}));
const bio=D.bio.map((d,index)=>({id:index,d,names:vals(d.keys)}));
const index=x=>{const z=new Map(); for(const row of x)for(const name of row.names){const k=exact(name);if(!k)continue;(z.get(k)||z.set(k,new Set()).get(k)).add(row);}return z};
const bkIndex=index(bk),bioIndex=index(bio);
function strictMatches(map,names) {
 const hits=new Set();
 for(const n of names)for(const d of map.get(exact(n))||[])hits.add(d);
 return [...hits];
}
const present=(...x)=>x.some(a=>Array.isArray(a)?a.length>0:typeof a==="string"?a.trim()!=="":a!=null);
const groupScope=(d,b)=>d.gen_scope||b?.gen_scope||"unclassified";
const count=arr=>arr.reduce((acc,s)=>(acc[s]=(acc[s]||0)+1,acc),{});
const recordSources=o=>vals(o?.sources);
const all=[];
for(const [id,p] of Object.entries(D.prof)){
 const o=official.get(id);
 const names=vals(id,o?.display_name,o?.aliases);
 const bh=o? bk.filter(b=>b.id===o.bk_key):strictMatches(bkIndex,names);
 const suggest=bh.length===1?bh[0]:null;
 if(suggest)matchedBk.add(suggest.id);
 const bi=strictMatches(bioIndex,vals(names,suggest?.names));
 if(bi.length===1)matchedBio.add(bi[0].id);
 const b=suggest?.d;
 const scope=groupScope(p,b), gid=exact(id);
 const roster=people.records.filter(x=>exact(x.group_id)===gid);
 const gap=[];
 if(!present(p.co,b?.co))gap.push("company_missing");
 if(!present(p.deb,b?.deb))gap.push("debut_missing");
 if(!present(p.style,b?.style))gap.push("style_missing");
 if(!bi.length)gap.push("bio_link_not_found");
 if(!bh.length)gap.push("encyclopedia_link_not_found");
 if(bh.length>1||bi.length>1)gap.push("cross_table_link_ambiguous");
 if(["kpop_group","project_parent","unverified"].includes(scope)&&!present(p.mem,b?.members)&&!roster.length)gap.push("roster_missing");
 if(scope==="kpop_group"&&!present(p.gen,p.generation_label,b?.gen))gap.push("generation_missing");
 if(!recordSources(o).length)gap.push("no_curated_fact_source");
 if(p.deb&&b?.deb&&/^\d{4}-\d{2}-\d{2}$/.test(p.deb)&&/^\d{4}-\d{2}-\d{2}$/.test(b.deb)&&p.deb!==b.deb)gap.push("debut_date_conflict");
 all.push({kind:"profile",key:id,label:o?.display_name||b?.en||id,scope,type:p.type||b?.type||null,
  source_basis:o?"curated_overlay":"existing_catalog_not_independently_rechecked",sources:recordSources(o),roster_links:roster.length,
  encyclopedia:bh.map(x=>x.id),bio:bi.map(x=>x.id),gaps:gap});
}
for(const r of bk)if(!matchedBk.has(r.id))all.push({kind:"encyclopedia_unlinked_cue",key:r.id,label:r.d.en||r.id,scope:groupScope(r.d),type:r.d.type||null,gaps:["no_unique_profile_link"]});
for(const r of bio)if(!matchedBio.has(r.id))all.push({kind:"bio_unlinked_cue",key:r.id,scope:"unclassified",gaps:["no_unique_profile_link"]});
const collisions=[...keyed(all.filter(r=>r.kind==="profile"&&compact(r.label)),r=>compact(r.label))].filter(([,r])=>r.length>1)
 .map(([token,rs])=>({token,profiles:rs.map(r=>r.key),status:"review_candidates_do_not_merge"}));
const dupIds=[...keyed(people.records,r=>r.id)].filter(([,r])=>r.length>1).map(([k])=>k);
const profileKeys=new Set(all.filter(r=>r.kind==="profile").map(r=>exact(r.key)));
const memberRows=people.records.map(p=>({id:p.id,group_id:p.group_id,public_name:p.stage,has_source:!!p.source,has_birthday:!!p.birthday,
  group_key_exact_in_profiles:profileKeys.has(exact(p.group_id))}));
const profiles=all.filter(r=>r.kind==="profile");
const coverageByTable={
 encyclopedia:bk.map(r=>({key:r.id,label:r.d.en||r.id,profile_matches:profiles.filter(p=>p.encyclopedia.includes(r.id)).map(p=>p.key)})),
 bios:bio.map(r=>({row:r.id,profile_matches:profiles.filter(p=>p.bio.includes(r.id)).map(p=>p.key)})),
 legacy_member_cards:Object.entries(D.membk).map(([id,p],row)=>({row,key_hash:sha(id),group:p.g||null,stage_name_reviewed:p.name_verified===true})),
};
const report={schema:"k-pulse-public-catalog-traversal.v1",loader_commit:REF,
 method:"Every effective profile, encyclopedia record, bio, and published member record was traversed using the production merge. Existing catalog assertions were not independently reverified; missing links and normalized collisions are queues, not conclusive duplicates.",
 counts:{base_profiles:m.tables.prof,base_encyclopedia:m.tables.bk,base_bios:m.tables.bio,effective_profiles:Object.keys(D.prof).length,
 effective_encyclopedia:bk.length,effective_bios:bio.length,published_member_records:people.records.length,member_groups:new Set(people.records.map(p=>p.group_id)).size,member_source_count:memberRows.filter(p=>p.has_source).length,
 member_corrections:fixed.names,curated_overlays:result.upgraded,identical_encyclopedia_alias_rows_removed:result.dedup,
 collision_buckets:collisions.length,unlinked_bios:bio.length-matchedBio.size,unlinked_encyclopedia:bk.length-matchedBk.size},
 profile_scope:count(all.filter(r=>r.kind==="profile").map(r=>r.scope)),profile_gaps:count(all.filter(r=>r.kind==="profile").flatMap(r=>r.gaps)),
 provenance:{data_file_sha256:hashes,board_loader_sha256:sha(fs.readFileSync(loaderPath))},coverage:all,member_coverage:memberRows,
 tables:coverageByTable,duplicate_member_ids:dupIds,duplicate_candidates:collisions};
fs.writeFileSync(out,JSON.stringify(report,null,2)+"\n");
console.log(JSON.stringify({counts:report.counts,scope:report.profile_scope,gaps:report.profile_gaps,dupIds},null,2));
