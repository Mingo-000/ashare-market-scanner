# 报告层重构专项台账

最后更新：2026-12-07（北京时间）
执行分支：main
权威总入口：docs/MASTER_LEDGER.md

> **当前执行状态覆盖（2026-12-07，北京时间）：** 本文前序“不修改main”、仅在refactor分支实施等内容属于报告层迁移前的历史状态。正式业务代码与工作流现统一在main；reports仅负责报告/附件归档。报告层现行代码、测试、文档及业务调用均以main为准，旧分支不得作为运行时依赖；例外须事先向用户二次确认。生产任务、正式邮件及研究回放/优化仍须单独授权。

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


## 9. 本轮一次性实现记录（2026-12-07，北京时间）

### 已实施的代码职责
- 14:40邮件草稿/正文模板迁入 `ashare/reporting/templates/afternoon_1440.py`；`ashare/reporting/afternoon_1440.py` 负责生成草稿、图表内嵌选择和CSV附件选择。
- 15:30邮件草稿/正文模板迁入 `ashare/reporting/templates/daily_close.py`；`ashare/reporting/daily_close.py` 负责生成草稿、图表和报告Markdown。
- 14:40/15:30 Notifications只保留SMTP凭据检查、MIME封装和发送；邮件正文、HTML、图表选择和附件选择不再位于Notifications。
- 09:26报告通过 `ashare/reporting/auction.py` 生成HTML、全池CSV、JSON摘要、邮件正文快照和manifest；`auction_analysis_task.py` 只把已完成的分析/策略结果交给Reporting，并将报告放入独立 `auction-report/<trade_date>/<run_id>/` 目录，不覆盖原分析目录的manifest。
- MIME/SMTP继续只在 `ashare/notifications/mime.py`、`ashare/notifications/smtp.py`；不保留Reporting兼容入口。

### 结果读取、质量检查和manifest
- 新增 `ashare/reporting/lifecycle.py`，归入既定六模块中的结果读取/适配、产物校验、manifest/归档职责，不新增业务模块。
- 校验必需文件、JSON可解析、文本可读、交易日期/研究窗口、上游状态、市场环境完整性、板块状态、候选/全市场/竞价池CSV数量一致性及候选图表存在性。
- 质量未通过的报告写入 `DIAGNOSTIC_NOT_FORMAL` manifest，归档器拒绝写入正式目录。
- manifest记录报告类型、交易日期/研究窗口、决策时点、北京时间、run_id、实际代码SHA、输入数据/快照版本、策略/参数版本字段、策略参数SHA256、质量结果、产物相对路径/大小/SHA256、通知状态及归档状态。
- 邮件正文保存为 `email_body.html` 和 `email_body.txt`；不保存SMTP密码、token或收件人配置。

### 历史报告重生成
- 新增 `ashare/reporting/rebuild.py`，仅使用已保存结果和报告附件重建，不重新运行采集、分析、策略、回测或优化。
- 已支持：`daily_1440`、`daily_close`、`auction`、`replay`、`optimization`。
- 重生成写入独立输出目录，不覆盖原始报告目录；生成后重新执行质量检查并生成新manifest。
- 研究回放/优化仅重新渲染已有结构化结果及附件，不改变研究样本边界、参数排名或计算结果。
- CLI支持在明确指定 `--archive` 时将重生成结果追加到reports分支；研究报告需额外提供安全的 `--experiment-id`。

### GitHub归档器
- `lifecycle.archive_report` 已实现向 `reports` 分支追加归档，目录遵循 `docs/REPORT_ARCHIVE.md`。
- 归档路径按报告类型和run_id分开；同一路径已存在时拒绝覆盖。
- 先提交报告产物，再以第二个追加commit更新manifest，使manifest本身包含产物提交SHA；归档失败不会掩盖报告生成结果。
- 缺少写权限token时，manifest明确标记 `BLOCKED_MISSING_WRITE_TOKEN`；质量不通过时标记 `BLOCKED_QUALITY_FAILED`。只有GitHub分支更新成功才返回 `ARCHIVED`。
- **当前没有首份报告实际归档到reports分支。** 归档器代码已实现，但生产工作流权限尚未接通。

### 测试与架构检查
- 新增固定样本测试：`test_reporting_email_templates.py`、`test_reporting_lifecycle.py`、`test_reporting_rebuild.py`；原竞价和MIME测试保留。
- `.github/workflows/reporting-layer-tests.yml` 仍只使用 `repository_dispatch: reporting-layer-tests`，未改为push或workflow_dispatch。
- **测试尚未执行**：该工作流目前只提交在重构分支；GitHub Actions默认分支的同名路径返回404，因此无法按repository_dispatch触发。未伪报测试通过。
- 本轮未启动任何生产采集、扫描、竞价通知、正式邮件、研究回测或参数优化。

