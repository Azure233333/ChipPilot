# 实物检测：接线、串口协议与本地桥（v0.3 固件协议 / v0.4 页面）

[本次 COM3 复验](OPTIMIZATION.md)

「连接诊断」只枚举，可选串口。启动时使用 `chat.cmd --serial-port COM3` 会固定端口，网页无法改选。请按实际 COM 号启动。检测和实测都会驱动 PB0。输入「实物状态」或「上次实测」仅查看本页记录。

CLI 支持 `--port` 与 `--serial-port`。找不到设备返回 1。指定 `--measure` 且已识别设备，但因接线不确定等原因没有得到测量值时返回 2。退出码 0 表示命令完成，是否通过请检查 `measured.result` 与 `checks`。

> **状态先说清楚**：v0.3 的「真实串口 → 识别设备 → 扫描实际 JP1 → 运行回环实测 → 与推演对照」完整链路**已在真实 F103 上跑通**：本机 **STM32F103C8T6 + 4 针 OLED + ST-Link/V2 + CH340 USB-TTL（COM3）**；`bench_oled` 台架自检实机烧录并读回（OLED 0x3C / PB1 PASS）；正式 v0.3（GNU GCC 13.3.1 + CubeF1 构建、`v03_flash.cmd` 烧录）在 CH340 COM3 上识别 `ChipPilot-F103-R1 / STM32F103C8T6 / FW 0.3 / IN=PB1`，JP1 扫描 `1-2`（PB1_HIGH=6 / PA7_HIGH=0），`CP_PASS / 10`，页面检测/实测与推演一致（历史验证截图）。**仍未做**：R1 底板/JP1 实物（本次用杜邦线 `PB0→1kΩ→PB1` 等效）、PA7/2-3 路线、AHT20 等其它 I²C、真实 CubeMX+EDA 双端对账；原 ARMCLANG/CubeIDE 流程未使用。详见 [USB_TTL_TEST.md](USB_TTL_TEST.md)。
> v0.4 页面新增 **连接诊断**（`--diagnose`）区分 USB 串口与 ST-Link/DAPLink 调试器：**ST-Link（尤其 PID 3748 的 ST-Link/V2）是 SWD 调试/烧录器，不是串口，不能直接用于 ChipPilot 检测**。软件串口链路仍用 `tests/fake_device.py` + 真实 pyserial、HTTP 桥和 Edge 验证；带 `--simulated` 的界面会标明。

> v0.3 另有一个**默认关闭的可选 AI 解释**（规则没覆盖的自由问题/`问 AI：…`），它与检测、扫描、实测完全独立，不能改变硬件状态或代替实测；配置与边界见 [AI.md](AI.md)。本文的检测流程不需要 AI。

v0.3 在 v0.2 的离线推演基础上新增一条**可选的本地实物通路**：

```
F103 开发板 ──USART1 (PA9 TX / PA10 RX, 115200 8N1)── USB-TTL ── PC
   │                                                            │
   └─ PB0/R3/JP1/PB1/PA7 回环接线                          pyserial
                                                                ▼
                                                 chippilot/hardware.py
                                                                ▼
                                          chippilot/live.py（127.0.0.1 本地桥）
                                                                ▼
                                    浏览器 chat 工作台：检测 / 同步实验台 / 实测 / 对照
```

没有检测到设备时，页面仍然只是 v0.2 的离线推演；不会凭空出现「已连接实物」。

---

## 1. 先用什么、不用什么

| 需要 | 说明 |
|---|---|
| 一块 STM32F103C8T6 开发板 | 按本项目 R1 默认引脚：PB0 输出、PB1 默认输入、PA7 备用输入 |
| v0.3 串口固件 | 必须包含 `firmware/src/cp_link.c`；v0.2 及更早固件没有串口协议，**不会响应检测** |
| USB-TTL 适配器 | 3.3 V TTL 电平（CH340 / CP2102 / FT232 等均可），常见为 COMx |
| 回环与 JP1 | 按 [WIRING.md](WIRING.md) 接 PB0 → R3 1 kΩ → JP1 → PB1/PA7；或先做直连实验 |
| Python 3.10+ | 主机端；pyserial 已内置在 `chippilot/_vendor/serial`，无需 pip 安装 |

