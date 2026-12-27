# 多 MCU 速查与通用软硬件知识（v0.3 扩展）

> **先说边界**：右侧「本次实验」、R1 回环推演、`cp_map.h` 导出与串口检测仍**只针对 STM32F103C8T6 + R1 板**。本页新增的是：**AI 软硬件助手可以回答通用嵌入式软件/硬件知识，并讨论 13 类常见 MCU**；以及一个多 MCU 速查/讨论背景面板。其它 MCU 的回答是通用知识/经验，不是本页规则结论或实测，也没有经过对应开发板的验证。具体引脚、寄存器、时钟、供电、时序与工具链行为，请核对对应数据手册、参考手册、开发板原理图和 SDK 文档。

## 1. 现在能问什么

在已启用 AI（页面里填 Key，或 `--ai-provider …` / 环境变量启动）的前提下：

- **当前 R1 实验**：仍按页面规则/实测上下文回答（例如解释 `CP_HIGH_MISMATCH`、JP1/固件、下一步检查）。
- **通用软件知识**：C/C++、`volatile`/中断/DMA、启动流程、链接脚本、HAL/LL/SDK、RTOS、状态机、调试、单元测试、通信协议、版本/工具链差异等。
- **通用硬件知识**：电源、去耦、时钟/晶振、复位、GPIO 电平/上下拉、UART/I²C/SPI/CAN/USB、ADC/PWM/定时器、驱动/隔离、PCB/EMC、受潮/焊接/调试测量等。
- **多 MCU**：STM32F1/F4/G4/H7、ESP32、ESP32-C3、RP2040、ATmega328P、STC89C52、nRF52840、GD32F303、CH32V203、PIC16F877A 等的选型、工具链、下载调试、启动/时钟、常见坑与对比。
- **不指定 MCU 也能问**；如果指定「讨论背景」，AI 会自动拿到该 MCU 的摘要（`mcuFocus`）。

## 2. 怎么用 MCU 速查 / 设置讨论背景

- **桌面**：对话区标题旁 `MCU · 通用` → 打开「多 MCU 软硬件协同速查」。13 张卡片包含：内核、供电/时钟、下载/调试、工具链、特点与常见坑。
- **手机**：`?` → 多 MCU 速查与知识问答 → **打开 MCU 速查…**。
- 点某张卡的 **设为 AI 背景**：胶囊变为 `MCU · ESP32`（举例），AI 的上下文中会带 `mcuFocus`；再点 **问 AI 关于所选 MCU** 可直接生成一个有针对性的问题。也可以继续自己问。
- 点 **通用背景** 清除；背景只存在当前页面内存，**刷新后回到「通用」**。
- `MCU · 通用` 时也可以直接问具体 MCU；系统提示会把它当通用嵌入式知识问题回答，但不会自动附带 `mcuFocus`。
- **不改变右侧实验台**：MCU 背景只是 AI 讨论的知识背景，不影响 JP1/固件/状态/实测/导出，也不会让规则引擎支持其它芯片。



> 截图来自真实 DeepSeek 页面链路：live 不传 AI 参数 → 页面填 Key → `MCU · ESP32` → 问 AI；串口设备仍是 `--simulated` 模拟设备（非实物）。真实 DeepSeek 的通用与多 MCU 直连验证记录见 [AI.md](AI.md) 与 [TESTS.md](TESTS.md)。

## 3. 13 类 MCU 速查（家族级摘要）

> 下表是**典型值/经验摘要**，不是具体料号的数据手册；同一家族不同型号可能差很多。`mcu_data.py` 中还包含每类的一句「特点」、常见坑和一个示例问题。

