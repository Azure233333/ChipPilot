# 接上 USB-TTL，跑通 ChipPilot「检测实物 / 运行实测」

> **适用硬件**：STM32F103C8T6 + 4 针 OLED（可选）+ ST-Link/V2 + **USB-TTL（3.3 V TTL，CH340 / CP2102 / FT232 等）** + `PB0 → 1 kΩ → PB1` 环回线。
>
> **前提**：台架自检已经通过（`bench_oled` 显示 `OLED 0X3C OK`、`PB1 PASS L0 H1`）。现在要跑 ChipPilot 页面的真实串口检测/实测，需要把板子换成 **正式 v0.3 串口固件**，并把 USB-TTL 接到 **PA9 / PA10 / GND**。
>
> **OLED 在正式 v0.3 固件下不会显示**（v0.3 固件不驱动 OLED）；它不参与串口测试，可留着，也可以拆掉。页面「检测实物」不通过 SWD，也不使用 ST-Link 的虚拟串口。

## 0. 本机实测状态（2026-12-22，已全部通过）

本机现在 **ST-Link/V2（`STM32 STLink`，PID 3748）** 与 **CH340 USB-TTL（`USB-SERIAL CH340 (COM3)`）** 都已连接；正式 v0.3 已烧录，串口与页面检测/实测均通过：

- 烧录：`v03_flash.cmd` → `stm32f103c8` 目标；擦写 6144 B。
- CLI：`python -B -m chippilot.hardware --port COM3 --measure --json` → `found:true`、`simulated:false`、UID `[已脱敏]`、`CP:SCAN ROUTE=1-2 (PB1_HIGH=6, PA7_HIGH=0)`、`CP_PASS / CHECKS=10`。
- 页面：`real_hw_cdp_v04.mjs` 真实点击检测/实测，全部断言通过（无模拟标记；同步 1-2 + 旧 PB1；`MATCH / CP_PASS / 10`）；截图 历史验证截图。
- 复现时仍按下面步骤：ST-Link 插回 → `v03_flash.cmd` → USB-TTL 插上并确认 COM 口 → 运行 `chat.cmd`。

## 1. 接线（先断电，按线接好再上电）

### 1.1 USB-TTL ↔ F103 的 USART1

| USB-TTL | F103 引脚 | 说明 |
|---|---|---|
| `RXD` | **PA9**（F103 的 TX） | 交叉连接：板上 TX → 适配器 RX |
| `TXD` | **PA10**（F103 的 RX） | 交叉连接：适配器 TX → 板上 RX |
| `GND` | **GND** | 必须共地 |
| `VCC`（可选） | 不接 | 板子由 ST-Link 3.3V 或原有 USB 供电时，**不要**接 USB-TTL 的 VCC；避免重复供电 |

- USB-TTL 必须是 **3.3 V TTL 电平**（模块上有 3.3V/5V 跳线就选 3.3V）。**不要把 5V 接到 PA9/PA10**，也不要接 ST-Link 的 5V 脚。
- 有些适配器丝印是 `TXD / RXD / GND / 3V3`；以丝印为准，**TX/RX 必须交叉**。
- 可以同时保留 ST-Link 和 USB-TTL（两者共地），也可以烧完正式固件后拔掉 ST-Link；烧录时 ST-Link 必须在。

### 1.2 环回线与 OLED

| 连接 | 保持方式 |
|---|---|
| `PB0 → 1 kΩ → PB1` | 保持你已经通过自检的接法，**不要动**。它对应 JP1 `1-2` / 读 PB1（旧固件脚） |
| `PA7` | 保持不接（自检显示 `PA7 OPEN` 是正常的） |
| OLED `VCC=3V3, GND, SCL=PB6, SDA=PB7` | 可保留；正式 v0.3 不驱动 OLED，屏幕不会亮，**不是故障** |

> 想测 PA7（JP1 `2-3`）可以以后再改：`PB0 → 1 kΩ → PA7`，并要使用 PA7 固件映射；现在先用已验证的 PB1 路线，别一次改多个变量。

