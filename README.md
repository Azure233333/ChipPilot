# ChipPilot 芯航 v1.2 · 一句话生成工程

双击 [chat.cmd](chat.cmd)，打开 **想法建工程**。首次使用可点 **连接或更换 AI** 配置 DeepSeek 等兼容接口。连接成功后，写下想法，点一次 **AI 选型并生成完整工程**。程序会依次完成选型、CubeMX、Keil 5、原理图、PCB 布局、采购清单、布线和检查。无需手选外设或再次确认。选择 **只看方案** 可以先预览，未连接时可使用本机规则。

> 我想要做一个 STM32F103C8T6 最小开发板

这个例子保留指定主控，配 SWD、3.3 V 电源口、启动电阻、复位、去耦和两组 GPIO 扩展排针。无需额外的灯、屏幕或串口。固件可在 Keil 调试器中观察心跳和输入电平。也可只说用途，例如“我想做一个放在桌上看温湿度的仪表”。

**板框自动设计**　不写长宽时，ChipPilot 根据已选器件、接口分区、封装占用和板边余量给出矩形尺寸，生成后重开 PCB 复测。也可以写“做一个最小开发板，尺寸 40 × 50 mm”。如果固定尺寸放不下，程序会给出建议尺寸并保留原有净距要求。

需要先查看布局时，点 **只看方案**，取消自动布线再点 **生成工程底稿**。可以单独下载底稿，或者点 **开始自动布线** 继续。每次布线使用副本，保留现有位置、代码和清单。

- **选型和组合**　STM32F103C8T6 / CBT6、AHT20、按键、24LC256 计数保存、外接 128×64 OLED、USART1 和 0 至 4 路独立红灯或黄绿灯。可用“且”“或”组合温度、湿度和计数阈值。支持范围由器件库、引脚和固件能力共同决定。
- **从同一份方案生成软硬件**　CubeMX 配置与 HAL 源码、Keil 5 工程、嘉立创原理图与 PCB、立创采购表和接线说明。装有可用的 ARMCC 5 时自动编译并导出 HEX。
- **布线和检查**　ChipPilot 分区摆放器件、安排去耦和地过孔，使用本地 A* 搜索铜线路径。嘉立创专业版 CLI 负责绘图、保存、重新打开、DRC 和导出。全程禁用嘉立创自动布线。网表、飞线、铜线连通、丝印或参考地关键检查失败时停止交付。

未布线底稿位于 `idea-runs/Idea-*/Project`，布线结果位于 `idea-runs/Routed-*/Project`。两种 ZIP 请分别解压到不同目录，先读各自的 `START.html`。底稿保留飞线，禁止直接投板。原理图出现 ATTRMATCHCODE 时，按列出的位号检查物料映射、封装和极性。当前原型需要外接稳压 3.3 V。未执行采购、制板或烧录，未完成实验室电气验证。

[新手指南](docs/IDEA-LAB.md) · [验证记录](docs/IDEA-TESTS.md) · [可编辑的多功能方案](examples/idea/combo) · [源码索引](FILES.md)

## 工程设计与回读

ChipPilot 从网表生成可编辑的嘉立创原理图，也可以读取已有工程，在独立副本中修改网络或按 STM32CubeMX 配置调整引脚。生成 PCB 时，ChipPilot 自己计算布局、铜线路径和过孔，嘉立创 EDA 专业版 CLI 负责绘图、保存、导出和检查。**全程不调用嘉立创自动布线。**

## DeepLoop 多轮优化

在 [chat.cmd](chat.cmd) 的「绘图与布线」选择 DeepLoop，开启「AI 辅助布线」。选择在线规划并将请求上限设为 2–6 次，DeepLoop 默认 4 次。每次独立布线后比较 PCB DRC、回流与走线质量，合格候选才可替换当前结果。选择「离线复用 · DeepLoop 多轮 DRC 反馈」可免密钥复现本次建议。

