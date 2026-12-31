# 0.2.0 自主启动岛

**仅 AVDD 供电、不需要外部启动时钟或 CPU 固件的混合信号工程预览。** 这是一个组合 IP，不是整块可流片的 GDS。冷启动测试中没有给 `clk`、`valid`、`rst`、`refok`、`emptylv`、`pgok`、`porlv` 或 `uvok` 注入理想健康信号。仍需外部分压、电容及串联电阻、静态修调位和系统请求。数字岛耗电、互连和复位树未签核。

## 接入顺序

1. 综合 [hardware/pmu_top.sv](hardware/pmu_top.sv)、[rtl/pmu_island.sv](rtl/pmu_island.sv)、`rtl/ics55_pmu.sv` 和同级 POR 的 `rtl/por_sync.v`。顶层 `ics55_pmu_system` 把 34 脚黑盒 `ics55_pmu_front` 连接到数字控制器。数字标准单元必须使用 `aon/g` 供电，不能接 `vcore`。`make island-replay` 用 Yosys 核对两侧端序、反馈、修调位和隔离极性。
2. 模拟端用 [hardware/island.sp](hardware/island.sp) 绑定黑盒。加载 `hardware/bridge.sp`、`analog/ics55_pmu.sp`、`analog/ics55_core_guard.sp`、AON 的 `views/boot.sp` 和各 IP 网表。所需模块版本见 [hardware/dependencies.txt](hardware/dependencies.txt)。`assembly.py` 展开相同实例到联测夹具，不把 `hardware/fixture.sp` 中的行为源作为电路交付。调试节点 `bg`、`ref` 不应额外带载。
3. `avdd/g` 目标 3.0–3.6 V，`sense` 接 AVDD 的 30 kΩ / 10 kΩ 分压，`store` 经 4.7 Ω 串接 470 nF 至地，禁止直接跨接 `raw`。`vcore` 负载按 100 pF 和 1 MΩ 评估，满载加 121 Ω 支路。`trim[4:0]` 是 AVDD 域稳定绑定位，低位先接。TT 示例为 23；测试角码来自上游 BGR 标定表，实物需验证修调存储器的上电默认值。标定码不能依赖复位后的 CPU。
4. `mode_req[1:0]`、`idle_ack`、`clear_fault` 使用已同步的 AON 邮箱；`wake` 应保持到控制器接收。停钟前确认内核已卸载。`takeover` 为外部强驱接管前的请求，`external_short` 为可选额外过流告警，不使用时拉低。禁止未提前互锁的双源竞争。`isolate` 是 AON 域高有效隔离请求，`core_data_allowed` 是核心域高有效许可，实际跨域数据仍需按位加入隔离单元。
5. `core_reset_n` 为核心域低有效复位，`boot_clock` 是核心域低速启动时钟，不是目标 80 MHz 系统时钟。CPU 时钟切换、CDC、常开唤醒锁存、复位树延时、完整 SRAM 保持及 VBAT 不在本轮签核范围。`fault`、`phase`、`reason`、`mode_valid`、`mode`、`quiesce` 含义沿用兼容控制器。

## 自举与保护

AVDD 直接启动带隙及 3.3 V RC 振荡器。AON 监控器在 VAON 关闭时也有电源。它根据 AVDD 与 BGR 的比例产生 `avvalid`，经延迟和独立参考缓冲建立 VAON。`window_ok` 同时要求 VAON 达到比较点；释放路径增加 RC 闭锁，撤销不等待该延迟。OD33 接收器将 AVDD 域监测信号送入 1.2 V 域；交叉耦合升压器和四级栅极驱动器控制供电、隔离和储能泄放。CPU 复位有直连的低压复位钳位。所有接口见 [bridge.sp](hardware/bridge.sp)。

`pmu_island` 按 25–60 kHz 设计。复位同步后等待 7 个周期，使能主参考，3 周期后确认参考有效，开启 PVD，3 周期后确认电源及核心无预偏置，随后开启 LDO 和开关。至少再等待 7 周期，确认 PG、POR 和快速检测器通过后先请求启动时钟，连续确认 3 周期并经核心域两级同步才解除复位。正常时钟使能在下降沿锁存。故障撤销优先于正常时钟脉宽。异步安全及动态负载仍需用实际单元和布线复核。

在 [初版 0.1 µs 快上电](reports/history/early_overlap.csv) 中，VAON 尚未建立时开关与放电控制端出现重叠，三组最高 2.36 V，虽然最后都能启动，仍判定失败。增加 RC 释放闭锁后，三组 `max(min(Vswt,Vdump))` 均低于 46 mV。该指标不等价于器件级瞬态应力或零漏电保证。

## 测量层次

| 检查 | 证据与适用范围 |
|---|---|
| [RTL + 晶体管前端](reports/island.csv) | 17 组。冷启动为 SS/3.0 V/−40 °C、TT/3.3 V/27 °C、FF/3.6 V/125 °C，各扫 0.1、10、100 µs 上升。另测 TT 非单调上电、四模式、欠压、掉电、10 Ω 过载、核心预偏置、外部接管和负载切换 |
| [同角提取冷启动](reports/island_pex.csv) | TT、3.3 V、27 °C、10 µs 上升，七个宏使用 typ/cbest/cworst/rcbest/rcworst 同角降阶网表。启动 RC、桥、开关、快检测器和宏间连接仍为原理图级 |
| [9T SVT 功能网表 + 晶体管前端](reports/mapped.csv) | 17 组重新在线联测。Yosys 映射控制器为 437 个标准单元，含 77 个寄存器。Verilator 使用 Liberty 功能模型，不是时序或晶体管模型 |
| [端口事件](reports/island_events) | 22 组，含每次逻辑变化的时间、输入和预期输出。Icarus 逐项比较 RTL 与 9T 功能输出。为避免零延迟竞争，回放重排时间间隔，不视为 SDF 验证 |
| [理想时钟 STA](reports/island_timing.csv) | 60 kHz，16 个 NLDM 角，寄存器路径最小 min/max 余量约 0.0677 / 8329 ns。未覆盖布线、失效时钟、所有异步端口和复位树 |

