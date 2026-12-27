# v0.5 测试入口

2026-12-24　转角与接点更新。Python 180 项与 Node 26 项通过。R1 和 DeepLoop 均经过嘉立创保存重开，合计验证 52 处接点倒角。两板 PCB DRC 均为 0 组，飞线均为 0。DeepLoop 保留原理图 3 组警告和回流复核提示。

2026-12-24　分区和回流更新。Python 173 项与 Node 26 项通过。嘉立创 CLI 实际复核 R1、DeepLoop、通用改脚样例。R1 为 237.20 mm、2 个接地过孔、0 飞线、DRC 0 组。DeepLoop 见 [本次回读数据](../examples/design-demo-complex/README.md)。


设计案例、嘉立创 CLI 复验数据和预期告警见 [绘图与布线](DESIGN.md)。当前测试命令见 [v0.5 首页](../README.md)。下列记录和根目录的 v0.4 测试报告保留作历史参考。

2026-12-23 夜间：新增复杂工程例子 DeepLoop（6 芯片 / 24 器件 / 22 网络 / 99 脚）并实际通过页面、API 与 CLI：PROBE_IN PA7→PB1；54 过孔、0 飞线、PCB DRC 0 组、总铜长 1010.08 mm、状态 review（教学板需复核）。本次回归 Python **166/166**、Node **26/26**，`chippilot.chat --check` 通过；R1 默认回归仍为 67 段 / 2 过孔 / 0 飞线 / DRC 空 / 236.99 mm。详见 [examples/design-demo-complex/README.md](../examples/design-demo-complex/README.md) 与 [docs/ROUTING.md](ROUTING.md)。

---

# v0.4 测试结论

[最新优化与复验记录](OPTIMIZATION.md)

本次通过 Python 140/140、Node 26/26、MSVC 主机测试和 ARMCLANG 三组目标构建。COM3 的 PB1 等效回环通过 10 次检查。下文保留优化前的测试明细与原报告基线。

原报告环境为 Windows，Python 3.12.14（DSH 运行时）与 Python 3.10.8（系统 `python`），Node 24.21.0，Microsoft Edge（Chromium，headless + CDP）。测试日期：2026-12-21 至 2026-12-22。

## 优化前的历史执行记录

| 层次 | 方法 | 结果 |
|---|---|---|
| Python（v0.1 核心 + v0.2 数据/页面 + v0.3 硬件/实时桥/AI/MCU/流式/审阅 + v0.4 工程对账） | `python -B -m unittest discover -s tests -v` | **125 / 125 通过**（Python 3.12.14；3.10.8 同版本复跑，约 20–22 s） |
| Node 对话核心 | `node --test tests/chat_core.test.js` | **23 / 23 通过** |
| 离线聊天页 | Edge headless + CDP；1440×900 与 390×844 | 全流程通过；无 console error；无横向溢出 |
| live 实物桥页（模拟设备 `--simulated`） | Edge headless + CDP + pyserial `socket://` + `tests/fake_device.py` | 全流程通过；无 console error；无横向溢出 |
| **ST-Link/串口诊断（真实 ST-Link/V2）** | `python -B -m chippilot.hardware --diagnose` + `stlink_cdp_v04.mjs` + 本机 `STM32 STLink 0483:3748` | 识别 ST-Link 无 VCP、不误报实物；页面诊断卡/USB-TTL 建议；无 console error |
| 可选 AI 解释（Mock 服务，非真实模型） | `tests/test_ai.py`（29 项）+ live `/api/ai/chat`；Node mock 服务 + Edge CDP | 全流程通过；AI 卡/开关/显式 `问 AI：`/上下文/错误回退；无 console error |
| 页面内填写 API Key（Mock 服务） | `ai_config_cdp_v04.mjs` + fake 设备 + Edge；设置/保存/刷新/改模型沿用 Key/清除/缺 Key/移动端 | 全部通过；Key/地址不进入 DOM/HTML/health/bootstrap；无 console error |
| 多 MCU 速查 / AI 背景（Mock 服务） | `mcu_cdp_v04.mjs` + fake 设备 + Edge | 13 张卡；选 ESP32 带 `mcuFocus`；通用知识回答；移动端无溢出；状态不变 |
| 实时流式互动（Mock SSE） | `stream_cdp_v04.mjs` + fake 设备 + Edge | 分步增长、思考面板、停止生成、错误兜底、多轮历史；无 console error |
| 工程审阅（CubeMX `.ioc`/软件导入 + LCEDA `.epro2` + LCEDA CLI） | `tests/test_review.py`（9 项）+ `review_cdp_v04.mjs`；本机 LCEDA CLI 示例 `.eprj2` + 真实 `.epro2` 归档 | `.ioc`/main.h/gpio.c/main.c/Keil 解析；页面导入；`.epro2` 3 错误/2 警告；CLI DRC/BOM/网表通过；无 console error |
| **v0.4 工程对账（软件 ↔ 硬件网表）** | `tests/test_reconcile.py`（5 项）+ `review_cdp_v04.mjs`（步骤 2 导入 `.net`）；本机 CubeMX 引脚库 + 合成 F103 工程 + 真实 LCEDA `.eprj2` | 匹配 4/4、PA7 硬件接但 `.ioc` 未配、PA2 `.ioc` 配但网表未接；真实示例无 STM32 → `cross-no-mcu`；无 console error |
| **v0.4 内嵌嘉立创EDA CLI 驱动** | `tests/test_lceda.py`（5 项）+ 真实 `python -B -m chippilot.lceda status` / `extract quickstart.eprj2` + `review_cdp_v04.mjs` 状态条 | 客户端 4.1.128 / 桥接已连接；`extract` 只读读回 BOM/网表/DRC；headless 会话关闭；无 console error |
| **F103 + 4 针 OLED 台架自检 + 正式 v0.3 真机** | `tests/test_bench.py`（5 项）+ GNU Arm GCC 13.3.1 构建 bench 与正式 v0.3（GCC+CubeF1）+ ST-Link 实机烧录 | bench：实机烧录并 SWD 读回 **OLED 0x3C / PB1 PASS**；正式 v0.3：**实机烧录；CH340 COM3 检测/实测通过：`ChipPilot-F103-R1` / FW 0.3 / IN=PB1 / SCAN 1-2 / CP_PASS 10** |
| 真实 DeepSeek API（临时脚本，非自动化） | 12 次小样本：6 次直连（含通用硬件、volatile、ESP32 对比、reasoner 思考流）+ 6 次页面调用（含页面输入 Key、ESP32 背景、受潮问题、实时流式） | R1 上下文、页面输入 Key、通用软件/硬件、多 MCU 与流式回答均得到有用结果；Key 未进页面 |
| 下载验证 | Edge headless 下载，核对三个文件 | `cp_map.h` / `cp_map.diff` / `review.json` 均成功；头文件为 PA7 映射 |
| 启动脚本冒烟 | `cmd.exe /d /c chat.cmd --no-open --http-port 8788`（系统 `python` 3.10.8） | 本地桥成功启动，`/api/health` 返回 `ok:true, version:"0.4", live:true`；Ctrl+C/终止后端口释放 |
| 窗口/资源隔离 | performance 资源条目、CSP、静态断言 | 离线页无外部资源请求；live 只访问同源 `127.0.0.1` API；无外链脚本/字体/图片 |
| C 源码语法检查（仅主机 stub） | TinyCC 0.9.27 + 自写 HAL stub；`cp_link.c` / `cp_probe.c` / `main.c`（无 I²C） | 三个文件编译通过；**不是 ARM 构建，也未运行链接/上板** |
| 真实硬件 / ARM 目标构建 | `bench_oled` 实机 + 正式 v0.3 实机；ST-Link/V2 + pyOCD + CH340 COM3；页面真实硬件 CDP | **已执行**：台架自检 + 正式 v0.3 烧录 + 串口检测/实测 + 页面检测/实测均通过；R1 PCB/JP1 实物、PA7/2-3 路线与 ARMCLANG 构建仍未执行 |