[操作指南](docs/AI-ROUTING.md) · [四轮建议](examples/ai-routing/DeepLoop-Loop.json) · [离线复盘台](examples/studio/index.html)

| DeepLoop | 本地基准 | 四轮反馈后 |
|---|---:|---:|
| 45° 转弯 | 122 | 113 |
| 直段短于 15 mil | 16 | 14 |
| 铜线总长 | 555.329 mm | 555.106 mm |
| 信号顶层比例 | 100% | 100% |
| 地过孔 | 25 | 25 |
| PCB DRC / 飞线 | 0 / 0 | 0 / 0 |

这次真实请求了四轮 DeepSeek。前三轮改善了五条网络，第四轮保留上一版。原理图有三组待核警告。本次没有完成投板、实测或场仿真。

## AI 辅助布线

双击 [chat.cmd](chat.cmd)，进入「绘图与布线」。选择 R1 或 DeepLoop，打开「AI 辅助布线」。

- **在线规划**　点击「设置 API」，选择 DeepSeek，填入密钥并保存。点「测试接口」验证虚拟网络，选择目标后再生成。填写“缩短 [I2C1_SDA] 和 [I2C1_SCL]”可以指定 R1 重点网络。在线测试与在线生成分别会向服务商请求模型，可能计费。
- **离线复用**　策略来源选择对应样例的 DeepSeek 策略。无需密钥或模型联网，依然在副本执行完整的本地寻路、嘉立创检查和重开回读。
- **只看结果**　打开 [离线复盘台](examples/studio/index.html)，选择「R1 · DeepSeek 引导」，对照「R1 · 回环底板」，点击 I2C1_SDA 查看线长和铜线变化。

AI 只接收编号网络摘要、试布统计、目标与偏好文字。方括号内的有效网络名会被替换为编号，其他文字按原样发送。线宽、间距、禁布区、差分组和允许转角仍由本地规则控制。默认关掉 AI，设计输入和操作范围沿用原有流程。新版本将 AI 建议与本地方案比较，走线未改善时保留本地方案。

[API 设置与命令行操作](docs/AI-ROUTING.md) · [测试记录](docs/TESTS.md) · [可复用的策略](examples/ai-routing)

## 已有板体检和补线

打开 [离线复盘台](examples/studio/index.html)，右上角选择「R1 体检 · 断线」。点「下一条」切换飞线和 DRC 定位。切到「R1 · 已补线」，用「对照版本」选择断线板，点击「定位补线」，查看恢复的 3.175 mm 顶层线。共 10 份样例，离线查看无需安装编辑器。

用自己的板时，双击 [chat.cmd](chat.cmd)，打开「绘图与布线」，输出模式选「已有 PCB · 只读体检」。执行检查需要嘉立创专业版 CLI。只读体检在临时副本运行，体检包不含可编辑工程。选择「按基准补线 · 新副本」只能恢复与已验证基准完全对应的一处普通信号或总线直线缺口。不会覆盖原件。

[操作和验收指南](docs/BOARD-CHECK.md) · [故障样例](examples/board-check/README.md) · [复盘与交付](docs/STUDIO.md)

## 工程预检与 PCB 复盘

**首次体验**　解压后双击 [studio.cmd](studio.cmd)，或直接打开 [离线复盘台](examples/studio/index.html)。无需 Python、嘉立创、串口或联网。选择 DeepLoop，输入 `U1.19` 后按回车，点击“定位选中”。选择“DeepLoop · 整理前”作对照，在“只看有变化的网络”中查看 `LED_RUN`。粉色虚线为对照走线。点击“导出网络表 CSV”保存逐网数据。

**处理自己的工程**　安装 Python 3.10+ 和嘉立创 EDA 专业版后双击 [chat.cmd](chat.cmd)。进入“绘图与布线”，选择本机工程，通过“浏览…”选择文件，或直接粘贴路径。先点“只读预检”，确认后点“生成副本并验证”。完成后打开当前 PCB 复盘页，可从右上角导出工程 ZIP。

