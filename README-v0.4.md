# ChipPilot 芯航 v0.4 · STM32 软硬件工程对账

**先体验改脚对账**　打开 [离线页面](examples/chat/index.html)，点「导入工程，开始对账」，展开「试试改脚对账」。原接线覆盖 4/4。切到 PA7 后，点「只看待核对」即可定位 PA7 与 PB1。导入自己的工程请双击 `chat.cmd`。

[优化与复验记录](docs/OPTIMIZATION.md) · [教学样例](examples/reconcile/)

**改完板子，固件还对吗？** 导入 CubeMX 工程（`.ioc` + `Core` 源码 / Keil）和嘉立创EDA 网表/工程，核对 **硬件接线 ↔ `.ioc` 配置 ↔ 固件 `main.h` / `gpio.c`**；找出改脚、改板或忘记重新生成代码后的不一致。R1 改脚推演 + 串口实测作为验证案例保留，可选 AI 用来解释对账结果、回答通用软硬件问题。

## 三个可运行案例与目标验收表

**安装**　下载仓库并完整解压，安装 Python 3.10 或更高版本，确认 `python --version` 能显示版本。三个静态对账案例使用标准库和项目自带的 F103 引脚表，无需连接硬件、配置模型或安装 EDA 客户端。

**运行**　Windows 可双击根目录的 `run_cases.cmd`。也可在项目根目录打开终端执行以下命令。

```powershell
python -B tools/run_cases.py
```

| 案例与目标 | 单独运行命令 | 软件目录 + 网表 | 预期结果 |
|---|---|---|---|
| 1 验证正常设计 | `python -B tools/run_cases.py 1` | `firmware` + `original.net` | 覆盖 4/4，0 错误，0 警告。PB1 输入一致 |
| 2 定位改脚遗漏 | `python -B tools/run_cases.py 2` | `firmware` + `rerouted.net` | 覆盖 3/4，0 错误，2 警告。PA7 未配置，PB1 未连接 |
| 3 发现固件初始化错误 | `python -B tools/run_cases.py 3` | `wrong-mode` + `original.net` | 覆盖 4/4，1 错误，0 警告。PB1 在 .ioc 中为输入，gpio.c 却设为输出，报告 gpio-mode-mismatch |

**怎样判断是否通过**　脚本调用项目实际解析器，核对覆盖率、具体引脚状态与错误或警告代码。三个结果都符合预期时显示 `3/3 PASS`，退出码为 0。后两个案例故意引入错误，工具能准确定位才算通过。任一结果不符时返回非零退出码。

**页面演示**　双击 `chat.cmd`，进入「导入工程，开始对账」。所有输入在 `examples/reconcile` 下。按表格选择软件目录，等解析完成，再选择对应的 .net 文件，主控填 `U1`。选择文件后如未自动执行，点「开始引脚级对账」。案例 2 可沿用第一次的软件目录，只换网表。案例 3 先清除报告，再选 `wrong-mode` 和原网表。用「只看待核对」定位问题，可下载 JSON 或 CSV 保存证据。

这些文件是精简测试样例，仅供静态解析，请勿烧录。它们验证工程对账功能。参赛演示还需单独展示真实嘉立创 EDA 工程接入和模型调用记录。

> **v0.4 改了什么**：把主线从“功能很多的聊天工作台”收敛为 **工程对账**——首页直接说明它解决什么问题；`工程对账` 工作台分两步：① 软件工程（软件自洽）② 可选硬件工程（引脚级对账）。`project_review.py` 继续做文件解析；新增 `reconcile.py`（Protel 网表解析、CubeMX 引脚库映射、引脚级对账）、`/api/project/reconcile`、页面引脚对账表；R1 改脚演示、多 MCU、实时 AI 等保留为验证案例/扩展能力。详见 [docs/RECONCILE.md](docs/RECONCILE.md)。
>
> **先说清楚状态与边界**：工程对账与 C 源码/Keil 解析已在测试夹具、真实 `.epro2`、本机 CubeMX 引脚库与真实 LCEDA CLI 示例工程上验证；**本机仍未找到真实 CubeMX `.ioc` 工程，也没有“带 STM32 的完整 EDA 工程”做真实双端引脚对账**。**R1 串口链路已在真实 F103 上跑通**：CH340 COM3 → `ChipPilot-F103-R1 / STM32F103C8T6 / FW 0.3 / IN=PB1`，JP1 扫描 `1-2`，回环实测 `CP_PASS` 10 次，页面检测/实测与推演一致；ST-Link + OLED 的 `bench_oled` 台架自检也已实机通过（OLED I²C 0x3C / PB1 PASS）。完整硬件/烧录边界见 [docs/TESTS.md](docs/TESTS.md)、[docs/HARDWARE.md](docs/HARDWARE.md) 与 [docs/USB_TTL_TEST.md](docs/USB_TTL_TEST.md)。截图里模拟设备/模拟 AI 均明确标注，不是实物或真实模型。


>
> 可选 AI 此前已用**真实 DeepSeek API** 验证（2026-12-22；含页面填 Key、通用知识、多 MCU 对比、实时流式与 `reasoning_content`）；本机没有 Ollama / OpenAI 服务，它们与其它兼容端点仍只用 Mock 测试。默认不配置 AI 时全部本地规则可运行。详见 [docs/AI.md](docs/AI.md)。

![v0.4 首页：改完板子，固件还对吗？——导入工程，开始对账 / 看 R1 改脚演示](docs/images/chat-home.png)

> 首页主线：左侧一句话 + 两步对账 CTA + 对账案例；右侧是保留的 R1 改脚实证（验证案例）。

## v0.4 主线：工程对账（两步）

### 30 秒看懂

1. **导入软件工程**：CubeMX `.ioc` + `Core/Inc/main.h`、`Core/Src/main.c`、`Core/Src/gpio.c`，可选 Keil `.uvprojx`。可以选文件/目录/ZIP/拖入，或粘贴本机路径（只在本机解析，不上传外网）。
2. **软件自洽对账**：`.ioc` 的引脚/标签 ↔ `main.h` 宏 ↔ `gpio.c` 的 `HAL_GPIO_Init` 方向/上下拉 ↔ `main.c` 初始化/主循环 ↔ Keil 芯片/源文件。
3. **加硬件工程（可选）**：嘉立创EDA `.eprj2/.eprj3`（本机 LCEDA CLI 只读打开，跑 DRC/BOM/网表）或导出的 Protel `.net` 网表。
4. **引脚级对账**使用本机 CubeMX 引脚库解析封装脚号。STM32F103C8Tx / STM32F103C8T6 还可使用内置 LQFP48 表。有多个主控候选时，填写位号后重试。
   - 硬件接了网络、但 `.ioc` 没配置这个脚 → 警告（例如 `PA7/FAN`）；
   - `.ioc` 配了 GPIO/外设脚、但硬件网表没连接 → 警告；
   - 两边都有 → 计入覆盖；网络名与标签不同 → 标成“需人工确认”，不直接判错；
   - 主控系列/软件 `main.h`/`gpio.c`/Keil 的问题一并列出。
