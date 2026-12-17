# 云端存储与 Runner 生命周期管理规范

更新日期：2026-12-17（北京时间）
仓库：Mingo-000/ashare-market-scanner；正式代码分支：`main`
状态：腾讯云COS Bucket已创建（私有、上海地域），Bucket为`ashare-research-archive-1550066518`；COS适配器与审计留存模块已合入main。HeadBucket非写入式连通检查已成功；尚未验证对象上传/下载及SHA-256回读，正式资产尚未迁移。filesystem仍为唯一启用后端。

## 1. 当前边界

不购买/挂载新云硬盘，不启用COS运行后端；COS接通后按专项台账直接迁移正式资产，迁移过程中逐文件校验并留痕。本地原件保留，不删除、覆盖或移动现有正式资产；不卸载、注销、重启Runner。

GitHub `main`是唯一正式代码/工作流分支；`data`分支当前仅保留采集工具和说明，旧原始数据副本及旧清单已按用户授权清理。GitHub `reports`仅用于报告归档。

## 2. 资产保留规则

| 相对路径 | 类别 | 规则 |
|---|---|---|
| `current/**` | 权威/正式资产 | 永久保留 |
| `runtime/results/**` | 正式运行结果 | 永久保留 |
| `runtime/research/**` | 研究实验与结果 | 永久保留 |
| `runtime/diagnostics/**` | 诊断与审计证据 | 保留，不按普通缓存清理 |
| `runtime/simulations/**` | 回测/模拟结果 | 永久保留 |
| `runtime/code/<commit-sha>/**` | 不可变代码快照 | 相同SHA复用，不同SHA隔离；不能仅因旧而删除 |
| `runtime/cache/**` | 可重建缓存候选 | 不纳入正式资产迁移；人工确认来源、引用和重建能力后处理 |
| `runtime/tmp/<run-id>/**` | 临时文件候选 | 不纳入正式资产迁移；仅精确run结束后评估 |
| 未知文件/压缩包 | 未知资产 | 默认保护，先识别用途 |

`ashare/storage/lifecycle.py`只做路径分类，没有删除能力。

审计信息属于受保护资产：Runner审计、磁盘/资产清理审计、COS上传/下载/校验/迁移记录及失败事件须长期留存。记录至少包含UTC时间、事件ID、事件类型、对象键/源路径、字节数、SHA-256、运行标识和结果；严禁记录SecretKey、Token或完整环境变量。审计先可靠写入本地`runtime/diagnostics/audit/`，COS可用后再复制到`audit/events/YYYY/MM/DD/<event-id>.json`唯一对象键；本地原件不得因复制成功而自动删除。

## 3. 存储根配置

默认资产根`/var/lib/ashare-cloud-assets`；数据`{root}/current/branch-assets/current/data/data`；代码`{root}/runtime/code`；结果、研究、诊断分别在`{root}/runtime/results`、`research`、`diagnostics`。

Repository Variables（不是Secrets）：
- `ASHARE_CLOUD_ASSET_ROOT`：默认`/var/lib/ashare-cloud-assets`；未来指向已挂载云硬盘路径。
- `ASHARE_DATA_ROOT`、`ASHARE_RESULTS_ROOT`、`ASHARE_RESEARCH_ROOT`、`ASHARE_DIAGNOSTICS_ROOT`：可选覆盖；默认由资产根推导。
- `ASHARE_STORAGE_BACKEND`：当前必须为`filesystem`。
- `ASHARE_STORAGE_REQUIRE_MOUNT`：当前默认`false`；迁移完成后设为`true`。

本轮不设置这些变量，当前路径保持不变。未来切换挂载点前，必须先复制并逐文件校验；切换后启用挂载点强制检查，挂载缺失时程序失败关闭，避免写入系统盘的空挂载目录。

## 4. COS预留边界

COS是对象存储，不是Linux目录，不能将`cos://bucket/prefix`填入filesystem路径。专项分支已新增独立COS对象适配器，但尚未将`ASHARE_STORAGE_BACKEND=cos`接入路径层和业务调用方；当前生产后端仍为filesystem，不能切换COS。

