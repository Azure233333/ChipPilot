# 构建与调试

所有命令从解压后的项目根目录运行。离线分析只需 Python 3.10+ 标准库。下面的正式 v0.3 构建步骤使用本机已有工具，没有自动安装或下载过程；`bench_oled` 的 `bench_flash.cmd` 首次运行会自动下载 STM32F1 的 pyOCD 目标包（约 48 MB）。

v0.3 的聊天工作台不需要前端构建：**离线推演**直接打开 `examples/chat/index.html`；**实物检测**运行 `chat.cmd`（即 `python -B -m chippilot.live`）。串口依赖 pyserial 3.5 已内置在 `chippilot/_vendor/serial/`，无需 pip 安装。修改聊天层源码后的重建与测试见文末第 4 节；实物接线与协议见 [HARDWARE.md](HARDWARE.md)。

> [本次构建与复验记录](OPTIMIZATION.md)　ARM Compiler 6.7 和 STM32CubeF1 1.8.6 下的 PB1、PA7、PB1 加 I²C 三组构建通过。原先使用 GNU Arm GCC 13.3.1 编译的正式 v0.3 PB1 及 bench 镜像保留原样。

## 1. 主机测试

```powershell
python -B -m unittest discover -s tests -v
python -B tools/test_host.py
```

第二条需要已配置的 C11 编译器。Windows 可用 Visual Studio 的 x64 Native Tools 命令提示符。脚本从 PATH 选择 cl、gcc 或 clang，也可加 `--cc` 指定编译器。使用临时目录编译实际 `cp_probe.c` 和 `cp_i2c.c`，由 `tests/host` 模拟 HAL。测试固定使用 R1 默认 PB1、PA7 和 PB0。测试头文件只能进入主机测试。

本次执行了 140 项 Python 自动化测试，并在 MSVC 2019 下通过两组主机 C 测试。串口集成测试连接本机模拟设备。COM3 复验另行记录，未烧录新编译的镜像。

## 2. 独立 F103C8 固件

**GNU GCC 替代构建（本机已成功，不需要 ARMCLANG）**：

```powershell
python -B tools\build_f103_gcc.py --gcc-bin <GNU Arm bin> --cube <STM32CubeF1 根目录>
# 产物：firmware\standalone\prebuilt\chippilot-v0.3-pb1.hex / .bin
```

它用 CubeF1 的 `startup_stm32f103xb.s`、`stm32f103c8.ld`、`gcc_stubs.c` 与 newlib-nano；支持 `CHIPPILOT_ARM_GCC` / `CHIPPILOT_CUBE_F1`。下方是原来的 ARMCLANG + CubeF1 流程，仍保留。

已验证的组合为 Keil MDK 5.24 附带的 ARM Compiler 6.7 和 STM32Cube_FW_F1_V1.8.6。需要 ARMCLANG 的 bin 目录下有 armclang、armasm、armlink、fromelf，CubeF1 根目录下有 Drivers、HAL 和 CMSIS。工具链和厂商源码由使用者本机提供。

以下 PowerShell 命令中的两个路径改成现有安装位置。也可用 `--cube` 和 `--arm-bin` 逐次传入。每次构建请使用新的输出目录。

```powershell
$env:CHIPPILOT_CUBE_F1 = 'D:\SDK\STM32Cube_FW_F1_V1.8.6'
$env:CHIPPILOT_ARM_BIN = 'D:\Keil_v5\ARM\ARMCLANG\bin'
python -B tools/build_f103.py --out build/fw-pb1
```

PA7 版复用 README 导出的 `build/pa7/cp_map.h`。如果尚未导出，先执行 README 的 check 与 export。只在确认板型、3.3 V 电源、总线上拉和外设接线后，才考虑第 2 行的可选探测版。

```powershell
python -B tools/build_f103.py --map build/pa7/cp_map.h --out build/fw-pa7
python -B tools/build_f103.py --i2c --profile config/board.json --out build/fw-i2c
```