### v0.4 新增的 15 项 Python 测试（含台架自检 5 项）

**`tests/test_reconcile.py` — 5 项**

- Protel 2.0 解析：器件块内空值保留、`*` 结束标记、网络块 `U1-10` 引脚引用、MCU 候选识别。
- 合成 F103 工程：`U1=STM32F103C8T6` + 最小 CubeMX 引脚库；`KEY`/`LED`/`CP_OUT`/`CP_IN` 4 个匹配；`PA7/FAN` 硬件接但 `.ioc` 未配；`PA2/SPARE` `.ioc` 配但网表未接；电源脚不误报未映射；验证引脚表、`main.h`/`gpio.c` 状态与统计。
- 无 STM32 网表（`NE555DR`）→ `cross-no-mcu`，不产生引脚级误报；`STM32F407VGT6` 对照 `.ioc` 的 F103 → `cross-mcu-mismatch`。
- 上传文件（`.ioc`+main.h/main.c/gpio.c）+ `.net` 网表经 `review_upload`/`reconcile` 对账（匹配 2、`.ioc` 配但未接 3）。
- `/api/project/reconcile`：token 校验、结果结构；无 token 403。

**`tests/test_lceda.py` — 5 项（内嵌嘉立创CLI驱动）**

- `parse_version`（JLCEDA Pro / EasyEDA Pro 头部）、`find_cli`（显式路径/环境变量/缺失提示）。
- `status`：真实客户端版本、桥接、会话、文档目录、缓存；找不到时返回可读信息。
- `extract_project`：mock `run` 验证 headless open → 首次“工程未就绪”重试 → invoke 成功 → 无论成功/失败都 `session close --destroy`、清理临时目录。
- `lceda.main(["--json","status"])` 输出纯 JSON 且返回 0。
- `POST /api/lceda/status`：token 校验、`refresh` 透传、结果结构。

**真实客户端验证（2026-12-22）**：`lceda.cmd status` / `python -B -m chippilot.lceda status` → `JLCEDA Pro 4.1.128.eafc08c8`、桥接已连接、文档目录 `D:\lceda-pro\docs`；`python -B -m chippilot.lceda extract ..\chipwork\eda-project\quickstart.eprj2` → 工程 `quickstart` / 板卡 `波形变换电路`，BOM 3678 B、网表 38568 B、PCB 网表 38968 B、原理图 DRC 1 条、PCB DRC 1 组。另对新项目 `1212.eprj2` 的副本运行 `report`：1 错误（PCB DRC Netlist Error）+1 警告（sch DRC CHECKFLOATPIN，21 图元）；项目只有 6 个连接器、无 STM32。`review_cdp_v04.mjs` 断言：标题旁 **嘉立创CLI** 弹窗显示用法（“不需要 ST-Link/串口”）并有实时客户端版本/桥接状态；工程对账对话框状态条显示 **嘉立创EDA CLI 已内嵌 · JLCEDA Pro 4.1.128.eafc08c8 · 桥接已连接**；截图 `chat-lceda-cli.png`。

**`tests/test_bench.py` — 5 项（F103+4 针 OLED 台架自检 + 正式 v0.3 预编译）**

- 两个预编译镜像（SSD1306/SH1106）的 Intel HEX 校验和、`SP=0x20005000`、复位向量 Thumb 位/Flash 范围、HEX 与 BIN 一致、长度 ≤64 KB。
- `bench_main.c` 的接线条目、`PB1/PA7` 判定、OLED 文本 ≤21 字符、PB6/PB7 开漏与 PB1/PA7 下拉配置、无 HAL 依赖。
- `font5x7.h` 37 个字符、每字 5 列、非空；`A` 字模首列校验。
- 正式 v0.3 预编译 `chippilot-v0.3-pb1.hex/.bin`：HEX/BIN 校验一致、`SP=0x20005000`、复位向量 Thumb 位、长度 >5000；包含 `ChipPilot-F103-R1`、`FW=0.3`、`CP:INFO/PING/SCAN/START/STATUS/PONG`；不含 bench-only 的 OLED 文案。
- GCC 正式构建输入齐全：`build_f103_gcc.py` 引用 `startup_stm32f103xb.s` / `stm32f103c8.ld` / `gcc_stubs.c` / `--defsym=end=_ebss`；`v03_flash.cmd` 存在。

**台架自检固件构建与实机验证（2026-12-22）**：GNU Arm Embedded Toolchain 13.3.1（`arm-none-eabi-gcc`）构建 SSD1306 (`text 1831 B / bss 1025 B`, HEX 5208 B) 与 SH1106 (`text 1830 B / bss 1025 B`, HEX 5206 B) 成功；未使用 HAL/CubeF1，`tools/build_bench_gcc.py` 可复现。通过 `bench_flash.cmd` + pyOCD 0.47 + Keil.STM32F1xx_DFP 2.4.1 的 `stm32f103c8` 目标，经 ST-Link/V2 烧录到真实 F103C8T6；SWD 读回：`g_oled_addr=0x3C`、framebuffer 解码为 `OLED 0X3C OK / PB1 PASS L0 H1 / PA7 OPEN L0 H0`；并观察到两页提示切换、PC13 ODR 翻转。**尚未人工确认 OLED 屏幕是否肉眼可见点亮**（若全黑先换 SH1106 版本或查接线）。接线、烧录、预期屏幕与结果解读见 [BENCH_TEST.md](BENCH_TEST.md)。

**正式 v0.3 串口固件构建与真机验证（2026-12-22）**：新增 `tools/build_f103_gcc.py`（GNU Arm GCC 13.3.1 + STM32CubeF1，启动文件用 CubeF1 的 `startup_stm32f103xb.s`、GNU ld 脚本与 newlib-nano；`--defsym=end=_ebss`、`gcc_stubs.c` 提供 `_init/_fini`）。构建 `chippilot-v0.3-pb1.hex`：**5312 B BIN / 15004 B HEX，5220 text + 92 data + 172 bss；FLASH 8.11% / RAM 1.29%**；含 `CP:*` 与 `ChipPilot-F103-R1`/`FW=0.3`；`tests/test_bench.py` 2 项校验。重连 ST-Link 后 `v03_flash.cmd` 烧录成功（擦写 6144 B）；CH340 `COM3` 实测：`CP:INFO` → `ChipPilot-F103-R1 / STM32F103C8T6 / FW 0.3 / IN=PB1`，UID `[已脱敏]`；`CP:SCAN` → `ROUTE=1-2 / PB1_HIGH=6 / PA7_HIGH=0`；`--measure --json` → `simulated:false / CP_PASS 10`；`real_hw_cdp_v04.mjs` 页面点击检测/实测全部断言通过（检测卡无模拟标记、同步 1-2+old、`MATCH / CP_PASS / 10`），截图 历史验证截图。步骤见 [USB_TTL_TEST.md](USB_TTL_TEST.md)。

### v0.3/v0.4 的 65 项 Python 测试（含连接诊断 2 项）

**`tests/test_hardware.py` — 16 项**