**交付给队友**　完整解压工程 ZIP，按“先读我.txt”打开嘉立创工程。直接打开 `review.html` 可在离线状态下查看当前板。校验、兼容范围、版本差异与复核项见 [复盘台使用指南](docs/STUDIO.md)。

## 自主布线与验收

[查看扩展口、供电与 SPI 回流对照](examples/design-demo-complex/expected/return.html) · [逐一查看泪滴与接点倒角](examples/design-demo-complex/expected/copper.html) · [规则说明](docs/ROUTING.md)

DeepLoop 的 J3 接口改用四路对称扇出。U5 一侧节距 50 mil，J3 一侧 100 mil。此次调整了 LED、限流电阻和部分去耦电容的位置。相对上版全顶层方案，45° 转向由 136 处降至 122 处，短于 15 mil 的物理直段由 27 段降至 16 段。

同层走线只允许直行或 45° 转弯，禁用锐角分叉。分支的正交内角用同网实心铜斜切。默认倒角目标 8 mil，空间不足的方案会被淘汰。保存后重新校验走线和倒角图元。DeepLoop 本地基准回读 103 处泪滴与 25 处倒角，R1 回读 41 处泪滴与 5 处倒角。每次生成后可在任务目录内打开 `copper.html` 放大查看。


优先走顶层。按关键器件、网络类别和引脚局部密度分配通道。去耦电容电源端作为供电入口，地端就近接地。默认严格检查同层信号平行段的 3W 中心距与跨层信号正交。板边和已声明的安装孔设禁布边界。25 ℃、1 oz 预设须输入实测或经设计确认的电流上限才会加粗，详见规则说明。

入口为 **绘图与布线 → PCB 布线规则**。R1 先按功能分区，再按网络优先级规划主干和分支。程序比较多轮候选，在副本上逐段绘图，重开后检查网表、铜线连通、丝印和底层参考铜。实测 R1 走线总长约 204.58 mm，全部信号走顶层，6 个过孔均为接地过孔。设计文件保存在报告所列的 `route-N` 文件夹中。

[完整规则说明和验收命令](docs/ROUTING.md) · [默认线宽与间距](config/routing.json) · [平行双线示例](examples/routing/parallel.json) · [禁布区阻断示例](examples/routing/blocked.json)

## 复杂工程例子（6 芯片 / 24 器件，测试「生成设计副本」）

**[examples/design-demo-complex/](examples/design-demo-complex/README.md)** 是一套可压力测试原理图副本、`.ioc` 改脚和规则驱动双层布线的真实工程：

- **嘉立创EDA**：`examples/design-demo-complex/EDA/DeepLoop/DeepLoop.eprj3` — STM32F103C8T6 + AHT20 + 24LC256 + W25Q64 + PCF8574T + AMS1117-3.3，另含 6 个电阻、7 个电容、LED、按键、3 个排针；**24 器件 / 22 网络 / 99 个已接引脚 / 130 焊盘**。`PROBE_IN` 故意接 PA7，等待 `.ioc` 把它移到 PB1。
- **STM32CubeMX**：`examples/design-demo-complex/CubeMX/DeepLoop/DeepLoop.ioc` — STM32F103C8T6，I2C1 + SPI2 + USART1 + SWD，7 个带 GPIO Label 的引脚，附带 `Inc/`、`Src/` 生成代码。
- 在 **绘图与布线** 的输入下拉框中选择 **DeepLoop**，工作台自动填入 .ioc 和专用规则。5 轮寻路会花几分钟。
- 新版按 6 区摆放，7 条去耦电源支路均无过孔。回读 22 个网络与 99 个已接引脚一致，PCB DRC 0 组、0 飞线。总铜线 555.33 mm，信号与供电走线全部在顶层，25 个过孔全部接地。SPI2_SCK 顶层直连 3.175 mm，同层两段转角未发现直角或锐角。
- [查看本次工程检查报告](examples/design-demo-complex/expected/engineering.json)。底层为一片连通地铜，2,590 个有效信号采样点均有地铜覆盖。原理图保留 3 组警告，电流、温升与信号完整性需复核。状态为 `review`。

