# R001｜A/B/AB动态模型分阶段优化器重构

- 任务ID：R001-STAGED-OPTIMIZER
- 任务名称：A/B/AB动态模型分阶段优化器重构
- 负责区域（01—08）：06 量化研究实验室；涉及08 Runner执行隔离
- 负责人对话：百万计划｜R001专项研究
- 状态：DEV
- 开始时间（北京时间）：2026-12-15
- main基线SHA：a07ea2b0df9f48e54e22a8ac94873b2a5f06b69e
- 开发分支：research/strategy-optimization-runner
- PR：暂无
- 涉及文件/资产：ashare/research/optimization/ab_dynamic_v1.py；新增分阶段研究模块；.github/workflows/strategy-optimization-research.yml；tests/unit；docs/R001_RESEARCH_DASHBOARD.md
- 当前分支SHA：0affd8daacedcc3d6c63a8abfa17a9bb835fd16e

## 1. 目标与非目标

目标：把原先单进程全量A/B/AB联合优化拆为独立阶段。阶段顺序为安全门禁、数据/特征准备、A型优化、B型优化、AB型优化、独立评估汇总。每个阶段单独运行、落盘、退出；支持断点续跑、心跳、耗时和峰值RSS记录。

非目标：不减少每模型3,000组候选；不使用分钟/秒级数据；不加入市场环境参数；不改变选股日收盘价入场约定；不修改正式策略参数、生产任务、采集器或权威原始数据；不合并main。

## 2. 用户确认与授权边界

用户已明确同意按分阶段计划执行。允许在现有专项分支内重构研究代码和专项Workflow，并运行隔离的研究准备/离线验证阶段。研究阶段不得并行；未通过当前阶段验收不得启动下一阶段。云端历史研究数据只读，产物写入该Run独立的runtime/research与runtime/simulations目录。不得清理或覆盖既有资产。

## 3. 验收标准

1. push仅限专项分支及研究代码/测试/Workflow路径；普通push只执行编译与离线测试。带有`[r001-prepare-data]`的专项提交在验证通过后启动数据准备；手动入口仍支持显式`prepare_data`。
2. 准备阶段逐交易日CSV读取、按板块处理，按时间切分训练/验证/OOS，分别产出gzip JSONL特征/标签文件和校验manifest；进程退出释放行情对象。
3. A/B/AB各自独立Job/阶段，顺序运行，每模型3,000候选；每10组心跳，每100组checkpoint，支持恢复。
4. 每阶段记录开始/结束、耗时、进度、峰值RSS、输入/输出指纹、退出码。
5. 任一阶段失败/超阈值时停止，不自动推进后续阶段。
6. OOS仅在参数选择结束后评估，不参与调参。
7. 离线测试、云端准备阶段和参数优化结果分别记录；不混淆测试证据。
8. main、正式参数、正式任务和权威原始数据无变化。

## 4. 风险、隔离要求与回滚方案

最大风险为云Runner内存耗尽或长时间无响应。第一道保护是立即关闭push自动触发并禁用旧单体优化入口；后续每阶段设置资源上限、心跳超时、checkpoint和独立进程退出。回滚只回退专项分支研究文件，不触碰main及云端历史资产。

## 5. 执行记录

- 2026-12-15：核验main HEAD为a07ea2b0df9f48e54e22a8ac94873b2a5f06b69e；专项分支为66ba7ae2cc48c7e0d1d6fb75c9599e3c399f274b；分支ahead 35、behind 0；无开放PR。
- 2026-12-15：Run #10（49479625089）已completed/failure；无Actions artifact；不再占用该次Job。完整日志接口返回BlobNotFound，根因仍未确认。
- 2026-12-15：确认旧ab_dynamic_v1.py在单一进程中保留load()返回的全板块原始数据和全量事件列表；每个候选重复扫描事件两次；A/B/AB串行但未释放原始数据/事件对象。此实现不满足本任务的内存隔离要求。
- 2026-12-15：阶段0完成。Workflow关闭push触发，手动入口仅允许validation_only；旧单体A/B/AB参数搜索步骤已暂停。
- 2026-12-15：阶段1代码初版已提交：新增prepare_ab_dynamic_dataset.py，按板块顺序读取，逐股票构建事件特征并流式写入gzip JSONL；特征与1/3/5/10日未来收益标签分文件保存；manifest记录数据指纹、代码SHA、时间切分、分区文件SHA/大小、运行时间和峰值RSS。
- 2026-12-15：动态事件生成器新增_iter_events单板块迭代入口；旧_make_events保留兼容包装，未改变A/B/AB状态判定逻辑。
- 2026-12-15：新增阶段1序列化单测；Workflow增加prepare_data手动阶段，并保留confirm_research=true授权门禁。该阶段与参数搜索分离，参数搜索入口仍未开放。
- 2026-12-15：加入cgroup/系统内存预算检测、RSS硬阈值及3小时准备阶段运行时上限；修正研究输出路径与Workflow隔离目录对齐。
- 2026-12-15：新增逐板块checkpoint；重启时先校验代码/数据身份与特征、标签文件SHA，完整板块可跳过重算，损坏或身份不匹配则失败关闭。
- 当前阶段1尚未通过实际测试：尚未执行py_compile、离线单测或云端validation_only；也未读取云端历史数据、未运行数据准备。

## 6. 最终结论

- 最终状态：进行中
- 合并PR / Merge SHA：暂无
- 实际变更：待记录
- 测试与验收证据：待记录
- 对应领域台账最终更新位置：docs/ledgers/06_QUANT_RESEARCH.md
- 未解决事项及责任区域：06完成分阶段优化器；08核对Runner可观测性与资源阈值；05审查阶段验收证据
- 关闭日期（北京时间）：未关闭