脚本也接受 `--netlist` 和 `--pinmap`。如使用自定义映射，应把相同文件传给 check、export 和构建脚本。脚本校验初始化用的输出和两个候选输入是否匹配，保留旧采样脚以便复现失配。

- 脚本调用编译、汇编、链接及格式转换工具，使用 CubeF1 的 `startup_stm32f103xb.s`、系统文件和 HAL，链接区域按 F103C8 的 64 KiB Flash、20 KiB RAM 设置。独立入口按复位后 HSI 运行，不要求外接晶振。
- **v0.3 新增**：`firmware/src/cp_link.c` 已加入构建源文件；构建出的固件在原有回环之上提供 USART1（PA9 TX / PA10 RX，115200 8N1）行协议：`CP:INFO` / `CP:PING` / `CP:SCAN` / `CP:START` / `CP:STATUS`。上电仍先跑一次回环，之后可由主机 `CP:START` 重测。本次 ARMCLANG 目标构建通过。
- 若做实物检测，除了 PB0/PB1/PA7 回环，还要按 [HARDWARE.md](HARDWARE.md) 接 USB-TTL（PA9/PA10/GND，3.3 V TTL）；PA9/PA10 不在 R1 的 J1/J2 上。
- 产物位于指定目录，含 `firmware.axf`、`firmware.hex`、`firmware.bin`、`firmware.map` 和实际编译的映射副本。末尾检查 BIN 长度、初始栈指针和复位向量。构建不会连接或烧录板卡。若中途失败，保留目录用于排错，修正后另选目录重建。
- 基础版做 GPIO 回环 + v0.3 串口链路。`--i2c` 版在回环结束后初始化 PB6、PB7 并按三个候选地址各检查一次。Watch 查看 `cp_bus_init`、`cp_oled[0]`、`cp_oled[1]`、`cp_sensor`。若总线初始化失败，地址状态保留 `CP_UNTESTED`。`CP_ACK` 表示收到应答，其他结果要结合总线状态排查。**v0.3 串口协议没有 I²C 命令**，I²C 结果仍只能在调试器中看。

## 3. 集成到现有 CubeMX / Keil 工程

1. 使用独立的 STM32F103C8T6 HAL 工程副本，保留原业务代码。启用 GPIO 与 HAL 毫秒时基。确认 PB0、PB1、PA7 不被其他功能使用。
2. 加入 `firmware/src/cp_probe.c`，将 `firmware/include` 加入头文件搜索路径。若用 PA7，优先搜索导出的目录，确保实际包含正确的 `cp_map.h`。不要加入 `tests/host` 或 `firmware/standalone`，以免与现有 HAL、main 和 SysTick 重复。
3. 在 main.c 的用户代码区包含 `cp_probe.h`。完成 HAL 和本工程 GPIO 初始化后执行下方调用，保留原主循环业务。

```c
CP_GPIO_Init();
CP_Start();
while (1) {
    CP_Poll();
    /* Existing non-blocking tasks */
}
```

每次 CP_Poll 最多采一次。每个电平至少保持 50 ms，低高交替共 10 次，首次失配或结束后输出回到低。`cp_result` 依次编码为 0 空闲、1 运行、2 通过、3 低电平失配、4 高电平失配。`cp_checks` 包含失配的那次采样。再次调用 `CP_Start()` 可重测。

### 3.1 接入 v0.3 串口链路

要让聊天页能够检测这块板，除 `cp_probe.c` 外还需：

1. 加入 `firmware/src/cp_link.c`，将 `firmware/include` 加入头文件搜索路径；`cp_link.c` 需要与 `cp_probe.c` 使用同一份 `cp_map.h`（`IN` 由 `CP_IN_PORT` / `CP_IN_PIN` 推导）。也可以直接采用 `firmware/standalone/main.c` 与 `tools/build_f103.py` 的构建方式。
2. 确认 PA9、PA10、USART1 未被你的工程占用（或按需改引脚/重映射后同步改主机端）；`CP_Link_Init()` 会开启 GPIOA / AFIO / USART1 时钟并把 PA9 设为复用推挽、PA10 设为上拉输入，BRR 按 `HAL_RCC_GetPCLK2Freq()` 计算。
3. 在 `main()` 里按顺序初始化，并在主循环中**频繁、非阻塞**地调用两个 Poll：

