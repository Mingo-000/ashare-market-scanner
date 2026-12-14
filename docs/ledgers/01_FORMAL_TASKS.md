# 01｜四大正式任务｜领域台账

更新日期：2026-12-12（北京时间）

## 1. 职责范围

09:26竞价分析、09:45开盘池观察、14:40尾盘扫描、15:30收盘任务的业务入口、参数、任务间依赖和正式Workflow治理。

## 2. 当前有效状态

- `main`是唯一正式代码与Workflow来源；执行前动态核验当前HEAD，不在台账固定记录旧SHA。
- 四个正式任务均保留手动触发入口；当前没有GitHub Actions schedule。外部cron、systemd timer及Runner调度状态单独核验，不由Workflow清单推断。
- 市场行业/概念行情及成分股采集默认关闭，Workflow界面隐藏；关闭时邮件不展示市场行情状态或内容。
- 市场数据源完成开发与验证后，再恢复统一“市场行情”开关；该开关同时控制采集与邮件展示。
- 个股竞价、5分钟K线和日线采集不受市场行情开关影响。
- 单只股票最多读取两次；仍无法取得有效目标数据即标记通用`FAIL`，不增加特殊失败分类。

## 3. 已完成的重要修复

- **09:26 Run #24 分析与采集结果修复（已合并）**：PR [#59](https://github.com/Mingo-000/ashare-market-scanner/pull/59) 已合并main，Merge SHA `64c1b2dbbc5d0a627665a76c315b654d0258c59f`。修复分析编排返回的 `data_quality_status` 字段及与正式 `COLLECT_MARKET=false` 配置一致的测试契约；同时使失败股票清单依据标准化最终记录状态生成，避免COMPLETE记录误入失败CSV。未改变单只股票最多两次读取规则、09:26业务硬条件、正式Workflow触发方式或市场行情开关。PR对应分支SHA未检索到关联Actions验证Run，故不将本次修复标记为自动化测试通过。

## 3. 当前重要未解决事项

- 市场行业/概念行情、成分股关系及个股实时行情数据源仍需完成低成本、稳定性和真实接口验证；完成前保持市场行情入口关闭。
- 四个任务的采集、分析、策略、邮件和归档行为以当前main实现及对应技术契约为准，不重复建立平行入口。

## 4. 技术索引

- `docs/WORKFLOW_INVENTORY.md`：四个正式Workflow入口、触发方式和市场行情开关。
- `docs/AFTERNOON_1440_PIPELINE.md`：14:40业务流程。
- `docs/AUCTION_0925_DATA_CONTRACT.md`：09:26竞价数据契约。
- `docs/AUCTION_0925_STRATEGY_CONTRACT.md`：09:26策略契约。
- `docs/analysis/INPUT_CONTRACTS.md`：分析输入、数据版本和各任务接口边界。

本台账只维护当前规则和重要未解决事项，不保存PR、Run或逐次开发测试流水。
