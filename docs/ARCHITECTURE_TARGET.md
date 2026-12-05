# 量化研究与数据分析系统架构

状态：第一阶段架构基线；以 main 当前代码为基准，分阶段迁移，不整体覆盖任何历史分支。

## 1. 项目边界

- `main` 是唯一正式代码、正式配置和正式工作流来源。
- `data` 是权威数据资产分支，历史原件永久保留；程序与研究任务默认只读。
- 腾讯云自托管 Runner 是正式运行环境。代码、数据、运行结果分开存储。
- 云端数据根目录由 `ASHARE_DATA_ROOT` 指定；当前正式路径为 `/var/lib/ashare-cloud-assets/current/branch-assets/current/data/data`。
- 运行结果按 `runtime/results/<task>/<run_id>` 隔离；研究实验按 `runtime/research/<experiment_id>` 隔离；诊断按 `runtime/diagnostics/<run_id>` 隔离。
- 本次重构不恢复暂停中的业务工作流，不触发采集、扫描、回测、优化或正式邮件。

## 2. 目标代码结构

```text
ashare/
  providers/       # BaoStock、Tencent、AKShare/THS、Eastmoney 等数据源适配
  collectors/      # 日线、5分钟、竞价、行业/概念数据采集
  universe/        # 四板块当前股票池、交易日历、股票代码分类
  schemas/         # 统一数据契约、字段和单位定义
  validation/      # 完整性、重复、异常、上市状态和覆盖率门禁
  storage/         # 云端路径、数据版本、manifest、结果隔离
  features/        # MA、量价、板块强弱、市场阶段等特征
  strategies/      # A/B尾盘、收盘涨停交集、次日竞价策略
  backtest/        # T+1、涨跌停可成交性、费用、滑点和组合回测
  optimization/   # 候选参数搜索，不直接发布正式参数
  reporting/       # CSV、图表、报告内容生成
  notifications/   # 正式邮件发送，与报告生成分离
  orchestration/  # 只编排模块顺序，不实现业务逻辑

configs/
  data_sources/
  datasets/
  strategies/
  backtest/
  runtime/

scripts/
  maintenance/     # 手动数据修复、初始化和运维入口
  diagnostics/    # 数据源探测、诊断和一次性检查
  research/       # 手动研究工具入口

tests/
  unit/
  integration/
  regression/
  fixtures/

.github/workflows/ # 只保留薄编排入口和可复用工作流
docs/
old/               # 已归档旧版程序和工作流，保留历史证据
```

## 3. 数据与研究流水线

数据源适配 → 原始采集 → 标准化 → 数据质量门禁 → 数据集版本/manifest → 特征计算 → 策略硬条件 → 评分排序 → 独立回测 → 参数优化 → 样本外验证 → 发布门禁 → 报告/通知。

每层只做自己的职责。工作流只负责依赖顺序；不得在 YAML 中复制业务逻辑，也不得让策略脚本自行采集、发邮件或修改正式参数。

## 4. 关键业务契约

- 四板块统一使用 `main_sh`、`main_sz`、`chinext`、`star`；板块差异通过参数/配置表达，不复制四套采集引擎。
- 当前股票池快照与历史点时股票池是不同概念。最新 `universe.csv` 不得被回测当成所有历史日期的股票池。
- 日线、5分钟、竞价、行业/概念数据使用独立 schema；时间戳、成交量单位、来源、采集时间和缺失状态必须明确。
- 上市前 `-1` 占位必须标记为 PRE_LISTING，不能参与价格指标、特征和回测。
- 数据完整性门槛维持已确认的 100%；不以策略未通过掩盖数据缺失。
- A/B策略硬条件和已确认阈值不因重构改变；评分只负责通过硬条件后的排序。
- 14:40目标K线仍为14:35–14:40；15:30收盘策略和09:25竞价策略保持独立入口。
- 优化器只生成带版本的候选参数；候选必须由独立回测在固定数据版本上验证，经过样本外门禁和批准后才能发布。

## 5. 分支治理

- `main`：唯一正式主干；只接收完成测试、数据契约检查和回归验收的代码。
- `data`：永久权威数据资产，不参与代码重构和常规代码合并。
- `strategy-dev`：策略研究、回测和优化实验；不直接成为生产运行来源。
- `feature/*`、`fix/*`：短期开发分支，完成后通过 PR 合并 main。
- `refactor/quant-research-architecture`：本次短期整合分支；验收后合并 main 并归档，不作为第二套长期系统。
- 既有 `test/*`、`run/*`、`task/*`、`analysis`、`report`、`develop`、`ops/*` 等分支先保留为历史证据；不批量删除、不强制重置。

## 6. 迁移原则

1. 以最新 main 为基线，不用旧分支整体覆盖 main。
2. 从 `refactor/cloud-first-storage` 选择性迁入云端路径、版本检查、云端 Runner 和存储隔离能力。
3. 从 `integrate/four-board-universe-to-main` / `task/four-board-universe-refresh` 迁入已验证的四板块股票池功能；一次性初始化与每日10:00刷新分开管理。
4. 从 `task/afternoon-1440-strategy` 只迁移经核对的策略代码、配置和测试；该分支含大量历史 CSV，不整体合并。
5. 先迁移共享基础设施和数据契约，再迁移采集、校验、特征、策略、回测、优化、报告和工作流。
6. 每迁移一层，保留旧入口兼容壳，执行单元测试、固定样本回放和新旧结果对照；完成调用迁移后才讨论归档旧入口。
7. 所有历史数据、CSV、报告、manifest、提交历史和旧版 Runner 程序永久保留；不清理 GitHub 原件和云端正式数据。

## 7. 当前实施顺序

- 阶段A：建立包结构与统一存储/股票池入口（本分支首批变更）。
- 阶段B：抽离数据源 provider、collector、schema、validator。
- 阶段C：拆分14:40、15:30、09:25策略与报告/通知。
- 阶段D：统一回测成交模型，隔离优化实验和候选参数发布。
- 阶段E：收敛 GitHub Actions 为薄入口与可复用编排，保留现有暂停状态。
- 阶段F：静态检查、单测、集成测试、固定数据回放和发布门禁；全部通过后再合并 main。

本文件是目标架构和迁移边界，不代表所有模块已经迁移或验收完成。
