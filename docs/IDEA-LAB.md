# 用 ChipPilot 1.1 做第一块组合板

## 先选一种用法

**想先看结果**　完整解压示例工程，打开 `ChipIdea-Project/START.html`。点板图看走线，点原理图查看接线。要编辑请从嘉立创专业版打开 `ChipPilot/ChipPilot.eprj3`，同级的 sch、pcb 文件夹需要一起保留。

**想自己生成**　解压源码并双击 `chat.cmd`，在打开的页面点 **想法建工程**。这个入口需要本机服务。静态离线页面只适合浏览和推演。

1. 要用 DeepSeek，请点 **连接或更换 AI**，选提供商、填写密钥并保存，选择 **已连接的 AI**。规划会发送需求和能力范围。密钥只填到设置中，不要写入需求或工程。也可以选 **本机规则**，用下面的句式和按钮组合功能。
2. 试着输入“每3秒测温湿度，温度超过30度或湿度超过75%亮红灯，按键亮绿灯5秒，串口输出”。本机规则请用逗号分开功能，每个判断写明指标、整数和单位。要加计数保存，追加“按键计数，掉电记忆”。
3. 点 **生成方案**。检查主控型号、每一盏灯的判断方向、时间单位、屏幕接口和引脚。模型可能漏读需求。可改写想法后再点一次生成方案。
4. 保持 **工程生成后自动布线** 勾选，点 **生成并自动布线**。运行期间请保持命令窗口开启。先完成 CubeMX、Keil、原理图和 PCB 布局，再按回读的原理图导出立创采购单。此时会自动保存一份完整的未布线底稿。
5. ChipPilot 在底稿副本上搜索路径并写入铜线、倒角、泪滴、过孔和地铜。嘉立创专业版 CLI 负责写入、保存和检查，全程不用嘉立创自动布线。保存后从磁盘重开，核对原理图、焊盘网表、实际铜线、回流、丝印、飞线与 DRC。
6. 点 **下载布线工程**，解压后打开 `START.html`。**下载未布线底稿** 可用于对照。两种 ZIP 内层目录名相同，请分别解压到不同目录。

## 先看底稿，稍后布线

取消勾选自动布线，点击 **生成工程底稿**。界面停在第 4 步，显示待连接的飞线数量。点 **开始自动布线** 可继续执行第 5、6 步。续布不再请求 AI，也不会重新调用 CubeMX 或编译器。

底稿保存在 `idea-runs/Idea-*/Project`，布线结果保存在 `idea-runs/Routed-*/Project`。如果布线失败，下载底稿或回到对应目录查看。修改底稿文件、增删文件、加入铜线或变更焊盘会阻止续布。请保留原底稿供后续使用，对需要手工调整的部分另存副本。

关闭浏览器或重启服务后，可从源码目录运行以下命令。将引号内的路径换为底稿中 `START.html` 所在的目录。仅可复用 v1.1 生成的未布线底稿。若底稿被改动，请从原始 ZIP 另行解压。

```powershell
python -B -m chippilot.idea_cli --check "底稿目录"
python -B -m chippilot.idea_cli --route "底稿目录"
```

命令行默认也会在生成后自动布线。下例第一条生成完整工程，第二条只生成底稿。

```powershell
python -B -m chippilot.idea_cli --plan examples/idea/combo/counter.json --build
python -B -m chippilot.idea_cli --plan examples/idea/combo/station.json --build --layout-only
```

## 可以自由组合什么