- 协议解析（`CP:INFO` / `CP:ERR` / 噪声行）、`CP:SCAN` 计数到 route 的映射（1-2 / 2-3 / open / both / uncertain，含边界值）。
- 端口筛选：USB 优先、蓝牙默认跳过、`--all-ports` 纳入蓝牙、显式 `socket://` 覆盖；内置 pyserial 可导入且本机串口列表结构正确。
- 无候选设备的诚实失败；仅有蓝牙时的跳过说明；非 ChipPilot 设备被拒绝。
- 成功检测：设备名、MCU、FW、PROTO、`IN`、UID、真实扫描 route、计数（0/6）、`countsConsistent`、`STATUS=IDLE`、`measured=None`、`simulated=False`，命令序列包含 `CP:INFO` / `CP:SCAN`。
- 物理跳帽改变后扫描结果随之改变；`open` / `both` / `uncertain` 的 `valid` 标记。
- 实测：PB1 + 2-3 → `CP_HIGH_MISMATCH / 2`；PA7 + 2-3 → `CP_PASS / 10`；PB1 + 1-2 → `CP_PASS / 10`；`sawRunning`。
- 运行中扫描的等待（`BUSY` 后等到空闲）与 CLI `--measure --json` 子进程集成。

**`tests/test_live.py` — 11 项**

- `GET /` 注入 `window.__CHIP_LIVE__` 与 token，保留静态数据与 CSP `connect-src 'self'`；`GET /api/health` 版本 0.3。
- 无/错 token 访问 detect / measure / last 返回 403。
- 带 token 的 detect：真实 `CP:INFO`/`CP:SCAN` 回复、route/计数正确；measure：`CP_HIGH_MISMATCH / 2`；`last` 缓存；请求体 `port` 覆盖服务器默认端口。
- 非法 JSON 400、未知路径 404。
- 设备移除后 `found:false`，无 `device`/`measured`，不伪造。
- 优化后虚拟串口 URL 会自动标记为模拟。用 `--simulated` 也可显式标记。

**`tests/test_ai.py` — 29 项**

- `resolve_config`：无配置返回 `None`；DeepSeek/OpenAI/Ollama 的默认 URL、默认模型与 Key 规则；`compatible` 的显式/环境变量路径；`CHIPPILOT_AI_*` 回退；无效提供方、URL、带用户名密码的 URL、模型名、超时的拒绝。
- 安全：`AIConfig.public()` 不含 Key/base URL；`repr` 不含 Key；Key 不进入请求 JSON 正文。
- `build_messages`：系统提示包含当前实验 JSON 与 `simulated` 说明、禁止操作/编造；历史只取最近 8 条并截断；各种非法输入抛出 `AIInputError`。
- `chat`（对接本地 Mock OpenAI 兼容服务）：POST `/v1/chat/completions`、Bearer Key、model/messages/stream 正确；content parts 数组；401/429/500 映射且 Key 在错误文本中被替换为 `***`；非 JSON/空 choices/空内容报错；超时提示。
- live 集成：未配置 AI 时 `/api/ai/chat` 为 503、页面注入 `ai.enabled=false`；配置后页面/health 含 provider/model 但不含 Key 或上游 URL；带 token 的代理返回 AI 回复并真正把上下文/历史发给 mock；无/错 token 403、非法输入 400、上游失败 502。
- 运行时配置（页面输入 Key）：POST `/api/ai/config` 带 token 可即时启用/替换提供方；`/api/ai/clear` 停用；响应/health/page 不含 Key 或上游地址；无/错 token 403；非法提供方/URL/字段/缺失 Key 400；同服务商且同接口地址时留空 Key 沿用内存 Key，换服务商或换接口地址不沿用；清除后 `/api/ai/chat` 回到 503。
- 流式：`chat_stream` 按 reasoning→delta→done 顺序产出、`stream:true` 与 Accept 头正确；忽略 streaming 的 JSON 回退；空 SSE 内容报错；401/流中错误映射且 Key 脱敏为 `***`；live `/api/ai/chat/stream` 的 SSE 事件/模型/回退、token 与输入校验、未配置 503、上游失败以 SSE error 事件返回；`/api/ai/chat` 一次性接口继续通过。

**`tests/test_chat.py` — 13 项（v0.2 已有，本轮更新断言）**

- 版本为 `v0.4`；`edition = "工程对账 + R1 实证版"`；CSP `connect-src 'self'`；页面含 `__CHIP_LIVE__`、`hw-detect`、`ai-toggle` 与 `/api/ai/chat` 入口；无 `https://` 外部引用；3 个 script 标签；其余离线/转义/不提前闭合 JSON/导出回读/UI id/安全 API 断言保留。
- `test_multi_mcu_reference_data`：`mcu.families` ≥13、id 唯一、仅 STM32F103 标记 R1、包含 ESP32/ESP32-C3/RP2040/AVR/8051/nRF/GD32/CH32/PIC 等、每条含所有速查字段与以问号结尾的示例问题；`mcu-toggle`/`mcu-dialog` 存在于页面。
- `tests/test_chippilot.py` 的 v0.1 核心 32 项继续通过；`tests/chat_core.test.js` 的 23 项继续通过（版本断言为 v0.4；「只有通用兜底回复带 `aiCandidate:true`」断言）。

**`tests/test_review.py` — 9 项**

- CubeMX `.ioc`：SWD 冲突/缺失、`Mcu.Pin` 重复、缺 Signal、重复外设信号、I²C/UART 单边配对、重复/非法标签、无生成代码提示；`.ioc` ↔ `main.h` 的 `<Label>_Pin`/`<Label>_GPIO_Port` 不一致与缺失；路径分派/旧 `.epro` 提示。
- `.epro2`：最小 V3 归档（缺原理图页、空位号、重复位号、全空 PAD_NET）→ 3 类错误；带 `SCH_PAGE` 和命名网络时不再报缺原理图/无网络，只提示单焊盘网络。
- CLI 结果解析：BOM 重复/空位号、原理图 DRC 条目、分组 PCB DRC 扁平化、网络数与统计；live `/api/project/review` 的 token、路径校验与结果结构。
- 软件解析：`gpio.c` 的 `HAL_GPIO_Init` 块与 `.ioc` 对照（方向/Pull/缺失）；`main.c` 的 `HAL_Init`/`SystemClock_Config`/`MX_GPIO_Init`/主循环；Keil `.uvprojx` 的 Device 与 `.ioc` MCU、`FilePath` 缺失；页面导入（`.ioc`+main.h、ZIP、`.epro2`）与 `/api/project/review-import`。

### 离线页 Edge CDP 全流程

流程：初始欢迎（含 `检测实物` chip）→ 离线点 `检测实物`：只显示「离线演示模式 + 如何启动 `chat.cmd`」，**不生成硬件卡**；点 `连接方法` 得到 PA9/PA10 指南 → 离线点 AI 胶囊：打开设置对话框但隐藏 Key 表单，只显示需要 `chat.cmd` 的提示（静态页不接收 Key）→ 重置 → 点「JP1 改到 2-3 了」→ 推演卡 + diff → 问「为什么读不到？」→ 确认导出 → 下载三文件 → 切新固件 → 四步演示 → 引脚速查 / 使用说明 → 重置 → 实验台 `open` → 接回 1-2 → 切 2-3 并导出下载 → 移动端 390×844 初始/失配/导出/说明 → 无横向溢出。

- 下载目录得到 `cp_map.h`、`cp_map.diff`、`review.json`；`cp_map.h` 含 `CP_IN_PORT GPIOA` 与 `GPIO_PIN_7`。
- 控制台/页面无 JS 异常或 error 级日志；离线页 `performance` 资源条目为空（全部内联）；桌面端右侧实验台在 1440×900 内完整显示（含实物检测卡、页脚、引脚速查）。