实时仿真在 ngspice 接受采样点后读电平，Verilator 只接收转换后的 AON 数字引脚并决策。测试台把输出按 VAON 电平、1 ns 延时和 2 ns 斜率驱动接口。模拟主时钟和核心时钟来自 LSI，没有第二条测试台 CPU 时钟。外部测试请求用于负载、唤醒、清错及强驱互锁，不在冷启动窗口替代电源控制。

典型上电 10 µs，第一次 `cpu_reset` 高于 0.8 V 为 699.82 µs；五角约 707.65–708.83 µs。冷启动时间从 AVDD 斜坡起点计算。过载在 1150 µs 施加，约 48.7 ns 后复位输出跌过 0.8 V，复位有效前最低核心电压约 1.142 V。1.10 V 为项目筛选线，不是芯片最低工作电压承诺。外部接管依赖预告；失效后由 AON 清错或供电恢复重启。与 MCU 规格要求的毫秒级上电保持、全部故障角和设计裕量仍需单独比对。

[四模式电流](reports/island_power.csv)来自 TT 的 AVDD 时间积分。RUN/SLEEP/STOP/STANDBY 为 520.5/520.4/507.6/457.3 µA。含 AON 60 kΩ、10 pF 等效负载及模拟供电路径，不含真实数字开关电流、CPU 和存储器。**未达到深睡功耗目标。**

## 全晶体管冷启动

[TT 单点报告](reports/cdl_boot.json)��� ngspice 44.2 完成 900 µs 瞬态，12,807 个样点。AVDD 在 10 µs 内上升至 3.3 V，27 °C，修调码 23。顶层唯一独立源为 AVDD；数字岛采用 437 个映射单元与一个隔离反相器的 9T SVT CDL，共 4,528 个数字 MOS 实例，电源和井接 `aon/g`。没有 Verilator 回调、理想数字驱动、启动时钟或预置初始条件。VAON 仅保留 10 pF 去耦，移除了联测中的 60 kΩ 数字等效负载。

- 常开复位在 10.637 µs 越过 0.8 V，VREF、PVD、LDO 命令依次在 243.123、319.167、395.214 µs 有效。LSI 测得 39.450 kHz，首个 CPU 时钟沿在 598.011 µs。第 5 个上升沿后，复位在 **699.409 µs** 越过 0.8 V，距 RTL 混合仿真的 699.818 µs 约 0.409 µs。复位释放后 VCORE 最低 1.20185 V。
- 低压数字电源在常开复位有效后最低 1.1581 V。但在启动前段出现 **−31.85 mV** 下冲；LDO 与大开关使能附近的 AVDD 瞬时电流峰值 **122.95 mA**。700–900 µs 空载窗口平均输入电流 500.59 µA。峰值为理想电源条件下的仿真采样最大值，并非持续负载能力，需结合引线、封装、板级阻抗和实际去耦复核。
- 该项是单点全晶体管原理图前仿，未包含 CPU 本体、标准单元互连寄生或高低温全角负载。频率、电压筛查合格不能覆盖电源完整性、复位释放恢复移除或器件可靠性。

## 复建

从 A-IP 递归检出，按 `local.mk.example` 配置 ngspice 44.2 共享库、Verilator、Yosys、Icarus、OpenSTA 及本地授权 PDK。先在同级 BGR、VREF、PVD、POR P2、LDO、AON 和 LSI 生成 `make pex` 产物。请不要用不同 POR 版本替换 P2 归档。

```sh
make test              # 公开视图、事件回放和 Yosys 顶层检查，无需 PDK
make live              # 17 组原理图，实时 RTL 闭环
make live-pex          # 5 组同角提取网表
make island-map        # 映射、16 角 STA、功能回放
make live-mapped       # 9T 功能模型在线闭环
make island-verify     # 上述检查、复建证据摘要和图表
make cdl               # 本地授权标准单元绑定，仅生成网表
make cdl-boot          # 单独运行全晶体管冷启动，耗时长，不计入上述 39 组
make cdl-check         # 检查已完成的本地全晶体管轨迹
```

`hardware/transistors.py` 重新生成网表并与本机运行的 `boot.cir` 比对后才复算结果。`make cdl-boot` 独立于 `island-verify`，本机报告在 `build/reports/cdl_boot.json`。保留原始波形和日志，切勿把含 PDK 定义的生成网表公开。

**系统签核阻断**：AON、BGR、PVD 和 LDO 仍有默认 ERC 提示；启动支路、快保护、跨域桥和功率开关尚无完整布局后仿；常开岛真实供电瞬态、复位树和可靠性尚未签核。保留 [旧版本](README.md) 的理想接口事件回放，不能用旧版本功耗或启动时间代替本版数据。
