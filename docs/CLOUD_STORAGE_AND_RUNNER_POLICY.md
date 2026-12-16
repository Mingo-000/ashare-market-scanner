# 云端存储与 Runner 生命周期管理规范

更新日期：2026-12-12（北京时间）
仓库：Mingo-000/ashare-market-scanner；正式代码分支：`main`
状态：腾讯云COS桶已创建（私有、上海地域）；专项分支开始实现COS适配器与审计留存模块。filesystem仍为唯一启用后端，正式资产尚未迁移至COS，真实连通性和凭据待核验。

## 1. 当前边界

不购买/挂载新云硬盘，不启用COS运行后端，不迁移数据；COS桶已创建但当前仅作为待接入存储资源，不删除、覆盖、移动现有正式资产、历史数据、报告、研究结果、代码快照、压缩包或Runner目录；不卸载、注销、重启Runner。

GitHub `main`是唯一正式代码/工作流分支；`data`分支当前仅保留采集工具和说明，旧原始数据副本及旧清单已按用户授权清理。用户确认原始数据已上传云端，但云端对象完整性未由本文件或本次文档核对验证。GitHub `reports`仅用于报告归档。

## 2. 资产保留规则

| 相对路径 | 类别 | 规则 |
|---|---|---|
| `current/**` | 权威/正式资产 | 永久保留 |
| `runtime/results/**` | 正式运行结果 | 永久保留 |
| `runtime/research/**` | 研究实验与结果 | 永久保留 |
| `runtime/diagnostics/**` | 诊断与审计证据 | 保留，不按普通缓存清理 |
| `runtime/simulations/**` | 回测/模拟结果 | 永久保留 |
| `runtime/code/<commit-sha>/**` | 不可变代码快照 | 相同SHA复用，不同SHA隔离；不能仅因旧而删除 |
| `runtime/cache/**` | 可重建缓存候选 | 人工确认来源、引用和重建能力后处理 |
| `runtime/tmp/<run-id>/**` | 临时文件候选 | 仅精确run结束后评估；本轮不清理 |
| 未知文件/压缩包 | 未知资产 | 默认保护，先识别用途 |

`ashare/storage/lifecycle.py`只做路径分类，没有删除能力。\n\n审计信息属于受保护资产：Runner审计、磁盘/资产清理审计、COS上传/下载/校验/迁移记录及失败事件须长期留存。记录至少包含UTC时间、事件ID、事件类型、对象键/源路径、字节数、SHA-256、运行标识和结果；严禁记录SecretId以外的密钥内容、SecretKey、Token或完整环境变量。审计先可靠写入本地`runtime/diagnostics/audit/`，COS可用后再复制到`audit/events/YYYY/MM/DD/<event-id>.json`唯一对象键；本地原件不得因复制成功而自动删除。

## 3. 存储根配置

默认资产根`/var/lib/ashare-cloud-assets`；数据`{root}/current/branch-assets/current/data/data`；代码`{root}/runtime/code`；结果、研究、诊断分别在`{root}/runtime/results`、`research`、`diagnostics`。

Repository Variables（不是Secrets）：
- `ASHARE_CLOUD_ASSET_ROOT`：默认`/var/lib/ashare-cloud-assets`；未来指向已挂载云硬盘路径。
- `ASHARE_DATA_ROOT`、`ASHARE_RESULTS_ROOT`、`ASHARE_RESEARCH_ROOT`、`ASHARE_DIAGNOSTICS_ROOT`：可选覆盖；默认由资产根推导。
- `ASHARE_STORAGE_BACKEND`：当前必须为`filesystem`。
- `ASHARE_STORAGE_REQUIRE_MOUNT`：当前默认`false`；迁移完成后设为`true`。

本轮不设置这些变量，当前路径保持不变。未来切换挂载点前，必须先复制并逐文件校验；切换后启用挂载点强制检查，挂载缺失时程序失败关闭，避免写入系统盘的空挂载目录。

## 4. COS预留边界

COS是对象存储，不是Linux目录，不能将`cos://bucket/prefix`填入filesystem路径。代码预留`ASHARE_STORAGE_BACKEND`；目前仅实现filesystem，设置cos会明确报错停止，不会回退写本地磁盘。COS桶已存在，但真正启用前仍须实现对象存储适配器，验证原子发布、对象版本、manifest、SHA-256、并发写入、重试、分页读取和成本，再逐个验证读写调用方。当前未将COS配置为运行时后端，未将正式数据、报告或研究资产上传/迁移至COS。

## 5. COS接入与审计留存\n\n- COS对象前缀：`market-data/`、`research/`、`results/`、`diagnostics/`、`archives/`、`manifests/`、`audit/`。\n- COS SDK使用独立对象存储适配器；禁止把`cos://`当成本地路径。当前filesystem仍为默认且唯一生产后端。\n- 上传采用唯一对象键/版本化策略，保存SHA-256元数据；上传后HEAD核验，下载后重新计算SHA-256。大文件使用SDK分块上传。\n- 先做小样本试传和回读校验，再按manifest分批迁移；每批记录源路径、目标对象键、大小、SHA-256、时间和结果。\n- COS迁移期间保留本地原件；只有逐对象校验完成、业务读取验证通过并取得单独授权后，才可讨论本地副本处置。\n- 当前不开放对象删除接口，不设置自动生命周期删除规则。\n\n## 6. Runner与缓存

- 主业务工作流设置`PYTHONDONTWRITEBYTECODE=1`和`PIP_NO_CACHE_DIR=1`，减少新增pyc及pip下载缓存。
- 不删除已有pyc、pip缓存、Runner的`_work/_tool/externals`。
- 代码快照按commit SHA复用；不同SHA承担版本隔离和并发安全，不能直接当作重复目录。
- 新增只读Runner审计，读取systemd Runner服务、Listener/Worker进程、Runner安装目录及`_work/_tool/externals/bin`大小、系统盘和资产目录大小。报告写入云端diagnostics，不修改服务、不删除文件。
- 是否停用第二套Runner或清理缓存，必须先基于真实审计报告和运行依赖判断，再单独授权。

## 7. 未来云硬盘迁移门禁

1. 核对主台账、main SHA、云主机/Runner身份、源根目录、目标挂载点。
2. 检查挂载、文件系统、权限/属主、空间；启用挂载缺失失败关闭。
3. 暂停明确列出的写入任务，确认没有运行中任务。
4. 生成源manifest：相对路径、文件数、总字节数、逐文件SHA-256、目录类别和版本。
5. 复制到目标隔离暂存目录；禁止剪切、覆盖、删除源文件。
6. 目标端重建manifest，逐项比较路径、数量、大小、SHA-256；任一差异即停止。
7. 验证权限、读写、原子写入、并发、空间监控和重启后自动挂载。
8. 只切换Repository Variables，先做只读检查和合成读写测试，再逐个恢复获批工作流。
9. 保留旧副本，观察至少一个完整业务周期；旧副本处置须另行授权。
10. GitHub保留正式代码、必要文档和PR/Commit/Actions审计证据；云端正式数据、研究和运行资产按各自资产策略保留。不得把已清理的GitHub `data`分支副本误认为云端数据的唯一备份。

COS迁移需要独立对象存储方案，不能直接套用文件系统挂载步骤。