完整器件表、网络、预期、规则说明与命令见 **[examples/design-demo-complex/README.md](examples/design-demo-complex/README.md)**。

**检查范围**　`engineering.json` 区分本地连通、几何预检和待验证的电气条件。未提供完整叠层、载流数据与仿真模型，不作生产签核。

## 第一次使用

1. 在 Windows 上解压完整项目，使用可写目录。准备 Python 3.10+ 和已安装的嘉立创 EDA 专业版桌面客户端。本次实测版本为 4.1.128.eafc08c8。本地设计与离线复用无需安装 Python 第三方包、配置 AI 密钥或连接开发板。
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
| R1 网表生成原理图和双层板 | `python -B -m chippilot.design` | 13 个器件、10 个网络、34 个已接引脚。实测重开为 57 段铜线、6 个接地过孔、0 飞线，原理图和 PCB DRC 均为空。 |
| 网表生成时改网络名 | `python -B -m chippilot.design hardware/ChipPilot-netlist.json --schematic-only --rename PROBE_OUT LOOP_TX` | 导出的 `schematic.net` 中两个相关端点都改为 LOOP_TX，原网表不变。只检查原理图。 |
| 依据固件工程改脚并布线 | `python -B -m chippilot.design examples/reconcile/rerouted.net --ioc examples/reconcile/firmware/Loopback.ioc` | U1 的 PROBE_IN 从 PA7（17 脚）移到 PB1（19 脚）。8 个连接点、0 飞线。教学网表只接 4 根信号线，原理图保留悬空脚警告，预期返回 `review`。 |

## 使用自己的工程

先保存并关闭源工程。在「我的网表或工程文件」粘贴完整文件路径。网表可选嘉立创 `.json` 或 Protel `.net` / `.netlist`。新建图纸支持内置的 10 种物料。工程副本可选 `.eprj3`、受支持的 V3 `.epro2` 或实验性的 `.eprj2`，沿用原有器件库。当前支持单板、单原理图页。

- **只改原理图**　选「仅原理图」，填原网络名和新名称，或展开「按 .ioc 自动调整引脚」。改名和改脚分开执行。PCB 保持原样，需另行同步复核。
- **自动改脚**　目标引脚以 `.ioc` 中同名的 GPIO 标签为准，仅适用于 STM32F103C8T6 / LQFP48 上能明确匹配的独立引线。点击「载入 PA7 → PB1 示例」可直接试用。`.ioc` 只提供目标引脚，还需要能说明器件与连接关系的工程或网表。
- **自动布线**　选择「原理图 + 双层 PCB 布线」。只在空白 PCB 上生成布局。已有板框、布局或走线的 PCB 会触发保护。程序不会清空已有设计。
- **检查结果**　`checked` 表示本次选定范围通过回读和规则检查，`review` 表示需人工复核，`failed` 表示中止。输出是设计草稿。投板前还需复核原理、封装、机械间隙、供电、回流路径和生产规则。

[设计操作与验证细节](docs/DESIGN.md) · [CLI 驱动](docs/LCEDA_CLI.md) · [工程对账](docs/RECONCILE.md) · [文件清单](FILES.md) · [v0.4 说明和历史台架记录](README-v0.4.md)

## 回归测试

```powershell
python -B -m unittest discover -s tests -v
python -B -m chippilot.chat --check
python -B tools/run_cases.py
node --test tests/chat_core.test.js
```

首项使用模拟设备和临时文件，第三项覆盖原接线、硬件改脚、固件方向错误。最后一项需要 Node.js。实际嘉立创读写通过上面的设计案例复验。v0.4 的串口、对账与离线推演仍可使用，设计流程不会烧录固件。
