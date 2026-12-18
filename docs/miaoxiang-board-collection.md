# 妙想板块行情与成分股采集

## 数据边界

妙想 API 仅承担东方财富行业板块、概念板块的：
- 板块每日行情；
- 行业板块成分股关系；
- 概念板块成分股关系。

个股日线、分钟线及其他个股行情继续由项目现有数据源提供。本采集器不会调用妙想查询个股行情，也不会写入或覆盖现有腾讯/其他个股行情数据。

## 请求预算策略

- 单次请求最多规划 500 个板块；行业和概念混合去重后统一分批。
- 默认每日请求上限为 50，可通过仓库 Actions Variable `MX_DAILY_CALL_LIMIT` 调整。
- 交易日优先采集板块行情。已有板块目录时按每批最多 500 个板块查询；首次运行以一条“全部行业+概念板块行情”请求同时获取行情和板块目录，避免额外目录请求。
- 计算板块成分股批次数：若“当日板块行情请求 + 全部成分股请求”不超过额度，则同日完成；否则当日只采板块行情，成分股安排在周末。
- 周末不重复采集板块行情，只按额度推进成分股批次。周六、周日分别执行；超过两天容量时，持久化游标并在后续周末继续。
- 每个 POST 先写入本地请求账本，再发送请求；失败也计入保守额度。没有自动重试、API 冒烟测试、额度探测或额外真实请求。
- 相同日期/批次已尝试过时拒绝重复发送，防止人工重跑造成重复扣次。

## 持久化

默认目录为 `data/miaoxiang`；云端工作流使用独立持久目录：

`$ASHARE_CLOUD_ASSET_ROOT/runtime/miaoxiang`

可通过 Actions Variable `ASHARE_MIAOXIANG_DATA_ROOT` 覆盖，但工作流会限制其必须位于云资产根目录的 `runtime/miaoxiang` 命名空间内。

目录结构：

- `catalog/boards.json`：行业/概念板块目录；
- `market/YYYY-MM-DD.json`：当日板块行情，保留原始 API 响应、DTO 表格和可识别的标准化字段；
- `membership/raw/YYYY-Www/batch-NNNNN.json`：每个成分股批次的原始响应；
- `membership/boards/{type}-{code}.json`：每个板块最新成分股快照；
- `membership/cursor.json`：跨周末的成分股刷新游标；
- `usage/YYYY-MM-DD.json`：每日已预留请求数及每次请求状态。

原始响应始终保留。DTO 字段发生变化时，无法识别的字段不会被丢弃，可离线补充解析。

## GitHub Actions

工作流：`.github/workflows/miaoxiang-board-market.yml`

- 工作日北京时间 16:00：板块行情优先，额度有余时同日更新成分股。
- 周末北京时间 09:00：仅在需要周末更新成分股时推进批次。
- 支持手动选择 `daily` 或 `weekend`。
- 只在 `main` 分支实际执行；专项分支上的手动触发不会运行采集任务。

仓库 Secret：
- `MX_APIKEY`：妙想 API Key。

可选 Actions Variables：
- `MX_DAILY_CALL_LIMIT`：每日额度，默认 50；
- `ASHARE_MIAOXIANG_DATA_ROOT`：独立持久化目录；
- `ASHARE_CLOUD_ASSET_ROOT`：项目现有云资产根目录。

## 启动边界

此分支仅添加代码和工作流定义。不会因 Secret 配置、代码提交或分支存在而自动发送妙想请求。GitHub 的定时工作流只有合入默认分支后才会生效；首次真实请求直接用于正式板块行情采集，不执行 API 探测。
