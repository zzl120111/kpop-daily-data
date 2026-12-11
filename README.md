# K-PULSE 原始数据仓库

本仓库只存放**原始榜单快照**，与看板日报分离，避免占用日报仓库容量。

## 目录

```
data/YYYY-MM-DD/   每日八榜原始 JSON（melon/genie/bugs/flo/vibe/spotify_kr/apple_kr/circle_kr …）+ status.json
data/_cold/*.json.gz  超限回收后的冷存（解压后与日期目录同构）
data/_usage.json   调用台账（hits / last），供按「最久未调用」淘汰使用
index.json         清单：可用日期、每日文件列表、raw / CDN 基址
```

## 调用方式

```bash
# 单日整目录
curl -L "https://raw.githubusercontent.com/zzl120111/kpop-daily-data/main/data/2026-12-10/melon.json"

# CDN（带缓存，速度快，适合页面直连）
https://cdn.jsdelivr.net/gh/zzl120111/kpop-daily-data@main/data/2026-12-10/melon.json

# 清单
curl -L "https://raw.githubusercontent.com/zzl120111/kpop-daily-data/main/index.json"
```

本地代码侧：

```bash
python3 dbremote.py 2026-12-09          # 缺哪天补哪天，落地到 kp/data/<date>/
python3 dbremote.py --list              # 看远端有哪些天
python3 dbremote.py --missing           # 只补本地缺失的日期
```

## 保留策略

- 数据**不随日报删除**，可被任意多天的日报反复调用；
- 仅当总量超过 300 MB 时按「最久未被调用」淘汰，且永远保留最近 14 天；
- 淘汰前先压成 `_cold/YYYY-MM-DD.json.gz`（约 1/8 体积），压缩件仍可调用。