5. **报告**：错误/警告/提示 + 证据 + 建议 + 引脚对账表；可 **让 AI 解读对账**（AI 仅收到摘要）；**只读**，不自动改工程、不编译、不烧录。

![工程对账报告：硬件主控 U1 / STM32F103C8T6、匹配 4/4、PA7/FAN 硬件接但 .ioc 未配、引脚对账表](docs/images/chat-project-review.png)

详细流程、算法、边界与验证见 **[docs/RECONCILE.md](docs/RECONCILE.md)**。真实已读工程：`nfc-campus.epro2`（PCB-only，3 错误/2 警告/1 提示；无网表 → 正确提示不能做引脚级对账）；本机 LCEDA 示例 `.eprj2`（33 器件 / 16 网络；无 STM32 → 正确提示 `cross-no-mcu`）。同一产品的真实 CubeMX 与 STM32 EDA 工程仍待验证。

**嘉立创EDA CLI 已内嵌**：`chippilot/lceda.py` 是内嵌驱动，自动定位本机 `lceda-pro.exe`（4.1.70+；本机 4.1.128），负责版本/桥接/会话查询、headless 打开、只读导出 BOM/网表、执行 DRC 并强制关闭会话。根目录新增 `lceda.cmd`，也可直接运行 `python -B -m chippilot.lceda status`。工程对账对话框顶部会显示 **`嘉立创EDA CLI 已内嵌 · JLCEDA Pro 4.1.128.eafc08c8 · 桥接已连接`** 状态条。**桌面客户端本体约 1 GB、是受许可的桌面软件，不会复制进项目**；只嵌入驱动并调用你本机已安装的客户端。详见 [docs/LCEDA_CLI.md](docs/LCEDA_CLI.md)。

> 页面标题旁还有独立的 **`嘉立创CLI`** 胶囊：点开就是“怎么用”弹窗（`lceda.cmd status/report`、页面入口、常见误区和实时状态）。**它不需要 ST-Link/串口/开发板**——不要用「检测实物」去找嘉立创CLI。

## R1 案例与扩展能力（v0.3 保留）

> **ST-Link 连上了却没有串口？** ChipPilot 的「检测实物」走 UART，不走 SWD：ST-Link（尤其 PID 3748 的 ST-Link/V2）是 SWD 调试/烧录器，本身没有虚拟串口。点 **连接诊断** 或运行 `python -B -m chippilot.hardware --diagnose`，会列出串口/调试器并给出接线；ST-Link 用于烧录，检测另接 USB-TTL（PA9/PA10/GND，3.3V TTL）。详见 [docs/HARDWARE.md](docs/HARDWARE.md) 9.1 与截图 历史验证截图。

> **只有 F103C8T6 + 4 针 OLED + ST-Link（没有 USB-TTL）怎么测？** 烧 `firmware/bench_oled/prebuilt/chippilot-bench-ssd1306.hex`（`bench_flash.cmd`），OLED 直接显示 I2C 地址与 PB1/PA7 环回结果，无需 USB-TTL；接线、烧录、结果解读与边界见 **[docs/BENCH_TEST.md](docs/BENCH_TEST.md)**。它是独立自检镜像，**不是正式 v0.3 串口固件**，页面「检测实物」仍会显示「未检测到实物」；要跑页面检测/实测仍需 USB-TTL。

> **有 USB-TTL 了怎么测？** 按 **[docs/USB_TTL_TEST.md](docs/USB_TTL_TEST.md)**：PA9→RXD、PA10→TXD、GND 共地（3.3V TTL）→ `v03_flash.cmd` 烧 `firmware/standalone/prebuilt/chippilot-v0.3-pb1.hex` → `chat.cmd`（必要时 `--serial-port COMx`）→ 检测实物 / 运行实测。正式 v0.3 预编译镜像已随项目附带（GNU GCC 13.3.1 + CubeF1 构建）。

### 三条使用路线

### A. 检测实物（需要板子、v0.3 串口固件与 USB-TTL）

1. **烧录 v0.3 串口固件**：预编译镜像 `firmware/standalone/prebuilt/chippilot-v0.3-pb1.hex` 已随项目附带；用 `v03_flash.cmd`（pyOCD + ST-Link）烧录。也可用 `tools/build_f103_gcc.py`（GNU GCC + CubeF1）或原来的 `tools/build_f103.py`（ARMCLANG + CubeF1）自行构建。v0.2 及更早固件没有串口协议，不会响应检测。本项目没有**自动**烧录正式固件；`v03_flash.cmd` 是手动触发的烧录助手（也可用 STM32CubeProgrammer）。详细步骤见 [docs/USB_TTL_TEST.md](docs/USB_TTL_TEST.md)。
2. **接 USB-TTL**（先断电）：PA9 → 适配器 RXD，PA10 → 适配器 TXD，GND ↔ GND；**3.3 V TTL**。PA9/PA10 不在 R1 的 J1/J2 排针上，要从开发板引出。回环仍按 [docs/WIRING.md](docs/WIRING.md) 接 PB0 → R3 1 kΩ → JP1 → PB1/PA7。
3. **双击根目录 `chat.cmd`**：启动本地实物桥（`python -B -m chippilot.live`），页面自动打开；窗口需保持打开，Ctrl+C 停止。也可以 `chat.cmd --serial-port COM5` 指定端口。
4. 页面右侧「实物检测」→ 点 **检测实物**，或直接说 `检测实物`。识别成功后会显示设备、UID、固件读取脚与扫描计数，并按真实 JP1/固件同步右侧实验台；再点 **运行实测** 或说 `运行实测`，读取真实 `CP_PASS` / `CP_HIGH_MISMATCH` / `CP_LOW_MISMATCH` 并与推演对照。
5. 蓝牙串口默认跳过，USB 串口优先；没有设备回复时只会显示「未检测到实物」，不会编造实测结果。

接线、协议、构建/烧录步骤、安全与排查见 **[docs/HARDWARE.md](docs/HARDWARE.md)**。

> 为什么需要 v0.3 固件：检测不是「枚举到一个 COM 口就当作实物」，而是发送 `CP:INFO` / `CP:SCAN` / `CP:STATUS` 并校验设备回复；扫描由板子实际驱动 PB0 并读取 PB1/PA7 的跟随次数（6 轮），实测由 `CP:START` 启动并轮询终态。旧固件不会回应。

