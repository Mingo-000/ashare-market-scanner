# 08｜研发与系统运维｜领域台账

更新日期：2026-12-12（北京时间）

## 1. 职责范围
研发规范、代码架构、依赖与CI/CD、GitHub治理、Runner、云主机、存储、备份和系统运维。

## 2. 当前有效规则
- main是唯一正式代码和Workflow来源；data与reports分别承担权威数据和报告归档职责。
- 所有变更先在专项分支进行；经验证、审查和用户批准后合并main。
- Runner、云端存储、外部调度器和凭据属于受保护生产资源；未经授权不得修改或清理。
- 代码快照、运行结果、研究结果和诊断数据按不同路径管理，不混为普通缓存。

## 3. 当前重要事项
按需维护Runner、云端存储和代码快照机制；任何资产清理均先确认具体路径、用途和可恢复性，并取得明确授权。

## 4. 技术索引
`RUNTIME_ENVIRONMENT.md`；`CLOUD_STORAGE_AND_RUNNER_POLICY.md`；`CODE_SNAPSHOT_GIT_METADATA_OPTIMIZATION.md`。
