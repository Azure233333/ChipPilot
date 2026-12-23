[README.md](https://github.com/user-attachments/files/36765216/README.md)
# ChipPilot 芯航 v0.5

ChipPilot 从网表生成可编辑的嘉立创原理图，也可以读取已有工程，在独立副本中修改网络或按 STM32CubeMX 配置调整引脚。生成 PCB 时，ChipPilot 自己计算布局、铜线路径和过孔，嘉立创 EDA 专业版 CLI 负责绘图、保存、导出和检查。**全程不调用嘉立创自动布线。**

## 第一次使用

1. 在 Windows 上解压完整项目，使用可写目录。准备 Python 3.10+ 和已安装的嘉立创 EDA 专业版桌面客户端。本次实测版本为 4.1.128.eafc08c8。设计功能无需安装 Python 第三方包、配置 AI 密钥或连接开发板。
2. 双击 [chat.cmd](chat.cmd)，在浏览器首页点 **绘图与布线**。保留启动窗口，关闭服务可按 Ctrl+C。直接打开离线 HTML 只能查看演示。
3. 先保留「R1 底板」和「原理图 + 双层 PCB 布线」，点 **生成副本并验证**。只想直接生成默认工程也可双击 [design.cmd](design.cmd)。
4. 等待页面显示回读结果。复制工程路径，在嘉立创专业版中打开该 `.eprj3`。移动工程时保留同级 `sch`、`pcb` 等子目录。每次输出到 `design-runs/CP-日期-时间-随机标识/`，保留工程、网表、检查报告和可用的预览图。

若找不到客户端，在项目目录用 PowerShell 执行以下命令。请将第一行换成本机实际安装路径。

```powershell
$env:CHIPPILOT_LCEDA_EXE = 'D:\lceda-pro\lceda-pro.exe'
.\lceda.cmd status
.\chat.cmd
```

## 三个可复现的设计案例

全部命令在项目根目录执行。用 Python 调用时不会弹出暂停提示。

| 案例 | 命令 | 预期结果 |
| --- | --- | --- |
| R1 网表生成原理图和双层板 | `python -B -m chippilot.design` | 13 个器件、10 个网络、34 个已接引脚。实测重开为 70 段铜线、6 个过孔、0 飞线，原理图和 PCB DRC 均为空。 |
| 网表生成时改网络名 | `python -B -m chippilot.design hardware/ChipPilot-netlist.json --schematic-only --rename PROBE_OUT LOOP_TX` | 导出的 `schematic.net` 中两个相关端点都改为 LOOP_TX，原网表不变。只检查原理图。 |
| 依据固件工程改脚并布线 | `python -B -m chippilot.design examples/reconcile/rerouted.net --ioc examples/reconcile/firmware/Loopback.ioc` | U1 的 PROBE_IN 从 PA7（17 脚）移到 PB1（19 脚）。8 个连接点、0 飞线。教学网表只接 4 根信号线，原理图保留悬空脚警告，预期返回 `review`。 |

## 真实工程例子（嘉立创EDA + STM32CubeMX）

想直接用「我的网表或工程文件」测试本功能，请用 **[examples/design-demo/](examples/design-demo/README.md)** 里的真实例子（不是手写缩略夹具）：

- **嘉立创EDA 工程**：`examples/design-demo/EDA/Loopback-PA7/Loopback-PA7.eprj3` — STM32F103C8T6 + 4 针排针，单页原理图 + **空白 PCB**；`PROBE_IN` 故意接在 **PA7（U1-17）**，适合测试按 `.ioc` 改脚和双层 PCB 布线。
- **STM32CubeMX 工程**：`examples/design-demo/CubeMX/Loopback/Loopback.ioc` — CubeMX 实际创建：`PROBE_OUT`=PB0 输出、`PROBE_IN`=PB1 输入下拉、USART1=PA9/PA10；含 CubeMX 生成的 `Inc/`、`Src/`（`Drivers/`、`MDK-ARM/` 未复制，可在 CubeMX 重新生成）。
- **页面操作**：选择「我的网表或工程文件」→ 输出「原理图 + 双层 PCB 布线」→ 本机文件填 EDA 例子路径 → **确保「原网络名/改为」留空**（灰色 `PROBE_OUT` / `LOOP_TX` 只是占位提示；改脚不能和改名同时做）→ 在「按 .ioc 自动调整引脚」里填 CubeMX `.ioc` 路径 → 生成副本并验证。
- **实测预期**：U1 的 `PROBE_IN` 由 PA7（17）移到 PB1（19）；`4 个网络 · 8 个引脚 · 17 段铜线 · 1 个过孔 · 0 条飞线`；板框 1100 × 650 mil、总铜长 1653.5 mil；PCB DRC 0 组、原理图 `CHECKFLOATPIN` 2 组，因此状态为 `review`（需复核，不是失败）。规则审计通过（7/7 mil、最小实测铜间距 8.5 mil、最小中心离板边 115 mil）；其余引脚未接，**不能投板**。
- **改名测试**：清空 `.ioc`，原网络名填 `PROBE_OUT`、改为 `LOOP_TX`；实测 `17 段铜线 · 1 个过孔 · 0 飞线`（总铜长 1645.2 mil），`LOOP_TX` 取代 `PROBE_OUT`。改名与改脚请分开执行。
- **真实 `.ioc` 兼容修复**：CubeMX 生成的 `.ioc` 写 `Mcu.Name=STM32F103C(8-B)Tx`、`Mcu.UserName=STM32F103C8Tx`；`align_gpio()` 现已同时识别两者。若页面仍提示旧错误，请重启 `chat.cmd` 并刷新浏览器。

详细步骤、预期数值、截图索引与命令行复现见 **[examples/design-demo/README.md](examples/design-demo/README.md)**。
布线核心原理、代价函数、规则审计与“美观”取舍见 **[docs/ROUTING.md](docs/ROUTING.md)**（紧凑布局把板框从 2680×1500 缩到 1100×650，铜线总长从 6081 降到 1653.5 mil、过孔 2→1）。

## 使用自己的工程

先保存并关闭源工程。在「我的网表或工程文件」粘贴完整文件路径。网表可选嘉立创 `.json` 或 Protel `.net` / `.netlist`。新建图纸支持内置的 10 种物料。工程副本可选 `.eprj3`、受支持的 V3 `.epro2` 或实验性的 `.eprj2`，沿用原有器件库。当前支持单板、单原理图页。

- **只改原理图**　选「仅原理图」，填原网络名和新名称，或展开「按 .ioc 自动调整引脚」。改名和改脚分开执行。PCB 保持原样，需另行同步复核。
- **自动改脚**　目标引脚以 `.ioc` 中同名的 GPIO 标签为准，仅适用于 STM32F103C8T6 / LQFP48 上能明确匹配的独立引线。点击「载入 PA7 → PB1 示例」可直接试用。`.ioc` 只提供目标引脚，还需要能说明器件与连接关系的工程或网表。
- **自动布线**　选择「原理图 + 双层 PCB 布线」。只在空白 PCB 上生成布局。已有板框、布局或走线的 PCB 会触发保护。程序不会清空已有设计。
- **检查结果**　`checked` 表示本次选定范围通过回读和规则检查，`review` 表示需人工复核，`failed` 表示中止。输出是设计草稿。投板前还需复核原理、封装、机械间隙、供电、回流路径和生产规则。

[设计操作与验证细节](docs/DESIGN.md) · [布线核心工作原理](docs/ROUTING.md) · [CLI 驱动](docs/LCEDA_CLI.md) · [工程对账](docs/RECONCILE.md) · [文件清单](FILES.md) · [v0.4 说明和历史台架记录](README-v0.4.md)

## 回归测试

```powershell
python -B -m unittest discover -s tests -v
python -B -m chippilot.chat --check
python -B tools/run_cases.py
node --test tests/chat_core.test.js
```

首项使用模拟设备和临时文件，第三项覆盖原接线、硬件改脚、固件方向错误。最后一项需要 Node.js。实际嘉立创读写通过上面的设计案例复验。v0.4 的串口、对账与离线推演仍可使用，设计流程不会烧录固件。
