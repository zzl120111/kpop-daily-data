import json,re
from pathlib import Path
M=json.load(open('input/membk.json'))
groups={
'nmixx':('https://nmixx.jype.com/profile',[
 ('LILY','릴리','Lily','朴珍'),('HAEWON','해원','吴海嫄','吳海嫄','Haewon'),('SULLYOON','설윤','薛仑娥','薛侖娥','薛允雅','雪允','Seol Yoona'),('BAE','배이','裴真率','Bae'),('JIWOO','지우','金智友','Jiwoo'),('KYUJIN','규진','张圭珍','張圭珍','Kyujin')]),
'ive':('https://www.starship-ent.com/musician/ive?tab=1',[
 ('ANYUJIN','안유진','安宥真','安俞真','Yujin','An Yujin'),('GAEUL','가을','金秋天','Gaeul'),('REI','레이','直井怜','Rei'),('JANGWONYOUNG','장원영','张元英','张员瑛','張員瑛','Wonyoung','Jang Wonyoung'),('LIZ','리즈','金志垣','Liz'),('LEESEO','이서','李贤瑞','李賢瑞','Leeseo')]),
'illit':('https://beliftlab.com/artist/profile/ILLIT?lang=en',[
 ('YUNAH','윤아','卢玧我','盧玧我','Yunah'),('MINJU','민주','朴慜柱','Minju'),('MOKA','모카','境萌花','Moka'),('WONHEE','원희','李沅禧','Wonhee'),('IROHA','이로하','外园彩羽','外園彩羽','Iroha')]),
'cortis':('https://ibighit.com/en/cortis/profile/',[
 ('MARTIN','','Martin','马丁'),('JAMES','','James','赵雨凡','赵宇凡'),('JUHOON','','Juhoon','金主训'),('SEONGHYEON','','Seonghyeon','严成玹'),('KEONHO','','Keonho','安乾镐')]),
'kiiikiii':('https://www.starship-ent.com/musician/kiiikiii?page=1&tab=1',[
 ('JIYU','지유','Jiyu','徐知裕'),('LEESOL','이솔','Leesol','李修旻'),('SUI','수이','Sui','李守彬'),('HAUM','하음','Haum','郭河音'),('KYA','키야','Kya','朴祉禹')]),
'rescene':('https://world.kbs.co.kr/service/contents_view.htm?board_seq=449638&lang=e',[
 ('Woni','원이','Woni','郑沅伊'),('Liv','리브','Liv','陈京恩'),('Minami','미나미','Minami','伊藤南美'),('May','메이','May','李睿彬'),('Zena','제나','Zena','金柯咏')]),
'ban':('https://m.ygfamily.com/en/artists/babymonster/profile', [
 ('RUKA','','Ruka'),('PHARITA','','Pharita'),('ASA','','Asa'),('AHYEON','','Ahyeon'),('RAMI','','Rami'),('RORA','','Rora'),('CHIQUITA','','Chiquita')]),
'enhypen':('https://beliftlab.com/artist/profile/ENHYPEN?lang=en',[
 ('JUNGWON','정원','梁祯元','Jungwon'),('JAY','제이','朴综星','Jay'),('JAKE','제이크','Jake'),('SUNGHOON','성훈','朴成训','Sunghoon'),('SUNOO','선우','金善禹','Sunoo'),('NI-KI','니키','Ni-ki','Niki')]),
}
groups['babymonster']=groups.pop('ban')
norm=lambda s:''.join(c for c in s.casefold() if c.isalnum())
fix={}; rosters={}
for g,(src,rows) in groups.items():
 rosters[g]={'names':[r[0] for r in rows],'source':src}
 for stage,native,*aliases in rows:
  match={norm(n) for n in [stage,native,*aliases]}-{''}
  ids=[k for k,r in M.items() if r.get('g')==g and norm(k.rsplit('@',1)[0]) in match]
  assert len(ids)<=1,(g,stage,ids)
  key=ids[0] if ids else stage+'@'+g
  fix[key]={'group':g,'stage_name':stage,'native_stage_name':native or None,'legacy_lookup_aliases':aliases,'source':src}
assert len(fix)==45,len(fix)
def mixed(x):return bool(re.search(r'[A-Za-z]',str(x or '')) and re.search(r'[\u3400-\u9fff\uac00-\ud7a3\u3040-\u30ff]',str(x or '')))
report={'schema':'k-pulse-member-name-audit.v1','member_entries_scanned':len(M),'entries_without_stable_internal_id':sum(not x.get('id') for x in M.values()),'entries_without_display_name':sum(not x.get('disp') for x in M.values()),'entries_mixing_scripts_in_legacy_foreign_name':sum(mixed(x.get('info',{}).get('外文名')) for x in M.values()),'corrected_member_names':len(fix),'groups':len(rosters),'note':'结构异常不是身份错误。已核对人员只按团体和明确别名匹配；没有官方中文名的，不把旧译名当成正式写法。'}
out={'schema':'k-pulse-member-fix.v1','status':'verified-display-only','fix':fix,'drop':[],'rename':{},'group_rosters':rosters,'former':{'enhypen':[{'id':'李羲承@enhypen','stage_name':'HEESEUNG','native_stage_name':'희승','source':'https://weverse.io/enhypen/notice/34159'}]},'notes':['简体中文为界面语言。艺名采用官方拼写；原文艺名独立显示，旧中文写法只供检索。','不改历史成员 ID，不按无团体的同名合并，不改原始成员数据库。','RESCENE 原文对照：官方出道直播；成员英文拼写同时核对 KBS World。']}
out['group_rosters']['rescene']['native_source']='https://www.youtube.com/watch?v=8T0J9NrvxYs'
for f,d in [('member_fix.json',out),('member-name-audit.json',report)]:Path('out/'+f).write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n','utf-8')
print(report)
