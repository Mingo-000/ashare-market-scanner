# Python运行环境规范

更新：2026-12-12（北京时间）
生产基线：腾讯云Runner持久化CPython 3.11虚拟环境。

## 1. 当前生产运行方式

- 正式Workflow不依赖每个Job临时执行`actions/setup-python`。
- 各业务Job调用`scripts/activate_cloud_python.sh`，按Runner名称选择持久化环境：
  - `tencent-cloud-runner`
  - `tencent-cloud-runner-2`
- 默认环境目录：`/var/lib/ashare-cloud-assets/runtime/python/{runner-key}/py311-cloud-v1`。
- 脚本检查Python 3.11、虚拟环境配置和对应的`libpython3.11.so.1.0`，并输出关键依赖版本。
- 正式Workflow不自动重建或升级该环境；环境缺失时应停止，不得静默回退到系统Python。
- 仓库当前没有Python运行环境自动安装Workflow；环境准备和升级按云端运维流程单独执行。

## 2. 依赖边界

- 依赖按Workflow职责使用；不在每个Job无差别安装全部可选包。
- 主要依赖包括requests、pandas；不同任务按需使用BaoStock、AKShare、matplotlib等。
- 不执行无边界系统级pip升级；使用当前持久化虚拟环境中的`python -m pip`。
- 调查环境问题时记录Runner名称、Python版本、虚拟环境路径及关键依赖版本。

## 3. 版本升级规则

1. 生产环境继续固定Python 3.11 minor版本；补丁版本更新与minor版本迁移分开处理。
2. Python 3.12及以上版本只做隔离兼容性验证，不承载生产采集、回测、邮件或正式归档。
3. 升级前验证实际依赖导入、重点单元测试和四个正式Workflow的运行契约。
4. 只有测试证据进入工程运维台账并经用户批准后，才切换生产minor版本。
5. 不替换Ubuntu系统Python，不因Runner日志中的工具缓存提示而升级系统解释器。
