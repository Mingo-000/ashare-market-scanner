# 专项任务台账：云存储清理与COS接入

- 任务ID：ops-cloud-storage-cleanup
- 任务名称：腾讯云资产治理、审计留存与COS接入
- 负责区域：08 研发与系统运维
- 负责人对话：08区域研发子对话（本专项分支）
- 状态：代码接入与非写入式连通验证已完成；正式资产迁移、对象读写验证及运行快照归档仍待实施
- 开始时间（北京时间）：2026-12-17
- main基线SHA：b6845cb333c11ca4da773b4774021b3568374d8c
- 开发分支：ops/cloud-storage-cleanup
- PR：https://github.com/Mingo-000/ashare-market-scanner/pull/63（已合并）
- COS Bucket：ashare-research-archive-1550066518（用户于2026-12-17确认）
- 涉及文件/资产：ashare/storage/**、tests/**、requirements-cloud.txt、docs/CLOUD_STORAGE_AND_RUNNER_POLICY.md、腾讯云COS桶、云服务器资产根目录

## 1. 目标与非目标

### 目标
1. 基于既有审计治理磁盘，不重复全盘盘点；删除须核验路径、用途、可恢复性并单独授权。
2. 实现腾讯云COS接入，支持上传、下载、对象列举及SHA-256校验。
3. 按资产类型规划前缀：market-data、research、results、diagnostics、archives、manifests、audit。
4. 长期保存审计信息：Runner审计、磁盘/资产审计、清理操作、COS上传/下载/校验/迁移事件及失败记录；保留时间、对象键、源路径、大小、SHA-256、运行标识和结果，不记录密钥。
5. 代码快照最多保留10个快照单元；优先保留最新、当前部署/Runner/工作流/活动任务引用的快照。超限只生成候选清单；确认无人引用、可从Git SHA重建并经用户明确批准后方可清理。
6. COS接通后直接执行正式资产批量迁移；不做独立小文件试传或试验。上传过程中自动逐文件校验、记录清单和审计结果。

### 非目标
- 不将COS当作POSIX文件系统，不把cos://路径传入Path。
- 不自动删除COS对象或本地正式资产。
- 未验证前不切换生产后端，不修改或重启Runner。
- 不把密钥写入仓库、日志、台账或命令历史。
- 上传成功不代表允许删除本地原件。

## 2. 用户确认与授权边界

用户明确要求开始COS接入，并增加审计信息保存。COS桶为私有、上海地域；Bucket名称已确认为`ashare-research-archive-1550066518`。凭据只通过GitHub Secrets或受控运行环境注入，严禁发送到聊天。

用户明确否决独立小文件试传、试验；COS接通后直接迁移正式资产。迁移程序必须在正式上传过程中自动记录文件清单、大小、SHA-256、目标对象键、时间和结果，并对每个对象进行上传后校验。迁移失败须记录失败审计并可安全重试。本地原件全部保留，任何本地删除均须另行授权。

## 3. 验收标准

- COS SDK加入云端依赖；无配置时明确失败，不回退伪装成本地路径。
- 上传后核验远端对象及SHA-256；下载后重新计算SHA-256。
- 大对象上传使用SDK分块机制；对象列表支持分页。
- 不提供删除能力；filesystem仍为默认，生产路径不变。
- 审计事件可靠写入本地诊断目录；可选复制到COS唯一对象键；日志不含凭据。
- 单元测试覆盖配置、路径穿越、SHA-256、审计写入和SDK调用。
- COS真实连通后直接执行正式资产批量迁移；迁移中自动逐文件校验和留痕，不安排独立试传。
- 迁移范围遵循正式资产保护策略；排除Runner安装目录、活动工作区、Python环境及可重建缓存等不适合迁移内容；未知资产默认保护并先识别。
- 迁移完成后保留本地原件，不自动删除、不切换生产读写后端。

## 4. 风险、隔离与回滚

- COS与本地文件系统语义不同；调用方逐个适配，禁止全局替换路径类型。
- 凭据只从环境变量读取，严禁打印环境变量或客户端配置。
- 网络中断/部分上传通过唯一对象键、SHA-256和远端核验识别；失败不触碰源文件。
- 目标对象已存在且SHA-256一致时记为已完成并跳过；存在但校验不一致时停止该对象处理，不覆盖。
- 保持filesystem默认；适配器未被业务调用时不影响现有路径。
- 本地原件在整个迁移及后续观察期间保留。

## 5. 执行记录

- 2026-12-17：确认专项分支ops/cloud-storage-cleanup已存在；此前记录HEAD为b6845cb333c11ca4da773b4774021b3568374d8c。
- 2026-12-17：读取存储路径、生命周期分类、Runner审计、云存储规范和测试；确认COS后端尚未实现，storage_backend()仅允许filesystem。
- 2026-12-17：已提交COS适配器`ashare/storage/cos.py`、本地追加式审计记录`ashare/storage/audit.py`、单元测试初稿及官方COS SDK依赖；filesystem仍为默认，数据读写调用方尚未迁移。
- 2026-12-17：已核对腾讯云官方Python SDK包名为`cos-python-sdk-v5`，修正依赖声明。
- 2026-12-17：已将Runner存储审计完成事件、COS上传成功及下载校验成功事件接入本地审计日志；可通过`ASHARE_AUDIT_COS_ENABLED=true`启用COS审计复制。失败事件、真实COS连通、Runner依赖部署和测试执行尚未完成。
- 2026-12-17：用户确认COS Bucket为`ashare-research-archive-1550066518`。
- 2026-12-17：根据用户明确要求，将迁移流程调整为“接通后直接正式批量迁移，上传中自动逐文件校验和留痕”，删除独立小文件试传/试验门槛；本地原件保留。
- 2026-12-17：复核专项分支台账、云存储规范及工作流目录；当前未见专用COS接入/迁移工作流。
- 2026-12-17：用户提供GitHub Actions设置截图，确认Repository Secrets已存在且名称为`COS_SECRET_ID`、`COS_SECRET_KEY`；两项更新时间均为上周。用户确认Variables为空。
- 2026-12-17：用户确认CAM子用户已创建，策略`AshareCOSArchiveAccess`已关联；子用户有两组启用中的API密钥，创建日期为12月9日。
- 2026-12-17：发现COS适配器此前只读取`TENCENT_CLOUD_SECRET_ID`/`TENCENT_CLOUD_SECRET_KEY`，与仓库已存在的`COS_SECRET_ID`/`COS_SECRET_KEY`不一致。已在本分支提交兼容修正：优先读取现有`COS_SECRET_ID`/`COS_SECRET_KEY`，并保留旧名称回退，不要求用户重建或改名Secrets。提交：a877197da31a808ff685696e87fa2da2f8500627。
- 2026-12-17：用户确认Repository Variables已添加：`ASHARE_COS_BUCKET=ashare-research-archive-1550066518`、`ASHARE_COS_REGION=ap-shanghai`、`ASHARE_AUDIT_COS_ENABLED=true`。密钥值不经聊天传递。
- 2026-12-17：新增手动触发工作流`.github/workflows/cos-connection-check.yml`，使用既有self-hosted/tenc ent-cloud/Linux/X64 Runner标签，在隔离虚拟环境安装COS SDK，通过HeadBucket做非写入式权限检查，不上传测试文件、不输出凭据。提交：570ca7da7f933cf08e6177046d9407e782403281。
- 2026-12-17：COS适配器凭据变量名兼容修正提交：a877197da31a808ff685696e87fa2da2f8500627。

## 6. 最终结论
- 最终状态：代码接入与HeadBucket连通验证完成；正式迁移阶段未开始
- 合并PR / Merge SHA：PR #63；Merge SHA：5a781926cfd0b140a77c27252c4d005e8c047ff2
- 实际变更：COS SDK适配器、审计事件写入/可选COS复制、Runner审计事件接入、单元测试初稿、COS依赖及云存储规范更新；已兼容仓库现有COS_SECRET_ID/COS_SECRET_KEY名称
- 测试与验收证据：COS SDK安装与HeadBucket非写入式请求成功（Run 49940783257，attempt 2）；对象上传/下载、SHA-256回读、正式迁移及本地单元测试尚未验收
- 对应领域台账最终更新位置：docs/ledgers/08_ENGINEERING_OPS.md（已在专项分支更新）
- 未解决事项：COS对象读写与回读校验、审计复制验证、正式资产清单及批量迁移程序；程序代码快照单独归档至COS的审计与实现
- 关闭日期：未关闭

## 7. 关闭检查
- [x] 用户批准合并（2026-12-17）
- [x] 已核对main最终SHA和实际变更
- [ ] 已完成适用测试，未执行项明确标注
- [x] 已更新对应领域台账
- [ ] 已更新当前状态快照（仅状态变化时）
- [ ] 本台账保留为专项执行记录
- [ ] 已清理临时分支（保留PR、Commit、Run审计证据）
- 2026-12-17：首次由main入口触发COS非写入式连通检查，Run ID：49932603489。Runner接单、专项分支检出、COS SDK安装均成功；失败发生于HeadBucket。日志未输出HTTP状态码和COS错误码，尚不能据此判定密钥或CAM策略问题；未执行任何COS写入。
- 2026-12-17：main入口工作流增加安全异常诊断，捕获CosServiceError并输出HTTP状态码、COS错误码/描述、RequestId、TraceId及资源位置，不输出密钥或请求头。提交：756c24c2ec56ac1a01060407a2e85907707f563a。
- 2026-12-17：按COS自助诊断提示补充CAM Bucket访问权限后，COS Connection Check工作流Run ID 49940783257、attempt 2成功。触发入口为main的workflow_dispatch，触发者Mingo-000；代码从ops/cloud-storage-cleanup检出；执行Runner为/opt/actions-runner。COS SDK安装成功，HeadBucket返回成功，日志确认COS_CREDENTIALS_PRESENT=true、COS_BUCKET_ACCESS=verified、Bucket与Region匹配。未上传对象，未验证GetObject/PutObject/下载回读及SHA-256。
- 2026-12-17：已确认GitHub Secrets为COS_SECRET_ID/COS_SECRET_KEY，CAM子用户ashare-cos-backup已关联AshareCOSArchiveAccess；Repository Variables为ASHARE_COS_BUCKET、ASHARE_COS_REGION、ASHARE_AUDIT_COS_ENABLED。密钥明文未读取或写入日志。
- 2026-12-17：资产清理历史边界按云存储规范记录：GitHub data分支旧原始数据副本及旧清单已按用户授权清理；data分支保留采集工具和说明，reports分支继续承担报告归档。用户确认原始数据已上传云端，但本专项没有重新核验云端对象完整性，不能将其表述为本次COS迁移成果。Runner安装目录、_work/_tool/externals、现有pyc及pip缓存未擅自删除；未知资产默认保护。
- 2026-12-17：用户提出将程序运行代码快照单独归档至COS。确定为后续独立阶段：先识别快照生成机制及快照单元结构，再实现快照归档/校验/恢复流程；不改变业务程序运行位置，不将运行缓存和临时目录混入快照；暂不视为已实现或已上传。