| 家族（速查） | 内核 | 典型供电 / 逻辑 | 最高时钟 | 下载/调试 | 常用工具链 | 典型协同要点 / 坑 |
|---|---|---|---|---|---|---|
| **STM32F103C8T6**（当前 R1） | Arm Cortex-M3 | 2.0–3.6 V；R1 3.3 V | 72 MHz | SWD / ST-Link | Keil MDK、STM32CubeF1（HAL/LL）、CubeIDE | AFIO 重映射；PB3/PB4/PA15 调试占用；ADC 时钟；本页确定性实验只针对它 |
| **STM32F4**（F407/F411 等） | Cortex-M4F | 1.8–3.6 V | 84–180 MHz | SWD / JTAG | STM32CubeF4 | 时钟树/Flash 等待周期；DMA 流/通道冲突；CCM RAM |
| **STM32G4**（G431/G474 等） | Cortex-M4F | 1.71–3.6 V | 约 170 MHz | SWD | STM32CubeG4 | 运放/比较器/ADC/HRTIM 的引脚与地布局；PWM 采样时序 |
| **STM32H7**（H743/H750 等） | Cortex-M7 | 1.62–3.6 V | 480–550 MHz | SWD / JTAG | STM32CubeH7 | Cache 与 DMA 一致性；AXI/SRAM/DTCM 地址；多电源域；外部 Flash 启动 |
| **ESP32**（WROOM-32 等） | Xtensa LX6 双核 | 3.0–3.6 V（3.3 V） | 240 MHz | UART0；JTAG 可选 | ESP-IDF、Arduino-ESP32、MicroPython | 不耐 5 V；strapping 脚；ADC2 与 Wi‑Fi 冲突；34–39 仅输入 |
| **ESP32-C3** | RISC-V 单核 | 3.3 V | 160 MHz | USB Serial/JTAG、UART | ESP-IDF、Arduino-ESP32 | GPIO 少；strapping 脚；USB/JTAG/串口共用 |
| **RP2040**（Pico 等） | Cortex-M0+ 双核 | 3.3 V IO | 133 MHz | SWD + BOOTSEL | C/C++ SDK、MicroPython、Arduino-Pico | 无片内 Flash（外部 QSPI + boot2）；PIO/DMA；3.3 V IO |
| **ATmega328P**（Uno R3 等） | AVR 8 位 | 2.7–5.5 V；Uno 5 V | 16 MHz | ISP/ICSP、bootloader | Arduino IDE、avr-gcc | 5 V 逻辑与 3.3 V 器件；Flash/RAM 小；fuse 位；ADC 参考 |
| **STC89C52** | 增强 8051 8 位 | 5 V 常见 | 11.0592/12 MHz 常见 | UART ISP（冷启动） | Keil C51、STC-ISP | 5 V；P0 开漏；无片上 ADC；12T/1T 差异；ISP 冷启动 |
| **nRF52840** | Cortex-M4F | 1.7–5.5 V 供电；IO 常见 3.3 V | 64 MHz | SWD | nRF Connect SDK（Zephyr）、nRF5 SDK | 2.4 GHz 天线/匹配；低功耗；NCS/Zephyr 版本差异 |
| **GD32F303**（GD32F103 可参考） | Cortex-M4F / M3 | 3.3 V 常见 | F303 约 120 MHz；F103 约 108 MHz | SWD | GD32 固件库、Keil 等 | 与 STM32 的时钟/Flash 等待/ADC 时序/外设差异；不要假设完全兼容 |
| **CH32V203** | RISC‑V（WCH 青稞） | 3.3 V 常见 | 约 144 MHz（按型号） | WCH‑Link / 两线调试 | MounRiver Studio、WCH SDK、RISC‑V GCC | 启动文件/链接脚本、SDK/工具链、WCH‑Link 接线、外设命名差异 |
| **PIC16F877A** | PIC 8 位 | 4.0–5.5 V 常见 | 20 MHz | ICSP（PGD/PGC/MCLR） | MPLAB X + XC8 | 配置位；14 KB Flash/368 B RAM；无 USB；5 V 电平；复用脚 |

> 上表只是速查。每个家族的 `name / core / voltage / clock / debug / toolchain / highlights / watch / ask` 原文在 `chippilot/mcu_data.py`，构建后内联进 `examples/chat/chat-data.json` 的 `mcu.families`。

## 4. 真实 AI 验证（2026-12-22）

扩宽系统提示后，用真实 DeepSeek API（请求 `deepseek-chat`，响应 `model=deepseek-flash`）做过三次通用知识直连验证：

