# F103 + 4 针 OLED 最小自检（只有 ST-Link 也能测）

> **适用场景**：你手头只有 **STM32F103C8T6 最小系统板**（Blue Pill 类）、**4 针 I2C OLED**、**ST-Link/V2**、杜邦线和 1 kΩ 电阻，没有 R1 底板、没有 USB-TTL。
>
> **结论先说**：现在的 `chippilot-v0.4` 页面「检测实物」走 **UART（PA9/PA10）+ USB-TTL**，只有 ST-Link 时它一定显示「未检测到实物」——ST-Link 只负责烧录，不是串口。要马上用手头硬件确认板子/OLED/引脚是好的，请烧本项目新增的 **`bench_oled` 自检固件**：它**不需要 USB-TTL、不需要 ChipPilot 串口协议**，直接把测试结果显示在 OLED 上。

> **已经有 USB-TTL 了？** 不用再烧 `bench_oled`：项目已附正式 v0.3 串口固件预编译 `firmware/standalone/prebuilt/chippilot-v0.3-pb1.hex`（`v03_flash.cmd`），接好 PA9/PA10/GND 后按 [USB_TTL_TEST.md](USB_TTL_TEST.md) 跑页面检测/实测。

![F103 + 4 针 OLED 自检固件的预期屏幕（SSD1306 128x64）](images/bench-oled-preview.png)

## 1. 接线

### 1.1 OLED（4 针 I2C，3.3 V）

| OLED 引脚（以模块丝印为准） | F103 引脚 | 说明 |
|---|---|---|
| `GND` | `GND` | 共地 |
| `VCC` | `3V3` | 用 3.3 V；不要接 5 V 到 ST-Link |
| `SCL` | `PB6` | I2C1 SCL（软件 I2C，约 100–200 kHz） |
| `SDA` | `PB7` | I2C1 SDA |

不同厂家的 4 针 OLED 丝印顺序可能是 `GND VCC SCL SDA`、`VCC GND SCL SDA` 或 `GND VCC SDA SCL`，**按丝印接，不要按顺序猜**。常见 0.96 寸 128x64 为 SSD1306（地址 0x3C 或 0x3D）；1.3 寸可能是 SH1106，用 `sh1106` 版本的镜像。模块自带上拉，不需要另加。

### 1.2 ST-Link/V2（只烧录）

| ST-Link | F103 |
|---|---|
| `SWDIO` | `PA13` |
| `SWCLK` | `PA14` |
| `GND` | `GND` |
| `3.3V`（可选） | `3V3` |

- 建议先用 ST-Link 的 3.3 V 给板子供电；若板子另接了 USB/5 V，就只接 `GND`、`SWDIO`、`SWCLK`，**不要重复供电**。
- **不要接 SWIM/5V**；ST-Link 的 3.3 V 不要接到 5 V 脚。
- 先断电接线，再接电脑；烧录后按一下板子的 RESET（或重新上电），无需 ST-Link 参与运行；可以拔掉 ST-Link 用 USB 供电看 OLED。

### 1.3 环回测试（等效 R1 的 PB0 → 1 kΩ → 输入）

| 接法 | 等效 | 说明 |
|---|---|---|
| `PB0` → **1 kΩ** → `PB1` | 旧固件读脚 / JP1 `1-2` | 只接这一根即可 |
| `PB0` → **1 kΩ** → `PA7` | 新固件读脚 / JP1 `2-3` | 另一根可选；接两个就各串一个 1 kΩ |
| 不接 | — | 会显示 `OPEN`，用来确认“开路长什么样” |

- **推荐 1 kΩ 串联**（1/4 W 任意，1 k、2.2 k、4.7 k、10 k 都能试；1 k 最稳）。PB1/PA7 在自检固件里配置为 **输入下拉**，所以：
  - `PASS L0 H1`：PB0 输出低时读到 0、输出高时读到 1，环回正常；
  - `OPEN L0 H0`：引脚一直是低——没有线/接错脚/电阻虚接（或对地短路）；
  - `HIGH L1 H1`：引脚被拉高——接到 3.3 V 或其它高电平，检查接线；
  - `FAIL L1 H0`：电平反了/异常，检查是不是接到了别的输出脚。
- **没有电阻时，可临时用杜邦线直接短接 PB0–PB1（仅在运行本自检固件时；PB1 只做输入不会两边对驱）**。不要用直接短接去跑正式/其它固件，也不要接 5 V。

## 2. 烧录自检固件

预编译镜像（不需要先装编译器）：