**不需要**：IDE 插件、EDA 实时会话、联网、模型、Node.js 或浏览器自动化工具。

**不能做**：自动烧录、自动改固件、自动改 `cp_map.h`、绕过你确认写文件、检测 OLED/AHT20 的实际应答（I²C 仍未在 v0.3 串口链路中暴露）。

---

## 2. 接线：USART1 与 USB-TTL

USART1 使用 **PA9（TX）** 与 **PA10（RX）**，115200 8N1，3.3 V TTL。

> **PA9 / PA10 不在 R1 底板的 J1/J2 排针上。** 需要从外接开发板排针引出（以板上丝印为准；U1 封装脚号不能当排针位置）。不要拔掉或改动其它回环接线。

| 开发板（U1） | USB-TTL | 说明 |
|---|---|---|
| PA9（USART1_TX） | RXD | 开发板发 → 适配器收 |
| PA10（USART1_RX） | TXD | 适配器发 → 开发板收 |
| GND | GND | **必须共地** |
| — | — | 不要接 5 V；TTL 适配器必须是 3.3 V 电平 |

注意：

- **先断电再接线**；不要让杜邦线碰到 3.3 V / 5 V 以外的引脚。
- USB-TTL 的 3.3 V 电源脚**不要**直接给开发板供电，除非你已核对该适配器的供电能力与开发板电源方案；通常只接 TX/RX/GND。开发板由它原有的 USB/3.3 V 电源供电。
- 若开发板/ST-Link 的虚拟串口也占用 PA9/PA10，先确认跳线（SB）或拔掉 ST-Link 的 TX/RX，避免两个主机同时驱动一条线。
- 不要使用 5 V TTL（会损坏 F103 引脚）；确认适配器电平跳线在 3.3 V。
- 先用 USB-TTL 供电后插拔会引入不确定性；**每次改 JP1、改 PB0/PB1/PA7 或改串口线都先断电**。

### 2.1 先验证哪一步

1. **只测串口固件**：烧好 v0.3 固件，只接 PA9/PA10/GND 和 USB-TTL；用串口助手 115200 8N1 发 `CP:PING`，应收到 `CP:PONG,OK=1`（或直接运行下面的 `hardware` CLI）。
2. **再接回环**：按 [WIRING.md](WIRING.md) 接 PB0 → R3 → JP1 → PB1/PA7；上电后固件本身仍会先跑一次回环（v0.1 行为），主机检测会等它结束再扫描。
3. 点「检测实物」核对设备名、IN 和扫描计数。需要回环结果时点「运行实测」。

`CP:INFO` 里的 UID 来自 F103 的 96 位唯一 ID（`0x1FFFF7E8`），可用来区分不同芯片；同一芯片不同固件/重启应保持稳定。

---

## 3. 固件串口协议

行协议：主机发送 ASCII 命令 + `\n`（`\r` 可省略）；设备回复以 `\r\n` 结束。主机按 `CP:` 前缀解析，忽略启动噪声和非 `CP:` 行。

### 3.1 命令表

| 主机发送 | 设备回复（成功） | 说明 |
|---|---|---|
| `CP:INFO` | `CP:INFO,PROTO=1,FW=0.3,DEV=ChipPilot-F103-R1,MCU=STM32F103C8T6,IN=PB1,UID=A1B2C3D4E5F6` | 识别设备与固件实际读取脚；`IN` 可为 `PB1` 或 `PA7` |
| `CP:PING` | `CP:PONG,OK=1` | 存活确认 |
| `CP:SCAN` | `CP:SCAN,ROUTE=2-3,PB1_HIGH=0,PA7_HIGH=6,ROUNDS=6` | 真实扫描 JP1；同时重置回环状态为 IDLE |
| `CP:START` | `CP:START,OK=1` | 从 IDLE/终态启动一次回环；运行中返回 BUSY |
| `CP:STATUS` | `CP:STATUS,RESULT=CP_PASS,CHECKS=10` | 查询当前回环状态/采样数 |