### live 页 Edge CDP 全流程（`--simulated` + fake 串口设备）

测试脚本启动 `tests/fake_device.py`（TCP 9422）、`python -B -m chippilot.live --serial-port socket://127.0.0.1:9422 --simulated`、Edge headless；页面所有检测结果均带「模拟设备（非实物）」标记。

1. 初始：顶栏「实物桥就绪 · 待检测」，工作台「待检测」。
2. 点 `检测实物`：fake 设备 PB1 + JP1 2-3 → 页面显示设备 `ChipPilot-F103-R1`、UID、FW 0.3、IN `PB1`、扫描 `2-3`、`PB1 0 / PA7 6 · 6 轮`；同步实验台为 2-3 + 旧固件 → `CHANGE` / `CP_HIGH_MISMATCH`，出现 diff；顶栏与工作台标「模拟设备」。
3. 点对话建议 `运行实测`：真实 pyserial 发 `CP:START`、轮询到 `CP_HIGH_MISMATCH / 2`；硬件卡显示「与推演一致（推演 CP_HIGH_MISMATCH / 2 次）」；实验台状态不变。
4. 确认导出并下载三个文件；`cp_map.h` 映射到 PA7。
5. 把 fake 设备换成 PA7 + JP1 2-3（同一 TCP 端口重连）：点顶栏检测 → IN `PA7`、route `2-3`；同步为 2-3 + 新固件 → `MATCH` / `CP_PASS`；点 `运行实测` → `CP_PASS / 10`，与推演一致。
6. 停止 fake 设备 → 再点检测 → 显示「未检测到实物 / 未发现实物」，无设备卡、无实测值，顶栏显示未发现实物。
7. 移动端 390×844 live 页面：点 `检测实物` → 硬件卡显示模拟设备、页面无横向溢出；工作台显示实物检测状态与按钮。
8. 全程无 JS 异常/console error；设备记录的命令顺序（INFO → STATUS 等 → SCAN → STATUS → START → STATUS 轮询）由测试断言和设备记录佐证。

### 可选 AI 解释 Edge CDP（Mock OpenAI 兼容服务，非真实模型）

内部脚本 `chipwork/ai_cdp_v04.mjs` 在同一页面同时启动 fake 串口设备（`--simulated`）、带 `--ai-provider compatible --ai-base-url http://127.0.0.1:<mock>/v1 --ai-model mock-ai` 的 live 桥，以及本地 Node mock OpenAI 服务（非真实模型；返回固定 `【MOCK-AI-REPLY】` 文本与 `model: mock-ai-2026`）。断言全部通过：

1. 页面注入 AI 配置：标题右侧 `AI 解释 · mock-ai`、`AI 解释已开启` 的隐私提示、欢迎语多出 `问 AI 当前情况`；帮助对话框状态显示提供方/模型。
2. 规则未覆盖的自由问题（「如果板子受潮了应该先看什么？」）只触发一次 AI 请求；请求为 `/v1/chat/completions`，末尾是用户问题，system 含「当前实验事实」与禁止操作声明，历史包含上一条规则问候；页面出现独立 AI 卡（标注「非规则引擎结论或实测」），**实验状态仍为未声明**，未出现规则兜底气泡。
3. 随后用 `检测实物` / `运行实测` 读取模拟设备（2-3 + PB1 → CHANGE / `CP_HIGH_MISMATCH` 2），再问自由问题：system 上下文包含 `jp1=2-3`、`firmware=old`、`state=CHANGE`、`simulated=true`、`route=2-3`、`input=PB1`、`result=CP_HIGH_MISMATCH`、`checks=2`；**不包含设备 UID**；历史带入上一轮用户问题与 AI 回复。
4. `#ai-toggle` 关闭后，未知问题回到规则兜底（「这句我还没听懂」），不发 AI 请求；重新开启后，规则内的 `JP1 改到 1-2 了` 仍由规则引擎处理（状态变 `MATCH`），不发 AI 请求、不出现 AI 卡。
5. `问 AI：解释当前实验状态` 强制走 AI：前缀被剥离，上下文为最新 `1-2 + old + MATCH`，状态不变。
6. Mock 上游返回 500 时：页面显示「AI 解释没有成功：AI 服务返回 HTTP 500：mock upstream failure」，随后附规则兜底，**不新增 AI 卡**；帮助对话框内的 `AI 解释` 开关也能关闭/重新开启并更新状态。
7. 移动端 390×844：欢迎区的 `问 AI 当前情况` 仍可见，桌面标题区（含 AI 胶囊）隐藏，帮助内的 AI 开关可用；无横向溢出。

截图（均为 **Mock AI + 模拟设备**，不是真实模型/硬件）保存在 `docs/images/chat-ai-enabled.png`、`chat-ai-answer.png`、`chat-ai-context.png`、`chat-ai-help.png`、`chat-ai-settings.png`。

### 页面内填写 API Key Edge CDP（Mock 服务 + 模拟设备）

内部脚本 `chipwork/ai_config_cdp_v04.mjs` 在 **没有启动 AI**（无 `--ai-provider`、清理相关环境变量）的 live 桥、fake 串口设备与 mock OpenAI 服务下，验证“直接输入 API Key 启用 AI”：

1. 初始：`AI 解释 · 未配置`，无 AI chip；health `ai.enabled=false`。
2. 点 `#ai-toggle` 打开 `AI 解释设置`；表单默认 DeepSeek，API Key 是空密码框，服务商/模型/接口地址与“只存在内存”说明齐全。
3. 选 `compatible`，填 mock 的接口地址/模型/Key，点保存：对话框关闭，胶囊变为 `AI 解释 · mock-ai`，欢迎 chip 与 composer 提示更新；health 立即为 enabled；**无需重启**。响应、page DOM/HTML、bootstrap、health 均不含 Key 或上游地址；Key 输入框清空。
4. 提问：AI 请求使用页面填写的 Key（`Authorization: Bearer …`）与模型；AI 卡正常。
5. 刷新：页面仍显示已配置且欢迎 AI chip 存在（配置在服务端内存）；页面仍不含 Key。
6. 从 `?` → 填写 / 更换 API Key… 重新打开：provider/model 预填、Key 框为空、显示“清除配置”；只改模型并保存，服务端沿用内存 Key，下一次请求仍带同一 Key 且使用新模型。
7. 清除配置：胶囊回到未配置、欢迎 chip 移除、health disabled；再问自由问题回到规则兜底且不再请求 AI。
8. 空 DeepSeek Key 提交：对话框保持打开并显示内联错误（提到 API Key / `DEEPSEEK_API_KEY`）；关闭后 Key 输入清空，AI 仍关闭。
9. 移动端 390×844：通过帮助里的 `填写 / 更换 API Key…` 打开设置，无横向溢出。

全程无 console error；截图：`config-01-unconfigured.png`、`config-02-settings.png`、`config-03-configured-settings.png`（空 Key）/`config-04-validation-error.png`、`config-05-mobile-settings.png`（内部；不随包分发）。正式文档使用 `docs/images/chat-ai-settings.png`。

### 多 MCU 速查 / 讨论背景 Edge CDP（Mock 服务 + 模拟设备）

内部脚本 `chipwork/mcu_cdp_v04.mjs` 验证扩宽后的 AI 与多 MCU UI：

