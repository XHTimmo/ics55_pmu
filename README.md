# ICS55 PMU · 电源管理子系统 · 0.2.0

**自主启动版** 使用 [AON](https://github.com/XHTimmo/ics55_aon)、[LSI](https://github.com/XHTimmo/ics55_lsi)、常开控制器和晶体管级接口，从 AVDD 建立 VAON、生成启动时钟，按实际监控结果释放 VCORE 复位。入口为 [ics55_pmu_system](hardware/pmu_top.sv) 和 [ics55_pmu_front](hardware/island.sp)。请先读[自主启动版集成与验证说明](HARDWARE.md)，不要把旧测试台的 1 MHz 时序用于低速启动岛。

![实际时钟驱动的启动与模式切换](reports/island.svg)

17 组 RTL 实时联测和 17 组 9T 功能网表联测通过，另有 5 组同角宏提取冷启动。独立的 [TT 全晶体管冷启动](reports/cdl_boot.json) 在 699.409 µs 释放复位。**未达到流片放行条件。** 全晶体管测试只覆盖单点启动，未做顶层布局后仿；启动下冲和电流尖峰仍需复核。原有外接常开域版本仍保留如下。

# 0.1.0 兼容路径 · 外部 AON 与事件迭代

[可综合时序控制器](rtl/ics55_pmu.sv)与[模拟连接网表](analog/ics55_pmu.sp)组合 BGR、VREF、固定档位 PVD、LDO、双域 POR P2，增加快欠压检测、内核开关、储能开关和受控泄放。目标为 3.3 V 模拟电源、1.2 V 内核。**工程预览，未放行。** 不依赖 CPU、固件、VCORE 或 CPU 时钟启动模拟链，但依赖独立的常开域。未提供可直接流片的完整 PMU 硬宏。

![四种模式和过载响应](reports/summary.svg)

## 系统必须提供的条件

1. 独立 AON 电源、上电复位和持续运行的 1 MHz `clk_aon`。控制器不能供电自 VCORE。数字控制和模拟端口之间需要跨域电平转换、关断隔离和能快速放掉大栅极电荷的驱动。`core_clk_req` 交给无毛刺门控时钟单元，不要直接与时钟相与。每个目的时钟域单独同步复位解除。
2. `avdd_ok` 是上游独立电源监控，不依赖 BGR 或 LDO；`reference_ok` 必须同时确认 BGR 和 VREF 建立。`core_empty` 确认内核端无外部预偏置。测试台以 2.999 V、1.14–1.26 V 和 <100 mV 判定；这些监控在本版为外部接口，尚无实体实现。上电不得超出各 IP 额定电压。
3. `reverse_trip` 用于外部电源接管前的互锁，`short_trip` 可接常开硬件过流告警。已运行的 10 Ω 过载测试不强制 `short_trip`，由新快检测器和 PG/POR 实际输出触发。外部强驱必须先请求隔离并等开关断开；未覆盖运行中无预告的双源竞争、负电压或芯片引脚反接。
4. `sense` 接 AVDD 的 30 kΩ / 10 kΩ 外部分压，固定 PLS=1，以 2.87/2.70 V 为名义上升/下降点。该 PVD 只能在参考可用时工作，不能替代独立上游监控。`store` 接串联 4.7 Ω 的 470 nF 电容至地，**不能接到 `raw` 或 `core`**。`core` 是开关后内核端，验证使用 100 pF 和 1 MΩ，模拟核心负载约 10 mA 峰值，低偏置时不超过 100 µA。电容开关本身也有电阻，此组合要在实际负载及板级寄生下复核。

## 1. 自主冷启动与复位

`aon_reset_n` 或 `avdd_ok` 拉低会异步关断并保持隔离。上游电源恢复后，用 AON 时钟同步解除控制器复位，先给 BGR 110 周期建立并检查 `core_empty`。使能 VREF 后至少等 25 周期且要求 `reference_ok`。再使能 PVD 至少 20 周期，要求 `pvd_good` 和内核无预偏置。随后使能 LDO 及两个开关，保持负载隔离。**POR 只约束复位释放，不作为 LDO 启动条件。**

LDO 建立至少 100 周期，PG、POR 输出和 `core_uv_n` 有效后才请求核心时钟，继续隔离并保持复位 16 周期。随后允许解除隔离，`core_reset_n` 经过目的时钟的两级同步器才拉高。没有目的时钟时不能开始 CPU 执行。`mode_valid` 表示 AON 状态稳定，不代表 CPU 已完成复位释放。

典型 0–10 µs 线性上电联合仿真：120.5 µs 启动 VREF，145.5 µs 启动 PVD，165.5 µs 启动 LDO，265.5 µs 请求 CPU 时钟，281.53 µs 释放复位。该时序采用 50 MHz 测试 CPU 时钟。不是 CH32V103 的 16–44 ms 复位持续时间保证；如需兼容，由系统另行规定并校验保持时间。

## 2. 低功耗状态

| `mode_req` | 模式 | 核心时钟请求 | LDO / 隔离 | 恢复 |
|---|---|---|---|---|
| 00 | RUN | 开 | 正常 / 解除 | 正常运行 |
| 01 | SLEEP | 关 | 正常 / 解除 | 唤醒后请求时钟，保留上下文 |
| 10 | STOP | 关 | 低偏置 / 隔离 | 先恢复正常偏置，等 20 周期再解除隔离与请求时钟 |
| 11 | STANDBY | 关 | 断开内核及储能，复位拉低，VREF、PVD、LDO 关闭 | 冷启动，不承诺核心状态保持 |

`mode_req`、`idle_ack` 和 `clear_fault` 使用 AON 同步邮箱。请求后 PMU 拉高 `quiesce`。系统需先完成存储器事务、降低负载并确认 `idle_ack`，才允许停钟或切换电源。无需 CPU 时钟即可通过 AON 接收唤醒。`wake` 是经过两级同步的电平，请保持至少三个 AON 周期或使用外部事件锁存。唤醒后原请求不会自动重复，下一次请求前须回到 00。STOP 的状态保持还需 SRAM 保持电压验证。STANDBY 不包含 VBAT 和 RTC。

[TT 空载模拟域窗口平均电流](reports/power.csv)：RUN 331.0 µA，SLEEP 331.1 µA，STOP 318.3 µA，STANDBY 223.8 µA。包含板级分压和各模拟支路，不含 AON 数字逻辑、时钟树、开关驱动器或 CPU 的功耗。SLEEP 的收益来自数字停钟，不能由该模拟电流证明。BGR、快检测器和泄放仍有开销，尚未达到深睡低漏电目标。

## 3. 异常保护

`pg` 指示 LDO 输出，`por_n` 指示开关后的内核及 IO 复位，`core_uv_n` 来自[独立快检测器](analog/ics55_core_guard.sp)。运行期间任一失效会异步拉低复位、隔离、关闭开关，AON 时钟恢复后进入故障锁定。AVDD 丢失直接强制冷启动。故障解除、内核端低于阈值且 AON 发出 `clear_fault` 后才重试。启动和卸载握手有 260 周期超时。短路电流仍由 LDO 本体限制，系统不提供热关断或长时短路保证。

`reason`：1 轨道建立超时，2 参考失效，3 电压监测异常，4 内核/PG/POR 失效，5 外部短路，6 反向供电互锁，7 预偏置，8 卸载超时。多个异常并发时按类别优先级记录，不表示最早的物理原因。`phase` 编码见 [RTL](rtl/ics55_pmu.sv)。

- [早期过载反例](reports/history/no_fast_guard.csv)：只看 PG 和 POR 时，10 Ω 过载使复位前最低电压降至 1.045 V。加入快检测器后 [TT 联测](reports/cosim.csv) 约 56 ns 撤销复位释放，最低有效电压约 1.136 V。1.10 V 是项目筛查阈值，实际数字时序下限和复位树延时需另行核定。
- [反灌对照](reports/unprotected.csv)：电容绕过隔离开关时，电源下降导致约 334–361 nC 回流。[隔离版](reports/loss.csv) 的 9 组测试均小于 0.015 nC。这里积分的是外部 AVDD 电源的净回流，不是所有局部支路的电荷。AVDD 丢失时储能电容仍可带电，下次冷启动前通过 `dump` 泄放。不能依靠大阻值栅极泄放电阻替代主动关断。
- [预偏置](reports/reverse.csv)：开关断开，AVDD 为 0 或 3.3 V，强制核心从 0 升到 1.32 V，检查稳态 AVDD 回流与 LDO 端电压。测量包括 POR 和内核泄放，强驱端不等价于零漏电。

## 4. 验证方法

- [正常前仿](reports/normal.csv)和[五角联测](reports/pex.csv)：BGR、VREF、PVD、LDO、POR P2 五个宏使用原理图或同角降阶网表，新增开关和快检测器始终为原理图。TT/3.3 V/27 °C、SS/3.0 V/−40 °C、FF/3.6 V/125 °C，预设控制时序，覆盖 9.99 mA、90 µA 换载及关断。未提取宏间走线。
- [快检测器](reports/guard.csv)：5 MOS 角 × 3 电压 × 3 温度。参考 1.2 V，输出 30 fF，下降斜率 1 V/µs，半电源交点约 1.143–1.149 V。该单元消耗约 71–130 µA，未做失配与版图验证。
- [RTL 与 ngspice 反馈迭代](cosim.py)：TT、3.3 V、27 °C。Icarus 输出使能边沿并生成 PWL；ngspice 产生监测信号，回送 RTL，只有前后两轮实际模拟驱动完全一致才接受。初始时序猜测不作证据。接口采用 20 ns 量化、50 ns 输出延迟，快检测器另加 10 ns 接收延迟；[事件表](reports/events)以 ns 保存。0.5 µs 边沿、10 Ω 过载仅代表指定激励。此方法不是连续时间联合求解，亚采样毛刺、真实驱动与亚稳态须额外检查。
- 七个 TT 场景：四模式、非单调供电、完整掉电重启、过载锁定与恢复、欠压重启、带电预偏置、外部强驱互锁。对所有最终监测事件执行 RTL 和 Yosys 通用综合网表逐事件回放。无 SDF、时钟树或目标库 STA。额外 RTL 测试覆盖 AON 与 CPU 同时停钟时的故障撤销、握手超时和重试。

## 复建

从 [A-IP](https://github.com/XHTimmo/A-IP) 递归检出 [固定版本](dependencies.txt)。本目录 `make test` 仅依赖同级 POR 同步器、Python 3.10+、GNU Make、Icarus Verilog 和 Yosys。按 `local.mk.example` 配置工艺环境，使用指定的 POR P2，不要覆盖开发分支中的验收快照。

```sh
# 在主库根目录，先配置各工程的 local.mk
for ip in bgr vref pvd ldo por; do make -C ics55_$ip pex || exit 1; done
make -C ics55_pmu verify JOBS=6
make -C ics55_validation pmu-audit
```

单项入口：`rtl`、`synth`、`replay`、`normal`、`pex`、`reverse`、`loss`、`negative`、`guard`、`cosim`。PMU 的 `pex` 使用已有的同级提取结果。新结果保存在 `build/reports/`；公开报告不自动覆盖。独立审计需要原始本地波形，`pmu-gate` 在边界电路和版图未验收前返回非零。

**未关闭项**：独立电源、AON 复位/时钟及模拟监控、低压隔离与电平转换、开关大栅极驱动、快保护及新增器件的版图/寄生、整片电源完整性、上游 ERC、全角异常验证、POR 快速跌落及签核。该预览不承诺完全片内、无外部支持的自举或任意异常保护。许可见 [Apache-2.0](LICENSE) 和 [NOTICE.md](NOTICE.md)。