错误回复：

- 未知命令：`CP:ERR,CODE=UNKNOWN`
- 回环运行中再次 `CP:SCAN` 或 `CP:START`：`CP:ERR,CODE=BUSY`

`CP:INFO` 的 `DEV` 以 `ChipPilot` 开头、`PROTO=1` 才会被主机当成 ChipPilot 设备；其它设备不会通过。

`CP:SCAN` 的 `ROUTE` 和计数由设备按第 4 节的规则给出；`CP:STATUS` 的 `RESULT` 取值：

| 值 | 含义 |
|---|---|
| `IDLE` | 尚未开始；`CHECKS=0` |
| `RUNNING` | 回环进行中；`CHECKS=0`（或当前采样数） |
| `CP_PASS` | 10 次采样全部通过；`CHECKS=10` |
| `CP_HIGH_MISMATCH` | 输出拉高时读到低（第 2 次采样）；`CHECKS=2` |
| `CP_LOW_MISMATCH` | 输出拉低时读到高（第 1 次采样）；`CHECKS=1` |

### 3.2 主机的检测流程

`chippilot/hardware.py` 的 `detect_hardware()`：

1. 枚举串口；默认**跳过蓝牙串口**、优先 USB 串口；显式 `--serial-port` 或 `--port` 优先。
2. 打开串口（115200，8N1，短超时）；清掉残留输入。
3. 重试 `CP:INFO`（启动/复位时设备可能还没就绪）；要求 `DEV`、`PROTO=1`、`IN` 等字段有效。
4. 轮询 `CP:STATUS` 直到不是 `RUNNING`（上电自检/上一次测试结束）。
5. 发送 `CP:SCAN`，按回复的计数（以及设备自报 `ROUTE`）判断实际 JP1。主机**独立**由计数推导 route，避免设备回报不一致时误信。
6. 查询 `CP:STATUS`，确认回到 IDLE；返回设备、扫描与状态。

`measure_hardware()` 在检测完成后额外：

7. 发 `CP:START`；轮询 `CP:STATUS` 直到终态（PASS / HIGH / LOW MISMATCH），记录 `CHECKS` 与是否见过 `RUNNING`。
8. 关闭串口。

任何一步失败都不会伪造结果：返回 `found:false`、`errors` 与可读 `message`。如果存在多个候选串口，会逐个尝试；如果串口都没回应，最终仍是「未检测到实物」。

---

## 4. 真实 JP1 扫描（`CP:SCAN`）

扫描不读主机声明，也不依赖固件读取脚；它在 PB1、PA7 的默认下拉条件下给 PB0 加一个高电平脉冲：

```
for i in 1..6:
    PB0 = HIGH;  delay 50 ms
    读 PB1  (若高则 PB1_HIGH += 1)
    读 PA7  (若高则 PA7_HIGH += 1)
    PB0 = LOW;   delay 50 ms
PB0 = LOW
```

两个输入都有下拉，所以悬空/断路时读低。6 轮的高电平次数：

| `PB1_HIGH` | `PA7_HIGH` | `ROUTE` | 含义 |
|---|---|---|---|
| ≥ 5 | ≤ 1 | `1-2` | PB0 经 R3 跟到 PB1（接 1-2） |
| ≤ 1 | ≥ 5 | `2-3` | PB0 经 R3 跟到 PA7（接 2-3） |
| ≤ 1 | ≤ 1 | `open` | 都不跟随：无跳帽/断路/接线断开 |
| ≥ 5 | ≥ 5 | `both` | 两边同时跟随：异常/短接，不能据此自动改实验台 |
| 其它 | 其它 | `uncertain` | 读数混杂，需要断电检查接线 |