| 功能 | 选型和接口 | 当前边界 |
|---|---|---|
| 主控 | STM32F103C8T6 或 [CBT6](https://www.lcsc.com/product-detail/C8304.html)，LQFP48 | 64 或 128 KB Flash，内部 HSI，保留 PA13、PA14 调试口 |
| 温湿度 | AHT20，I²C 地址 0x38 | 采集和串口报告周期 2 至 3600 秒，校验失败不使用无效读数 |
| 按键 | PB10，低电平触发 | 软件消抖，按下计数，支持按住、翻转、重新定时 |
| 掉电记忆 | [24LC256-E/SN](https://www.lcsc.com/product-detail/C615210.html)，0x50 | 仅保存按键计数，使用两页交替写入并回读，不记录温湿度历史。详见 [Microchip 器件资料](https://www.microchip.com/en-us/product/24LC256) |
| 外接屏 | [HS96L03W2C03 模块资料](https://datasheet.lcsc.com/datasheet/pdf/4cfb1fe29ff7e4fbff30eb4e2a452c3a.pdf?productCode=C5248080)，0x3C | 板上放 J4，屏幕单列在采购表中。只显示温湿度或按键次数 |
| 串口 | USART1，PA9、PA10 | 3.3 V TTL，115200 8N1，发送数值和灯状态 |
| 指示灯 | 红灯或[黄绿灯](https://www.lcsc.com/product-detail/C125090.html)，依次 PB1、PB0、PA7、PA6 | 最多 4 路。闪烁、定时、翻转、按住、采样、故障和阈值。亮灯或闪烁周期 100 至 3600000 毫秒 |

温度阈值范围 −20 至 80 ℃，湿度 1 至 99%，计数 0 至 999999。每路条件灯可以用同一种“且”或“或”串联两到三个判断。传感器、存储器和屏幕共用 PB6、PB7，板上只放一对总线上拉电阻。外接屏若自带上拉，需复核并联阻值和上升时间。

选型限定在已收录的 13 种板载料号和 1 种外接屏。CB 主控和黄绿灯沿用同引脚器件的符号及焊盘，黄绿灯封装名称会保留 RED 字样。请以型号、图纸尺寸和引脚极性为准逐项复核。当前组合生成器不支持任意商城料号、无线、电机或市电功能。

## 工程中先看这些文件

未布线底稿附 `layout-check.json` 和 `layout-manifest.json`。铜线复盘、最终 DRC 和实际铜线检查文件仅在布线版中提供。

| 文件 | 用途 |
|---|---|
| START.html、checks.json | 操作指引、选型、引脚、警告、编译及核验结果 |
| ChipPilot/ChipPilot.eprj3、schematic.net | 可编辑工程与原理图导出网表 |
| board.png、schematic.png、copper.html | 嘉立创预览图及可缩放铜线复盘 |
| constraints.json、placement.json、routes.json | 布线规则、摆放坐标和规划路径 |
| pcb-check.json、engineering.json | 保存后读回的铜线、焊盘、钻孔和工程检查 |
| LCSC.csv、BOM.csv | 商城配单用的编号和数量，以及带位号、型号、封装的采购明细 |
| ChipIdea/ChipIdea.ioc、ChipIdea/Src/main.c | CubeMX 配置和用户区 C 程序 |
| ChipIdea/MDK-ARM/ChipIdea.uvprojx、ChipIdea/rebuild.cmd | Keil 5 工程和直接调用 ARMCC 5 的重编译脚本 |

## 本机环境

本轮使用 Windows、Python 3.10+、STM32CubeMX 6.2.1、STM32Cube FW_F1 V1.8.7、Keil ARMCC 5、嘉立创 EDA 专业版 CLI 4.1.128。自定义安装可设置环境变量 `CHIPPILOT_CUBEMX` 指向 STM32CubeMX.exe，`CHIPPILOT_ARMCC` 指向 armcc.exe。先在首页的嘉立创 CLI 工具中确认服务可用。

找不到 ARMCC 时标注“未编译”并交付源码。编译器启动后报错则停止。µVision 中若仍指向旧安装位置，可在工程目录运行 `ChipIdea/rebuild.cmd`。本版没有修改全局 Keil 设置。检查本次目录下的 cubemx.log、compile.log 和 EDA 子目录中的 report.json 可定位失败阶段。

## 准备打样之前

请逐项检查 J2 的外接稳压 3.3 V、J1 调试器参考电压、J3 串口方向和 J4 屏幕针序。J4 依次为 GND、3V3、SCL、SDA。此原型没有板载稳压或反接保护。应复核额定电流、压降、器件封装与方向、连接器机械空间、板厂规则、参考地和串扰。程序不会采购、投板或写入芯片。PCB DRC 和几何筛查无法替代实物验证。