### 当前工作流阻塞（需要用户确认后处理）
- main分支 `four-board-afternoon-scan.yml` 当前为 `permissions: contents: read`；虽然已注入SMTP secrets，但没有reports分支写权限。
- main分支 `four-board-daily-close-analysis.yml` 当前为 `permissions: contents: read`，且workflow未显式传入SMTP_HOST/PORT/USER/PASSWORD/EMAIL_TO；除非Runner另有全局环境配置，否则15:30通知会返回缺少凭据。
- 归档需要运行任务的GitHub token具备contents:write；测试工作流需要默认分支存在同一repository_dispatch工作流文件。以上涉及main分支workflow定义，本轮没有擅自修改main。
- 在用户批准前，代码只会明确报告归档阻塞，不会尝试改用PAT、改动main、启用其他触发方式或启动生产任务。

### 验收状态
- 六模块职责边界：IMPLEMENTED。
- 14:40/15:30模板拆分：IMPLEMENTED，尚未通过目标Runner测试。
- 09:26 Reporting接入：IMPLEMENTED，尚未通过目标Runner测试。
- 结果质量检查/manifest：IMPLEMENTED，尚未通过目标Runner测试。
- 历史报告重生成：IMPLEMENTED（五类），尚未通过目标Runner测试。
- GitHub归档器：IMPLEMENTED；生产工作流写权限/测试默认分支入口BLOCKED。
- 实际GitHub报告归档：NOT YET VERIFIED。
- 本专项整体：IMPLEMENTED_PENDING_TEST_AND_WORKFLOW_PERMISSION_APPROVAL。


### 9.1 后续补强核对
- 09:26编排已实际调用Reporting报告构建器；市场环境状态、0926快照版本、输入完整性和缺失源一并传入报告质量门禁。
- 14:40/15:30即使设置通知模拟，也先生成邮件正文快照；邮件发送状态与报告生成/归档状态分别记录。
- 质量门禁进一步校验上游状态、市场环境状态、各板块状态、全市场CSV数量、候选CSV数量、涨停池数量、竞价全池数量和候选图表文件。
- 历史回放重生成从原报告快照解析准确数据窗口和事件数量，并与候选CSV重新核对；如果缺少原始报告快照或数量不匹配，拒绝猜测窗口/数量。
- 归档manifest现在优先记录质量阻断，再记录缺少写token；远端API失败/重复run路径由编排层记录为FAILED，不覆盖已有归档。
- 报告层最新代码HEAD核对后，基于研究层最新提交 `439185cd22` 的diff不包含Collectors、Analysis、Strategies、Research、Storage或data路径修改。


## 10. 主分支统一执行与报告归档接入（2026-12-07）

- 用户已确认：正式代码和业务工作流统一由 `main` 承担；`reports` 为报告及附件归档专用分支；其他分支删除GitHub Actions workflow文件，但保留分支、提交历史及其既有数据/输出资产。
- 报告层最新代码已迁移到 `main`；报告层测试工作流现位于默认分支，触发方式仍为 `repository_dispatch: reporting-layer-tests`。
- 14:40和15:30工作流现有 `contents: write` 权限，并注入 `ASHARE_GITHUB_ARCHIVE_TOKEN`；15:30显式注入已有SMTP Secrets。归档器实际提交仍需测试报告归档验收。
- 原第1节“不得修改main”、第7节旧分支部署状态，以及第9节中“main尚未批准修改”的记录，均为本次授权前的历史状态；与本节冲突时，以本节及用户2026-12-07最新确认的main-only决策为准。
- `ashare/reporting/lifecycle.py` manifest日期派生和正则转义缺陷已在main修复。
- 测试和首份reports归档尚未实际执行；不得将代码/权限配置提交等同于测试通过或归档成功。


### 10.1 非主分支工作流清理与测试状态

- 已核对仓库28个分支。main保留14个workflow；reports无workflow；其他26个分支中22个分支共删除443个workflow YAML文件，4个分支原本没有workflow。复核后全部非main分支workflow数量为0。
- 只删除workflow YAML，不删除任何分支、提交历史、代码、数据、历史输出或报告资产。
- 报告层测试workflow已进入main并保持repository_dispatch only；当前没有测试Run，故尚不能标记测试通过。未以push或workflow_dispatch临时改变触发规则。
- 首份报告尚未实际归档到reports分支。


### 10.2 reports归档分支workflow清理补充
- reports分支最初创建时继承了12个main workflow文件；本轮已全部删除。
- 复核后reports分支不包含任何GitHub Actions workflow，只保留报告归档规范和报告产物。


## 11. 独立验收与reports归档实测（2026-12-07，北京时间）

### 11.1 独立报告层测试工作流

- .github/workflows/reporting-layer-tests.yml 已补充三种触发方式：手动 workflow_dispatch、限定报告层代码/测试文件变更的 push、既有 repository_dispatch: reporting-layer-tests。
- 使用main固定代码SHA和云端Runner；权限为 contents: write，仅用于本工作流的隔离测试归档。增加并发互斥，避免同一报告测试工作流重叠运行。
- Run [47774699744](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47774699744)，执行SHA 5f899343265e8d5f6eeffdd069210182bb5178a，最终结论SUCCESS。
- Bootstrap、Python环境准备、Reporting/Notifications compileall、报告层定向单元测试、隔离归档和临时缓存清理全部通过。
- 定向单元测试共10项，10项全部通过，覆盖竞价报告、图表、MIME、生命周期/质量门禁/Manifest、邮件模板和历史报告重建。