`ROUTE=both` / `uncertain` 是**异常信号**：UI 会显示设备已响应，但不会把 JP1 自动同步到实验台，并要求先断电检查 JP1、R3 与接线。`1-2` / `2-3` / `open` 才会触发自动同步。

`firmware/standalone/main.c` 上电后会先 `CP_Start()` 跑一次回环（保留 v0.1 的独立运行行为）；`CP:SCAN` 会把回环状态重置为 `IDLE`，之后主机可正常检测与重新实测。若开启了 `CP_ENABLE_I2C`，每次完成回环后会执行原 v0.1 的 I²C 地址检查（只在调试器 Watch 中可读，**不会通过 v0.3 串口协议返回**）。

---

## 5. 主机端命令

### 5.1 `chat.cmd`（推荐）

双击根目录的 `chat.cmd` 会启动本地实物桥（`python -B -m chippilot.live`），并自动打开浏览器。这个窗口需要保持打开；按 Ctrl+C 停止。

- 页面右上角/工作台「实物检测」→ 点「检测实物」，或直接说 `检测实物`。
- 没发现串口时点 **连接诊断** 或说 `连接诊断` / `ST-Link 没有串口`：会列出串口与 USB 调试器、判断是否存在虚拟串口，并给出接线建议。**它只读枚举，不打开、不烧录调试器。**
- 检测成功后自动把扫描到的 JP1 与固件 `IN` 同步到右侧实验台，并给出差异/推演。
- 点「运行实测」或说 `运行实测`，主机发 `CP:START` 并轮询真实结果；卡片显示「与推演一致 / 不一致」。
- 没接设备时如实显示「未检测到实物」；静态直接打开页面（离线）时，点检测只会告诉你如何启动本地桥。
- 传参：`chat.cmd --serial-port COM5`、`chat.cmd --serial-port socket://127.0.0.1:9422`、`chat.cmd --all-ports`。没有 Python 3.10+ 时脚本会退回打开离线页。

纯离线推演：双击 `chat-offline.cmd`，或直接打开 [`examples/chat/index.html`](../examples/chat/index.html)。

### 5.2 只测硬件，不开页面

```powershell
# 只读诊断：串口 + ST-Link/DAPLink + 为什么没有串口（不改状态、不烧录）
python -B -m chippilot.hardware --diagnose
python -B -m chippilot.hardware --diagnose --json

# 枚举本机串口并检测（蓝牙串口默认跳过）
python -B -m chippilot.hardware

# 自动选择 USB 串口，检测（INFO + 等待空闲 + SCAN + STATUS）
python -B -m chippilot.hardware

# 指定端口；加 --measure 会运行回环并等待终态
python -B -m chippilot.hardware --port COM5 --measure --json

# 测试/演示：使用 fake 串口设备（socket）
python -B tests/fake_device.py --tcp-port 9422 --input PB1 --route 2-3 --delay 0.15
python -B -m chippilot.hardware --port socket://127.0.0.1:9422 --measure --json
```

- 蓝牙串口默认跳过（Windows 上很多是蓝牙链接上的标准串行，不能指望它连 F103）；如确有 USB 蓝牙串口要尝试，加 `--all-ports`。
- 端口枚举失败、端口被占用、不是 ChipPilot 设备、超时等都会返回可读错误，不会抛出到页面之外。

### 5.3 本地桥 API

`chippilot/live.py` 只绑定 `127.0.0.1`（默认 8765，占用会换端口）。页面加载时，服务把一次性 token 注入页面；所有 `/api/hardware/*` 请求必须带 `X-ChipPilot-Token` 才能访问（跨站页面拿不到 token，返回 403）。

