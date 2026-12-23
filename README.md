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
```# ChipPilot 芯航 v0.5 文件清单

运行与验收见 [README.md](README.md)。本版增加以下设计文件，后半部分保留 v0.4 文件说明和历史数量。

| 文件 | 用途 |
| --- | --- |
| [design.cmd](design.cmd) / [chippilot/design.py](chippilot/design.py) | 从命令行新建工程、修改副本、比对网络及走线、导出报告 |
| [chippilot/eda_source.py](chippilot/eda_source.py) / [hardware/r1-parts.json](hardware/r1-parts.json) | 根据网表组装符号及封装，转换单页设计流 |
| [chippilot/eda/](chippilot/eda/) | CLI 会话公用逻辑、绘图、摆件、写线、检查和预览 |
| [chippilot/routing.py](chippilot/routing.py) | 布局、双层 A* 寻路、铜线几何核验 |
| [tests/test_design.py](tests/test_design.py) / [tests/test_live.py](tests/test_live.py) | 路由、输入保护、会话清理和本机接口回归 |
| [docs/DESIGN.md](docs/DESIGN.md) | 支持范围、示例命令、逐项验收和故障处理 |
| [docs/ROUTING.md](docs/ROUTING.md) | **布线核心工作原理**：紧凑布局、合法空间膨胀、双层 A* 代价、规则表与 `audit_rules()`、美观取舍和边界 |
| [examples/design-demo/README.md](examples/design-demo/README.md) | **真实工程例子**：嘉立创EDA `Loopback-PA7.eprj3`（PA7 故意接错 + 空白 PCB）+ STM32CubeMX `Loopback.ioc`（PB1 PROBE_IN + 生成代码），测试步骤与实测预期 |
| [examples/design-demo/expected/](examples/design-demo/expected/) | 改脚/改名运行的原理图、双层板预览与报告摘要 |
| [README-v0.4.md](README-v0.4.md) | 旧版说明，含对账、规则推演、台架与测试说明 |

首页和本机桥沿用 chat.cmd、chippilot/live.py、chat_template.html、chat_ui.js、chat.css 和 chat.py。design-runs 是本机生成目录，不随源码分发。

---

# ChipPilot 芯航 v0.4 文件清单

共 **163** 个文件。路径均相对于项目根目录。先打开 [README.md](README.md)，或直接体验 [examples/chat/index.html](examples/chat/index.html)（离线）。**v0.4 主线是工程对账**：导入 CubeMX 软件工程 + 嘉立创EDA 网表，核对硬件接线 ↔ `.ioc` 配置 ↔ 固件引脚/初始化；详见 [docs/RECONCILE.md](docs/RECONCILE.md)。**嘉立创EDA CLI 驱动已内嵌**（`chippilot/lceda.py`、`lceda.cmd`、标题旁「嘉立创CLI」说明与页面状态条），详见 [docs/LCEDA_CLI.md](docs/LCEDA_CLI.md)。要检测实物/R1 案例，先看 [docs/HARDWARE.md](docs/HARDWARE.md) 与 `chat.cmd`；只有 F103+4 针 OLED+ST-Link 时看 [docs/BENCH_TEST.md](docs/BENCH_TEST.md)（`bench_flash.cmd` 烧 `bench_oled` 自检镜像）；有 USB-TTL 后按 [docs/USB_TTL_TEST.md](docs/USB_TTL_TEST.md) 烧正式 v0.3 并跑页面检测/实测；可选 AI 见 [docs/AI.md](docs/AI.md)；13 类 MCU 速查见 [docs/MCU.md](docs/MCU.md)。

v0.4 新增：`reconcile.py`（Protel 网表解析、CubeMX 引脚库映射、引脚级对账）、`tests/test_reconcile.py`（14 项）、`/api/project/reconcile`、首页“改完板子，固件还对吗？”主线、两步对账工作台、引脚对账表、`docs/RECONCILE.md`、首页/对账 2 张截图；**内嵌嘉立创EDA CLI 驱动**：`chippilot/lceda.py`、`lceda.cmd`、`tests/test_lceda.py`（5 项）、`/api/lceda/status`、`docs/LCEDA_CLI.md`、工程对账对话框顶部 CLI 状态条（自动定位本机 4.1.128、版本/桥接/会话）；**连接诊断**（ST-Link/DAPLink/串口分类）：`hardware.py` 的 Windows PnP 诊断、`--diagnose`、`/api/hardware/diagnose`、页面诊断卡、`tests/test_hardware.py`/`test_live.py` 新增 2 项、`docs/images/chat-stlink-diagnosis.png`；`project_review.py` 增加 `pinTable`，并把 LCEDA 调用收拢到 `lceda.py`；版本升到 0.4（R1 串口固件/协议仍是 v0.3）。v0.3 保留：`cp_link.c/h` 串口协议/JP1 扫描、`hardware.py`/`live.py`/内置 pyserial、`fake_device.py`、`HARDWARE.md`、可选 AI（`ai.py`、页面填 Key、流式/思考过程）、多 MCU 速查（`mcu_data.py`）、`project_review.py` 工程审阅（`.epro2` 直接解析，`.eprj2/.eprj3` 经内嵌 LCEDA CLI 驱动跑 DRC/BOM/网表）。设备结果截图来自 `--simulated` 模拟设备；Mock AI 截图来自 Mock 服务；真实 DeepSeek 截图（`chat-ai-deepseek.png`、`chat-ai-general.png`、`chat-ai-streaming.png`、`chat-mcu.png`、`chat-mcu-answer.png`）来自真实 API，但串口设备仍是模拟的。

## 入口与清单（11）

- [run_cases.cmd](run_cases.cmd) — 双击运行三个案例

- [README.md](README.md) — v0.4 总览：工程对账主线（两步）、R1 改脚实证、规则速查与验证摘要
- [FILES.md](FILES.md) — 本文件
- [ChipPilot-v0.4-测试报告-2026-12-22.docx](ChipPilot-v0.4-测试报告-2026-12-22.docx) — **本轮测试报告（25 页 Word）**：ST-Link 诊断、LCEDA CLI、F103+OLED 台架自检、USB-TTL 实物链路、回归、问题与修复、原始日志与证据索引
- [chat.cmd](chat.cmd) — 启动本地实物桥 `python -B -m chippilot.live` 并打开聊天页；参数透传（如 `--serial-port COM5`）
- [chat-offline.cmd](chat-offline.cmd) — 打开纯离线聊天页 `examples/chat/index.html`
- [lceda.cmd](lceda.cmd) — 内嵌嘉立创EDA CLI 驱动入口：`lceda.cmd status` / `sessions` / `extract` / `report`（等价 `python -B -m chippilot.lceda`）
- [bench_flash.cmd](bench_flash.cmd) — F103+4 针 OLED 自检镜像烧录入口（默认 SSD1306；参数 `sh1106`；依赖 pyOCD + ST-Link）
- [v03_flash.cmd](v03_flash.cmd) — 正式 v0.3 串口固件烧录入口（`firmware/standalone/prebuilt/chippilot-v0.3-pb1.hex`；ST-Link + pyOCD）
- [demo.cmd](demo.cmd) — 重新计算并打开 v0.1 四场景报告
- [.gitignore](.gitignore)

## 设计说明与截图（41）

- [docs/OPTIMIZATION.md](docs/OPTIMIZATION.md) — 优化、使用步骤、实测与边界
- [docs/COM3-2026-12-22.json](docs/COM3-2026-12-22.json) — 本次 COM3 回环摘要

- [docs/CHAT.md](docs/CHAT.md) — v0.4 工程对账工作台、R1 改脚实证、实物检测/实测、状态表、安全边界与示例
- [docs/HARDWARE.md](docs/HARDWARE.md) — USB-TTL 接线、串口协议、扫描算法、构建/烧录、本地桥 API、限制与排查
- [docs/WIRING.md](docs/WIRING.md) — F103 接线、USART1 接法、实物验收表（含 v0.3 串口验收预期）
- [docs/BUILD.md](docs/BUILD.md) — 主机测试、F103 串口固件构建、集成、聊天页重建与本地桥
- [docs/TESTS.md](docs/TESTS.md) — v0.4 测试结果（当前 140/26，历史 9 套 CDP + 页面填 Key/AI Mock/多 MCU/实时流式/工程对账/真实 DeepSeek）、未验证边界与 v0.1 历史记录
- [docs/AI.md](docs/AI.md) — 可选 OpenAI 兼容 AI：页面内填写 Key / 环境变量两种启用方式、实时流式/停止/思考过程、上下文与隐私、安全边界、排查与验证
- [docs/MCU.md](docs/MCU.md) — 多 MCU 速查、AI 讨论背景、13 类家族摘要、通用软硬件知识与边界
- [docs/RECONCILE.md](docs/RECONCILE.md) — **v0.4 主线**：工程对账做什么、两步流程、Protel 网表 + CubeMX 引脚库映射、引脚级规则、只读边界、LCEDA CLI、验证与未验证项
- [docs/LCEDA_CLI.md](docs/LCEDA_CLI.md) — **内嵌嘉立创EDA CLI 驱动**：自动定位、`lceda.cmd` 命令、headless 抽取流程、页面状态条、只读/安全边界；客户端本体不入包
- [docs/BENCH_TEST.md](docs/BENCH_TEST.md) — **只有 F103+4 针 OLED+ST-Link 怎么测**：接线、烧录、预期屏幕、结果解读、边界与后续 USB-TTL 路线
- [docs/USB_TTL_TEST.md](docs/USB_TTL_TEST.md) — **有 USB-TTL 后怎么测**：PA9/PA10/GND 接线、烧正式 v0.3、`hardware --diagnose/--port`、`chat.cmd` 检测/实测、预期结果与排查
- [docs/images/chat-home.png](docs/images/chat-home.png) — v0.4 首页：一句话定位 + 两步对账 CTA + R1 改脚实证
- [docs/images/chat-ready.png](docs/images/chat-ready.png) — live 页面就绪（模拟设备模式）
- [docs/images/chat-change.png](docs/images/chat-change.png) — 检测到模拟设备 PB1 + JP1 2-3，自动同步并给出 diff
- [docs/images/chat-measured.png](docs/images/chat-measured.png) — 实测 `CP_HIGH_MISMATCH / 2`，与推演一致
- [docs/images/chat-new-match.png](docs/images/chat-new-match.png) — 新固件 PA7 + 2-3 → `MATCH`，实测 `CP_PASS / 10`
- [docs/images/chat-notfound.png](docs/images/chat-notfound.png) — 移除设备后的「未检测到实物」提示
- [docs/images/chat-export.png](docs/images/chat-export.png) — 硬件同步后的确认导出/下载卡
- [docs/images/chat-demo.png](docs/images/chat-demo.png) — 四步离线回环演示
- [docs/images/chat-help.png](docs/images/chat-help.png) — 使用说明与「连接实物（v0.3 可选）」边界
- [docs/images/chat-offline-detect.png](docs/images/chat-offline-detect.png) — 静态离线页点检测只给启动说明，不伪造结果
- [docs/images/chat-mobile.png](docs/images/chat-mobile.png) — 移动端 390×844 检测结果
- [docs/images/chat-mobile-workbench.png](docs/images/chat-mobile-workbench.png) — 移动端实验台与实物检测卡
- [docs/images/chat-ai-enabled.png](docs/images/chat-ai-enabled.png) — AI 解释已开启（Mock 模型）+ 欢迎 `问 AI 当前情况`
- [docs/images/chat-ai-answer.png](docs/images/chat-ai-answer.png) — 自由问题由 AI 软硬件助手解释（Mock 模型）
- [docs/images/chat-ai-context.png](docs/images/chat-ai-context.png) — AI 上下文含实测/模拟摘要，不含 UID（Mock 模型）
- [docs/images/chat-ai-help.png](docs/images/chat-ai-help.png) — 帮助中的可选 AI 状态与开关（Mock 模型）
- [docs/images/chat-ai-deepseek.png](docs/images/chat-ai-deepseek.png) — **真实 DeepSeek** 回复引用模拟设备的 JP1/固件/实测上下文
- [docs/images/chat-ai-general.png](docs/images/chat-ai-general.png) — **真实 DeepSeek** 回答通用硬件问题「板子受潮了先看什么？」（页面填 Key、模拟设备）
- [docs/images/chat-ai-settings.png](docs/images/chat-ai-settings.png) — 页面内填写 API Key 的「AI 解释设置」对话框（空表单）
- [docs/images/chat-ai-streaming.png](docs/images/chat-ai-streaming.png) — **真实 DeepSeek** 流式回答进行中：`正在生成回答… 49 字` 与「停止生成」（模拟设备）
- [docs/images/chat-ai-reasoning.png](docs/images/chat-ai-reasoning.png) — Mock SSE：推理内容实时进入可折叠的「思考过程」面板
- [docs/images/chat-project-review.png](docs/images/chat-project-review.png) — v0.4 工程对账报告：软件 + 硬件网表、主控 U1/STM32F103C8T6、匹配 4/4、PA7/FAN 硬件接但 `.ioc` 未配、引脚对账表
- [docs/images/chat-stlink-diagnosis.png](docs/images/chat-stlink-diagnosis.png) — 连接诊断：真实 ST-Link/V2（VID:PID 0483:3748，无虚拟串口）→ 说明 SWD 不是串口，并给出 USB-TTL（PA9/PA10）方案
- [docs/images/chat-lceda-cli.png](docs/images/chat-lceda-cli.png) — 标题旁「嘉立创CLI」入口弹窗：内嵌状态、`lceda.cmd` 命令、页面用法；明确不需要 ST-Link/串口
- [docs/images/bench-oled-preview.png](docs/images/bench-oled-preview.png) — 自检固件的预期 OLED 屏幕（由实际嵌入的 5x7 字模渲染）
- [docs/images/chat-real-cp-pass.png](docs/images/chat-real-cp-pass.png) — **真实硬件实测截图**：CH340 COM3、ChipPilot-F103-R1 / STM32F103C8T6 / FW 0.3 / IN=PB1、JP1 1-2、回环 CP_PASS 10、与推演一致（无模拟标记）
- [docs/images/chat-mcu.png](docs/images/chat-mcu.png) — 多 MCU 软硬件协同速查（13 类卡片；真实 DeepSeek 页面链路）
- [docs/images/chat-mcu-answer.png](docs/images/chat-mcu-answer.png) — 选中 ESP32 作为 AI 讨论背景后的真实 DeepSeek 回答

## 电路与配置（5）

- [hardware/ChipPilot-F103.svg](hardware/ChipPilot-F103.svg)
- [hardware/ChipPilot-netlist.json](hardware/ChipPilot-netlist.json)
- [hardware/ChipPilot-pinmap.json](hardware/ChipPilot-pinmap.json)
- [hardware/lqfp48.json](hardware/lqfp48.json)
- [config/board.json](config/board.json)

## 改脚对账教学样例（10）

- [方向错误样例](examples/reconcile/wrong-mode/) — 同样四份软件文件，仅将 PB1 初始化改为输出，用于静态检查

- [软件侧](examples/reconcile/firmware/) — Loopback.ioc、Core/Inc/main.h、Core/Src/main.c、Core/Src/gpio.c
- [原接线](examples/reconcile/original.net) 与 [改线后](examples/reconcile/rerouted.net) — 同一输入从 PB1 改接 PA7

## 离线演示（5）

- [examples/chat/index.html](examples/chat/index.html) — **v0.4 工程对账工作台（单文件；静态打开可看 R1 离线推演，经 live 打开可读工程文件/对账）**
- [examples/chat/chat-data.json](examples/chat/chat-data.json) — 对话页同一份数据的可读版本
- [examples/demo/report.html](examples/demo/report.html) — v0.1 四场景离线报告
- [examples/demo/report.json](examples/demo/report.json)
- [examples/demo/cp_map.diff](examples/demo/cp_map.diff)

## 聊天工作台源码（9）

- [chippilot/chat.py](chippilot/chat.py) — 数据构建、HTML 内联与 `--check`
- [chippilot/chat_core.js](chippilot/chat_core.js) — 纯对话状态机与安全约束
- [chippilot/chat_ui.js](chippilot/chat_ui.js) — 对话、实验台、实物检测卡片、同步/对照、AI 开关/卡片/`问 AI：`/设置对话框（页面填 Key、清除、沿用 Key）、**SSE 流式卡片/停止生成/思考面板**、下载与对话框
- [chippilot/chat.css](chippilot/chat.css) — 视觉与响应式样式（含 v0.3 实物卡片）
- [chippilot/chat_template.html](chippilot/chat_template.html) — 页面骨架、CSP 与帮助对话框
- [chippilot/mcu_data.py](chippilot/mcu_data.py) — 13 类 MCU 家族速查数据与边界说明（内联进 chat-data.json）
- [chippilot/project_review.py](chippilot/project_review.py) — 只读工程审阅：CubeMX `.ioc` 规则/`main.h`/`gpio.c`/`main.c`/Keil 对照、页面导入、`.epro2` V3 日志解析、LCEDA CLI DRC/BOM/网表提取
- [chippilot/reconcile.py](chippilot/reconcile.py) — **v0.4 工程对账**：Protel 网表解析、CubeMX 引脚库映射、引脚级对账（匹配/未配置/未连接）、报告合并
- [chippilot/lceda.py](chippilot/lceda.py) — **内嵌嘉立创EDA CLI 驱动**：查找客户端、版本/桥接/会话、headless 打开+只读导出/DRC+强制关会话、`--json` CLI

## v0.1 分析工具（7）

- [chippilot/__init__.py](chippilot/__init__.py)
- [chippilot/__main__.py](chippilot/__main__.py)
- [chippilot/board.py](chippilot/board.py)
- [chippilot/engine.py](chippilot/engine.py)
- [chippilot/report.py](chippilot/report.py)
- [chippilot/report.css](chippilot/report.css)
- [chippilot/reviewer.py](chippilot/reviewer.py)

## 实物检测与可选 AI 主机模块（3）

- [chippilot/hardware.py](chippilot/hardware.py) — 串口枚举、`CP:*` 协议、检测/扫描/实测与 CLI
- [chippilot/live.py](chippilot/live.py) — 只监听 `127.0.0.1` 的本地 HTTP 桥、token 注入、`/api/hardware/*`、运行时 `/api/ai/config|clear`（Key 仅内存）与 SSE `/api/ai/chat/stream`
- [chippilot/ai.py](chippilot/ai.py) — 可选 AI 配置解析、提示词/上下文、OpenAI 兼容调用/SSE 流式解析与 Key 脱敏；`/api/ai/chat` 与 `/api/ai/chat/stream` 的上游实现

## 内置 pyserial 3.5（29）

`chippilot/_vendor/serial/` 为 pyserial 3.5 的未修改副本（BSD 3-Clause；见 [chippilot/_vendor/PYSERIAL-LICENSE.txt](chippilot/_vendor/PYSERIAL-LICENSE.txt)），主机端不需要 `pip install`。

- `chippilot/_vendor/PYSERIAL-LICENSE.txt`（1）
- `chippilot/_vendor/serial/` 根目录（10）：`__init__.py`、`__main__.py`、`rfc2217.py`、`rs485.py`、`serialcli.py`、`serialjava.py`、`serialposix.py`、`serialutil.py`、`serialwin32.py`、`win32.py`
- `chippilot/_vendor/serial/threaded/`（1）：`__init__.py`
- `chippilot/_vendor/serial/tools/`（9）：`__init__.py`、`hexlify_codec.py`、`list_ports.py`、`list_ports_common.py`、`list_ports_linux.py`、`list_ports_osx.py`、`list_ports_posix.py`、`list_ports_windows.py`、`miniterm.py`
- `chippilot/_vendor/serial/urlhandler/`（8）：`__init__.py`、`protocol_alt.py`、`protocol_cp2110.py`、`protocol_hwgrep.py`、`protocol_loop.py`、`protocol_rfc2217.py`、`protocol_socket.py`、`protocol_spy.py`

## 固件（24：v0.3 HAL + GCC 预编译 + bench 自检）

- [firmware/include/cp_map.h](firmware/include/cp_map.h)
- [firmware/include/cp_probe.h](firmware/include/cp_probe.h)
- [firmware/include/cp_i2c.h](firmware/include/cp_i2c.h)
- [firmware/include/cp_link.h](firmware/include/cp_link.h) — **v0.3** USART1 行协议接口
- [firmware/src/cp_probe.c](firmware/src/cp_probe.c)
- [firmware/src/cp_i2c.c](firmware/src/cp_i2c.c)
- [firmware/src/cp_link.c](firmware/src/cp_link.c) — **v0.3** `CP:INFO` / `PING` / `SCAN` / `START` / `STATUS`
- [firmware/standalone/main.c](firmware/standalone/main.c) — v0.3 接入 `CP_Link_Init/Poll`，保留上电自检
- [firmware/standalone/f103c8.sct](firmware/standalone/f103c8.sct)
- [firmware/standalone/stm32f1xx_hal_conf.h](firmware/standalone/stm32f1xx_hal_conf.h)
- [firmware/standalone/stm32f103c8.ld](firmware/standalone/stm32f103c8.ld) — 正式 v0.3 的 GNU ld 链接脚本（含 newlib `end` 符号）
- [firmware/standalone/gcc_stubs.c](firmware/standalone/gcc_stubs.c) — GNU GCC/newlib 链接所需 `_init`/`_fini` 空桩（ARMCLANG 流程不用）
- [firmware/standalone/prebuilt/chippilot-v0.3-pb1.hex](firmware/standalone/prebuilt/chippilot-v0.3-pb1.hex) / [.bin](firmware/standalone/prebuilt/chippilot-v0.3-pb1.bin) — **正式 v0.3 串口固件**（GNU GCC 13.3.1 + CubeF1；5312 B BIN / 15004 B HEX；PB1 映射；**已实机烧录，CH340 COM3 上检测/实测通过：SCAN 1-2 / CP_PASS 10**）
- [firmware/bench_oled/bench_main.c](firmware/bench_oled/bench_main.c) — **v0.4 台架自检**：裸机启动、PB0→PB1/PA7 环回、OLED 文本与 PC13 心跳
- [firmware/bench_oled/oled.c](firmware/bench_oled/oled.c) / [oled.h](firmware/bench_oled/oled.h) — 软件 I2C（PB6/PB7）、SSD1306/SH1106 初始化与 128x64 刷新
- [firmware/bench_oled/regs.h](firmware/bench_oled/regs.h) — 最小 STM32F103 寄存器访问（无 HAL）
- [firmware/bench_oled/font5x7.h](firmware/bench_oled/font5x7.h) — 自检固件用 37 字符 5x7 字模
- [firmware/bench_oled/stm32f103c8.ld](firmware/bench_oled/stm32f103c8.ld) — GNU ld 链接脚本（64K Flash / 20K RAM）
- [firmware/bench_oled/prebuilt/chippilot-bench-ssd1306.hex](firmware/bench_oled/prebuilt/chippilot-bench-ssd1306.hex) / [.bin](firmware/bench_oled/prebuilt/chippilot-bench-ssd1306.bin) — SSD1306 预编译镜像（1831 B；**已实机烧录并读回验证：OLED 0x3C / PB1 PASS**）
- [firmware/bench_oled/prebuilt/chippilot-bench-sh1106.hex](firmware/bench_oled/prebuilt/chippilot-bench-sh1106.hex) / [.bin](firmware/bench_oled/prebuilt/chippilot-bench-sh1106.bin) — SH1106 预编译镜像（1830 B；未实机）

## 构建、测试与模拟设备（19）

- [tools/run_cases.py](tools/run_cases.py) — 验收脚本

- [tools/build_f103.py](tools/build_f103.py) — 构建脚本；源文件已加入 `cp_link.c`
- [tools/build_f103_gcc.py](tools/build_f103_gcc.py) — **GNU Arm GCC + CubeF1** 构建正式 v0.3（不依赖 ARMCLANG/CubeIDE），输出 `firmware/standalone/prebuilt/chippilot-v0.3-pb1.hex/.bin`
- [tools/build_bench_gcc.py](tools/build_bench_gcc.py) — GNU Arm GCC 构建 `bench_oled`（--variant all/ssd1306/sh1106）
- [tools/flash_bench.py](tools/flash_bench.py) — pyOCD 烧录自检镜像（`--dry-run` 可只看命令）
- [tools/test_host.py](tools/test_host.py) — v0.1 主机 C 测试脚本（本轮未重跑）
- [tests/test_chippilot.py](tests/test_chippilot.py) — v0.1 核心 32 项
- [tests/test_chat.py](tests/test_chat.py) — v0.2 数据/页面/导出一致性 13 项（v0.3 断言 + 多 MCU 数据/入口检查）
- [tests/test_hardware.py](tests/test_hardware.py) — **v0.3/v0.4** 协议/端口/检测/扫描/实测/CLI/ST-Link 诊断 20 项
- [tests/test_live.py](tests/test_live.py) — **v0.3/v0.4** 本地桥注入/token/API/无设备/模拟标记/对账诊断 13 项
- [tests/test_ai.py](tests/test_ai.py) — **v0.3 可选 AI**：配置/提示词/Key 脱敏/超时/错误映射 + live 代理、Mock OpenAI 服务、页面运行时配置 + 流式 SSE 29 项
- [tests/test_review.py](tests/test_review.py) — **工程审阅**：`.ioc`/`main.h`/源码/Keil、`.epro2` 结构、页面导入、CLI 结果解析、`/api/project/review*` 9 项
- [tests/test_reconcile.py](tests/test_reconcile.py) — **v0.4 工程对账**：Protel 网表解析、引脚级对账/引脚表、上传 + `.net`、无 STM32/系列不一致、`/api/project/reconcile` 14 项
- [tests/test_lceda.py](tests/test_lceda.py) — **v0.4 内嵌 CLI**：版本解析/查找、状态/缓存、解压会话重试与关闭、`--json status`、`/api/lceda/status` 5 项
- [tests/test_bench.py](tests/test_bench.py) — **台架自检 + 正式 v0.3 预编译**：两个 bench HEX/BIN 与正式 v0.3 的校验和/向量/SP/64K 范围/HEX=BIN、`CP:*` 字符串、接线条目与 OLED 行宽、字模完整性、GCC 构建输入 5 项
- [tests/fake_device.py](tests/fake_device.py) — **v0.3** TCP 协议模拟设备（测试/演示，不是实物）
- [tests/chat_core.test.js](tests/chat_core.test.js) — 对话核心 26 项（Node 18+；含 `aiCandidate` 标记断言）
- [tests/host/stm32f1xx_hal.h](tests/host/stm32f1xx_hal.h) — v0.1 主机 C 测试 HAL 模拟
- [tests/host/test_probe.c](tests/host/test_probe.c) — v0.1 主机 C 测试

**未包含**：厂商 SDK/ARM 编译器、浏览器自动化/CDP 脚本、TinyCC 语法检查 stub、额外的原始台架目录。**附带预编译镜像**：`bench_oled` 自检镜像（GNU Arm GCC 13.3.1；已实机烧录并 SWD 读回 `OLED 0x3C / PB1 PASS`）与**正式 v0.3 串口镜像**（GCC + CubeF1；已实机烧录，CH340 COM3 检测/实测通过）。本次 ARMCLANG 的三组构建用于验证源码，未替换包内镜像。


首项使用模拟设备和临时文件，第三项覆盖原接线、硬件改脚、固件方向错误。最后一项需要 Node.js。实际嘉立创读写通过上面的设计案例复验。v0.4 的串口、对账与离线推演仍可使用，设计流程不会烧录固件。
[FILES.md](https://github.com/user-attachments/files/36765265/FILES.md)