## 2. 烧正式 v0.3 串口固件（不是 `bench_oled`）

项目现在附了用 **GNU Arm GCC 13.3.1 + STM32CubeF1** 构建好的正式 v0.3 镜像（不是 bench 自检镜像）：

- `firmware/standalone/prebuilt/chippilot-v0.3-pb1.hex`（5312 B BIN / 15004 B HEX）
- 内含 `CP:INFO / CP:PING / CP:SCAN / CP:START / CP:STATUS`；`IN=PB1`；USART1 PA9/PA10 115200 8N1。

**在项目根目录运行：**

```powershell
cd /d "F:\DeepSeek输出\ChipPilot项目\ChipPilot-v0.4"
.\v03_flash.cmd
```

- 它和 `bench_flash.cmd` 用同一套 ST-Link + pyOCD（自动使用 Keil STM32F1 DFP 的 `stm32f103c8` 目标；首次会自动下载目标包）。
- 烧完会自动复位。**此时 OLED 不亮是预期**（正式 v0.3 不驱动 OLED）；`bench_oled` 的显示/心跳会消失。
- 也可以用 STM32CubeProgrammer 烧同一个 `chippilot-v0.3-pb1.hex`，或直接运行：
  ```powershell
  python -m pyocd flash -t stm32f103c8 --pack <DFP.pack> --format hex firmware\standalone\prebuilt\chippilot-v0.3-pb1.hex
  ```
- 重新编译（可选）：`python -B tools\build_f103_gcc.py --gcc-bin <GNU Arm bin> [--cube <STM32CubeF1>]`；与 `tools/build_f103.py`（ARMCLANG 原流程）并存。

## 3. 确认 USB-TTL 已出现为 COM 口

插上 USB-TTL 到电脑后：

```powershell
# 列出串口与调试器（蓝牙 COM 会被标注/跳过）
python -B -m chippilot.hardware --diagnose
```

- 新出现的 **USB 串口**才是 USB-TTL；`COM4–COM7` 是蓝牙串口，默认跳过。
- 如果 `--diagnose` 只有蓝牙、没有 USB 串口：
  - 装驱动：CH340 → `CH341SER`；CP2102 → Silicon Labs CP210x；FT232 → FTDI VCP；
  - 换一根**能传数据**的 USB 线/换 USB 口（有些线只能充电）；
  - 检查设备管理器是否有“未知设备/黄色感叹号”；
  - 确认适配器不是只有充电引脚的坏线。
- 记下新 COM 号（例如 `COM8`）。也可以直接用 `--all-ports` 让程序尝试全部串口（含蓝牙，不推荐）。

先用命令行确认硬件能回 `CP:PING`（可选但推荐）：

```powershell
python -B -m chippilot.hardware --port COM8 --measure --json
```

预期（`--measure` 不是必须；先测 INFO/SCAN 也可以）：

```
CP:INFO → DEV=ChipPilot-F103-R1, MCU=STM32F103C8T6, FW=0.3, IN=PB1, UID=…
CP:SCAN → ROUTE=1-2, PB1_HIGH=…, PA7_HIGH=0, ROUNDS=6
CP:STATUS → RESULT=CP_PASS, CHECKS=10
```

也可以把 USB-TTL 当普通串口助手：115200 8N1，发送 `CP:PING`（加换行），应回 `CP:PONG,OK=1`。**不接 USB-TTL 时页面无法检测到实物**——ST-Link 没有 COM 口，这是正常的。

## 4. 在 ChipPilot 页面里跑检测/实测

```powershell
cd /d "F:\DeepSeek输出\ChipPilot项目\ChipPilot-v0.4"

# 自动选择 USB 串口；若自动选错/找不到，用下面的 --serial-port 指定 COM8
.\chat.cmd
# 或明确指定：
.\chat.cmd --serial-port COM8
```