| 方法与路径 | 请求头/体 | 返回 |
|---|---|---|
| `GET /` | — | 注入 `window.__CHIP_LIVE__` 的聊天页 |
| `GET /api/health` | — | `{ok, app, version, live}` |
| `GET /api/hardware/last` | `X-ChipPilot-Token` | 最近一次检测/实测结果 |
| `POST /api/hardware/detect` | token；`{}` 或 `{"port":"COM5"}` | `{ok, action:"detect", result}` |
| `POST /api/hardware/measure` | token；同上 | `{ok, action:"measure", result}` |
| `POST /api/hardware/diagnose` | token；`{}` | `{ok, action:"diagnose", result}`（只读；不改 `last_result`/实验状态） |

虚拟串口 URL 自动标记为模拟。`--simulated` 是**测试/演示模式**：结果会带 `simulated: true`，界面会显示「模拟设备（非实物）」。真实设备不要加这个参数。`--no-open` 禁止自动开浏览器，`--verbose` 打印请求日志。

---

## 6. 页面上的表现

**检测成功（旧固件 PB1 + JP1 2-3 的模拟设备示例）** —— 注意卡片右上角与顶栏的「模拟设备（非实物）」标记：

![检测到模拟设备：扫描 JP1 2-3，同步实验台为 2-3 + 旧固件](images/chat-change.png)

**实测结果对照**：主机读取设备真实 `CP:STATUS`，与当前推演对比；不一致时会提示先核对固件、供电与接线：

![回环实测 CP_HIGH_MISMATCH / 2，与推演一致](images/chat-measured.png)

**没有设备时**：不会出现实测值或成功卡片；展示错误摘要与排查建议：

![未检测到设备时的诚实提示](images/chat-notfound.png)

**静态离线页点检测**：说明需要 `chat.cmd` 启动本地桥，而不是生成假结果：

![离线页的检测提示](images/chat-offline-detect.png)

更多截图（新固件 CP_PASS、导出、移动端）见 [CHAT.md](CHAT.md)。

### 6.1 检测后的自动同步规则

| 设备真实读到的 `IN` | 扫描 `ROUTE` | 行为 |
|---|---|---|
| PB1 | 1-2 | 同步为 1-2 + 旧固件 → `MATCH` / `CP_PASS` 10 次 |
| PB1 | 2-3 | 同步为 2-3 + 旧固件 → `CHANGE` / `CP_HIGH_MISMATCH` 2 次，给出 diff |
| PB1 | open | 同步为 open + 旧固件 → `OPEN`；提示断电检查 |
| PA7 | 1-2 | 同步为 1-2 + 新固件 → `CHANGE` / `CP_HIGH_MISMATCH` 2 次 |
| PA7 | 2-3 | 同步为 2-3 + 新固件 → `MATCH` / `CP_PASS` 10 次 |
| PA7 | open | 同步为 open + 新固件 → `OPEN` |
| 任意 | both / uncertain | **不同步**；卡片警告接线异常，需断电检查 |
| 其他（非 PB1/PA7） | 任意 | 不自动切换固件；提示固件映射不在本版范围 |

同步后仍沿用 v0.1/v0.2 的规则引擎：只有 `CHANGE` 才生成 diff；仍要你确认才导出；导出是浏览器下载，不会自动写工程目录。检测和实测都**不会自动烧录**。

### 6.2 实测对照

实测完成后，页面把当前推演的 `prediction.result` / `prediction.checks` 与设备 `measured.result` / `measured.checks` 对照，显示「与推演一致」或「与推演不一致（推演 … / … 次）」。

- 推演是**理想下拉模型**；实测来自真实 `CP:STATUS`。二者一致能增加信心，但不能证明示波器意义上的波形、上升沿或电源完整性。
- 不一致时优先核对：固件 `IN` 是否真的改了、桥接/跳帽是否在 `CP:SCAN` 之后被改动、R3 与共地、供电、串口线；不要只凭一次失配改脚。
- 如果接线是 `both/uncertain` 或固件映射未知，不会给出对照，避免拿不可比的推演做结论。