1. 初始 `MCU · 通用`；`#mcu-toggle` 打开「多 MCU 软硬件协同速查」，13 张卡覆盖 STM32F103/F4/G4/H7、ESP32/ESP32-C3、RP2040、ATmega328P、STC89C52、nRF52840、GD32F303、CH32V203、PIC16F877A；STM32F103 卡带「当前 R1」；说明明确 R1 确定性边界。
2. 选 ESP32 → 胶囊 `MCU · ESP32`、`#mcu-focus-label` 更新、可点「问 AI 关于所选 MCU」；请求 system 中包含 `"mcuFocus":{"id":"esp32"` 与 Xtensa LX6 摘要；用户问题含 ESP32 与软硬件协同；回答为 AI 卡、状态保持未声明。
3. 清除背景后问「如果板子受潮了应该先看什么？」：`mcuFocus:null`；system 已含「通用软件/硬件问题」、MCU 架构等通用知识要求且不再含旧的 R1-only 限制；Mock 回复出现在 AI 卡（不是旧提示词的拒绝）。
4. 帮助 → 打开 MCU 速查 → 选 STM32F4 → 胶囊更新；移动端 390×844 经帮助打开速查、无横向溢出。

Mock CDP 的内部截图在 `chipwork/shots-v03-mcu/`；**正式文档图片** 历史验证截图、历史验证截图 来自随后用真实 DeepSeek 跑的页面链路（见下）。源码数据在 `chippilot/mcu_data.py`，说明在 [MCU.md](MCU.md)。

### 实时流式互动 Edge CDP（Mock SSE 服务 + 模拟设备）

内部脚本 `chipwork/stream_cdp_v04.mjs`（Mock OpenAI 兼容服务按请求返回带延迟的 SSE）验证：

1. 普通回答：轮询到多段文本增长（13→27→40→53→71 字）；流中 `AI 解释 · 思考中…` 胶囊、「正在生成回答… N 字」、停止按钮与 `.card-ai.is-streaming` 可见；完成后停止按钮/状态隐藏、胶囊恢复模型、追加建议 chips，请求带 `stream:true`；状态保持未声明。
2. `reasoning_content`：先看到「思考过程（模型推理 · 实时）」展开面板（「正在思考… 3 字」）；内容逐段增长；完成后自动折叠但可展开；正文正常；第二轮请求历史包含第一轮流式回答。
3. 停止生成：慢速 SSE 中途点击「停止生成」→ 保留部分文本、停止按钮/状态切到「已停止生成」、busy 释放；等待 650 ms 文本不再增长（停止后无新 token）；可继续提问。
4. 上游 500：SSE `error` 事件 → 「AI 解释没有成功」+ `mock stream upstream failure`，不新增 AI 卡，busy 释放、胶囊恢复。

无 console error（修复了中止时 `reader.cancel()` 的未处理 Promise 拒绝）。内部截图 `stream-01-live.png`、`stream-03-reasoning.png`、`stream-06-stopped.png` 等；**正式文档图片** 历史验证截图 来自随后真实 DeepSeek 流式页面，`chat-ai-reasoning.png` 来自本 Mock CDP。

### ST-Link / 串口诊断（v0.4 更新，2026-12-22 真机）

- 本机连接的真实调试器为 `USB\VID_0483&PID_3748`（`STM32 STLink`，ST-Link/V2，WinUSB）；它**不提供虚拟串口**，Windows `SerialPort.GetPortNames()` 只有蓝牙 COM4–7。
- `python -B -m chippilot.hardware --diagnose` 识别为 `stlink-no-serial`，列出 ST-Link 与蓝牙串口，并给出 USB-TTL（PA9/PA10/GND）接线建议；`python -B -m chippilot.hardware`（检测实物）返回 `found:false`，消息明确“ST-Link 不是串口”，不再给笼统的“没有串口/请插 ST-Link 虚拟串口”。
- 页面新 **连接诊断** 按钮、`连接诊断`/`ST-Link 没有串口` 聊天意图、失败卡片的 ST-Link 识别与 USB-TTL 提示；`stlink_cdp_v04.mjs` 真实打开无 COM 的 live 页面：诊断卡含 `STM32 STLink / 0483:3748 / 虚拟串口：无`、`检测实物` 失败卡提到 ST-Link+USB-TTL、聊天意图创建诊断卡；无 console error。截图 历史验证截图。
- 新增测试：`test_hardware.test_stlink_is_diagnosed_as_swd_not_serial`（ST-Link/V2 无 VCP；374B VCP 正向识别）、`test_live.test_hardware_diagnose_endpoint_is_read_only_and_explains_stlink`（token、只读、不覆盖 `last_action`）。
- **未做**：没有通过 ST-Link 烧录/调试目标（本机没有 F103 板、未装 Keil/STM32CubeProgrammer/pyOCD/OpenOCD，也没有 SWD 读取）；诊断是 USB 枚举只读，不打开调试器。

### 工程对账（v0.4 主线）与工程审阅

- **Edge 工程对账 CDP（`review_cdp_v04.mjs`，Mock AI）**：读 `.ioc` 夹具 → 1 错误/1 警告；AI 请求 system 含 `"projectReview":{"kind":"cubemx"` 与 `mainh-mismatch`；读真实 `nfc-campus.epro2` → 3 错误/2 警告/1 提示；清除；**页面导入 5 个软件文件**（`.ioc` + main.h/main.c/gpio.c + Keil，不填路径）→ 源文件 3/代码行 48/GPIO 初始化块 4/Keil 芯片 STM32F103C8；**步骤 2 导入合成 `.net` 网表** → 对账 1 错误/2 警告/1 提示；主控 U1/STM32F103C8T6/LQFP48，匹配 4/4，PA7/FAN 硬件接但 `.ioc` 未配，引脚表 7 行；第二次 AI 请求含 `"kind":"reconcile"`、`"hardware_mcu":"STM32F103C8T6"`、`cross-pin-unconfigured`；手机 390×844 无溢出；无 console error。
- **`tests/test_reconcile.py` 5 项**：Protel 解析；合成 F103 工程对账（4 匹配 / PA7 未配置 / PA2 未连接；电源脚不误报）；无 MCU 与系列不一致；上传 + `.net`；`/api/project/reconcile`。**`tests/test_review.py` 9 项**覆盖 `.ioc`/main.h/gpio.c/main.c/Keil、`.epro2`、导入、CLI 解析、`/api/project/review*`。
- **本机 CubeMX 引脚库**：真实 `STM32F103C(8-B)Tx.xml` 与 `STM32G030C(6-8)Tx.xml` 成功解析（LQFP48，48 pin）；合成测试用独立最小 XML，不依赖安装。**真实双端对账仍缺**：本机无真实 CubeMX `.ioc`，也没有带 STM32 的完整 EDA 工程（官方示例 `quickstart.eprj2` 无 STM32，对账正确给 `cross-no-mcu` 并保留 DRC/BOM 结果）。
- **本机 LCEDA Pro CLI 4.1.128**：官方示例 `.eprj2` 导出 BOM 20 行/33 位号/16 网络；sch DRC 1 警告（`ATTRMATCHCODE`）、PCB DRC 1 错误（`Netlist Error`）；当前对账复跑得到 33 器件/16 网络、`cross-no-mcu`。CLI 会话关闭，示例工程未修改；脚本只读、不保存。`.eprj2` 验证，`.eprj3` 未实机；`.epro2` 由直接解析覆盖。
- **真实 `.epro2` 归档**：`【校园卡】安职大NFC校园卡`（PCB 名 `Az NFC`，4.2 MB，65 元件，PCB-only）：**3 错误 / 2 警告 / 1 提示**（7 空位号、10 组重复位号/45 元件、155 条 PAD_NET 全空、缺 `SCH_PAGE`、`nb1`）；对账提示 `cross-no-netlist`，不做假引脚级结论。直接解析未运行 DRC。
- **未验证**：真实 CubeMX `.ioc`、真实 STM32 EDA 双端对账、`.eprj3` 实机；`.ioc`↔EDA 自动交叉核对现已在合成 + 最小引脚库上验证，但真实工程符号脚号/封装对应关系仍需用户文件确认。

