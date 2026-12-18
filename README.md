# K-PULSE 独立数据仓库

本仓库与 K-PULSE 主程序仓库分离，保存加密后的每日榜单快照、艺人百科主数据库和上报记录。主程序通过 HTTPS 读取清单，再按需下载并在浏览器端解密。

## 目录结构

```
data/YYYY-MM-DD.enc       每日榜单快照（KPD1/KPD2）
index.json                每日榜单快照清单
db/artists-*.enc          艺人百科主数据库（AES-256-GCM + gzip）
db/index.json             艺人数据库版本、数据表数量、代际规则和质量审计摘要
db/reports-*.enc          加密上报回信台账
reports/index.json        上报状态索引
tools/audit_artists.py    解密只读审计：字段覆盖、别名碰撞、缺失出道日期
tools/repair_artists.py   艺人库修复：代际重算、非破坏式实体索引、质量摘要
db/SCHEMA-v2.md           规范化实体结构、去重与主程序连接契约
.github/workflows/        审计与加密资料库修复工作流
```

## 艺人数据库加载协议

主程序读取 `db/index.json` 的 `latest` 字段，下载对应的 `db/artists-*.enc`，使用文件名（去掉 `.enc`）作为 AES-GCM 附加认证数据（AAD），解密并 gzip 解压为 JSON。

数据包结构：

```
magic KPD1/KPD2 (4B) | header (16B) | nonce (12B) | ciphertext + GCM tag
```

KDF：PBKDF2-SHA256，200000 次迭代，AES-256-GCM。浏览器端解密实现位于 K-PULSE 主程序。历史数据包保留用于回滚；`db/index.json` 的 `latest` 始终指向当前版本。

## 固定代际规则

艺人库的代际字段只按**团体正式出道日期**计算：

- 五代：2018-01-01 至 2022-12-31。
- 六代：2023-01-01 起。
- 2018 年以前：标记为「五代以前」，不纳入五代/六代榜单。
- 缺少可核实正式出道日期：标记「待核实」，不猜测。
- 不按歌曲发行日期、成员个人出道日期或媒体常用代际标签判定。
- 多团体厂牌/项目容器不是单一团体，不分配团体代际；跨国团、企划团按实际团体身份及正式出道日期处理。

规则保存在 `db/index.json` 的 `generation_policy`，主程序加载艺人包时同时传入 manifest，避免前端与数据端各用一套规则。

## 去重与质量规则

- 以标准化实体名和明确共享别名识别重复候选。
- 不再仅凭别名相同自动合并原始记录；别名只用于生成重复候选。
- 只有跨表严格一对一的精确别名映射才建立稳定实体 ID 关联；歧义记录保持独立。
- 冲突字段记录在 `db/index.json` 的 `data_quality.merge_field_conflicts`，不静默覆盖。
- 缺失出道日期、别名碰撞和字段覆盖问题进入质量摘要；不伪造数据。
- 每次修复生成新加密包并更新 `latest`，旧包不删除。
- 新增 `entity_registry` 作为非破坏式跨表身份索引；旧表保持兼容。

## 每日榜单数据

```
data/YYYY-MM-DD.enc
index.json
``

页面端调用：

```js
const manifest = await KPData.manifest();
const snapshot = await KPData.load("2026-12-18");
```

## 说明

加密用于避免仓库直接暴露明文 JSON 与搜索引擎索引，不等同于对拥有页面和客户端代码访问权者的密码学保密。