```c
#include "cp_probe.h"
#include "cp_link.h"

CP_GPIO_Init();
CP_Link_Init();
CP_Start();                 /* 可保留上电自检；也可由主机 CP:START 启动 */
while (1) {
    CP_Poll();
    CP_Link_Poll();
    /* Existing non-blocking tasks */
}
```

不要在主循环里放长时间阻塞任务（主机命令/响应超时约 1–2.5 秒）；不要在中断中调用 `CP_Link_Poll()`。若保留上电自检，主机会先等待 `CP:STATUS` 不再是 `RUNNING`，再执行 `CP:SCAN`。`CP:SCAN` 会短暂驱动 PB0 并按 [HARDWARE.md](HARDWARE.md) 的 6 轮算法采样；扫描与测量期间不要改线。

如需探测 I²C，在现有工程中启用并初始化 I²C1，再加入 `cp_i2c.c` 和 `cp_i2c.h`。例如 `CP_CheckAddress(&hi2c1, 0x38U)` 使用未移位的 7 位地址。不要在中断中调用这项阻塞式检查。

## 4. 重建聊天工作台（v0.3）

聊天页由 v0.1 规则引擎的出参加上对话层源码生成，不需要前端构建工具。修改 `chippilot/chat_core.js`、`chat_ui.js`、`chat.css`、`chat_template.html`、`mcu_data.py` 或规则引擎数据后，重新生成 `examples/chat/index.html` 与 `examples/chat/chat-data.json`：

```powershell
python -B -m chippilot.chat
python -B -m chippilot.chat --check
python -B -m unittest discover -s tests -v
node --test tests/chat_core.test.js
```

- 第二条只检查已生成页面是否为最新；`tests/test_chat.py` 也会检查这一点。
- 第四条需要 Node 18+；只测纯对话核心，不启动浏览器。
- 页面无外部依赖，修改后双击 `examples/chat/index.html` 或运行 `chat.cmd` 即可查看。
- `chat.cmd` 启动 `python -B -m chippilot.live`（自动打开浏览器，Ctrl+C 停止）；`chat-offline.cmd` 只打开静态离线页。修改 `hardware.py` / `live.py` 无需重建页面。
- 浏览器全流程验证用 Edge headless + CDP 完成（见 [TESTS.md](TESTS.md)）；未随包分发浏览器自动化脚本，也不要求安装 Playwright。

### 4.1 本地实物桥

```powershell
python -B -m chippilot.live                    # 默认 http://127.0.0.1:8765，自动开浏览器
python -B -m chippilot.live --no-open --serial-port COM5
python -B -m chippilot.live --serial-port socket://127.0.0.1:9422 --simulated
```

`--simulated` 仅用于测试/演示（配合 `tests/fake_device.py`），结果会在页面显示「模拟设备（非实物）」。真实设备路径不要带该参数。桥只绑定 `127.0.0.1`；API 需要页面注入的 token。完整 API 与安全说明见 [HARDWARE.md](HARDWARE.md)。

### 4.2 可选 AI 解释（默认关闭）

**最简单：不用传任何 AI 参数，双击 `chat.cmd` 后，在页面点 `AI 解释 · 未配置`（或 `?` → 填写 / 更换 API Key…），选服务商、粘贴 Key、保存并启用。** Key 只保存在 live.py 进程内存，不写盘；刷新仍在，重启需重填；同服务商/同接口地址时可留空 Key 沿用内存 Key。页面里也能清除配置。运行时接口为 `POST /api/ai/config`、`POST /api/ai/clear`（均需页面 token；响应/health/page 不回显 Key 或上游地址）；AI 问答默认走 `POST /api/ai/chat/stream`（SSE 实时输出，需 token），`POST /api/ai/chat` 保留为一次性 JSON 接口。