| 文件 | 适用屏 |
|---|---|
| `firmware/bench_oled/prebuilt/chippilot-bench-ssd1306.hex` | 常见 0.96 寸 SSD1306（默认先用它） |
| `firmware/bench_oled/prebuilt/chippilot-bench-sh1106.hex` | 1.3 寸 / SH1106；SSD1306 不亮时试它 |

### 方式 A：`bench_flash.cmd`（pyOCD）

在项目根目录（先接好 ST-Link 并给板子上电）：

```powershell
cd /d "F:\DeepSeek输出\ChipPilot项目\ChipPilot-v0.4"
.\bench_flash.cmd                 # SSD1306 版本
.\bench_flash.cmd sh1106          # 如果 SSD1306 不亮，再试 SH1106
```

- 若提示缺 `pyocd`：运行 `python -m pip install pyocd`，再重跑；也可以直接运行：
  ```powershell
  python -m pyocd flash -t stm32f103c8 --format hex firmware\bench_oled\prebuilt\chippilot-bench-ssd1306.hex
  ```
- 等价脚本：`python -B tools\flash_bench.py --variant ssd1306`；`--dry-run` 只打印命令。
- 本机没有 STM32CubeProgrammer；Keil 只有注册表残留（目录不存在）。我在当前会话的 Python 环境装了 pyOCD 0.47；`bench_flash.cmd` 若发现系统 `python` 没 pyOCD，会自动改用这个运行环境。
- **pyOCD 0.47 的内置 target 只有 `stm32f103rc`，直接写 `-t stm32f103c8` 会报 “Target type not recognized”，用 RC 目标烧 C8 会在编程时报 `flash program page failure`。** `tools/flash_bench.py` 已改用 Keil `STM32F1xx_DFP` 里的 **stm32f103c8** 目标；首次运行会自动下载 `Keil.STM32F1xx_DFP.2.4.1.pack`（约 48 MB，缓存在 `tools/.cache/`），也可用 `--pack` 或 `CHIPPILOT_STM32_DFP` 指定已有的 DFP。STM32CubeProgrammer 不受这个影响。

### 方式 B：STM32CubeProgrammer（图形界面）

1. 连接 ST-Link → 选 `STM32F103C8`（或 `STM32F103C8Tx`）。
2. 模式选 `Under Reset`（连接不稳定时）；`Connect`。
3. `Erasing & Programming` → 选择 `chippilot-bench-ssd1306.hex` → 勾选 `Verify` → `Start Programming`。
4. 烧完自动复位；拔掉 ST-Link 也可以用 USB 3.3 V 供电看 OLED。

### 方式 C：从源码重建（需要 GNU Arm 工具链）

```powershell
python -B tools\build_bench_gcc.py --gcc-bin "C:\路径\arm-gnu-toolchain\bin" --variant all
# 或设置 CHIPPILOT_ARM_GCC 指向 bin 目录
```

- 产物写到 `firmware/bench_oled/prebuilt/`；脚本只用 `arm-none-eabi-gcc`，**不依赖 CubeF1/HAL 或 ARMCLANG**（与 `tools/build_f103.py` 的正式 v0.3 构建不同）。
- 本机用 GCC 13.3.1 编译：SSD1306 `text 1831 B / bss 1025 B`、HEX 5208 B；SH1106 `text 1830 B / bss 1025 B`、HEX 5206 B。向量表 SP=`0x20005000`、复位地址带 Thumb 位，已由 `tests/test_bench.py` 校验。

### 2.1 本机实机记录（2026-12-22，STM32F103C8T6 + 4 针 OLED + ST-Link/V2）

- **烧录**：`bench_flash.cmd` 经 ST-Link/V2（`STM32 STLink`，唯一 ID `37FF71064E573436DF561743`，PID 3748）→ pyOCD 0.47 → Keil.STM32F1xx_DFP 2.4.1 的 `stm32f103c8` 目标；烧录成功（擦除/写入 2048 B），随后 `reset` 运行。
- **SWD 读回 RAM**（不是用模拟数据推断）：
  - `g_oled_addr`（0x20000400）= **0x3C**：OLED 在 0x3C 应答；
  - framebuffer（0x20000000，1024 B）按固件字模解码为：
    ```
    CHIPPILOT
    F103 OLED BENCH
    OLED 0X3C OK
    PB1 PASS L0 H1
    PA7 OPEN L0 H0
    (下面三行在两页提示间切换)
    ```
  - 说明 **PB0 驱动 + 1 kΩ 环回 + PB1 读取正常**；`PA7 OPEN` 是只接 PB1 时的预期结果。
