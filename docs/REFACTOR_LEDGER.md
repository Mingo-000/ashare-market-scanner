# 重构项目台账（当前唯一进度入口）

更新时间：2026-12-03（北京时间）
当前分支HEAD（更新前）：develop `5b07e66f`；strategy-dev `c4a0260c`；main `47d1690d`；data `ee3c2996`。每次提交后以GitHub分支HEAD为准。
当前工作分支：`develop`；策略研究分支：`strategy-dev`
仓库：`Mingo-000/ashare-market-scanner`

> 新对话继续项目时，先读本文件，再读 `docs/REFACTOR_RULES.md` 和 `docs/REFACTOR_CHANGELOG.md`。本文件记录当前状态；历史细节看变更日志。旧聊天或旧文档中与本台账冲突的“下一步”描述，以本台账为准。

## 一、最高优先级约定（CONFIRMED_REQUIREMENT）

1. **只重构结构，不改变主体功能。** 在用户另行批准前，严禁改变原程序业务行为。
2. **数据源不变**：不替换、不增加、不删除正式数据源；不改变接口、字段请求或数据源优先级。
3. **参数不变**：不改变采集时间、目标K线、股票池、日期范围、覆盖率门槛、重试/超时、策略阈值、评分权重、费用、滑点、成交假设等。
4. **计算口径不变**：不改变字段含义、单位、精度、缺失处理、排序、过滤、交易规则和输出语义。
5. **不擅自修bug或顺手优化**：发现旧程序问题，先登记为 `DISCOVERED_NOT_APPROVED`，说明影响和建议，等待用户批准；不夹带进重构。
6. **先并行拆分，后固定样本回归，最后才考虑替换入口。** 旧脚本/旧workflow在验收前保留，不能提前删除或切换。
7. **生产保护**：不修改 `main`、`data`，不恢复任何workflow，不运行采集/选股/回测/优化/邮件，除非用户明确授权。
8. **每次操作留记录**：提交、文件、职责迁移、测试、差异、未完成项和下一步都写入本台账/变更日志。

## 二、当前分支与环境

| 分支 | 职责 | 状态 |
|---|---|---|
| `main` | 正式代码与生产入口 | 冻结；不得在本轮重构中修改 |
| `data` | 权威历史数据 | 只读；不得修改/重采/覆盖 |
| `develop` | 模块拆分、兼容性回归、集成 | 当前主工作分支 |
| `strategy-dev` | 策略研究、回测、优化 | 只同步共享基础模块；不开展策略调参 |
| 既有 `test/*`、`fix/*`、`run/*` | 历史证据 | 保留，不删除、不重置 |

所有现有workflow继续保持暂停。不得发送 `repository_dispatch`。测试/研究不得发送正式邮件或写入权威数据。

## 三、当前进度

| 工作包 | 状态 | 说明 |
|---|---|---|
| 分支与资产盘点 | VERIFIED_EXECUTION | 已建立develop/strategy-dev；历史分支保留 |
| 模块目录骨架 | VERIFIED_EXECUTION | `src/ashare`分层目录已建立 |
| 数据契约初稿 | IN_PROGRESS | 8份JSON Schema；仍需逐字段与旧程序/真实CSV核对 |
| BaoStock provider拆分 | IN_PROGRESS | 并行适配器已建立；尚未接入旧入口 |
| 日线标准化/校验拆分 | IN_PROGRESS | 已对照旧代码发现差异，并将验证规则回调至旧版接受口径 |
| 交易日历规则拆分 | IN_PROGRESS | 新增纯函数模块，提取交易日标记、截止日期过滤、1/10/11/60窗口校验、尾部截取和原错误文本；未接入旧入口，测试未运行 |
| 股票池规则拆分 | IN_PROGRESS | 新增纯函数模块，提取旧版板块映射、ST/退市/停牌过滤、代码去重排序和四板块最小数量门槛；未接入旧入口，测试未运行 |
| 日线固定样本回归 | IN_PROGRESS | 已增加旧CSV无损序列化adapter，保留原始数值文本与尾随小数位；四板块真实样本测试现逐字段比较旧CSV文本；provider测试补充读取失败/传输异常重试；日线校验测试补充缺量额、负数、非法tradestatus和非数字价格边界；新增股票池和交易日历纯函数拆分及兼容性测试；尚未实际运行pytest；静态核对测试函数共32个（contracts 5、daily normalization 12、provider 5、real-data fixture 1、universe 4、calendar 5） |
| 5分钟/竞价/板块采集拆分 | TODO | 未迁移 |
| 特征/策略/评分拆分 | TODO | 未迁移；任何策略参数不得改动 |
| 回测/优化拆分 | TODO | 未迁移；不得开始参数搜索 |
| 报告/邮件拆分 | TODO | 未迁移；SMTP不启用 |
| 工作流重构/CI | TODO | 现有workflow保持暂停 |
| 旧脚本归档/删除 | BLOCKED | 依赖、文档、命令、跨分支引用核验及回归完成前不删除 |

