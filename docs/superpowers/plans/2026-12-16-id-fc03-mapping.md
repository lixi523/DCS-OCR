# 按 ID 固定 FC03 映射实施计划

> **For agentic workers:** 使用 executing-plans 在当前会话执行，按 TDD 顺序验证。

**Goal:** 新点 ID1/ID2 默认 40021/40023，已有配置一次性迁移 FC03；帮助提供 40001–40020 点表。

**Architecture:** config.py 增加 ID 地址计算与一次性迁移；load_config 在校验迁移结果后先保留原始备份再原子保存。用 modbus.address_mapping_version=1 标识完成，后续手动编辑不被重新覆盖。ui.py 采用固定 ID 计算，冲突报错而非寻找空闲槽。快照全局表不变。

**Tech Stack:** Python、Tkinter、pytest、PyInstaller。

## 已确认规格

所有既有点值与状态统一 FC03，地址为 20+2*(ID-1)、+1000/+2000/+3000。数值保持类型/倍率/字序，旧离散 DI 转 float32、scale=1。无点配置也记录迁移标记；迁移校验失败不写文件。备份 `config.json.pre-id-fc03.bak` 永久保留，不受后续保存的普通 `.bak` 轮换影响。ID 非正、越界、值/状态交叠均拒绝。新点固定槽冲突时提示，原点不改。

## Task 1：配置与分配
- [x] tests/test_id_mapping.py：覆盖空配置、稀疏 ID、FC04/旧 DI 迁移、原始字节备份、二次加载幂等、手改地址不回迁、错误不落盘、冲突不追加点；先运行确认失败。
- [x] config.py 新增 point_address_for_id、迁移标记和 load_config 迁移，ui.py 改固定分配及冲突提示；更新旧空闲槽测试。
- [x] 定向测试通过。

## Task 2：帮助与协议验证
- [x] HELP_TEXT 写入 ID1/ID2、全局 20 地址和状态位说明；修正开发文档错误表，README 更新迁移说明。
- [x] 测试帮助各行与 FC03 快照相符，迁移点通过 FC03 读出原数值和 DI；完整测试、编译、pip check。

## Task 3：交付
- [x] 无运行发布进程时备份/迁移当前发布配置并重建；不主动终止用户进程。
- [x] 核验 EXE 新代码与帮助，配置迁移备份、日志、模型哈希。
- [x] handoff 记录证据及未完成现场验收。

Ruling: 工作区无 Git，沿用已确认原工作区，不做提交或 worktree。用户本轮授权迁移覆盖此前“不迁移”约定。规格和计划合并记录在本文件，避免再次要求确认同一设计。


## 执行记录
Task 1/2: complete — 新增13个用例先红测，再实现；补充协议全局20字、原子替换失败不破坏原文件、隐式数值编码保留检查。全量98 passed in 2.29s，编译与pip check通过。
Final review: 自查确认迁移标记仅在校验通过后保存，备份用原始字节并flush/fsync；状态和值重叠（例如ID501与ID1）拒绝而非局部写入。数值隐式编码显式固定scaled_int32，避免转换语义变化。独立审查显式路由magpie/group/gpt-6不在注册表，未创建子代理；历史group/gpt别名存在route mismatch，因此不机械重试，不能声称独立审查通过。
发布任务 b10ed6c2b 已启动，包含用户数据备份及构建后迁移；等待完成通知后核验。


Task 3: complete — b10ed6c2b exit 0。EXE 45,393,121 bytes；.tmp/verify_frozen_id_mapping.py 通过固定 ID 地址、执行冻结配置迁移与持久备份及幂等、全局帮助点表。当前发布0点，仅增加迁移标记，其他字段与构建前相同；pre-id-fc03.bak 与原始字节一致；旧普通bak另在用户数据备份中；1日志、5模型和3份发布文档哈希核对通过。
用户数据备份：.tmp/id-fc03-release-backup-20261216-213423/；原发布目录备份：.tmp/previous-release-20261216-213841/。
边界：未运行真实DCS采集和现场Modbus客户端验收；独立审查未启动，不能当作审查通过。