1. **通用硬件**：「如果板子受潮了应该先看什么？」→ 给出断电/断电池、检查腐蚀与短路、无水乙醇清洁、低温干燥、分级上电等步骤（此前旧提示词会拒答）。
2. **通用软件**：「嵌入式 C 语言里 volatile 什么时候必须用？」→ 解释编译器优化语义、ISR 共享变量、外设寄存器、DMA 缓冲区，并指出 volatile 不保证原子性/内存序。
3. **多 MCU**：带 `mcuFocus=ESP32` 问「ESP32 和 STM32F103 在软硬件协同上主要有哪些区别？」→ 比较 3.3 V 逻辑/不耐 5 V、strapping 脚、ADC2/Wi‑Fi 冲突、双核/FreeRTOS、工具链、射频与时钟等，并提醒核对数据手册。

这些是**模型回答**，不是规则结论，也没有实物验证。模型/提供方可能变化；Ollama、OpenAI 等其它提供方未在真实服务上验证。

另外，`real_mcu_cdp_v03.mjs` 用**真实 DeepSeek + 页面输入 Key + 模拟设备**跑通了页面链路：不传 AI 参数启动 → 页面里填 Key → 选 `MCU · ESP32` → 点「问 AI 关于所选 MCU」→ 回答覆盖 ESP-IDF/Arduino/MicroPython、UART0/esptool/JTAG、strapping 脚、ADC2 与 Wi-Fi、与 STM32F103 的差异（历史验证截图）；清除背景后直接问「如果板子受潮了应该先看什么？」→ 给出断电、检查腐蚀/短路、清洁干燥、限流上电等步骤（历史验证截图）。两次均显示 `AI · deepseek-flash` 卡，实验状态保持未声明，页面/health 不含 Key，无 console error。此后页面默认改为**实时流式**输出（历史验证截图，见 [AI.md](AI.md) 2.8）；MCU 问答同样受益于流式/停止生成，但真实多 MCU 页面链路是在流式改造前的一次性验证。

## 5. 验证与边界

- **自动化**：`tests/test_chat.py` 的 `test_multi_mcu_reference_data` 检查 13 类 MCU 数据字段/唯一性/R1 标记/示例问题；`tests/test_ai.py` 检查扩展后的系统提示包含通用软硬件知识与多 MCU 内容、`mcuFocus` 进入上下文。Python **120/120**、Node **23/23**、既有 CDP 与新的 `mcu_cdp_v04.mjs`、`stream_cdp_v04.mjs` 通过；工程对账的引脚库已实读 F103/G030 家族 XML（见 [RECONCILE.md](RECONCILE.md)）。
- **浏览器 CDP（Mock AI + 模拟硬件）**：MCU 速查 13 张卡；选 ESP32 → `MCU · ESP32` → 提问上下文带 `mcuFocus`；清除背景问受潮问题得到通用回答；帮助入口可选 STM32F4；移动端无横向溢出；实验状态不被改变。
- **真实 DeepSeek 页面链路**：见第 4 节；共 12 次小样本（6 直连 + 6 页面，含实时流式与 `deepseek-reasoner` 思考流），详见 [AI.md](AI.md) 5.2。
- **没有验证的东西**：其它 MCU 的真实板卡、引脚复用/电气/时钟/工具链/烧录、生成其它 MCU 的 pinmap/头文件/工程、AI 回答中的具体数值/寄存器/库函数细节。确定性实验台/导出仍只支持 STM32F103C8T6 + R1。
- **AI 不是执行器**：MCU 速查/背景/回答都不会改变 JP1、固件、实测、导出或烧录；AI 失败时仍回退规则/提示错误。

## 6. 增加或修改 MCU 条目

1. 编辑 `chippilot/mcu_data.py` 的 `MCU_FAMILIES`；每个条目应包含 `id`、`short`、`name`、`vendor`、`family`、`core`、`voltage`、`clock`、`debug`、`toolchain`、`highlights`、`watch`、`ask`，以及 `r1`（只有 R1 的 STM32F103C8T6 为 `true`）。
2. 运行 `python -B -m chippilot.chat` 重建页面/数据；`python -B -m chippilot.chat --check` 校验；运行测试（`test_multi_mcu_reference_data` 会检查字段与当前 R1 标记）。
3. 新条目只影响**速查与 AI 讨论背景**；不会让规则引擎自动支持该 MCU 的 pinmap/导出/检测。若要做确定性支持，需要另行建立该板卡的网表、引脚表、时钟/电气约束和验证记录。
