# 06｜量化研究实验室｜领域台账

更新日期：2026-12-14（北京时间）

## 1. 职责范围

长期策略案例与研究线索统一见`docs/STRATEGY_MEMORY.md`；本台账记录当前研究任务状态与最终结论。
历史数据集、事件研究、回放、回测、表现评估、归因、参数优化和实验治理。

## 2. 当前有效规则
- 研究层与正式业务数据、正式策略参数和生产任务隔离。
- 回测必须固定数据、策略、参数和成交假设；报告应可追溯。
- 动态优化只产生候选参数/策略建议，不自动修改正式策略。
- 经研究验证的成熟方案须经审查和用户批准，才可发布到正式策略层。
- 本项目使用腾讯云云端Runner作为持久化运行环境；正式Python基线为CPython 3.11。Runner名称、虚拟环境路径和运行约束以`docs/RUNTIME_ENVIRONMENT.md`为准。
- 回测与策略优化任务必须在任务记录和结果报告中明确区分本地开发验证与腾讯云Runner执行，不得将本地测试结果表述为云端正式运行结果。需要复现正式运行环境时，应使用项目规定的腾讯云Runner及其持久化Python环境；不得自行修改Runner、生产环境或调度配置。
- 研究数据与实验产物应按项目云端资产规范持久化。研究结果使用`runtime/research`，回测/模拟结果使用`runtime/simulations`；其他资产路径、保护规则和存储根配置以`docs/CLOUD_STORAGE_AND_RUNNER_POLICY.md`为准。不得覆盖或清理权威原始数据及既有研究资产。
- 腾讯云Runner所在云主机的文件系统与腾讯云COS对象存储是不同资源。当前运行时存储后端为filesystem，COS虽已创建但尚未集成为运行时后端；不得将COS桶路径当作Linux本地目录，也不得假定正式数据或研究资产已迁移至COS。具体边界以`docs/CLOUD_STORAGE_AND_RUNNER_POLICY.md`为准。

## 3. 当前重要事项

研究体系按`RESEARCH_LAYER_ARCHITECTURE.md`持续建设；任何研究实验不得覆盖权威原始数据或触发未经授权的生产操作。

## 4. 技术索引

`RESEARCH_LAYER_ARCHITECTURE.md`；`STRATEGY_PERFORMANCE_FEEDBACK.md`；实现位于`ashare/research/`。