### B. 只用离线推演（无需硬件、服务器或依赖）

- 直接打开 [`examples/chat/index.html`](examples/chat/index.html)（单文件、完全离线），或双击 `chat-offline.cmd`。
- 也可以双击 `chat.cmd` 进入带实物桥的页面但不接设备——点检测只会如实说明「未检测到实物」；不启动 `live.py` 的静态页点检测只给出离线提示。
- 离线推演仍是 v0.2 的规则流程：声明 JP1 和固件 → 看推演/diff → 明确确认 → 下载新 `cp_map.h` → 声明换固件 → 验证一致。原文件不动，不自动烧录。

#### 离线演示 30 秒

| 步骤 | 你做什么 | 芯航回应 |
|---|---|---|
| 1 | 点 **JP1 改到 2-3 了** | 旧固件仍读 PB1，推演 `CP_HIGH_MISMATCH`（第 2 次），给出两行最小 diff |
| 2 | 看 diff，点 **确认并导出 cp_map.h** | 生成 `cp_map.h`、`cp_map.diff`、`review.json` 下载卡；原文件不动 |
| 3 | 点 **我已改用新固件** | 声明读 PA7；`CP_PASS` / 10 次采样；右侧实验台变为「一致」 |
| 4 | 也可问「为什么读不到？」「下一步怎么实测？」「I²C 和传感器呢？」或点 **四步演示** | 解释、清单、边界或只读四步演示 |

也可直接看 [examples/demo/report.html](examples/demo/report.html)（v0.1 四场景报告）；双击 `demo.cmd` 可重新计算。

### C. 可选：AI 软硬件助手（默认关闭）

不配置就不调用任何模型。**最直接的方式：打开 `chat.cmd` 的页面 → 点标题右侧 `AI 解释 · 未配置` → 选服务商、粘贴 API Key → 保存并启用。** 无需重启或改环境变量；Key 只保存在本机 `live.py` 进程内存，不写盘、不回显到页面。也可以点 `?` → 可选 AI 解释 → **填写 / 更换 API Key…**（手机端用这个入口）。

配置后，规则没覆盖的自由问题会交给 AI；回答以**实时流式**逐步出现（状态栏显示「正在思考… / 正在生成回答… N 字」），可随时点「停止生成」或按 `Esc` 保留已生成部分。若使用推理模型（如 `deepseek-reasoner`）且服务返回思考内容，会显示可折叠的思考过程面板。规则声明/确认/导出、硬件检测与实测仍由本地规则和串口协议决定。点 `?` 里同一个入口可以更换服务商/模型或**清除配置**；同服务商且接口地址未变时，改模型可留空 Key 沿用内存中的 Key。刷新页面仍在；**重启 `chat.cmd` 后需重新填写**（或用下面的启动参数/环境变量方式持久配置）。

![页面内填写 API Key：AI 解释设置（空表单，Mock 测试）](docs/images/chat-ai-settings.png)

```powershell
# 也可以启动时配置（适合不想每次输入；先设置当前终端环境变量，不要把 Key 写进文件）
$env:DEEPSEEK_API_KEY = "sk-…"
.\chat.cmd --ai-provider deepseek

# 本机 Ollama（不需要 Key，数据不出本机）
ollama pull qwen2.5:7b
.\chat.cmd --ai-provider ollama
```

也支持 `--ai-provider openai`（`OPENAI_API_KEY`，默认 `gpt-4o-mini`）和任意 OpenAI 兼容服务：`--ai-provider compatible --ai-base-url https://host/v1 --ai-model …`。只在当前终端生效；可用 `--ai-model` 覆盖模型。

- 对话区标题右侧出现 `AI 解释 · <model>` 胶囊，点击可开关；帮助 `?` 里也有开关与配置说明。未配置时点胶囊会打开说明。
- 问规则没覆盖的问题（如「这个回环测试有什么局限性？」）会走 AI；也可用 **`问 AI：…`** 强制让 AI 回答。AI 现在也能回答通用软件/硬件知识、讨论其它 MCU（见下一节）。回答卡片标注「AI 软硬件助手 / 非规则结论、非实测」。
- AI 只发送你的问题、最近几条对话与**当前实验摘要**（JP1、固件、推演/实测摘要；不含 UID、API Key、工程文件）；云端服务会收到这些文本，隐私与安全边界见 [docs/AI.md](docs/AI.md)。
- API Key 可在页面设置里填写（只留在本机 `live.py` 内存，不写盘），也可在启动时用环境变量提供；不会进入页面注入/health/日志。AI 失败时显示原因并回退规则，不生成假卡。


> 截图是**真实 DeepSeek API** 的回复（请求 `deepseek-chat`，服务返回的 `model` 为 `deepseek-flash`），但串口设备仍是模拟的（`--simulated`）；卡片同时标注了「模拟设备（非实物）」与「非规则结论、非实测」。这张 R1 上下文截图为扩宽前的较早截图（卡片旧文案「AI 补充解释」）；当前界面已统一为「AI 软硬件助手」，扩宽后的真实截图见下文。Mock 截图与更多说明见 [docs/AI.md](docs/AI.md)。

**实时流式（真实 DeepSeek 进行中）**：回答边生成边显示，可随时停止；状态栏显示字数，思考过程面板只在服务返回推理内容时出现。


![Mock SSE：推理内容实时显示在可折叠的思考过程面板中](docs/images/chat-ai-reasoning.png)

> 上图是真实 DeepSeek 流式页面（设备为模拟）；下图是 Mock SSE 的思考过程面板（非真实模型）。真实 `deepseek-reasoner` 的 `reasoning_content` 也做了直连验证，详见 [docs/AI.md](docs/AI.md)。

## 多 MCU 速查与通用软硬件知识

AI 不再被限制在「只谈 R1 / STM32F103」。开启 AI 后，可以直接问通用嵌入式软件/硬件知识，也可以讨论更多 MCU：

- **13 类 MCU 速查**：STM32F103C8T6（当前 R1）、STM32F4、STM32G4、STM32H7、ESP32、ESP32-C3、RP2040、ATmega328P、STC89C52、nRF52840、GD32F303、CH32V203、PIC16F877A。每类含内核、供电/时钟、下载调试、工具链、特点和常见坑。
- **入口**：标题旁 `MCU · 通用` → 打开速查；手机端 `?` → 多 MCU 速查与知识问答。选择一张卡可设为这轮对话的 AI 讨论背景（胶囊变为 `MCU · ESP32`），点 **问 AI 关于所选 MCU** 直接带背景提问；**通用背景** 可清除（刷新后也回到通用）。
- **通用问题**：不选背景也能直接问，例如「板子受潮了先看什么？」「嵌入式 C 的 `volatile` 什么时候必须用？」「ESP32 和 STM32F103 软硬件协同有什么区别？」。




