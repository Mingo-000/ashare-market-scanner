# GitHub报告归档规范

归档分支：`reports`
正式代码来源：`main`

## 当前状态

- 旧正式报告和测试报告目录已清空；后续报告由当前正式代码重新生成。
- 本分支只作为报告产物归档位置，不保存原始行情、采集缓存、研究中间数据、业务代码或Workflow。
- 本分支当前保留本规范；历史报告不再作为当前项目状态或业务判断依据。

## 归档目录

```text
daily/YYYY/YYYY-MM-DD/0926/<run_id>/
daily/YYYY/YYYY-MM-DD/0945/<run_id>/
daily/YYYY/YYYY-MM-DD/1440/<run_id>/
daily/YYYY/YYYY-MM-DD/1530/<run_id>/
research/<experiment_id>/<run_id>/
```

## 每次归档的最低要求

- 每次运行使用独立的 `run_id` 目录，不覆盖已有产物。
- 保存主报告及必要的CSV/JSON/PNG附件。
- 保存 `manifest.json`，至少包含报告类型、状态、交易日期、北京时间生成时间、输入数据版本、策略/参数版本、生成代码SHA、质量检查结果、文件清单和SHA256。
- 测试报告必须明确标记为TEST，不得混入正式报告目录。
- 不保存SMTP密码、访问令牌、环境变量或收件人隐私配置。

## 归档验收

1. 报告由Reporting层生成，并完成完整性、可读性、数量一致性和附件检查。
2. 生成manifest并计算每个产物的SHA256。
3. Notifications独立发送邮件；邮件失败不得伪装成归档失败，发送状态应可追溯。
4. 将验收后的产物提交到本分支。
5. 重新读取远端文件并核对manifest、commit SHA及SHA256后，才能标记为ARCHIVED。

本规范描述目标归档契约，不代表当前归档链路已经完成生产验收。实际状态以main代码、Workflow Run和远端产物为准。