### 真实 DeepSeek API 验证（2026-12-22，非自动化）

用临时测试凭据（没有写入项目/文档/页面）跑了两类验证：

- 直连：`ai.chat` 请求默认 `deepseek-chat`，响应 `model=deepseek-flash`，回复「连接测试成功」；另问「这个回环测试有什么局限性？」得到基于当前上下文的范围内解释。
- 页面链路：`python -B -m chippilot.live --ai-provider deepseek --ai-timeout 60 --simulated` + `tests/fake_device.py` + Edge。模拟设备检测/实测为 `2-3 + 旧固件 → CHANGE / CP_HIGH_MISMATCH · 2` 后，用 `问 AI：请只根据当前实验事实回答：JP1 接在哪一组？固件读取脚是哪个？刚才的回环实测结果和采样次数是什么？` 调用真实 API：约 **1.0 s** 返回；卡片徽章为 `AI · deepseek-flash`，胶囊为 `AI 解释 · deepseek-chat`；回复正确写出 `2-3`、`PB1`、`CP_HIGH_MISMATCH`、2 次采样与 `simulated=true`；实验状态保持 `CHANGE`；页面 HTML 不含 Key；无 console error。（扩宽前同一会话问「板子受潮」曾被旧 R1-only 提示词拒绝。）
- **页面输入 Key 路径**：live 不带 `--ai-provider` 启动（health `ai.enabled=false`），在设置里选择 DeepSeek、只粘贴 Key 并保存；pill 变为 `AI 解释 · deepseek-chat`；发 `问 AI：请只回复六个字：页面输入成功`，真实回复「页面输入成功」，卡片徽章 `AI · deepseek-flash`。保存后页面 DOM/输入框/HTML、health 均不含 Key；无 console error。脚本 `chipwork/real_ai_config_cdp_v03.mjs`。
- **扩宽后通用知识 / 多 MCU 验证（另 3 次直连）**：
  - 通用硬件「如果板子受潮了应该先看什么？」→ 给出断电/断电池、检查腐蚀/短路、无水乙醇清洁、低温干燥、分级上电等步骤（不再拒绝）。
  - 通用软件「嵌入式 C 语言里 volatile 什么时候必须用？」→ 解释编译器优化语义、ISR 共享变量、外设寄存器、DMA 缓冲区，并区分原子性/内存屏障。
  - 带 `mcuFocus=ESP32` 问「ESP32 和 STM32F103 在软硬件协同上主要有哪些区别？」→ 正确比较 3.3 V/不耐 5 V、strapping 脚、ADC2/Wi-Fi 冲突、双核/FreeRTOS、工具链、射频/时钟等，并提醒核对数据手册。
- **多 MCU / 通用问题真实页面链路**（`chipwork/real_mcu_cdp_v03.mjs`；live 不传 AI 参数 + fake 设备 + 页面填 Key）：点 `MCU · 通用` → 选 ESP32 → 点「问 AI 关于所选 MCU」→ 真实回复覆盖 ESP-IDF/Arduino/MicroPython、UART0/esptool/JTAG、strapping 脚、ADC2 与 Wi‑Fi、与 STM32F103 的差异，`AI · deepseek-flash` 卡、状态保持未声明、页面不含 Key；清空背景后直接问「如果板子受潮了应该先看什么？」→ 得到断电/断电池、检查腐蚀与短路、清洁干燥、限流上电等通用硬件步骤。截图：历史验证截图（速查 + 选 ESP32）、历史验证截图（ESP32 回答）、历史验证截图（受潮排查回答）；设备仍为 `--simulated`，不是实物。
- **实时流式真实页面链路**（`chipwork/real_stream_cdp_v03.mjs`；live 不传 AI 参数 + fake 设备 + 页面填 Key）：问「请用约 220 字解释 GPIO 上拉和下拉的区别，并说明在 STM32 配置时要注意什么。」→ 首 token 约 **270 ms** 可见；约 **1.8 s** 完成；每 45 ms 轮询到 17 个不同的中间长度（1, 17, 35, 110, 124, 139, 146, 182, 197, 213, 224, 238, 250, 268, 279, 294, 302 字）；流中状态「正在生成回答… N 字」、停止按钮与「思考中」胶囊可见；最终回复完整（内部上下拉电阻、开漏 I²C、`GPIOx_PUPDR`、复位默认状态、5 V 容忍等）；状态保持未声明，页面不含 Key，无 console error。截图 历史验证截图（流式中）。
- **`deepseek-reasoner` 思考流直连**：`ai.chat_stream` + `model=deepseek-reasoner`，问「请用一句话说明：GPIO 上拉和下拉的区别。」→ 0.6 s 完成；`reasoning` 约 42 字（如「用户要一句话说明上拉和下拉的区别…」）→ `delta` 约 66 字 → `done`，响应 `model=deepseek-flash`。说明真实 DeepSeek 会返回 `reasoning_content`；页面思考面板的交互由 Mock SSE 验证（`chat-ai-reasoning.png`），未做真实推理面板截图。
- 真实截图：历史验证截图（设备仍为模拟）。测试脚本为工作区内部 `chipwork/real_ai_cdp_v03.mjs`，不随正式包分发。

### 本轮附加的 C 语法检查（不能替代 ARM 构建）

- 用 TinyCC 0.9.27（主机端）和自写的最小 HAL stub 头，分别编译 `firmware/src/cp_link.c`、`firmware/src/cp_probe.c`、`firmware/standalone/main.c`（不启用 `CP_ENABLE_I2C`），三个编译命令退出码均为 0。
- 检查中发现并修复了 `cp_link.c` 缺少 `#include "cp_map.h"` 的问题（否则 `CP_IN_PORT` 等宏未定义）。
- **局限**：TinyCC 不是 ARMCC/ARMCLANG；stub 不模拟真实 HAL/CMSIS，不检查 `-Wall -Wextra -Werror` 的 ARM 编译告警，没有链接、没有生成 `.hex/.bin`、没有上板运行。`main.c` 的 `--i2c` 分支未参与此检查。后续 ARM 目标构建见 [优化复验](OPTIMIZATION.md)。

### 启动脚本与本机串口枚举

- 用 `cmd.exe /d /c chat.cmd --no-open --http-port 8788` 冒烟：在系统 `python`（3.10.8）下 live 桥成功启动，`/api/health` 为 `ok:true, version:"0.3", live:true`。此前发现 `.cmd` 若使用 LF 行尾会被 cmd 错误解析，`chat.cmd` 与 `chat-offline.cmd` 已改为 CRLF。
- 在未接硬件的本机执行 `python -B -m chippilot.hardware --json`：`found:false`、`candidates:0`、`skipped:4`（COM4–COM7 均为蓝牙标准串行）；消息为「没有发现可探测的 USB 串口（已跳过 4 个蓝牙串口）」。没有用蓝牙口冒充检测成功。
- `chat-offline.cmd` 与 `demo.cmd` 的批处理行尾同为 CRLF；`chat-offline.cmd` 只打开静态页，不含网络逻辑。

## v0.1 已有记录（沿用，本轮未重跑）