> 以上三张是**真实 DeepSeek API** 的页面链路（live 不传 AI 参数 → 页面填 Key → 选 `MCU · ESP32` 或清空背景直接问）；串口设备仍是模拟的。13 类速查为家族级典型摘要，详见 [docs/MCU.md](docs/MCU.md)（也包含更完整的表与边界）。

**边界**：右侧实验台、R1 回环推演、`cp_map.h` 导出、串口检测仍**只针对 STM32F103C8T6 + R1**；其它 MCU 的讨论是通用知识/方案建议，没有做真实板卡验证，也不会让规则引擎自动支持其它芯片。AI 可能答错；具体引脚、时钟、寄存器与 SDK 行为请以数据手册/参考手册/开发板原理图为准。

## 工程对账的文件基础：审阅/体检能查什么

`工程对账` 的软件侧与硬件侧都复用只读文件检查；也可以只审阅单个工程（不强制凑齐两端）：

- **STM32CubeMX `.ioc` + 软件工程**：SWD（PA13/PA14）占用/缺失、引脚与 Signal、重复/非法 GPIO 标签、I²C/UART/SPI/CAN/USB 单边配对、重复信号、`.ioc`↔`main.h` 宏不一致；`gpio.c` 的 `HAL_GPIO_Init` 方向/上下拉/遗漏；`main.c` 初始化/主循环；Keil 芯片/目标/缺失源文件。
- **嘉立创EDA专业版**：
  - `.epro2` 归档：只读解析空位号、重复位号、位号格式、PAD_NET/网名是否为空、是否缺原理图页；**不运行编辑器 DRC**。无网络时只做工程体检，不做引脚级对账。
  - `.eprj2` / `.eprj3`：本机 **LCEDA Pro CLI** headless 打开（不保存），运行原理图/PCB DRC，导出 BOM、Protel 网表；本机 4.1.128 与官方示例已验证。
- **只读、不上传**：`live.py` 只读本机文件，页面导入写到临时目录后清理；不写工程/不保存/不烧录；AI 只拿到摘要（不含完整源码/网表）。详见 [docs/RECONCILE.md](docs/RECONCILE.md)。
- **现有 EDA 实测发现**：`nfc-campus.epro2`（65 元件、PCB-only）→ **7 个元件无位号、10 个位号重复涉及 45 个元件、155 条 PAD_NET 为空（0 网络）、缺原理图页**；因为无网表，软件正确提示“无法做引脚级对账”。本机尚无真实 CubeMX `.ioc`，请把你的 `.ioc` 和完整 EDA 工程（`.eprj2/.eprj3` 或 `.net`）交给我/导入页面，验证真实双端对账。

## 用模拟设备先看实物流程（无需板子）

仓库自带同一 ASCII 协议的 TCP 模拟设备，可复现软件链路；**`--simulated` 会让界面明确标注「模拟设备（非实物）」**：

```powershell
python -B tests/fake_device.py --tcp-port 9422 --input PB1 --route 2-3 --delay 0.15
# 另开一个终端：
python -B -m chippilot.live --serial-port socket://127.0.0.1:9422 --simulated
# 或直接：
python -B -m chippilot.hardware --port socket://127.0.0.1:9422 --measure --json
```

也可换 `--input PA7 --route 2-3` 看 `CP_PASS / 10`，或令 fake 设备停止来验证「未检测到实物」。`--simulated` 只用于测试/演示，真实设备不要带。

## v0.4 新增与 v0.3 基础能力

v0.4 的主线变化见上；新增/调整：

- `chippilot/reconcile.py`：Protel 2.0 网表解析、CubeMX MCU 引脚库映射、引脚级对账与报告合并；`/api/project/reconcile`；`project_review.py` 增加引脚表并把 LCEDA 调用统一委托给内嵌驱动。
- **内嵌嘉立创EDA CLI 驱动**：`chippilot/lceda.py`、`lceda.cmd`、`/api/lceda/status`、对话框状态条；`project_review` / `reconcile` 共用它完成 headless 打开、只读导出、DRC 与关会话；`docs/LCEDA_CLI.md`。另新增 **ST-Link/串口连接诊断**（`--diagnose`、页面「连接诊断」、Windows PnP 识别）与 历史验证截图。
- **F103 + 4 针 OLED 最小自检固件**：`firmware/bench_oled/`（无 HAL 裸机、软件 I2C SSD1306/SH1106、PB0→PB1/PA7 环回、PC13 运行灯）+ 预编译 `chippilot-bench-ssd1306.hex` / `sh1106.hex` + `bench_flash.cmd`（pyOCD）+ `tools/build_bench_gcc.py`（GNU Arm GCC 可复现）+ `docs/BENCH_TEST.md`。只用 ST-Link 烧录 + OLED 显示就能验证板子/OLED/引脚，不需要 USB-TTL；已实机烧录并读回 `OLED 0X3C OK / PB1 PASS`。
- **正式 v0.3 串口固件 GCC 构建**：`tools/build_f103_gcc.py`（GCC 13.3.1 + CubeF1）+ `firmware/standalone/prebuilt/chippilot-v0.3-pb1.hex`（5312 B BIN）+ `v03_flash.cmd` + `docs/USB_TTL_TEST.md`。已实机烧录并在 CH340 COM3 上跑通检测/实测；普通 ST-Link/V2 只负责烧录，检测走 USB-TTL。
- 首页改为“改完板子，固件还对吗？”+ 两步对账 CTA；`工程对账` 工作台步骤 1/2、对账 chips、**引脚对账表**、`让 AI 解读对账`；R1 改脚实证保留为验证案例。
- `tests/test_reconcile.py` 14 项（解析/对账/上传/端点）、`tests/test_lceda.py` 5 项（驱动/状态/会话/CLI/端点）、`tests/test_bench.py` 5 项（bench 两镜像 + 正式 v0.3 预编译的 HEX/BIN 向量与大小、`CP:*` 字符串、接线条目/OLED 行宽、字模完整性、GCC 构建输入）、`tests/test_review.py` 9 项、ST-Link 诊断 2 项；全量 **125 项**；`review_cdp_v04.mjs` 新增页面导入 + `.net` 对账 + AI 上下文 + LCEDA CLI 状态条检查；所有 CDP 迁到 v0.4。
- 文档新增 [docs/RECONCILE.md](docs/RECONCILE.md)；旧 `PROJECT_REVIEW.md` 的内容并入该文档与 [docs/CHAT.md](docs/CHAT.md)。