COS Bucket：`ashare-research-archive-1550066518`，私有桶，上海地域。HeadBucket已验证成功；尚未执行对象上传、下载及回读校验。接入时使用独立对象存储接口；不将COS伪装成本地路径。

## 5. COS接入、正式迁移与审计留存

- COS对象前缀：`market-data/`、`research/`、`results/`、`diagnostics/`、`archives/`、`manifests/`、`audit/`。
- 凭据只通过GitHub Secrets或受控运行环境注入；严禁写入代码、日志、台账或聊天。
- COS接通后直接执行正式资产批量迁移；不安排独立小文件试传或试验。
- 正式迁移前由程序生成完整文件清单，记录源路径、目标对象键、文件大小、SHA-256、资产类别、迁移时间和结果。
- 上传过程中自动逐文件校验；支持断点续传和重复执行。目标对象已存在且SHA-256一致时跳过；不一致时停止该对象处理，不覆盖。
- 上传失败写入失败审计事件，可安全重试；审计至少包含UTC时间、事件ID、源路径、目标对象键、字节数、SHA-256、运行标识及结果，不记录密钥。
- 大文件使用SDK分块上传；对象列表支持分页；上传后核验远端对象及SHA-256，下载回读时再次计算SHA-256。
- 本轮迁移范围包括正式数据、研究资料、运行结果、诊断和审计等受保护资产；排除Runner安装目录、活动任务工作区、Python环境、运行工具和可重建缓存等不适合迁移内容。未知资产默认保护，先识别用途。
- 本地原件在迁移后继续保留；不自动删除本地文件或COS对象，不设置自动生命周期删除规则。
- COS迁移完成不代表业务已切换到COS；filesystem仍为默认，生产读写后端切换须单独设计、验证和批准。

## 6. Runner与缓存

程序运行代码快照后续可作为独立归档对象上传COS，业务程序仍在服务器本地运行。实现前先审计现有快照生成机制、快照单元结构和引用关系；只归档可恢复的代码快照，不混入运行缓存、临时文件或活动工作区。保留策略及删除规则须另行审查，未获授权不得清理。

- 主业务工作流设置`PYTHONDONTWRITEBYTECODE=1`和`PIP_NO_CACHE_DIR=1`，减少新增pyc及pip下载缓存。
- 不删除已有pyc、pip缓存、Runner的`_work/_tool/externals`。
- 代码快照按commit SHA复用；不同SHA承担版本隔离和并发安全，不能直接当作重复目录。
- 新增只读Runner审计，读取systemd Runner服务、Listener/Worker进程、Runner安装目录及`_work/_tool/externals/bin`大小、系统盘和资产目录大小。报告写入云端diagnostics，不修改服务、不删除文件。
- 是否停用第二套Runner或清理缓存，必须先基于真实审计报告和运行依赖判断，再单独授权。

## 7. 未来云硬盘迁移门禁

1. 核对主台账、main SHA、云主机/Runner身份、源根目录、目标挂载点。
2. 检查挂载、文件系统、权限/属主、空间；启用挂载缺失失败关闭。
3. 暂停明确列出的写入任务，确认没有运行中任务。
4. 生成源文件清单：相对路径、文件数、总字节数、逐文件SHA-256、目录类别和版本。
5. 复制到目标隔离暂存目录；禁止剪切、覆盖、删除源文件。
6. 目标端重新生成文件清单，逐项比较路径、数量、大小、SHA-256；任一差异即停止。
7. 验证权限、读写、原子写入、并发、空间监控和重启后自动挂载。
8. 只切换Repository Variables，先做只读检查和合成读写测试，再逐个恢复获批工作流。
9. 保留旧副本，观察至少一个完整业务周期；旧副本处置须另行授权。
10. GitHub保留正式代码、必要文档和PR/Commit/Actions审计证据；云端正式数据、研究和运行资产按各自资产策略保留。不得把已清理的GitHub `data`分支副本误认为云端数据的唯一备份。

COS迁移属于对象存储流程，按第5节执行，不能直接套用云硬盘挂载步骤。