以下为 v0.1 阶段留下的验证记录；v0.2/v0.3 没有在本机重跑这些主机 C 与 ARM 构建。v0.3 只改了 `firmware/standalone/main.c`、`tools/build_f103.py`，并新增 `cp_link.c` / `cp_link.h`；因此旧记录**不能**当作新串口固件的构建结果。

| 层次 | 当时的方法 | 当时结果 |
|---|---|---|
| 设计输入 | 原始 EDA 2.0.0 网表与精简网表分别为配合 U1 引脚表读取 | 13 个底板器件，比较字段零差异 |
| 主机 C | Visual Studio 2019，MSVC，C11，警告视为错误 | PB1 与 PA7 两种配置各通过 6 组回环场景和 1 组 I²C 模拟检查 |
| 离线页面（v0.1） | Edge 离线，视口宽 1100 与 390 像素 | 4 个场景切换与预期一致，无横向溢出 |
| 目标固件（v0.1） | ARM Compiler 6.7，STM32CubeF1 1.8.6，Cortex-M3 | 3 组完成汇编、编译、链接、AXF → HEX/BIN；BIN 为 1704 / 1704 / 2928 字节 |

### GPIO 对照（v0.1 主机 C 模拟）

| 主机 C 用例 | 结果 | 采样次数 |
|---|---|---|
| 正常连接 | CP_PASS | 10 |
| 毫秒计数器溢出回绕 | CP_PASS | 10 |
| 断开下拉 / 恒低 | CP_HIGH_MISMATCH | 2 |
| 恒高 | CP_LOW_MISMATCH | 1 |
| 接另一输入，仍采旧脚 | CP_HIGH_MISMATCH | 2 |
| 故障后重新开始 | CP_PASS | 10 |

v0.1 目标构建旧记录：PB0 → PB1 与 PB0 → PA7 的 BIN 均为 1704 字节、初始 SP `0x20000680`、复位向量 `0x08000189`；附加 I²C 版本为 2928 字节。PB1 与 PA7 镜像长度相同、内容不同。v0.2 当时为 Python 44/44 + Node 22/22 + 离线 Edge 流程通过；v0.3 为 Python 108/108 + Node 23/23；优化前的 v0.4 为 Python 125/125 + Node 23/23，并加入工程对账/页面导入/`.net` 对账/ST-Link 诊断；9 套 CDP 全部通过（含真实硬件页面 CDP）。

## 未验证与边界

- **真实硬件已验证（F103C8T6 + 4 针 OLED + ST-Link/V2 + CH340 USB-TTL）**：`bench_oled` 实机烧录并读回（OLED 0x3C / PB1 PASS）；正式 v0.3 实机烧录后 CH340 `COM3` 检测/实测通过：`ChipPilot-F103-R1 / STM32F103C8T6 / FW 0.3 / IN=PB1`、UID `[已脱敏]`、`CP:SCAN ROUTE=1-2`（PB1_HIGH=6 / PA7_HIGH=0）、`CP:STATUS CP_PASS CHECKS=10`；`real_hw_cdp_v04.mjs` 在真实页面断言无模拟标记、设备/扫描一致、同步 `1-2 + old`、`MATCH / CP_PASS / 10`、无 console error；截图 历史验证截图。**未做**：R1 PCB/JP1 实物（用杜邦线 PB0→1k→PB1 等效）、PA7/2-3 路线、AHT20 等其它 I²C 外设。`tests/fake_device.py` 只验证协议与软件链路，**不是实物**；带 `--simulated` 的界面仍会标明。
- 原报告验证了 GNU Arm GCC 13.3.1 编译的 PB1 固件。本次追加通过 ARMCLANG 目标编译，包括 `--i2c` 分支。编译结果不能证明 I²C 外设工作正常。
- **扫描/时序是设计值**：6 轮 ×（50 ms 高 + 50 ms 低）、阈值 ≥5 / ≤1、上电先自检一次，均未在真实板卡上测过；真实 R1 的 R3、下拉、JP1 接触和杜邦线会让计数与理想值不同（预期会有少量边界读数，`both/uncertain` 会被警告）。
- **实测不是示波器**：结果来自 `CP:STATUS` 状态与采样次数；离线推演使用理想下拉模型。一致不代表上升沿、电源完整性与焊接质量；失配也不能区分断路、虚焊、错接或改脚。
- **I²C**：`bench_oled` 已实测 4 针 OLED（软件 I²C，PB6/PB7，0x3C 应答）；`cp_i2c.c` 的可选地址检查仍只在 `CP_ENABLE_I2C` 构建时运行、仅调试器 Watch 可见；v0.3 串口协议不返回 I²C 结果，AHT20/其它 I²C 器件未测。
- **浏览器**：只在 Windows Edge（Chromium）上完整回归；Firefox/Safari 未测。移动端只验证 390×844 视口下的布局与流程，不是原生 App。
- **平台**：COM 端口枚举只在 Windows 上测试；Linux/macOS 的 pyserial 路径未验证。`--simulated` 的 fake 设备是 TCP 测试替身，不是真实串口驱动。
- **AI 验证边界**：DeepSeek 已完成真实 API 验证（2026-12-22；请求 `deepseek-chat`，响应 `model=deepseek-flash`），包括启动参数路径、**页面内输入 Key** 路径、扩宽后的通用硬件、嵌入式 C `volatile`、ESP32 vs STM32F103 对比、真实页面的 ESP32 背景与受潮问答，以及**实时流式**（首 token ~270 ms、1.8 s、17 个中间阶段）与 `deepseek-reasoner` 思考流（共 12 次小样本：6 直连 + 6 页面）；但这只是小样本，不能代表长期稳定性、配额、延迟分布或其它模型。**Ollama、OpenAI 及其它兼容端点未在真实服务上验证**；`tests/test_ai.py` 与 Mock AI CDP 使用本地 mock OpenAI 兼容接口（`mock-ai` / `mock-ai-2026`）。首次使用其它服务时请先发一句简单问题验证。默认不配置 AI 时不发任何模型请求；离线静态页永不调用 AI。页面输入的 Key 仅保存在 `live.py` 内存，不写盘；重启进程后需重填。
- **流式验证边界**：真实流式只做了一次短问答；停止生成、中途断开、思考面板交互与上游 500 均由 Mock SSE 验证，真实 `deepseek-reasoner` 仅直连验证了 `reasoning_content` 事件（未截真实思考面板）。忽略 `stream:true` 的兼容端点会回退为整段 JSON；不支持 SSE 的浏览器（当前只验证 Edge/Chromium）不保证逐字。流式输出仍是模型生成内容，不能作为规则结论或实测。
- **多 MCU 知识边界**：13 类 MCU 速查是家族级典型摘要（人工整理、非引脚/寄存器数据库），未逐个料号或开发板实测；当前确定性实验台、回环推演、串口检测与 `cp_map.h` 导出仍只支持 STM32F103C8T6 + R1。其它 MCU 的 AI 回答属于通用知识/方案建议，可能出错；请核对数据手册、参考手册、开发板原理图和 SDK。`tests/test_chat.py` 只检查速查数据字段与 R1 标记，不验证电气/时序。
- **未接入**：EDA 实时会话、正式固件的自动烧录（`bench_flash.cmd`/`v03_flash.cmd` 手动触发 + pyOCD）、自动修复、其它板型/G030/重映射、正式 R1 固件的 OLED 绘图（仅 `bench_oled` 有 OLED 自检显示）/温湿度解码。可选 AI 仅对 DeepSeek 做过小样本真实验证，Ollama、OpenAI 及其它兼容端点未在真实服务上测试（见上）；v0.1 CLI 的 `--local-model` 适配器只用模拟响应测试过，且与页面 AI 模块互不相连。