以下为 v0.3 已有、v0.4 保留的能力：

- **固件串口协议**：`firmware/include/cp_link.h`、`firmware/src/cp_link.c` 使用 USART1（PA9 TX / PA10 RX，115200 8N1，寄存器级轮询），提供 `CP:INFO`、`CP:PING`、`CP:SCAN`、`CP:START`、`CP:STATUS`；`firmware/standalone/main.c` 已接入，`tools/build_f103.py` 已加入源文件。
- **真实 JP1 扫描**：PB0 经 R3 拉高 50 ms × 6 轮，统计 PB1/PA7 高电平跟随次数，推导 `1-2 / 2-3 / open / both / uncertain`；`both/uncertain` 只报警、不自动同步。
- **主机硬件桥**：`chippilot/hardware.py`（内置 pyserial 3.5，默认跳过蓝牙串口、优先 USB；`--serial-port` / `--all-ports` / `--measure` / `--json`）；`chippilot/live.py` 只监听 `127.0.0.1`，带一次性 token 的本机 HTTP 桥。
- **聊天工作台集成**：顶栏连接状态、右侧「实物检测」卡片、对话意图（`检测实物` / `运行实测` / `实物到货了吗` / `怎么连接实物` 等）、检测后自动同步实验台、实测与推演对照、无设备/离线/异常提示、帮助说明与移动端布局。
- **启动脚本**：`chat.cmd` 现在启动本地实物桥；`chat-offline.cmd` 打开纯离线页；`demo.cmd` 仍用于 v0.1 报告。
- **可选 AI 解释**：`chippilot/ai.py`（配置/提示词/调用/流式解析/脱敏）与 `live.py` 的 `/api/ai/chat`（JSON 兼容）及 `/api/ai/chat/stream`；支持 DeepSeek / OpenAI / Ollama / 自定义 OpenAI 兼容端点；对话页 AI 胶囊开关、AI 卡片、`问 AI：…`、上下文与历史、失败回退；默认关闭。
- **实时流式互动**：`/api/ai/chat/stream`（SSE）→ 页面边收边渲染；`思考中` 胶囊、实时字数状态、停止生成 / Esc、推理内容折叠面板、JSON 回退与流中错误处理；`/api/ai/chat` 保留为 JSON 兼容接口。
- **工程审阅（只读）**：`chippilot/project_review.py` 读取 CubeMX `.ioc`（+ `main.h` 对照）与嘉立创EDA `.epro2`（直接解析）或 `.eprj2`/`.eprj3`（本机 LCEDA CLI 跑 DRC、导出 BOM/网表）；页面「工程审阅」对话框展示错误/警告/证据/建议，可「问 AI 一起分析」（`projectReview` 摘要进入 AI 上下文）。
- **多 MCU 与通用知识**：AI 系统提示扩宽为通用嵌入式软件/硬件助手，可回答软件、硬件、RTOS、调试、电源/PCB、选型等知识；新增 13 类 MCU 速查与讨论背景（`chippilot/mcu_data.py`、`docs/MCU.md`、`chat-mcu*.png`）。确定性实验台/导出仍只针对 R1。
- **测试**：新增 `tests/fake_device.py`、`tests/test_hardware.py`、`tests/test_live.py`、`tests/test_ai.py`（Mock OpenAI 服务）、`tests/test_review.py`（工程审阅 9 项）、`tests/test_reconcile.py`（工程对账 5 项）、**`tests/test_lceda.py`（内嵌 CLI 5 项）**；`tests/test_chat.py` 增加 CSP/注入/硬件/AI 入口断言与多 MCU 数据检查；`tests/chat_core.test.js` 版本同步到 v0.4 并新增 AI 候选断言。
- **文档**：新增 [docs/HARDWARE.md](docs/HARDWARE.md)、[docs/AI.md](docs/AI.md)、[docs/MCU.md](docs/MCU.md)、[docs/RECONCILE.md](docs/RECONCILE.md)；更新 [docs/CHAT.md](docs/CHAT.md)、[docs/WIRING.md](docs/WIRING.md)、[docs/BUILD.md](docs/BUILD.md)、[docs/TESTS.md](docs/TESTS.md) 与 [FILES.md](FILES.md)。

## 对话规则（速查）

| 你说 | 会发生什么 |
|---|---|
| `JP1 接在 1-2` / `接 PB1` | 声明 JP1 1-2；旧固件 → `MATCH` / `CP_PASS` 10 次 |
| `JP1 改到 2-3 了` / `接 PA7` | 旧固件 → `CHANGE` / `CP_HIGH_MISMATCH` 第 2 次；给出 diff 等待确认 |
| `拔掉跳帽` / `JP1 open` | `OPEN`；`CP_HIGH_MISMATCH`；拒绝导出，提示断电排查 |
| `改用新固件（读 PA7）` / `我已改用新固件` | 声明固件读 PA7；与 JP1 2-3 一致 → `CP_PASS` 10 次 |
| `为什么读不到？` | 结合当前 JP1、固件读取脚和波形解释；失配不能单独证明故障根因 |
| `确认并导出 cp_map.h` | 只有在已展示差异的 `CHANGE` 状态下才生成下载卡 |
| `先不导出` | 撤销待确认；之后再说「确认」会重新展示 diff，不会盲导出 |
| `先看四步演示` | 只读四步回环：`PASS(10)`、`HIGH_MISMATCH(2)`、`HIGH_MISMATCH(2)`、`PASS(10)` |
| `下一步怎么实测？` / `哪些引脚不能用？` / `排针速查` | 首次实测清单 / 保留脚与 R1 限制 / J1·J2 排针表 |
| **`检测实物` / `再检测一次` / `扫描串口`** | 请求本地桥识别设备、读取 `IN` 并扫描实际 JP1；未启动本地桥或未接设备时如实说明 |
| **`运行实测` / `实测一下`** | 扫描并核对接线，通过检查后启动回环，与推演对照 |
| **`上次实测` / `读取实测`** | 读取本页最近记录，不重新启动回环 |
| **`实物状态` / `板子在线吗`** | 查看上次检测记录与时间。需要新读数时点「检测实物」 |
| **`怎么连接实物？` / `USB-TTL` / `连接方法`** | 显示 v0.3 固件、USB-TTL 接法与启动步骤 |
| **`问 AI：…` / `AI：…`**（AI 已启用时） | 强制走可选 AI 助手（不改状态、不触发硬件）；未配置/关闭时给出启用提示 |
| AI 已开启且规则听不懂的自由问题 | 交给 AI 解释；规则内的提问仍由规则回答 |
| **通用软件/硬件知识、其它 MCU** | AI 软硬件助手回答；可选 `MCU · 通用` → 选一个背景再问；属于通用建议，可核对数据手册 |
| `能直接烧录吗？` | 说明不自动烧录、不改原文件；需要人工构建与烧录 |
| `1-3`、`1-2 和 2-3 都短接` | 拦下：JP1 一次只能短接一对，不改变状态 |

