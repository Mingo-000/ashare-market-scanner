# GitHub报告归档规范

归档分支：reports
归档位置：Mingo-000/ashare-market-scanner 的 reports 分支
代码来源：main（由main工作流固定拉取代码SHA）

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
- main分支14:40和15:30报告工作流现已设置contents:write，并将github.token注入ASHARE_GITHUB_ARCHIVE_TOKEN；15:30工作流显式注入既有SMTP Secrets。
- 截至本更新，reports分支尚无首份正式报告归档。不能将归档器代码已提交等同于报告已归档。
- 报告层测试工作流现已位于默认分支main，仍仅使用repository_dispatch: reporting-layer-tests，不增加push或workflow_dispatch触发。
- 上述main工作流权限、归档token和测试入口已按用户2026-12-07明确授权完成配置；尚未触发测试Run或生产报告归档。


### 后续核对
- 09:26报告生成已接入独立报告输出目录；质量门禁检查竞价输入完整性、市场环境状态和全池CSV数量。
- 14:40/15:30邮件正文快照会随报告生成，不依赖邮件发送成功。
- 当前reports分支根目录仍未出现首份正式报告目录；目前只提交了归档规范和状态说明。
- 只有远端commit成功并验证manifest中的commit SHA、路径及附件SHA256后，才可将实际报告归档标记为完成。


## 主分支统一更新（2026-12-07）

- 业务代码来源已统一为main；reports分支仅保存报告归档规范和未来的报告产物，不运行业务workflow。
- 14:40/15:30正式报告工作流具备contents:write并注入ASHARE_GITHUB_ARCHIVE_TOKEN；15:30显式注入SMTP Secrets。
- 报告层测试workflow已在main，触发器仍为repository_dispatch: reporting-layer-tests。
- 首份报告尚未实际归档；测试也尚未执行。以上均需以实际Run和reports分支产物验收。


## 独立归档链路实测结果（2026-12-07，北京时间）

- 报告层独立测试工作流Run [47774699744](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47774699744) 成功；隔离测试报告真实写入本分支并完成远端回读。
- 测试目录：test/reporting-test-47774699744/
- 文件：report.md、manifest.json。
- Manifest：status=FORMAL（这是通过质量门禁的隔离测试样本，不是正式交易报告）；quality.status=PASS；archive.status=ARCHIVED；archive.branch=reports；archive.path=test/reporting-test-47774699744。
- 生成代码SHA：5f899343265e8d5f6eeffdd069210182bb5178a。
- 报告内容commit SHA：2c81d3dcb29b25d479ce6fdbf889f67caf6cde02。
- Manifest回执commit SHA：f095a05136adec2d695bd8eb619ba97ee70d4e7f。
- report.md大小：168 bytes；SHA256：9d35a41489f36df0f25ac7c388f1312b56276cde0cddb9adb5f08472f9012a39。工作流重新从reports分支下载文件并计算SHA256，结果与Manifest一致。
- notification_status=NOT_SENT；该测试不发送邮件，不含行情数据或SMTP凭据。
- 首次归档测试发现路径重复添加reports/的问题，已修复归档器。首次失败Run留下的错误嵌套测试目录已通过追加清理commit移除，未重写历史。
- 修复后Run [47774652307](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47774652307) 及最终Run [47774699744](https://github.com/Mingo-000/ashare-market-scanner/actions/runs/47774699744) 均完成正确根路径归档验证。
- **验收结论：**reports分支隔离测试归档的写入、目录、Manifest、两阶段commit、远端回读和产物SHA256验证通过。正式14:40/15:30生产报告仍未运行归档验收；不得将测试归档视为首份正式交易报告。


### Manifest测试状态语义后续修订（2026-12-07）

- 最初成功的测试归档Run 47774699744，其report_type=test但顶层Manifest status为FORMAL；该状态是修订前实现，目录、commit和产物SHA256均已验证，但状态语义存在歧义。
- main后续已修复：质量通过的report_type=test应写为status=TEST；正式业务报告仍为FORMAL。
- 新的测试归档Run及远端Manifest断言尚在等待执行/验收。修订前的历史测试目录保留为追加式历史记录，不覆盖或重写。
- 在新Run确认Manifest顶层status=TEST并完成远端回读前，不将本项状态语义补强标记为验收通过。