**下一步的验证清单**：正式 v0.3 已在 F103 + CH340 + ST-Link 上跑通（PB1/1-2）；剩余为 R1 PCB/JP1 实物、PA7/2-3、AHT20 等外设与真实 CubeMX `.ioc` + EDA 双端对账；步骤见 [USB_TTL_TEST.md](USB_TTL_TEST.md) 与 [HARDWARE.md](HARDWARE.md)。


## 2026-12-24 顶层优先、信号间距与泪滴复验

- `python -B -m unittest discover -s tests -v` 共 193 项通过，其中 `test_routing_policy.py` 覆盖 13 个专项场景。Node 的 `tests/chat_core.test.js` 共 26 项通过。
- 实际调用嘉立创 CLI，保存并重新打开两个独立工程副本。R1 为 34 个已接引脚、42 处泪滴，DeepLoop 为 99 个已接引脚、125 处泪滴。PCB DRC 与飞线均为 0。两个示例的泪滴轮廓、网络、铜层与规划一致，异网间距、同层 3W、跨层信号夹角和逐脚网表比对均通过。
- [复验数据及限制](../examples/design-demo-complex/README.md) 记录了原理图警告、回流缺口和未覆盖的工程验证。


## 2026-12-24 底层专用与地铜回流复验

Python 共 202 项、前端 26 项通过。新增 `tests/test_reference_plane.py` 的 9 项测试覆盖分阶段电源布线、顶层主干引导点、非法换层、分离铜区、线宽边缘避空、钻孔和采样点之间的狭缝。

DeepLoop 实际重开结果为 0 条底层走线、25 个接地过孔、1 片连通地铜、0 组 PCB DRC、0 条飞线。22 个网络和 99 个已接引脚与上一版目标及当前副本原理图一致。保留 3 组原理图警告。详情见 [回流交互对比](../examples/design-demo-complex/expected/return.html) 和 [验收记录](../examples/design-demo-complex/README.md)。

## 2026-12-26 对称扇出与局部整理

Python 211 项、Node 26 项通过。新增 9 项覆盖横竖两种扇出、等长但形状有误的回读、阻挡与错误节距、差分组保护、局部替换索引、引导点、短段合并和密度排序。

嘉立创实际重开 R1 与 DeepLoop，两份 PCB 的 DRC 和飞线均为零。R1 为 57 段、41 处泪滴，原理图检查无异常。DeepLoop 为 201 段、103 处泪滴，原理图仍有 3 组警告。详见 [工程复验](../examples/design-demo-complex/README.md)。

## v0.6 工程复盘

新增 `tests/test_studio.py` 的 13 项测试，覆盖只读预检、已有铜线、BLOB 归档提示、改脚配置、规则、文件选择、包内相对路径、清单复核、文件变化、历史范围、离线页面和本机接口授权。验收方法见 [使用指南](STUDIO.md)。

DeepLoop 和 R1 均重新运行嘉立创 CLI 并重开。DeepLoop 为 22 网、99 脚、201 段，PCB DRC 与飞线为零，原理图保留 3 组警告。R1 为 10 网、34 脚、57 段，原理图及 PCB DRC 为空，飞线为零。

## v0.7 体检与单段补线

Python 243 项及 Node 26 项通过。新增 19 项覆盖跨平台网表读写、逐脚差异、坐标换算、飞线、3W 定位、只读副本、补线边界和原理图索引延迟。运行 `python -B -m unittest discover -s tests -v` 及 `node --test tests/chat_core.test.js` 即可执行。

R1 和 DeepLoop 已经通过编辑器保存重开，PCB DRC 和飞线均为零。DeepLoop 保留 3 组原理图警告。另在嘉立创实际读取 R1 正常板、断线板、错网板。错网补线被拒绝，断线补线副本重开后 34 个引脚网络一致、PCB DRC 和飞线为零。详见 [对照实验](BOARD-CHECK.md)。

## v0.8 API 辅助布线与离线复用

- 通过 DeepSeek 官方接口调用 deepseek-flash，两次在线请求分别用于内置 R1 与 DeepLoop。模型只返回编号网络的偏好。仓库提供本次建议的本地映射与匹配摘要，见 [策略目录](../examples/ai-routing)。模型下次返回的建议可能不同。
- R1 在线规划给出 5 条建议。整体应用时，部分候选把过孔从 6 增到 9，保留本地方案。增加局部重试后离线复用同一次建议，第 6 轮采纳 I2C1_SDA 和 I2C1_SCL 的缩短偏好。实际变化发生在 I2C1_SDA，长度从 32.417 mm 降至 31.576 mm。全板走线从 204.58 mm 降至 203.74 mm。6 个地过孔，41 处泪滴，10 个网络和 34 个端点匹配，双端 DRC 与飞线为 0。
- DeepLoop 在线规划给出 4 条隔离建议。完整应用未通过寻路约束。离线复用时最后一轮只加强 SPI2_SCK 与 I2C1_SCL 的隔离，得到一个额外可行方案，仍由本地第 3 轮胜出。22 个网络、99 个端点、555.33 mm、25 个地过孔、103 处泪滴，100% 顶层信号。地铜 1 个连通区，PCB DRC 与飞线为 0。原理图仍有 1 组 ATTRMATCHCODE 和 2 组 CHECKFLOATPIN，电流及压降预算不完整。未完成 SI、PI、EMC 或投板验证。
- 两个示例均从独立副本重开，重新检查网表、铜线几何和参考地。结果包内的复盘来自增加局部重试后的离线复用。兼容接口通过本机模拟服务与页面验证。此版本未用其他厂商的真实付费接口验证。
- 新增 17 个策略测试。完整回归命令见 [README](../README.md)，覆盖匿名化、错误响应、请求鉴权、服务商切换、只读预检、离线复用、建议排序、筛选和本地回退。

## v0.8 多轮反馈更新

在 DeepLoop 上实际调用 deepseek-flash 四次。每个不同候选均由嘉立创 CLI 在单独的布局副本上写入和核查。共检查 1 个本地基准和 4 个引导候选。

| 轮次 | 目标 | 转弯 | 短段 | 总长 mm | PCB DRC / 飞线 | 决定 |
|---|---|---:|---:|---:|---|---|
| 基准 | 本地第 3 个候选 | 122 | 16 | 555.329 | 0 / 0 | 保留 |
| 1 | EEPROM_WP、I2C1_SDA | 116 | 14 | 555.255 | 0 / 0 | 采用 |
| 2 | PROBE_IN、EXP_INT | 113 | 14 | 555.255 | 0 / 0 | 采用 |
| 3 | PROBE_OUT | 113 | 14 | 555.106 | 0 / 0 | 采用 |
| 4 | I2C1_SCL、PROBE_IN | 113 | 14 | 555.106 | 0 / 0 | 综合指标未改善，保留第 3 轮 |

重新打开最终板，规划直线 188 段，编辑器分段后回读 192 段，22 个网络、99 个已接引脚核对一致，分支倒角 25 处，泪滴 102 处。基准为 103 处，部分焊盘引出直段过短，程序按净空及可用长度跳过。地铜连通区 1 个，25 个地过孔。2,584 个投影采样点未见缺口，排除同网通孔引出区 83 点。SPI2_SCK、SPI2_MOSI、SPI2_MISO 和 FLASH_CS 的铜线几何和回流检查结果与原版相同，最小几何余量 66.166 mil。原理图保留 1 组 ATTRMATCHCODE 和 2 组 CHECKFLOATPIN，仍需复核。

[逐轮复现命令](AI-ROUTING.md) · [回归测试](../tests/test_iteration.py)