也可在 live 启动命令后添加以下参数（`chat.cmd` 会透传）作为持久配置；Key 仅从环境变量读取：

```powershell
$env:DEEPSEEK_API_KEY = "sk-…"
python -B -m chippilot.live --ai-provider deepseek

python -B -m chippilot.live --ai-provider ollama --ai-model qwen2.5:7b

$env:CHIPPILOT_AI_API_KEY = "…"
python -B -m chippilot.live --ai-provider compatible --ai-base-url https://host/v1 --ai-model my-model
```

- 可选提供方：`deepseek` / `openai` / `ollama` / `compatible`；`--ai-model`、`--ai-base-url`、`--ai-timeout`（1–180 秒，默认 45）；也支持 `CHIPPILOT_AI_PROVIDER` / `CHIPPILOT_AI_MODEL` / `CHIPPILOT_AI_BASE_URL`。
- 页面通过同源 `POST /api/ai/chat/stream`（SSE 实时；`/api/ai/chat` 为 JSON 兼容）访问本机桥，由 `chippilot/ai.py` 请求 `<base-url>/chat/completions`；API Key 不进入浏览器。启用状态与模型名会注入 `window.__CHIP_LIVE__.ai` 供胶囊显示。
- **默认不启用**；不配置时 `/api/ai/chat` 与 `/api/ai/chat/stream` 均返回 503，页面继续只用规则对话。已用真实 DeepSeek 验证启动参数路径、页面输入 Key 路径与实时流式；Ollama、OpenAI 及其它端点仍只用 mock 测试，首次使用先发一句简单问题检查。完整说明、隐私与排查见 [AI.md](AI.md)。
- **工程审阅（只读）**：`project_review.py` 读 CubeMX `.ioc` 与嘉立创EDA `.epro2`/`.eprj2`/`.eprj3`；通过 `POST /api/project/review`（token，只读）返回报告。`.eprj2`/`.eprj3` 调用本机 LCEDA CLI（headless，不保存），`.epro2` 直接解析；不会自动修改工程或执行未做的 DRC/编译。详见 [RECONCILE.md](RECONCILE.md)。
- **工程对账（v0.4 主线）**：`POST /api/project/reconcile`（token、只读）接收软件工程（路径或上传文件）+ 硬件工程（嘉立创EDA 路径或 `.net` 网表）；`reconcile.py` 用本机 CubeMX 引脚库（`db/mcu`，可用 `CHIPPILOT_CUBEMX_DB` 覆盖）把 EDA 封装脚号映射成端口名，与 `.ioc` 对账；返回合并报告 + 引脚表。无引脚库/网表/STM32 时只完成对应子集并明确提示；不修改工程、不编译、不烧录。
- **内嵌嘉立创EDA CLI 驱动**：`chippilot/lceda.py`（自动定位 `lceda-pro.exe`/`easyeda-pro.exe`，提供 status/sessions/extract/report）+ 根目录 `lceda.cmd` + `POST /api/lceda/status`；工程对账对话框顶部显示 CLI 版本/桥接状态。桌面客户端 1 GB 本体**不**进入项目包；需要本机安装 4.1.70+。`.eprj2/.eprj3` 的抽取统一由该驱动完成。详见 [LCEDA_CLI.md](LCEDA_CLI.md)。
- **F103 + 4 针 OLED 台架自检固件**：`firmware/bench_oled/` 是独立裸机镜像（无 HAL/Cube 依赖），提供 `tools/build_bench_gcc.py` 用 GNU Arm GCC 构建 SSD1306/SH1106 两个版本；`prebuilt/` 附编译产物，`bench_flash.cmd` 通过 pyOCD + ST-Link 烧录。**只有 ST-Link、没有 USB-TTL 时用它验证板子/OLED/环回**；详见 [BENCH_TEST.md](BENCH_TEST.md)。正式 v0.3 固件仍需原 ARMCLANG + CubeF1 构建，尚未用 GCC 构建。
