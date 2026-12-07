# GitHub报告归档规范

归档分支：reports
归档位置：Mingo-000/ashare-market-scanner 的 reports 分支
代码来源：refactor/ashare-business-system（由报告工作流固定拉取代码SHA）

## 目的

报告层生成并通过质量检查的报告产物，正式存档在GitHub，方便用户直接浏览、查看历史和下载附件。云端Runner只作为执行环境和临时生成环境，不作为报告的唯一存档位置。

## 归档边界

- 本分支只保存报告产物及manifest，不保存原始行情、板块行情、成分关系、采集缓存或研究计算中间数据。
- 归档对象包括日报、14:40候选报告、15:30收盘报告、09:26竞价报告、研究回放/优化报告，以及经允许的测试报告。
- 报告可包含Markdown、HTML、JSON摘要、CSV附件、PNG图表和邮件正文快照。
- 不保存SMTP密码、访问令牌、环境变量、收件人隐私配置或其他凭据。
- 报告质量检查未通过时，不得标记为正式报告；可以保留为明确标注的失败/诊断记录，但不能混入正式报告目录。
- 每次运行使用独立run_id目录，历史归档只追加，不覆盖既有版本。
- GitHub归档成功后，manifest记录归档分支、commit SHA、归档路径和每个产物的SHA256。云端临时文件可按运行目录生命周期清理，不影响GitHub归档件。
- 报告提交到reports分支，不得提交到main、refactor/ashare-business-system或data分支。

## 目录规范

```text
reports/
  daily/YYYY/YYYY-MM-DD/1440/<run_id>/
  daily/YYYY/YYYY-MM-DD/1530/<run_id>/
  auction/YYYY/YYYY-MM-DD/0926/<run_id>/
  research/replay/<experiment_id>/<run_id>/
  research/optimization/<experiment_id>/<run_id>/
  test/<test_run_id>/
```

每个run目录至少包含：
- `manifest.json`：报告类型、状态、交易日期、北京时间生成时间、输入版本、策略/参数版本、生成代码SHA、质量检查结果、文件列表、SHA256。
- 人类可读主报告：`report.md` 或 `report.html`。
- 对应业务附件：CSV/JSON/PNG等；无附件时manifest明确写空列表。
- 邮件正文快照（如该报告有邮件交付），但不保存SMTP凭据。

## 归档流程

1. Reporting读取已完成的上游结果并生成报告文件。
2. Reporting执行完整性、可读性、数量一致性、图表/附件存在性检查。
3. 生成manifest并计算产物SHA256。
4. Notifications独立处理邮件发送；邮件发送失败不影响报告归档，发送状态回写manifest需通过独立、可追溯的新版本完成。
5. 归档步骤将验收后的产物提交到reports分支。
6. 验证GitHub提交成功后，记录归档commit SHA及路径；不能仅凭云端文件存在就标记归档成功。

## 状态

本规范已确认，reports分支已创建。归档器、归档工作流接入及首份报告尚未完成；不得把分支创建视为报告已归档。


## 实施状态更新（2026-12-07，北京时间）

- 重构分支已实现报告质量检查、manifest、SHA256、邮件正文快照、历史报告重生成和reports分支追加归档器。
- 归档器要求manifest质量状态为PASS；同一run_id归档路径已存在时拒绝覆盖。
- 归档采用两个追加commit：第一笔提交报告文件，第二笔更新manifest并记录第一笔报告内容commit SHA。只有远端refs/heads/reports更新成功才返回ARCHIVED。
- 归档器不保存token、SMTP密码或收件人配置；运行时token只从环境变量读取。
- 当前main分支14:40和15:30报告工作流的contents权限仍为read，未向Runner任务注入具有contents:write权限的归档token；因此归档器目前会明确报告BLOCKED_MISSING_WRITE_TOKEN或权限失败。
- 截至本更新，reports分支尚无首份正式报告归档。不能将归档器代码已提交等同于报告已归档。
- 报告层测试工作流当前只在重构分支更新，默认分支同名工作流文件路径返回404，尚不能按既定repository_dispatch策略执行测试。
- main工作流及触发规则未擅自修改；待用户批准后，才可补齐默认分支测试入口和报告工作流最小写权限。


### 后续核对
- 09:26报告生成已接入独立报告输出目录；质量门禁检查竞价输入完整性、市场环境状态和全池CSV数量。
- 14:40/15:30邮件正文快照会随报告生成，不依赖邮件发送成功。
- 当前reports分支根目录仍未出现首份正式报告目录；目前只提交了归档规范和状态说明。
- 只有远端commit成功并验证manifest中的commit SHA、路径及附件SHA256后，才可将实际报告归档标记为完成。
