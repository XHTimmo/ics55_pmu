# 交付与依赖

本仓库原创 RTL、电路、联测脚本、事件表和公开摘要采用 [Apache License 2.0](LICENSE)。同级工程见 [dependencies.txt](dependencies.txt)：调用 AnalogLib、BGR 的模型适配和 LDO 的 ngspice 执行工具；实例化 BGR、VREF、PVD、LDO 及 POR P2，并复用 POR 的 `por_sync`。这些工程的公开原创部分也使用 Apache-2.0。请按 A-IP 固定版本检出。

本地工艺模型、规则、工具和工艺相关物理视图适用各自许可。不要对外分发 `local.mk` 或 `build/`，其中可能有本机路径、模型副本或受限网表。公开数据为工程仿真结果，不是实测、工艺方签核或人身及设备保护认证。
