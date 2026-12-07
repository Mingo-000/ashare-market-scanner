# 报告层重构专项台账

最后更新：2026-12-07（北京时间）
执行分支：refactor/ashare-business-system
权威总入口：docs/MASTER_LEDGER.md

## 1. 目标与硬边界

报告层负责读取上游已完成的结构化结果，并进行格式适配、报告内容组织、图表生成、文件输出、邮件草稿生成、质量检查及归档追溯。

- 采集层、分析层、策略层已完成并冻结。本专项不得修改其代码、配置、目录、接口、数据口径或工作流。
- 报告层不得重新计算分析指标、筛选候选、执行策略、重新评分、推导买入信号或选择优化参数。
- 研究层的回测、收益计算、参数搜索和样本外评价继续留在研究层；报告层只呈现其结果。
- 编排层只负责调用顺序、输入路径和运行时机；不承载图表、模板、报告内容或邮件正文。
- 正式通知发送与报告内容生成分离；测试/研究报告不得调用正式邮件凭据。
- 报告归档位置已调整为GitHub专用分支 `reports`；云端Runner仅作为临时执行环境，不作为报告唯一存档位置。原始行情及数据资产继续遵守既有data/云端数据治理规则，不迁移到reports分支。
- 六个业务模块固定为：结果读取与适配、图表生成、报告内容与模板、文件与附件生成、邮件草稿/通知交付、报告归档与追溯。质量检查、版本溯源、报告重生成分别嵌入对应模块，不另设无限扩张的独立业务模块。
- 不触发生产采集、策略扫描、回测、优化、正式报告邮件或暂停中的工作流。
- 不修改 main，不合并PR，不改 data 分支、云端数据、历史报告或Runner资产。

## 2. 当前已有模块（只读盘点）

ashare/reporting/ 已有：
- afternoon_1440.py：14:40 CSV、JSON、Markdown、三个月日K图。
- daily_close.py：15:30日K图和CSV。
- auction.py：竞价全池CSV、JSON和HTML正文。
- charts.py：K线实体/影线和成交量柱的共享底层绘制。
- files.py：JSON及CSV序列化。
- mime.py：MIME邮件结构组装（归属需重新确认）。
- smtp.py：SMTP传输（归属需重新确认）。
- replay.py、optimizer.py：研究结果Markdown渲染。

ashare/notifications/ 已有：
- afternoon_1440.py、daily_close.py：目前仍混有邮件正文HTML/纯文本、图表选择、附件组织、凭据检查及SMTP发送；需拆分职责。

## 3. 目标模块职责

### Reporting
- 输入与契约适配：只读取上游标准结果和已生成的研究结果。
- 业务报告：14:40、15:30、09:26、回放、优化分别保留独立schema和业务模板。
- 图表：各业务独立控制窗口、均线、标记和样式；共享底层绘图原语。
- 模板：邮件纯文本/HTML、Markdown及其他展示格式。
- 文件：CSV、JSON、Markdown、HTML、PNG等报告产物。
- 质量检查：检查缺失输入、文件存在性、附件可读性、数量/清单一致性；不创造或补算上游数据。
- manifest：记录报告类型、交易日期、输入版本、策略/参数版本、生成代码SHA（可获得时）及产物SHA256。
- 重生成：可从已保存的上游结果重新生成报告，不重新运行分析或策略。

### Notifications
- 读取通知配置/凭据。
- 接收Reporting生成的邮件草稿。
- MIME封装、SMTP发送、发送状态与错误记录。
- 正式/测试发送环境隔离；不负责撰写邮件正文或挑选报告业务内容。

## 4. 必须保留的业务契约

- 14:40候选资格仍由策略层给出；报告只展示候选和分项分数。14:40涨停仅作附加标签。
- 14:40图表保持近三个月日K、MA5/10/20/60、选股日标记，不包含选股日之后数据。
- 15:30图表保持最近60条日K及MA5。
- 15:30候选仍严格为沪深主板既有A/B与收盘涨停交集；报告不得改变候选范围。
- 15:30的交集候选CSV、全市场结果CSV、次日竞价使用的涨停池CSV用途必须分别保留。
- 09:26竞价涨幅是连续特征，不设固定3%或其他涨幅硬门槛。竞价买入、风险和评分规则尚未配置时，报告明确显示未配置，不生成买入建议。
- 历史回放/参数优化报告只呈现研究层产出，不发送正式邮件，不调整训练/OOS边界或参数排名。