未启动本地桥时，检测/实测类请求只会返回操作说明，不会调用规则引擎假装已经检测。完整状态与边界见 [docs/CHAT.md](docs/CHAT.md)。

## 实物检测的边界

- **不是自动烧录器**：v0.3 不写 Flash、不改固件、不改工程文件；下载 `cp_map.h` 后仍需你人工构建与烧录。
- **不是 I²C 探测**：v0.3 串口协议不返回 I²C 地址应答；`cp_i2c.c` 的可选检查仍只在 `CP_ENABLE_I2C` 构建的 Watch 里可读，且本轮未验证。
- **不是示波器**：真实实测是设备 `CP:STATUS` 的采样状态/次数；推演是理想下拉模型。二者一致不能证明上升沿、电源或接触质量。
- **不是「有串口就当作实物」**：只接受 `DEV` 以 `ChipPilot` 开头、`PROTO=1` 的设备；扫描计数与设备回报不一致时以计数为准并提示。
- **真实硬件已验证（F103C8T6 + 4 针 OLED + ST-Link/V2 + CH340 USB-TTL）**：`bench_oled` 实机烧录并 SWD 读回（OLED 0x3C / PB1 PASS）；正式 v0.3 经 ST-Link 烧录后，CH340 `COM3` 识别 `ChipPilot-F103-R1 / STM32F103C8T6 / FW 0.3 / IN=PB1`，JP1 扫描 `1-2`（PB1_HIGH=6 / PA7_HIGH=0），`--measure` 得 `CP_PASS / 10`，页面 `real_hw_cdp_v04.mjs` 检测/实测/同步（`MATCH` + `CP_PASS`）全部通过，无模拟标记。**R1 PCB/JP1 实物仍未测试**（用杜邦线 `PB0 → 1kΩ → PB1` 等效 1-2）；AHT20 等其它 I²C 外设未测；详见 [docs/USB_TTL_TEST.md](docs/USB_TTL_TEST.md)。
- **确定性实验台/导出**仍只支持 R1 的 STM32F103C8T6；I²C、OLED、AHT20、其它板型/G030/重映射不在规则范围；聊天页不接 EDA 实时会话。默认不调用模型；只有显式启用可选 AI 助手后，自由问题/`问 AI：…` 才会经本机桥请求你配置的 AI 服务。
- **其它 MCU 支持在知识与速查层**：13 类 MCU 的数据是家族级典型摘要；AI 可基于它讨论与比较，但没有对其它 MCU 做板级验证、不会生成其 pinmap/netlist/导出的确定性结果。具体参数以数据手册、参考手册和开发板原理图为准。
- **可选 AI 的边界**：AI 输出不是规则结论或实测，可能出错；它不能改 JP1/固件声明、`pending`/`exported`、检测/实测结果，不能导出或烧录。DeepSeek 已完成真实 API 的启动参数路径与页面输入 Key 路径验证；Ollama、OpenAI 及其它兼容端点仍只用 Mock 接口测过。页面填写的 Key 仅在 `live.py` 内存中，重启需重填；不写盘。隐私与配置见 [docs/AI.md](docs/AI.md)。
- 仅 Windows COM 口枚举经过测试；Linux/macOS 未验证。浏览器只在 Edge（Chromium）上完整回归。

## 保留的命令行与离线报告

`chippilot/` 的确定性引擎、命令行和四场景报告继续可用（Python 3.10+）：

```powershell
python -B -m chippilot demo --out build/demo
python -B -m chippilot check --jp1 1-2
python -B -m chippilot check --jp1 open
python -B -m chippilot check --jp1 2-3 --out build/review
python -B -m chippilot export --jp1 2-3 --confirm --out build/pa7
python -B -m chippilot check --jp1 2-3 --firmware build/pa7/cp_map.h
```

- 直接打开 [examples/demo/report.html](examples/demo/report.html) 可看 v0.1 四场景离线报告；双击 `demo.cmd` 可重新计算。
- `export` 只向新目录写 `cp_map.h` 与审查报告，不改原头文件；`--confirm` 必填。退出码：0 成功、1 `check` 发现断路/配置不符、2 输入/输出/服务异常。
- 可用 `diff` 比较新旧网表与引脚表；可用 `--local-model` 请求本机模型**解释** `check` 结果（仅命令行可选，与页面 AI 模块独立，不发送工程文件）。
- 自定义网表/引脚表/配置文件、主机 C、F103 构建说明见 [docs/WIRING.md](docs/WIRING.md)、[docs/BUILD.md](docs/BUILD.md)、[docs/TESTS.md](docs/TESTS.md)。

### 重建与测试

```powershell
python -B -m chippilot.chat            # 重建 examples/chat/index.html 与 chat-data.json
python -B -m chippilot.chat --check    # 校验页面与源码/引擎是否同步
python -B -m unittest discover -s tests -v   # 140 项
node --test tests/chat_core.test.js          # Node 18+，26 项
```

- 修改 `chippilot/chat_core.js`、`chat_ui.js`、`chat.css` 或 `chat_template.html` 后需重建；`tests/test_chat.py` 会检查已提交的 HTML/JSON 是否为最新。
- 主机端只依赖 Python 3.10+；pyserial 3.5 已内置在 `chippilot/_vendor/serial`（BSD 许可），无需 `pip install`。
- 浏览器全流程用 Edge headless + CDP 在 1440×900 与 390×844 验证；自动化脚本不随正式包分发，详见 [docs/TESTS.md](docs/TESTS.md)。

## 验证记录

本次优化复跑了下列自动化测试、页面核心流程、主机 C 测试、ARM 目标构建和一次 COM3 回环。下文的整套 CDP、烧录与外部 AI 数据为原报告的历史记录。