---

## 7. 构建与烧录 v0.3 固件

本次在 ARMCLANG 与 CubeF1 下构建了三个目标。未烧录新固件，包内预编译镜像保持原样。详见 [BUILD.md](BUILD.md)。

预期步骤（在你已有工具链的机器上）：

1. 按 [BUILD.md](BUILD.md) 准备 ARM Compiler 6 + STM32CubeF1 1.8.6，设置 `CHIPPILOT_CUBE_F1`、`CHIPPILOT_ARM_BIN`。
2. `tools/build_f103.py` 的源文件列表已包含 `firmware/src/cp_link.c`；用新目录运行构建，例如：
   ```powershell
   python -B tools/build_f103.py --out build/fw-pb1
   # 或 PA7 版
   python -B tools/build_f103.py --map build/pa7/cp_map.h --out build/fw-pa7
   ```
3. 用该板适配的 ST-Link / STM32CubeProgrammer / Keil **人工**下载生成的 `firmware.hex` 或 `firmware.bin`，复位。构建脚本本身不连接板卡、不烧录。
4. 接 USB-TTL（第 2 节），运行 `python -B -m chippilot.hardware --port COMx --measure --json` 或 `chat.cmd` 验证。

把串口链路集成到已经运行的 CubeMX/Keil 工程时：

- 加入 `firmware/src/cp_link.c`，把 `firmware/include` 加入头文件搜索路径；同时保留你的 `cp_map.h`。
- 在 `main()` 的 GPIO 与 HAL 初始化之后调用 `CP_Link_Init()`；主循环频繁调用 `CP_Link_Poll()` 和 `CP_Poll()`（不能有长时间阻塞任务，否则 2.5 s 左右的主机命令超时可能会被触发）。
- 不要在中断里调用 `CP_Link_Poll()`；不要在主机测试运行中修改 PB1/PA7 的 GPIO 模式。`CP_Link_Init()` 使用 USART1 的 PA9/PA10 和 AFIO/RCC 时钟；若你的工程已占用 USART1、PA9、PA10 或用了重映射，需要先改引脚/方案。
- 如果你已经有自己的 `main.c`，可只参考 `firmware/standalone/main.c` 的串口与主循环集成方式，不要直接复制整个文件覆盖你的业务逻辑。

`cp_link.c` 使用寄存器级 USART1 + HAL GPIO/RCC（不依赖 HAL UART 模块）；`BRR = (PCLK2 + baud/2) / baud`（16 倍过采样），对 8 MHz HSI 与 72 MHz 时钟都已按公式计算。**这只是源码推导，不是上板验证。**

---

## 8. 限制与未验证事项

- **已验证**：`bench_oled` 在真实 F103C8T6 + 4 针 OLED + ST-Link/V2 上烧录并读回 RAM（OLED 0x3C / PB1 PASS）；正式 v0.3 实机烧录 + CH340 COM3 串口检测/实测（`IN=PB1`、`ROUTE=1-2`、`CP_PASS 10`）+ 页面真实硬件 CDP 通过。**未验证**：R1 底板/JP1 实物与完整 R1、PA7/2-3、AHT20/其它 I²C、真实 CubeMX+EDA 双端对账；正式 v0.3 的 ARMCLANG 原构建流程未用。
- **`cp_link.c` 的上板风险**：USART1 引脚/复用是否被底板占用、115200 波特率误差、PA9/PA10 引出是否方便、GPIO 扫描时序（50 ms）与真实 R3/下拉/跳帽接触、上电复位时 INFO 是否已就绪，都需首次上板确认。
- **模拟器不是实物**：`tests/fake_device.py` 按同一协议响应，验证的是主机/协议/页面链路；它不能证明硬件电气正确。带 `--simulated` 的界面会标明「模拟设备（非实物）」。
- **OLED 仅台架自检验证**：`bench_oled` 用软件 I²C（PB6/PB7）实测 4 针 OLED 0x3C 应答；`firmware/src/cp_i2c.c` 的可选地址检查仍在（仅 `CP_ENABLE_I2C` 构建、仅调试器 Watch 可读）；v0.3 串口协议没有 I²C 命令。不要把「检测到 ChipPilot」当成 I²C 外设已经正常工作；AHT20 未测。
- **不自动烧录、不改写固件、不改工程文件**；检测/扫描/实测只读设备回复并在主机内存中做推演。
- **单板单设备假设**：默认扫描第一个响应的 USB 串口；多块板同时接入需用 `--serial-port` 明确指定，且当前不提供多设备并行测量。
- **只支持本项目的 F103 R1 引脚表与 PB0/PB1/PA7 回环**；不改拓扑/不改 R3/G030/重映射。
- 串口适配器的 DTR/RTS 自动复位、驱动、线材、接触和电平都可能影响检测；排查见下一节。
- 仅 Windows 上的 COM 口经过枚举测试；Linux/macOS 的 `pyserial` 枚举理论上可用但未验证。