## 四、当前日线拆分的兼容性注意事项

旧入口：根目录 `fetch_board_history.py`（main分支blob SHA `a6675c0416cfef21f06d06665456b199a8ca198e`）。完整参数、数据源、重试、校验、输出及回归清单见[日线采集旧版基线](DAILY_COLLECTOR_BASELINE.md)。

已拆分但未接线：
- `src/ashare/providers/baostock.py`
- `src/ashare/collectors/daily.py`
- `src/ashare/validation/daily.py`
- `src/ashare/validation/listing.py`

已确认不能擅自引入的新规则：
- 旧代码未强制volume必须是整数；新模块不得新增整数限制。
- 旧代码没有对所有交易日K线增加high/low关系检查；新模块不得新增该限制。
- 旧代码对tradestatus=0且OHLC有效但不完全相同的行判为异常；新模块必须保持此规则。
- 新模块将数值转换为Python数值类型；已增加source_values原文保留及legacy CSV adapter，测试已覆盖四板块真实样本与尾随小数位，但尚未实际运行pytest。
- provider默认字段、frequency=d、adjustflag=3、最大尝试次数3、socket timeout 30秒和退避间隔必须与对照基线逐项核对；不得自行改参数。
- 任何新标准化字段（source、row_status等）只允许存在于新内部契约；不得静默改变旧CSV列结构。

**当前状态：并行实现，不是已验收的等价替换。**

## 五、固定回归验收门槛

每个旧模块迁移前必须登记：
1. 旧文件路径、旧版本commit/blob SHA。
2. 旧模块输入、输出、数据源、参数和副作用。
3. 新模块路径与职责边界。
4. 固定测试样本（包括正常、缺失、异常、边界和失败场景）。
5. 新旧逐行/逐字段结果对比；差异必须解释，不允许用“看起来一致”代替。
6. CSV/JSON序列化、文件路径、报告字段和退出码对比。
7. 单元测试与集成测试结果。
8. 用户批准后才切换调用入口；旧入口保留一个回滚周期。

没有可复现测试证据时，状态只能标为 `IN_PROGRESS` 或 `TODO`，不能标为PASS。

## 六、下一步执行顺序

1. 已完成台账、规则、变更日志、README和项目状态入口统一；继续维护，不重复建立第二套状态源。
2. 已固定旧日线采集程序基线，并建立四板块最小真实样本fixture和离线provider测试。
3. 下一步扩展停牌、缺失、重复、请求失败、存储冲突等golden fixtures，再执行完整pytest和逐字段/序列化回归；目前尚未执行。
4. 本地git clone因运行环境无法解析github.com而失败；所有workflow仍暂停，因此尚无可运行的CI测试环境。
5. 兼容性回归通过前，不继续接线或替换旧入口；后续再拆分股票池/交易日历/存储/report等子职责，原参数和行为保持不变。
6. 之后按相同方式拆分5分钟、竞价、板块概念采集，再拆分析/策略/回测/报告；最后才重构workflow和release gate。恢复生产必须另行获得用户明确指令。

## 七、最新已知提交
- main: `47d1690d7ac4c4d293b4fdabfddc1ce9894c480e`（本轮未修改）
- data: `ee3c2996a92e05941d923d076a19d4f63d903c6c`（本轮未修改）
- develop: 以GitHub当前HEAD为准；台账/变更日志记录每次快照，避免在台账中重复维护易过期的自引用SHA
- strategy-dev: `ca2e341ad4e7939e9094e2d5de1e4cc72f077764`（PR #8已同步共享基础模块）

## 七、当前本轮执行记录（2026-12-03，北京时间）
- 新增 `src/ashare/storage/daily.py`，提供旧版CSV列顺序和原始数值文本无损输出adapter。
- 日线normalizer保留source_values；内部数值仍供计算使用，旧CSV写出使用原始文本，避免float往返丢失尾随小数位。
- daily schema要求source_values；四板块2026-12-02真实样本测试增加旧CSV文本逐字段比较。
- BaoStock provider测试增加读取阶段失败和传输异常后的重试场景。
- 本轮改动均在develop；没有接入旧入口、没有采集真实接口、没有执行pytest。

## 八、标签说明

- `CONFIRMED_REQUIREMENT`：用户明确确认的约束。
- `VERIFIED_EXECUTION`：有GitHub文件/commit/run或实际测试证据。
- `IN_PROGRESS`：已开始但未验收。
- `TODO`：尚未开始。
- `DISCOVERED_NOT_APPROVED`：发现问题但未获准修复。
- `BLOCKED`：缺少依赖或批准，不能继续。
- `REPORTED_NOT_REVERIFIED`：历史报告存在，但本轮未重新核验。