- **Python 140 / 140 通过**，含核心规则 32、聊天数据 13、串口 20、本地服务 13、AI 29、工程审阅 9、工程对账 14、嘉立创 CLI 5、台架镜像 5。
- **Node 26 / 26 通过**，含对话状态机、建议按钮、导出确认及设备指令分类。
- **Edge 离线页**：1440×900 与 390×844 全流程；CSP 无外部资源；下载三文件并核对 `cp_map.h` 为 PA7 映射；无 console error、无横向溢出。
- **Edge live 页（模拟设备 `--simulated`）**：检测 → 同步实验台 → 运行实测 → 与推演对照 → 导出下载；切换为 PA7/2-3 → `MATCH` / `CP_PASS` 10；移除设备 → 「未检测到实物」；移动端 390×844 检测与布局；无 console error。
- **ST-Link 真机诊断（本机当前连接的 STM32 STLink，VID:PID 0483:3748）**：`python -B -m chippilot.hardware --diagnose` 与页面「连接诊断」都识别出 ST-Link/V2、无虚拟串口；`检测实物` 明确提示“ST-Link 不是串口，请另接 USB-TTL（PA9/PA10）”；不误报已检测实物，不改实验状态；`stlink_cdp_v04.mjs` 通过（截图 历史验证截图）。
- **内嵌嘉立创EDA CLI（本机真实客户端 4.1.128）**：`lceda.cmd status` / `python -B -m chippilot.lceda status` 读出 `JLCEDA Pro 4.1.128.eafc08c8`、桥接已连接、文档目录；`extract quickstart.eprj2` 通过内嵌驱动读回 BOM 3678 B / 网表 38568 B / PCB 网表 38968 B、1 条 sch DRC + 1 组 PCB DRC，会话关闭；`review_cdp_v04.mjs` 断言对话框出现 CLI 状态条与结构化状态；`tests/test_lceda.py` 5 项通过。
- **F103+OLED 台架自检固件（2026-12-22，已实机烧录）**：GNU Arm GCC 13.3.1 构建 SSD1306 与 SH1106 两个镜像（SSD1306 `text 1831 B / bss 1025 B`、HEX 5208 B；SH1106 `text 1830 B / bss 1025 B`、HEX 5206 B）；`tests/test_bench.py` 校验 HEX 校验和、SP=`0x20005000`、Thumb 复位向量、地址在 64 KB 内、HEX=BIN、OLED 行 ≤21 字符。**经 ST-Link/V2（`STM32 STLink`，PID 3748）+ pyOCD 0.47 + Keil.STM32F1xx_DFP 2.4.1 烧录成功**；随后通过 SWD 读回目标 RAM：`g_oled_addr=0x3C`，framebuffer 解码为 `OLED 0X3C OK / PB1 PASS L0 H1 / PA7 OPEN L0 H0`（PA7 未接属正常），并观察到两页提示切换、PC13 ODR 翻转。**尚未人工确认屏幕实物点亮**（若全黑请反馈，换 `sh1106` 版本）；正式 v0.3 串口链路仍未实机。详见 [docs/BENCH_TEST.md](docs/BENCH_TEST.md)。
- **Edge AI 页（Mock OpenAI 兼容服务 + 模拟设备）**：AI 胶囊/欢迎 chip → 自由问题 AI 卡 → 检测/实测后上下文含状态与模拟标记、不含 UID → 关闭 AI 回到规则 → 规则声明仍走规则 → `问 AI：…` 强制路径 → 上游 500 时失败 + 规则兜底 → 帮助内开关；无 console error。
- **Edge 页面内输入 Key（Mock 服务）**：未配置开始 → 点 AI 胶囊打开设置 → 填服务商/mock 接口/模型/Key → 保存即启用（无需重启）→ 提问带 Key → 刷新仍生效 → 改模型沿用内存 Key → 清除后回规则兜底 → 缺 Key 内联报错 → 移动端帮助入口；保存后 Key/接口地址不在 DOM/HTML/health/bootstrap 中，无 console error。
- **Edge 多 MCU（Mock AI + 模拟设备）**：13 张 MCU 卡 → 选 ESP32 → `MCU · ESP32` → 提问上下文带 `mcuFocus` → 清除后问受潮问题得到通用知识回答 → 帮助入口改选 STM32F4 → 移动端无横向溢出；实验状态不变，无 console error。
- **Edge 实时流式（Mock SSE + 模拟设备）**：普通回答分多步增长（13→27→40→53→71 字），流中显示 `思考中` 胶囊/「正在生成回答… N 字」/停止按钮；推理内容进入展开的思考面板，完成后折叠；停止生成保留部分内容且不再增长；上游 500 走失败提示且不产生 AI 卡；第二轮历史包含上一轮流式回答；状态不变，无 console error。
- **Edge 工程对账（v0.4 主线）**：`review_cdp_v04.mjs` 在页面导入 5 个软件文件（`.ioc` + main.h/main.c/gpio.c + Keil）→ 再导入合成 Protel 网表 → 对账 **1 错误 / 2 警告 / 1 提示**；主控 `U1 / STM32F103C8T6 / LQFP48`、匹配 4/4、`PA7/FAN` 硬件接但 `.ioc` 未配；引脚表 7 行；让 AI 解读 → 第二次请求含 `kind=reconcile`、`hardware_mcu=STM32F103C8T6`、`cross-pin-unconfigured`；手机无横向溢出；无 console error。
- **Edge 工程审阅（表单/导入，v0.4 回归）**：`.ioc` + `main.h` 夹具审阅 → 1 错误/1 警告；AI 请求含 `projectReview`；真实 4.2 MB `.epro2` → 3 错误/2 警告；导入 5 文件 → 源文件 3/代码行 48/GPIO 初始化块 4/Keil 芯片 STM32F103C8；无 console error。
- **真实 DeepSeek API（2026-12-22，临时验证脚本，未进入自动化）**：`--ai-provider deepseek` 默认 `deepseek-chat` 请求成功，响应 `model=deepseek-flash`；在模拟设备 2-3 + PB1 的上下文下，明确问 JP1/固件脚/实测结果时，回复正确给出 `2-3`、`PB1`、`CP_HIGH_MISMATCH`、2 次采样与 `simulated=true`；实验状态保持 `CHANGE`，Key 未进入页面，无 console error。**页面输入 Key 路径**同样用真实 DeepSeek 验证：不传启动参数，在设置里填 Key 保存后，回复「页面输入成功」，Key 不留在 DOM/health。详见 [docs/TESTS.md](docs/TESTS.md)。
- **真实 DeepSeek 扩宽后（2026-12-22）**：3 次直连验证通用硬件「板子受潮」、嵌入式 C `volatile`、`mcuFocus=ESP32` 的 ESP32 vs STM32F103 软硬件协同对比；又在真实页面链路中（页面填 Key → 选 ESP32 → 问 AI；清背景 → 问受潮）得到同样具体的回答（`real_mcu_cdp_v03.mjs`）。详见 [docs/AI.md](docs/AI.md) 5.2 与 [docs/MCU.md](docs/MCU.md)。
- **真实 DeepSeek 实时流式（2026-12-22）**：`real_stream_cdp_v03.mjs` 在页面填 Key 后问 GPIO 上拉/下拉，首 token 约 **270 ms** 可见、约 **1.8 s** 完成，轮询到 **17 个不同长度的中间阶段**（1 → 302 字），流中显示「正在生成回答… N 字」与停止按钮，最终回复约 302 字，状态保持未声明、页面不含 Key、无 console error。另直连 `deepseek-reasoner` 验证 `reasoning_content`（约 42 字思考 → 66 字回答，0.6 s）→ 页面思考面板可按 2.8 展示（面板 UI 用 Mock SSE 验证）。
- **工程对账验证（2026-12-22）**：本机 CubeMX 引脚库（`STM32F103C(8-B)Tx.xml`、`STM32G030C(6-8)Tx.xml`）成功解析；合成 F103 工程 + 自定义 `.net` 的引脚级对账测试通过（4 匹配、1 硬件接未配、1 配置未接）；真实 LCEDA CLI 4.1.128 + 官方 `.eprj2` 对账路径跑通（33 器件 / 16 网络，无 STM32 → `cross-no-mcu`，保留 1 sch warning + 1 PCB netlist error）；真实 `.epro2` → 3 错误/2 警告/1 提示 + `cross-no-netlist`。**本机未找到真实 CubeMX `.ioc`，也没有带 STM32 的完整 EDA 工程**；真实双端对账需用户提供。
- **正式 v0.3 固件**：原报告使用 **GNU Arm GCC 13.3.1 + CubeF1** 构建成功（`tools/build_f103_gcc.py`，5312 B BIN / 15004 B HEX，含 `CP:*` 与 `ChipPilot-F103-R1`/`FW=0.3` 字符串），并新增 `v03_flash.cmd`。重连 ST-Link 后已实机烧录成功（擦写 6144 B）；串口与页面实测见下条。`bench_oled` 是另一个镜像（主循环/OLED 自检），两者不要混用。
- **真实硬件全链路（2026-12-22）**：ST-Link + pyOCD 烧 `chippilot-v0.3-pb1.hex` → CH340 `COM3`（`--serial-port COM3`）识别 `ChipPilot-F103-R1 / STM32F103C8T6 / FW 0.3 / IN=PB1`，UID `[已脱敏]`；`CP:SCAN` → `ROUTE=1-2`、`PB1_HIGH=6`、`PA7_HIGH=0`；`--measure --json` → `simulated:false`、`CP_PASS / 10`；`real_hw_cdp_v04.mjs` 在真实页面点击检测/实测：无模拟标记、设备/固件/扫描一致、实验台同步 `1-2 + old`、`MATCH / CP_PASS / 10`、所有断言通过；截图 历史验证截图。
- **本次补测**通过主机 C 测试和 ARMCLANG 的 PB1、PA7、PB1 加 I²C 三组构建。板上仍运行原有 PB1 固件。
- **未验证**：R1 底板/JP1 实物与完整 R1 实机（本次用杜邦线 `PB0→1kΩ→PB1` 等效）、PA7/JP1 2-3 实机路线（只验证 PB1/1-2）、AHT20/其它 I²C 外设（4 针 OLED 已 bench 实测）、示波器/波形、EDA 实时编辑会话；其它 MCU 的真实板卡/引脚验证；真实 CubeMX `.ioc` 工程与真实 STM32 EDA 工程的引脚级双端对账（本机未找到可用一对）；`.eprj3` 实机（`.eprj2` 已测）；EDA 符号脚号≠封装脚号场景；OLED 屏幕肉眼确认（RAM 读回确认，实际显示由用户确认）；AI 只真实验证了 DeepSeek（6 次页面调用，含页面输入 Key、ESP32 背景、受潮问题与实时流式；6 次直连，含 R1 上下文、通用/多 MCU 与 `deepseek-reasoner` 思考流），Ollama / OpenAI / 其它兼容端点未在真实服务上测过；真实流式只做了一次短问答，中途停止/断流用 Mock 验证。