## 5. 建议目标目录

ashare/
  reporting/
    contracts.py
    inputs.py
    validation.py
    manifest.py
    charts.py
    files.py
    afternoon_1440.py
    daily_close.py
    auction.py
    replay.py
    optimizer.py
    templates/
      common.py
      afternoon_1440.py
      daily_close.py
      auction.py
      replay.py
      optimizer.py
  notifications/
    config.py
    mime.py
    smtp.py
    dispatcher.py
    afternoon_1440.py
    daily_close.py

以上是目标结构，不要求为每个小函数新建文件。MIME封装和SMTP传输属于通知交付，是否从现有 reporting/mime.py、reporting/smtp.py 迁至 notifications/，需按本轮确认的职责边界执行；迁移时同步更新全部调用方和测试，不留跨层兼容入口。

## 6. 当前实施记录

### 已完成
- 只读盘点当前分支已有报告模块、通知模块、策略竞价输出契约。
- 新增 ashare/reporting/templates/auction.py，将竞价HTML正文从业务报告函数中抽为独立模板。
- ashare/reporting/auction.py 改为调用模板，并根据策略输出状态区分规则未配置与已配置无信号。
- 修正竞价报告旧文案中“3%竞价涨幅门槛”的错误描述；模板明确竞价涨幅为连续特征，不设置固定涨幅门槛。
- 新增 tests/unit/test_reporting_auction.py 固定样本测试。
- 新增 .github/workflows/reporting-layer-tests.yml，使用既有云端 self-hosted Runner bootstrap，执行报告层定向单元测试；本轮未发现对应commit的Actions Run，因此测试尚未执行/验收。

### 待完成
1. 确认MIME封装和SMTP传输归属；建议迁至Notifications，Reporting只生成邮件草稿。
2. 将14:40和15:30邮件正文、HTML、内嵌图选择和附件选择从通知模块迁至独立报告模板。
3. 建立报告输入契约、质量检查及manifest/产物校验。
4. 复核14:40、15:30、09:26、回放和优化的报告输出字段及文件清单。
5. 补齐离线固定样本测试；只执行隔离的单元测试，不触发真实邮件或生产任务。
6. 更新主台账和本专项台账，核对受保护目录diff。

### 验收状态
- 本专项整体：IN_PROGRESS。
- 竞价模板迁移：IMPLEMENTED，尚未运行测试。
- 14:40/15:30邮件模板拆分：TODO_OR_BLOCKED。
- 报告质量检查及manifest：TODO_OR_BLOCKED。
- 生产任务、正式邮件、回测和优化：未触发。

## 7. 用户最新确认（2026-12-07）

1. 六个业务模块作为报告层固定业务划分，不继续无边界增加模块。
2. 质量检查归入结果读取/适配、报告输出校验等对应职责；溯源归入报告归档/manifest；报告重生成归入输入适配和报告构建流程。均不新设独立业务模块。
3. 已完成且用户确认完成的功能不重复优化；后续仅做缺失功能、明确指出的问题及本轮确认的职责迁移，不为重构而重构。
4. 报告及附件最终归档在GitHub专用 `reports` 分支，便于手机/网页直接查看；不以云端Runner文件作为报告唯一存档。云端只负责临时生成/传输。原始数据、行情数据及其他运行数据的现行存储规则不因此改变。
5. 已同意将MIME封装、SMTP传输从Reporting迁至Notifications。
6. 已创建 `reports` 分支，并添加 `docs/REPORT_ARCHIVE.md` 归档规范。首份报告、归档器和正式任务接入尚未完成。

## 8. 本轮代码迁移

- 新增 `ashare/notifications/mime.py`、`ashare/notifications/smtp.py`。
- 14:40/15:30通知模块更新为从Notifications导入MIME/SMTP函数；原调用参数、465端口SSL、其他端口STARTTLS、25秒超时保持不变。
- MIME固定样本测试迁移至 `tests/unit/test_notifications_mime.py`，测试逻辑保留。
- 删除 `ashare/reporting/mime.py`、`ashare/reporting/smtp.py` 和旧路径测试文件，避免跨层兼容入口。
- 更新报告层测试工作流中的测试模块路径。
- 尚未执行单元测试；不得标记迁移验收通过。