1. 浏览器打开后，**不要点那个「连接诊断」去期待检测成功**；直接点右侧「实物检测」里的 **检测实物**（或说「检测实物」）。
2. 预期过程：
   - 上位机发 `CP:PING` → 收到 `CP:PONG,OK=1`；
   - 发 `CP:INFO` → 识别 `ChipPilot-F103-R1` / `STM32F103C8T6` / `FW=0.3` / `IN=PB1`；
   - 发 `CP:SCAN` → `ROUTE=1-2`（你的 `PB0→1k→PB1` 环回），自动同步右侧实验台为 **1-2 + 旧固件（读 PB1）**；
   - 卡片显示设备信息、实际 JP1、UID 等；顶栏出现「实物在线」。
3. 点 **运行实测**（或说「运行实测」）：
   - 上位机发 `CP:START`，轮询 `CP:STATUS`；
   - 预期 `RESULT=CP_PASS, CHECKS=10`，页面显示「与推演一致」。
4. 若 SCAN 显示 `open` / `both` / `uncertain`：
   - 断电检查 `PB0 → 1kΩ → PB1` 是否接触好、是否误接到 PA7 或 3.3V/GND；
   - 不要自动同步，先按页面提示修线。
5. 若显示「没有找到响应 ChipPilot v0.3 协议的设备」：
   - 确认烧的是 **`chippilot-v0.3-pb1.hex`**（不是 `bench_oled`——bench 自检镜像不回应 `CP:*`）；
   - 确认 COM 号是 USB-TTL（不是蓝牙）、TX/RX 已交叉、GND 共地、适配器 3.3V；
   - 重新执行 `python -B -m chippilot.hardware --port COMx` 看具体错误；把错误原文发我；
   - 可用串口助手发 `CP:PING\n`，若完全无回显，查固件/接线/供电。
6. 若 `CP:INFO` 正常、但 SCAN 不是 `1-2`：
   - 把 `PB1` 回路线临时断开再重接（或换一根短杜邦线）；确认 1kΩ 电阻不是错用成 10k 以上（10k 可能仍能工作，但先试 1k）；
   - 检查 PB1 是否被其他外设占用；PA7 悬空应读低。

## 5. 如果还想看 OLED 结果

正式 v0.3 固件下 OLED 不显示。想再看自检屏，重新烧回 bench 镜像即可：

```powershell
.\bench_flash.cmd          # SSD1306
.\bench_flash.cmd sh1106   # 如果 SSD1306 不亮
```

再想跑页面检测/实测，就重新执行 `.\v03_flash.cmd`。两个镜像都只写 STM32 Flash，不改工程/不联网。

## 6. 本次实测结果（2026-12-22，通过）

- **bench_oled**（前一阶段）：`OLED 0X3C OK` / `PB1 PASS L0 H1` / `PA7 OPEN L0 H0`；SWD 读回 RAM 验证；记录在 F: `台架测试记录/bench-oled-实际读回-2026-12-22.*`。
- **正式 v0.3**：GNU GCC 13.3.1 + CubeF1 构建（5312 B BIN、15004 B HEX）；ST-Link 烧录成功（擦写 6144 B）。
- **CH340 COM3 实机串口**：`ChipPilot-F103-R1 / STM32F103C8T6 / FW 0.3 / IN=PB1`；UID `[已脱敏]`；`CP:SCAN → ROUTE=1-2 / PB1_HIGH=6 / PA7_HIGH=0 / ROUNDS=6`；`CP:START` → `CP_PASS / CHECKS=10`；`--measure --json` 的 `simulated:false`。
- **真实页面**：`chat.cmd --serial-port COM3` + `real_hw_cdp_v04.mjs` —— 检测卡显示真实设备；无「模拟设备」；右侧自动同步 `1-2 + 旧固件（读 PB1）`；`运行实测` 后 `MATCH / CP_PASS / 10`，卡片显示「与推演一致」；无 console error。截图 历史验证截图；原始 JSON/截图在 F: `台架测试记录/real-v03-*`。
- **未做**：R1 PCB/JP1 实物（本次用杜邦线 `PB0→1kΩ→PB1` 等效 1-2）；PA7/2-3 路线；AHT20；R1 完整实机。
