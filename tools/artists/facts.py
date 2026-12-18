# Facts from label/artist announcements or label-supplied release metadata.
# For most archived acts, a precise release date is not the same as an official debut day.
apple='https://music.apple.com/us/'
yg='https://www.ygfamily.com/'
jyp='https://kickflip.jype.com/'
star='https://www.starship-ent.com/'
rows=[
('hot','H.O.T.',['에이치오티'],'男團','SM Entertainment','1996','year','We Hate All Kinds of Violence',[apple+'album/we-hate-all-kinds-of-violence-the-1st-album/1060455860'],'團體早期發行可追溯至 1996；未用專輯上架日代替正式出道日。'),
('ses','S.E.S.',['에스이에스'],'女團','SM Entertainment','1997','year',"I'm Your Girl",[apple+'song/1060481744','https://www.youtube.com/watch?v=fBge8oUfFwU'],'原版發行在 1997；重製 MV 的上傳日期不是出道日。'),
('sechskies','SECHSKIES',['젝스키스','Sechs Kies'],'男團','','1997-04-15','day','School Byeolgok',['https://ygfamily.com/ko/artists/sechskies/profile','https://ygfamily.com/ko/artists/sechskies/discography/153'],'出道日依 YG 官方團體頁；不把後期經紀公司寫成出道公司。'),
('finkl','Fin.K.L',['핑클','Fin K L'],'女團','DSP Media','1998','year','Fine Killing Liberty : Blue Rain',[apple+'album/fine-killing-liberty-blue-rain/1456211552'],'唱片目錄日期與出道舞台是不同欄位，暫只標年份。'),
('shinhwa','SHINHWA',['신화','神話'],'男團','SM Entertainment（出道時）','1998','year','Resolver',[apple+'album/%ED%95%B4%EA%B2%B0%EC%82%AC-the-1st-album/1060504276'],'僅記唱片可核對的早期活動年份，不推定現任公司。'),
('god','g.o.d',['지오디'],'男團','','1999','year','Chapter 1',[apple+'album/chapter-1/1671479286'],'唱片目錄支持 1999 年；未將平台日期當作首次演出。'),
('babyvox','Baby V.O.X',['베이비복스','Baby Vox'],'女團','','1997','year','Equalizeher',[apple+'album/equalizeher/1811924661',apple+'album/equalize-her/1681505660'],'兩份授權發行目錄支持 1997 年，但月份日期不一致。'),
('boa','BoA',['보아','寶兒'],'個人歌手','SM Entertainment','2000-08-25','release','ID;Peace B',[apple+'album/id-peace-b-the-1st-album/1061840907'],'韓國首張專輯發行日；個人藝人不列團體代際。'),
('wonder girls','Wonder Girls',['원더걸스'],'女團','JYP Entertainment','2007','year','The Wonder Begins',[apple+'album/the-wonder-begins-ep/1698682216'],'發行目錄支持 2007 年；首次舞台日期不直接由音源目錄推定。'),
('kickflip','KickFlip',['킥플립'],'男團','JYP Entertainment','2025-01-20','day','Flip it, Kick it!',[jyp+'discography/816e3l0w',jyp+'profile'],'首張迷你專輯日期及官方名單已核對。'),
('nexz','NEXZ',['넥스지'],'男團','JYP Entertainment','2024-05-20','day','Ride the Vibe',['https://nexz.jype.com/discography/i4k507u4'],'JYP 與 Sony Music 合作選秀出身，官方為全球出道；資料收錄，代際邊界待核。'),
('kiiikiii','KiiiKiii',['키키','KiiKii'],'女團','Starship Entertainment','2025-03-24','day','UNCUT GEM',[star+'musician/kiiikiii',star+'board/mv/632',star+'board/notice/802'],'2 月 16 日是 I DO ME 宣傳 MV；3 月 24 日才是出道專輯發行。'),
('babymonster','BABYMONSTER',['베이비몬스터'],'女團','YG Entertainment','2023-11-27','day','BATTER UP',[yg+'en/artists/babymonster/discography/1578',yg+'en/news/report/5875'],'YG 曲庫稱 BATTER UP 為出道單曲；2024-04-01 是七人完整陣容出道，兩日期分列。'),
('cortis','CORTIS',['코르티스'],'男團','BIGHIT MUSIC','2025-08-18','day','What You Want',['https://weverse.io/cortis/notice/29183','https://hybecorp.com/en/company/artist/'],'8 月 18 日是首支單曲；9 月 8 日是出道 EP 發行。'),
('allday project','ALLDAY PROJECT',['올데이프로젝트','ALLDAYPROJECT'],'混聲團體','THEBLACKLABEL','2025-06-23','release','FAMOUS',[apple+'album/famous-single/1819675760'],'以唱片公司供應的單曲發行日為查核依據，不把原庫 6 月 16 日當作正式發行日。'),
('rescene','RESCENE',['리센느'],'女團','THE MUZE Entertainment','2024-03-26','release','Re:Scene',[apple+'album/re-scene-single/1737172693','https://www.youtube.com/watch?v=zpSejlkSXLA'],'核對正式單曲專輯，不混入先行發行日期。'),
('nmixx','NMIXX',['엔믹스'],'女團','JYP Entertainment','2022-02-22','day','AD MARE',['https://nmixx.jype.com/discography/514qe3en','https://nmixx.jype.com/profile'],'維持原出道日，補公司原始作品及現行官方資料來源。'),
('illit','ILLIT',['아일릿'],'女團','BELIFT LAB','2024-03-25','day','SUPER REAL ME',['https://beliftlab.com/artist/profile/ILLIT?lang=en','https://beliftlab.com/artist/discography/ILLIT/8'],'BELIFT 官方出道日和作品一致。'),
]
rosters={
'kickflip':['Kyehoon','Amaru','Donghwa','Juwang','Minje','Keiju','Donghyeon'],
'nexz':['Tomoya','Yu','Haru','So Geon','Seita','Hyui','Yuki'],
}
rows += [
('enhypen','ENHYPEN',['엔하이픈'],'男團','BELIFT LAB','2020-11-30','day','BORDER : DAY ONE',['https://beliftlab.com/artist/profile/ENHYPEN?lang=en','https://beliftlab.com/artist/discography/ENHYPEN/1?lang=en'],'以官方藝人頁明列的出道日取代舊百科 2020-09-18。'),
('먼데이 키즈','Monday Kiz',['먼데이 키즈'],'抒情演唱組合','','2005-11-03','release','First One… Bye Bye Bye',['https://www.melon.com/artist/album.htm?artistId=175155','https://music.apple.com/us/album/mondaykiz-first-one-bye-bye-bye/1804630061'],'填早期原團體發行日期，不把其後以同名活動的個人另算團體代際。'),
('아샤트리','Ashatree',['아샤트리','ASHA TREE'],'抒情女聲二人組','','2022','year','그대 에너지',['https://music.bugs.co.kr/album/20467457','https://music.apple.com/us/artist/ashatree/1561526788'],'發行介紹稱其為首支出道曲，早期客席演唱不等於出道；不強行套偶像團體代際。'),
]
# These are identical public biography records apart from the alias lists.
duplicate_keys=[
('Sung Si Kyung',['성시경'],'https://ssk-purpleocean.kr/profiles/'),
('HWASA',['화사 (HWASA)','화사(HWASA)'],'https://music.bugs.co.kr/artist/80177861'),
('Jung Seung Hwan',['정승환'],'https://www.antenna.co.kr/JungSeungHwan'),
]
from pathlib import Path
import json
catalog = json.loads(Path(__file__).with_name('catalog_expansion.json').read_text('utf-8'))
works = {}
catalog_rosters = {}
for r in catalog:
    sources = [w['source'] for w in r['works']] + r['additional']
    if r.get('roster'):
        catalog_rosters[r['id']] = r['roster']
        sources.append(r['roster']['source'])
    precision = r['precision']
    note = ('可核对的早期发行，发行日期与首次出道舞台不是同一口径。' if precision == 'release' else
            '仅记录来源能确认的年份，不推定具体月日。' if precision == 'year' else
            '出道由官方艺人介绍或出道发行资料确认。')
    note = r.get('note') or note
    if r['id'] in ('jinusean','1tym'): note += '收录韩国嘻哈活动资料；暂不强行套偶像团体代际。'
    if r['id'] == '82major': note += '先行曲和单曲专辑分别列示。'
    rows.append((r['id'],r['name'],r['aliases'],r['kind'],r['co'],r['date'],precision,r['works'][0]['title'],list(dict.fromkeys(sources)),note))
    works[r['id']] = r['works']