---

## 9. 排查

### 9.1 为什么 ST-Link 连上了却没有串口


这是最常见的新手误区：**ST-Link 是 SWD 调试/烧录器，不是 USB-TTL 串口。** 实测本机的 `STM32 STLink` 为 `USB\VID_0483&PID_3748`（ST-Link/V2），Windows 设备管理器里显示为 USB 设备、WinUSB；`USB\VID_0483&PID_3748` **没有 CDC 虚拟串口**，所以 pyserial / ChipPilot 看不到 COM 口（只剩蓝牙 COM4–7，默认跳过）。这不是驱动或代码坏了。

- **ST-Link/V2（PID 3748）**：只有 SWD（SWCLK/SWDIO）；可以烧录/调试，不能当 ChipPilot 串口。
- **ST-Link/V2-1、V3 部分型号**：可能带 VCP（虚拟串口），但还需把它的 UART TX/RX 接到目标 **PA10/PA9**，设备管理器才会出现可用 COM 口；并不是插上 ST-Link 就有串口。
- **DAPLink**：也是 SWD 调试器；只有带 CDC 虚拟串口的固件/板子才可能当串口用，同样要接 UART。
- 用 `--diagnose` 或页面「连接诊断」可确认：若输出 `code: "stlink-no-serial"`，就是“调试器在、串口不在”。

**两条线分开接：**

```
PC ──USB── ST-Link ──SWD: SWDIO→PA13, SWCLK→PA14, GND, 3V3── F103      （烧录/调试，需 Keil / STM32CubeProgrammer / pyOCD）
PC ──USB── USB-TTL (3.3V) ──UART: TX→PA10, RX→PA9, GND共地── F103       （ChipPilot 检测/实测；v0.3 串口固件）
```

1. 先用 ST-Link 通过 Keil / STM32CubeProgrammer / pyOCD **人工烧录** v0.3 串口固件（ChipPilot 不自动烧录）。
2. 再接 USB-TTL 到 PA9/PA10/GND（3.3V TTL；PA9/PA10 不在 R1 的 J1/J2 排针上，需引出）。
3. 重新点「检测实物」；自动扫描失败时用 `chat.cmd --serial-port COMx`。

> **只有 F103C8T6 + 4 针 OLED + ST-Link，暂时没有 USB-TTL？** 用新增的 **台架自检固件**：`bench_flash.cmd` 烧 `firmware/bench_oled/prebuilt/chippilot-bench-ssd1306.hex`，接 OLED（PB6/PB7）和 `PB0→1k→PB1` 或 `PA7`，OLED 会直接显示 I2C 地址与环回 `PASS/OPEN`；不需要 USB-TTL，也不是正式 v0.3 固件（页面仍不会检测到实物）。完整接线、烧录、预期屏幕和结果解读见 [BENCH_TEST.md](BENCH_TEST.md)。