## 目录

| 目录/文件 | 内容 |
|---|---|
| `examples/chat/` | **v0.4 工程对账工作台**（单文件 `index.html` + 数据 JSON；静态打开可看 R1 离线推演） |
| `examples/demo/` | v0.1 四场景离线报告 |
| `chippilot/chat*` | 对话核心、界面、样式、模板与数据构建器（含 v0.3 实物检测与可选 AI 的 UI/意图） |
| `chippilot/hardware.py`、`live.py`、`ai.py`、`mcu_data.py`、`project_review.py`、`reconcile.py`、`lceda.py`、`_vendor/serial/`；`firmware/bench_oled/`、`firmware/standalone/prebuilt/`；`bench_flash.cmd`、`v03_flash.cmd`、`lceda.cmd` | 串口硬件桥/连接诊断、本地 HTTP 桥、可选 AI 代理、13 类 MCU 速查、只读工程审阅、引脚级对账、内嵌嘉立创EDA CLI 驱动、内置 pyserial；F103+4 针 OLED 自检固件、正式 v0.3 预编译镜像与烧录/嘉立创CLI 入口 |
| `chippilot/` 其余 | v0.1 规则引擎：数据校验、比较、回环推演、报告、本机模型解释适配器 |
| `firmware/`、`tools/` | v0.3 HAL 回环/可选 I²C 检查/`cp_link` 串口协议与 GCC 预编译；`bench_oled/` 裸机 OLED 自检固件与预编译镜像；GCC/ARMCLANG 构建脚本与本机 C 测试 |
| `hardware/`、`config/` | 原理图、精简网表、封装对照、引脚表、默认假设 |
| `docs/` | 设计、工程对账（`RECONCILE.md`）、内嵌嘉立创CLI（`LCEDA_CLI.md`）、实物链路/协议（`HARDWARE.md`）、F103+OLED 台架自检（`BENCH_TEST.md`）、USB-TTL 实测步骤（`USB_TTL_TEST.md`）、可选 AI（`AI.md`）、多 MCU（`MCU.md`）、接线、构建、测试文档与 v0.4 截图 |
| `tests/` | Python、Node、fake 串口设备与 Mock OpenAI 服务测试 |

**R1 规则推演/导出**仅支持 STM32F103C8T6、当前 R1 底板拓扑和本项目格式的 `cp_map.h`。**工程对账**支持带 CubeMX 引脚库的 STM32（`db/mcu` XML），依赖 EDA 标准符号脚号与封装位置一致；`.epro2` PCB-only 无法做引脚级对账。未实现自动烧录正式固件、正式 R1 固件的 OLED 绘图、温湿度解码、G030 迁移或自主修复；项目包不含厂商 SDK/ARM 编译器和原始会话资料（附带 **bench_oled 自检镜像** 与 **正式 v0.3 串口固件预编译镜像**；`v03_flash.cmd`/`bench_flash.cmd` 为手动触发的烧录助手）。

#嘉立创EDA AI生态热身赛
