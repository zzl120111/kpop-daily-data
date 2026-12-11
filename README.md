# K-PULSE 原始数据仓库（加密）

本仓库只存放**加密后的原始榜单快照**，与看板日报分离；仓库内不出现明文 JSON。

## 结构

```
data/YYYY-MM-DD.enc   单日数据包（AES-256-GCM）
data/_usage.json      调用台账（hits / last），供按「最久未调用」淘汰
index.json            清单：日期、字节数、算法、盐、迭代次数
```

## 包格式

```
magic "KPD1"(4B) | salt(16B) | nonce(12B) | ciphertext+tag
密钥 = PBKDF2-SHA256(passphrase, salt, 200000) -> 32B
附加认证数据（AAD）= 日期字符串，防止换日重放
明文载荷 = {"date":"…","files":{"melon.json":{…}, …}}
```

## 调用

页面端（浏览器，需 https / localhost 才有 WebCrypto）：

```js
const m = await KPData.manifest();          // 读 index.json
const obj = await KPData.load('2026-12-10'); // 拉 .enc → PBKDF2 派生 → AES-GCM 解密
obj.files['melon.json'].rows;               // 100 行
```

命令行：

```bash
python3 dbremote.py 2026-12-10     # 拉取 + 本地解密到 kp/data/
python3 dbremote.py --missing      # 只补本地缺失日期
python3 dbcrypt.py 2026-12-10 --dec --src data/2026-12-10.enc --out /tmp/x
```

## 保留策略

- 数据不随日报删除，可被任意多天日报反复调用；
- 仅当总量超过 300 MB 时按「最久未被调用」淘汰，且永远保留最近 14 天。

## 说明

仓库为公开仓库，密钥随页面下发，作用是**防止直接抓取与搜索引擎索引明文数据**，不是对拥有页面访问权者的密码学保密；若需真正保密，应改为私有仓库 + 服务端签发短期令牌。