### 9.2 常见现象

| 现象 | 先检查 |
|---|---|
| `未检测到实物`，候选为空 | 先点 **连接诊断** 或运行 `python -B -m chippilot.hardware --diagnose`：如果显示 `stlink-no-serial`，说明只有 ST-Link（SWD）没有串口；需 USB-TTL 到 PA9/PA10。若显示 `bluetooth-only`，装 CH340/CP2102 驱动并确认 USB-TTL 已插好 |
| 找到端口但打开失败 | 关闭串口助手/Arduino 监视器/其它占用程序；换 USB 口和线；用 `--serial-port` 指定；看错误里的 `Access is denied` / `could not open port` |
| 打开成功但没有响应 | 烧录的是 v0.3 串口固件吗？PA9→RX、PA10→TX 是否交叉？GND 是否共地？适配器是否 3.3 V TTL？固件里 `CP_Link_Init()`/`CP_Link_Poll()` 是否在主循环里？ |
| 收到乱码或 `UNKNOWN` | 串口助手/终端是否误加了本地回显或行尾？先发 `CP:PING\n`；确认 115200 8N1；不要给命令加前导空格以外的内容（代码会 trim 前导空格） |
| 显示「不是 ChipPilot 设备」 | 分享的不是 ChipPilot 固件，或 `DEV` 不以 `ChipPilot` 开头；确认烧录的 hex 是 v0.3 构建产物 |
| `ROUTE=both` / `uncertain` | 先断电；检查 JP1 是否只短接一对、是否有锡渣短接、R3、PB0/PB1/PA7 接线和共地；不要自动同步实验台 |
| 实测 `CP_HIGH_MISMATCH` / `CP_LOW_MISMATCH` | 先看推演是否一致；再核对固件读取脚、JP1、接线、供电与采样脚是否被其它外设占用；失配不能单独区分断路/虚焊/错接 |
| 运行实测卡住/超时 | 检查设备是否被其它程序占用、主循环是否阻塞、固件是否真的进入 `CP_Start()`；重新上电再试；测量期间不要改线 |
| `CP:ERR,CODE=BUSY` | 上一次回环/扫描仍在运行；等待并轮询 `CP:STATUS`，或重新上电后重试（主机检测会自动等待空闲） |
| 用 ST-Link 虚拟串口 | 只有部分 ST-Link V2-1/V3 带 VCP，且要确认 VCP 的 UART 真的接到 PA9/PA10；普通 ST-Link V2（PID 3748）没有串口，需外接 USB-TTL |

---

## 10. 与 v0.2 的关系

- v0.2 的离线分析、对话、导出、CLI 全部保留；`docs/images/` 的截图是 v0.3 新拍，均来自 `--simulated` 模拟设备，且界面自己标明「模拟设备（非实物）」。
- v0.3 新增：`firmware/include/cp_link.h`、`firmware/src/cp_link.c`、`chippilot/hardware.py`、`chippilot/live.py`、`chippilot/_vendor/serial/`、`tests/fake_device.py`、`tests/test_hardware.py`、`tests/test_live.py`，以及 `chat_template.html` / `chat.css` / `chat_ui.js` 的实物工作流。
- 可选 AI 解释是同一 v0.3 的另一条独立扩展（`chippilot/ai.py`、`/api/ai/chat` 与流式 `/api/ai/chat/stream`、`docs/AI.md`）；**不配置就不调用模型**，它与实物验证无关，不能作为硬件已检测的证据。
- 历史 v0.1 / v0.2 文件夹保持原样，不在此目录内修改。

**下一步（需要真实硬件）**：按 [WIRING.md](WIRING.md) 与本文接好线，编译并烧录 v0.3，运行 `chat.cmd`，把真实设备返回的 `CP:INFO` / `CP:SCAN` / `CP:STATUS` 与截图补充到 [TESTS.md](TESTS.md) 和 [WIRING.md](WIRING.md) 的验收表里。