### 11.2 reports分支归档端到端验证

- 首次Run [47774252729](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47774252729) 的单元测试10/10通过，但归档回读暴露真实路径缺陷：归档器将 reports/ 重复拼入reports分支内路径，导致Manifest记录路径与实际目录不一致。
- 已修复 ashare/reporting/lifecycle.py：reports分支内路径直接以 daily/、auction/、research/ 或 test/ 为根，不再重复添加 reports/。
- 首次失败Run产生的错误嵌套测试目录 reports/reports/test/reporting-test-47774252729/ 已通过reports分支追加清理提交 a35bf5b70c20b88798cf764361acb314747db61c 移除；未改写历史提交。reports根目录恢复为既有docs资产，未触碰原始数据或正式报告。
- 修复后Run [47774652307](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47774652307) 成功完成首次正确路径归档回读；最终完整验证以Run [47774699744](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47774699744) 为准。
- 最终测试归档路径：test/reporting-test-47774699744/。远端已读取并核对 report.md 和 manifest.json，Manifest状态为 ARCHIVED、质量状态为 PASS，归档路径和内容commit SHA均一致。
- 内容commit SHA：2c81d3dcb29b25d479ce6fdbf889f67caf6cde02；Manifest回执commit SHA：f095a05136adec2d695bd8eb619ba97ee70d4e7f。
- 报告产物 report.md 大小168 bytes，SHA256：9d35a41489f36df0f25ac7c388f1312b56276cde0cddb9adb5f08472f9012a39。工作流从reports分支重新下载文件并计算SHA256，与Manifest记录完全一致。
- Manifest记录生成代码SHA 5f899343265e8d5f6eeffdd069210182bb5178a、run_id、北京时间、质量检查结果、产物路径/大小/SHA256及归档分支/路径/commit SHA。测试邮件状态明确为 NOT_SENT。
- 此验证证明隔离测试报告的真实GitHub写入、两阶段提交、Manifest回写、远端回读和产物SHA256校验完整通过；不等同于已完成正式14:40/15:30业务报告归档。

### 11.3 SMTP真实投递

- 新增 .github/workflows/reporting-smtp-delivery-test.yml，仅允许手动触发；输入 confirm_send 默认为 no，只有明确选择 yes 才会使用现有SMTP Secrets向 EMAIL_TO 发送一封无附件、无行情数据的测试邮件。
- 测试邮件主题明确标注“SMTP投递链路测试（非正式报告）”；凭据仅从GitHub Secrets读取，不写入日志、Manifest或报告归档。
- 本专项尚未发送SMTP测试邮件。本次授权覆盖报告层代码、测试和归档验证，不替代用户对实际邮件发送的单独明确许可。需用户确认允许发送一封测试邮件后，再由GitHub Actions手动运行该workflow并选择 confirm_send=yes；当前GitHub连接不提供workflow_dispatch调用能力，不能代替用户点击手动运行。

### 11.4 当前验收结论

- 报告层代码结构与模块职责：IMPLEMENTED。
- 报告层独立定向测试：VERIFIED，10/10通过。
- Reporting/Notifications compileall：VERIFIED。
- reports分支隔离归档、目录、Manifest、两阶段commit及产物SHA256：VERIFIED。
- 正式业务14:40/15:30报告归档：未通过生产报告Run验证，仍不得标记为生产链路已验收。
- SMTP实际投递：PENDING_EXPLICIT_USER_AUTHORIZATION_AND_MANUAL_DISPATCH。
- 本专项状态：CORE_REPORTING_AND_ARCHIVE_INTEGRATION_VERIFIED; SMTP_DELIVERY_PENDING。不得将未发送邮件描述为投递成功。


### 11.5 测试Manifest状态语义补强（后续修订）

- 在Run 47774699744成功后复核发现：质量通过的隔离测试报告在Manifest顶层status字段也被写成FORMAL，虽然report_type=test且归档目录位于test/，仍容易被误读为正式交易报告。
- 已修复 ashare/reporting/lifecycle.py：report_type=test且质量PASS时，Manifest顶层status写为TEST；其他正式报告仍按原逻辑写FORMAL，质量失败仍写DIAGNOSTIC_NOT_FORMAL。
- 新增 tests/unit/test_reporting_lifecycle.py 测试，要求隔离测试报告Manifest状态必须为TEST；独立测试工作流也新增远端Manifest状态断言。
- 代码提交：a498b0131a4075df8e7ec195f9444901c3cb400e；单元测试提交：10937f18214d7bd28eefe96415878bce1b6787d2；工作流断言提交：e9c87aba1c7cd6e0fcc651f4e2c87f3b186bde1f。
- 截至本次台账更新，Run 47775871160处于IN_PROGRESS但Bootstrap尚未报告步骤；Run 47775890830已CANCELLED；包含完整新断言的Run 47775909602处于PENDING。
- 因此，前述Run 47774699744的10/10和归档SHA验证仍是已完成证据；本次TEST状态语义补强尚未取得最新Runner验证，不得提前标记通过。最新Run完成后应核对Manifest顶层status=TEST及归档回读。
