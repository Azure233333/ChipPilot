# 想法建工程 · 从第一盏灯到温湿度监测

## 第一次用

1. 将项目完整解压到本机短路径，推荐英文路径。在 Windows 上双击根目录的 **chat.cmd**。静态 HTML 只演示界面，不能调用本机工具。
2. 点 **想法建工程**。在输入框写「每 3 秒测一次温湿度，温度超过 30 度亮灯，串口显示结果」。也能在首页对话框用「我想做……」或「建工程……」开头，唤起同一个向导。
3. 选 **连接或更换 AI** 后配置 DeepSeek 或兼容接口。选 AI 规划时，每次点击 **生成方案** 会向该服务发送一次需求和支持的功能范围，可能计费。不要把密钥、个人资料或保密设计放进描述。也可以选 **本机规则** 点击示例体验。
4. 核对生成的动作、时间、阈值和引脚。如果少了功能，请改写需求重新规划。点 **生成整套工程** 后，工具自动运行。请让本机服务保持开启。
5. 下载 ZIP 并完整解压，双击 **START.html**。若关闭了页面，可在项目的 `idea-runs/Idea-…/Project` 内找到文件。重新生成会另建文件夹。
6. 如要继续做板，先核对元件和供电，再点击 **交给 PCB 工作台**。工作台会填入生成的嘉立创工程，使用副本进行下一步设计。请自行补齐尺寸、接口固定位置、负载电流等约束并核验 DRC、网表、地回路和可制造性。

## 首批七个方向

| 你可以这样说 | 会用到的硬件 | 预期现象 |
|---|---|---|
| 红灯每 1 秒闪一次 | PB9 | 亮灭各半周期 |
| 每按一次切换灯的状态 | PB10 与 PB9 | 每次稳定按下翻转一次 |
| 按一下亮 5 秒，再按重计 | PB10 与 PB9 | 超时熄灯 |
| 按键计数，串口输出 | 按键、灯、USART1 | 开机清零，每按一次加一 |
| 每 2 秒测一次温湿度 | AHT20、I²C、USART1 | 输出温湿度，有效采样翻转一次灯 |
| 每 3 秒测温湿度，温度超过 30 度亮灯 | 同上 | 超过整数温度阈值亮灯 |
| 湿度超过 70% 亮灯，每 2 秒采样 | 同上 | 超过整数湿度阈值亮灯 |

每次生成一个方案。闪灯周期为 100 毫秒至 60 秒，定时灯为 100 毫秒至 1 小时，采样间隔为 2 秒至 1 小时。高温阈值为 −20 至 80 ℃，高湿阈值为 1% 至 99%。程序按十分之一单位显示与判断，等于阈值时灯灭。传感器无应答、状态异常或 CRC 失败时熄灯并输出 ERR，不能作为安全报警装置。

暂未覆盖其他 MCU、OLED、无线、执行器、电池充电、多功能组合和任意引脚重映射。本机规则按关键词和阿拉伯数字解析，优先使用示例句。模型也可能误读需求，生成前请看预览。每次规划只使用当前输入的描述。

## 打开工程

| 相对路径 | 用途 |
|---|---|
| ChipIdea/ChipIdea.ioc | STM32CubeMX 配置，内部 HSI 时钟和 SWD |
| ChipPilot/ChipPilot.eprj3 | 嘉立创专业版可编辑原理图，保留同级 sch 和 pcb |
| schematic.net、schematic.png | 嘉立创回读网表与可用时的预览 |
| LCSC.csv、BOM.csv | 商城配单数据、含位号与封装的明细 |
| ChipIdea/MDK-ARM/ChipIdea.uvprojx | Keil 5 工程，已带本地头文件、HAL 驱动与启动文件 |
| ChipIdea/Src/main.c | 应用逻辑写入 CubeMX 的 USER CODE 区域 |
| ChipIdea/rebuild.cmd | 使用本机 ARMCC 5 重编译，不依赖 µVision 的全局路径配置 |
| ChipIdea/MDK-ARM/ChipIdea.hex | 编译、链接和转换成功后生成 |
| checks.json | 参数、引脚、编译结果及原理图 DRC |

所有项目用 STM32F103C8T6、外部稳定 3.3 V 电源，不带稳压、反接保护或板载 USB 转串口。请按 START.html 核对 J1 下载排针、J2 电源和可选的 J3 串口，先断电检查。下载器、电源、线材和 USB 转串口另备。R1 或 DeepLoop 的接线可能不同，不能直接套用此处固件。

## 本机工具

- Windows、Python 3.10+。本次使用 STM32CubeMX 6.2.1、固件包 STM32Cube FW_F1 V1.8.7、嘉立创 EDA 专业版 CLI 和 Keil ARM Compiler 5。其他版本生成的文件格式与目录可能有差异。
- 自定义安装目录可设置环境变量 CHIPPILOT_CUBEMX 指向 STM32CubeMX.exe，CHIPPILOT_ARMCC 指向 armcc.exe。可先在首页的「嘉立创CLI」检查编辑器服务。
- 本机找不到 ARMCC 时仍会交付源码并标明未编译。若编译器启动后报错，请看本次目录的 compile.log。CubeMX 错误查看 cubemx.log，嘉立创检查见 EDA 目录的 report.json。
- 用 µVision 打开前，检查 ARM Compiler 5 与 STM32F1xx_DFP。若 µVision 指向旧磁盘，双击解压后的 ChipIdea/rebuild.cmd 直接编译。看到 Build OK 后再检查 HEX，编译失败不要使用遗留文件。仅运行可信项目中的脚本。
- 生成器既不购买元件，也不执行固件下载。原理图阶段的检查不覆盖 PCB、电源完整性、信号完整性、EMC 或实际板卡。

## 可复核的设计链

模型只决定 mode、periodMs、threshold、uart 四项。服务端校验类型、范围、外设约束及 AI 设置版本。模型不能提供文件路径、可执行命令、C 代码或自造料号。实际工具依靠本地固定器件、封装和引脚映射生成文件。

程序先核对 CubeMX 的 .ioc、生成的 GPIO、I²C、串口初始化和 SWD 配置，再将本地应用写入保留区。构建器按照 .uvprojx 中列出的源码编译，使用 64 KiB Flash 和 20 KiB SRAM 的链接布局。原理图由嘉立创 CLI 实际绘制、保存并重开。芯片引脚映射、网络、器件数量、型号或料号不一致时不发放完整包。

当前示例的原理图 DRC 有一组 ATTRMATCHCODE，涉及 C1、C2 与 LED1。采用本地符号和封装匹配的候选料号，需按实物资料确认电容容量、LED 极性与焊盘。立创商城清单按一块板汇总，未查询实时库存、价格和最小起订量，未实测商城导入。商城表头不匹配时按商品编号与数量两列映射。

[ST 芯片资料](https://www.st.com/resource/en/datasheet/stm32f103c8.pdf) · [CubeMX 命令说明](https://dev.st.com/stm32cube-docs/stm32cubemx/6.18.0/en/docs/markup/CubeMX_CLI.html) · [Keil 命令行](https://www.keil.com/support/man/docs/uv4cl/uv4cl_commandline.htm) · [奥松 AHT20 资料](https://www.aosong.com/userfiles/files/media/Data%20Sheet%20AHT20.pdf) · [电容 C15850](https://www.lcsc.com/product-detail/C15850.html) · [LED C94868](https://www.lcsc.com/product-detail/C94868.html)
