# 构建与调试

所有命令从解压后的项目根目录运行。离线分析只需 Python 3.10+ 标准库。下面的编译步骤使用本机已有工具，没有自动安装或下载过程。

v0.2 的聊天工作台不需要编译：直接打开 `examples/chat/index.html` 即可。修改聊天层源码后的重建与测试见文末第 4 节。

## 1. 主机测试

```powershell
python -B -m unittest discover -s tests -v
python -B tools/test_host.py
```

第二条需要已配置的 C11 编译器。Windows 可用 Visual Studio 的 x64 Native Tools 命令提示符。脚本从 PATH 选择 cl、gcc 或 clang，也可加 `--cc` 指定编译器。使用临时目录编译实际 `cp_probe.c` 和 `cp_i2c.c`，由 `tests/host` 模拟 HAL。测试固定使用 R1 默认 PB1、PA7 和 PB0。测试头文件只能进入主机测试。

## 2. 独立 F103C8 固件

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
- 产物位于指定目录，含 `firmware.axf`、`firmware.hex`、`firmware.bin`、`firmware.map` 和实际编译的映射副本。末尾检查 BIN 长度、初始栈指针和复位向量。构建不会连接或烧录板卡。若中途失败，保留目录用于排错，修正后另选目录重建。
- 基础版只做 GPIO 回环。`--i2c` 版在回环结束后初始化 PB6、PB7 并按三个候选地址各检查一次。Watch 查看 `cp_bus_init`、`cp_oled[0]`、`cp_oled[1]`、`cp_sensor`。若总线初始化失败，地址状态保留 `CP_UNTESTED`。`CP_ACK` 表示收到应答，其他结果要结合总线状态排查。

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

如需探测 I²C，在现有工程中启用并初始化 I²C1，再加入 `cp_i2c.c` 和 `cp_i2c.h`。例如 `CP_CheckAddress(&hi2c1, 0x38U)` 使用未移位的 7 位地址。不要在中断中调用这项阻塞式检查。

## 4. 重建聊天工作台（v0.2）

聊天页由 v0.1 规则引擎的出参加上对话层源码生成，不需要服务器或前端构建工具。修改 `chippilot/chat_core.js`、`chat_ui.js`、`chat.css`、`chat_template.html` 或规则引擎数据后，重新生成 `examples/chat/index.html` 与 `examples/chat/chat-data.json`：

```powershell
python -B -m chippilot.chat
python -B -m chippilot.chat --check
python -B -m unittest discover -s tests -v
node --test tests/chat_core.test.js
```

- 第二条只检查已生成页面是否为最新；`tests/test_chat.py` 也会检查这一点。
- 第四条需要 Node 18+；只测纯对话核心，不启动浏览器。
- 页面无外部依赖，修改后双击 `examples/chat/index.html` 或运行 `chat.cmd` 即可查看。
- 浏览器全流程验证用 Edge headless + CDP 完成（见 [TESTS.md](TESTS.md)）；未随包分发浏览器自动化脚本，也不要求安装 Playwright。