- **运行状态**：两次 SWD 读回之间，framebuffer 第 5 行从 `WIRE…`（W 字模）切到 `OLED…`（O 字模），PC13 的 ODR13 从 0 翻到 1，说明主循环在跑、两页提示/心跳灯在切换。
- **尚未人工确认 OLED 是否肉眼可见点亮**；如果屏幕仍黑，请把实际显示告诉我：先试 `sh1106` 版本（见下），再查排线/供电/对比度。

## 3. 烧好后应该看到什么

主页面（前 5 行固定；后 3 行每约 4.5 秒在两页间切换）：

```
CHIPPILOT
F103 OLED BENCH
OLED 0X3C OK
PB1 PASS L0 H1
PA7 OPEN L0 H0
WIRE PB0 1K PB1
OR PB0 1K PA7
STLINK 3V3 GND
```

另一页的 3 行提示：

```
OLED 3V3 GND B6 B7
I2C SCL PB6 SDA PB7
STLINK SWD PA13 PA14
```

- `OLED 0X3C OK` 也可能是 `0X3D`；表示 I2C 找到地址并已初始化/刷新。
- 只接 PB1 时：`PB1 PASS L0 H1`，`PA7 OPEN L0 H0` 属正常；只接 PA7 时反过来；两个都接则两个 `PASS`。
- 两种状态都 `OPEN`：环回线没接好，先查 PB0–1k–PB1（或 PA7）。
- **板载 PC13 LED**：找到 OLED 后作为心跳慢闪（约每 0.45 s 翻转）；OLED 没找到时快闪，并每约 4 秒自动重新扫描 I2C。
- 若屏幕一直全黑：先看 PC13 是否在闪（说明固件在跑）→ 检查 OLED 丝印/3.3 V/GND/SCL=PB6/SDA=PB7 → 换 `sh1106` 镜像 → 换一块 OLED 或降低杜邦线长度。

## 4. 这个测试覆盖什么、不覆盖什么

**能验证**：

- STM32F103C8T6 能正常上电/复位，ST-Link SWD 烧录有效；
- 4 针 OLED 的供电与 I2C（PB6/PB7）通信正常（扫描 + 初始化 + 刷新）；
- PB0 驱动、PB1 与 PA7 输入下拉、1 kΩ 环回接线是否正常；
- PC13 用户 LED 可作运行指示灯。

**不能验证 / 重要边界**：

- **它不是正式 v0.3 固件**：没有实现 `CP:PING/INFO/SCAN/START/STATUS` 串口协议，也没有 PA9/PA10 串口输出。烧了它，ChipPilot 页面点「检测实物」仍会显示「未检测到实物」——这是预期，不是故障。
- 正式 `firmware/standalone` 的 `CP_ENABLE_I2C` 只做 OLED 地址检查（`cp_oled[0..1]`，仅调试器 Watch 可读），**不驱动 OLED 显示**；所以不要把“以前固件 OLED 没亮”当成项目故障。
- 只有 ST-Link 没有 USB-TTL 时，无法让 ChipPilot 页面获得串口检测/实测结果；本测试是用 OLED 代替页面来验证硬件。
- `bench_oled` 不写 Flash、不改工程、不联网；烧录后想恢复正式固件，重新烧 `firmware.bin` 即可。

## 5. 之后要跑 ChipPilot 的「检测实物/运行实测」还缺什么

需要 **USB-TTL（CH340 / CP2102 / FT232，3.3 V TTL）** 或带 VCP 的调试器：

```
F103 PA9  (TX) → USB-TTL RXD
F103 PA10 (RX) → USB-TTL TXD
F103 GND       → USB-TTL GND
```

然后：

1. 烧 **正式 v0.3 串口固件**（不是本自检固件），接 USB-TTL；
2. 接线等效 R1：`PB0 → 1 kΩ → PB1` 时页面声明 `JP1 1-2` + 旧固件（读 PB1）；`PB0 → 1 kΩ → PA7` 时声明 `JP1 2-3` + 新固件（读 PA7）；
3. OLED 仍是 `VCC 3V3 / GND / SCL PB6 / SDA PB7`（可接可不接，正式固件不显示）；
4. 双击 `chat.cmd` → 点「检测实物」→ 成功后再「运行实测」；自动扫描失败时 `chat.cmd --serial-port COMx`。
5. 只有 ST-Link/V2（PID 3748）时不会出现 COM 口；这不是驱动问题（见 [HARDWARE.md](HARDWARE.md) 9.1）。带 VCP 的 ST-Link V2-1/V3 也仍需把 UART 接到 PA9/PA10。

若没有 USB-TTL，下一步可以先继续用本自检固件验证硬件，或告诉我你手头还有哪些模块（例如另一块 USB-TTL/带 VCP 的 ST-Link），我再按你的实际接线调整固件/测试步骤。
