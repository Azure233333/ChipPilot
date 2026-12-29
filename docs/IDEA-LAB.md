# 用 ChipPilot 1.2 做第一块组合板

## 先选一种用法

**想先看结果**　完整解压示例工程，打开 `ChipIdea-Project/START.html`。点板图看走线，点原理图查看接线。要编辑请从嘉立创专业版打开 `ChipPilot/ChipPilot.eprj3`，同级的 sch、pcb 文件夹需要一起保留。

**想自己生成**　解压源码并双击 `chat.cmd`，在打开的页面点 **想法建工程**。这个入口需要本机服务。静态离线页面只适合浏览和推演。

1. 要用 DeepSeek，请点 **连接或更换 AI**，选提供商、填写密钥并保存，选择 **已连接的 AI**。规划会发送需求和能力范围。密钥只填到设置中，不要写入需求或工程。也可以选 **本机规则**，用下面的句式和按钮组合功能。
2. 直接输入“我想要做一个 STM32F103C8T6 最小开发板”。已连接 AI 时，点击 **AI 选型并生成完整工程**。未连接时，可用 **一键生成完整工程** 走本机规则。只有选择 AI 规划才会向服务商发送想法和器件能力说明。
3. 程序自动显示对用途的理解、选型和引脚，随后直接建工程。只想先看选型时点 **只看方案**。示例和功能按钮在“参考示例与可选功能”内，可跳过。
4. 保持命令窗口开启。程序先完成 CubeMX、Keil、原理图、PCB 布局及立创采购表，保存底稿，随后由 ChipPilot 自研 A* 布线。嘉立创 CLI 负责绘图、保存与复查。完成后点 **下载布线工程**，解压打开 `START.html`。底稿请另行解压。

## 最小开发板的默认配置

- 使用 STM32F103C8T6，明确要求 128 KB 或 CBT6 时选择 STM32F103CBT6。采用内部 HSI、BOOT0 下拉、RC 复位、各电源脚去耦。J1 用于 SWD，J2 接外部稳压 3.3 V 和地。
- J5 的 1 至 4 脚为 PA4、PA5、PA6、PA7。J6 的 1 至 4 脚为 PB12、PB13、PB14、PB15。默认配置为输入上拉，扩展排针没有电源脚。需要串口时请直接写“带串口的核心板”。没有板载 USB、稳压器、外部晶振或全引脚引出。
- 不需要指示灯和屏幕。在 Keil 调试器中观察 `cp_heartbeat` 和 `cp_inputs`。前者预期每秒加一，后者低四位对应 J5、高四位对应 J6。新增硬件尚未上板验证。
- 选型范围受实际器件库、布线规则和已支持驱动限制。AI 可推断简单应用参数，仍应在下载后核对方案、阈值、封装与实际需求。不会自动采购、投板或烧录。

## PCB 尺寸怎么决定

不写尺寸即可。以最小开发板为例，程序缩短调试和扩展排针到主控的距离，计算所有器件旋转后的占用范围，给丝印和布线留出空间，再向上取整为毫米。选型页显示预计板框，成品页显示从嘉立创工程读回的宽高。不同功能的板子会得到不同尺寸。

如果已有外壳，可把“PCB 尺寸 40 × 50 mm”写进想法。支持 mm、毫米、cm、厘米。顺序为宽、高，单边输入范围 5 到 120 mm。没有明确标注单位时请用“板框”或“尺寸”引导并按毫米填写。如果原布局放不下，会尝试整体旋转 90° 适配，四路灯的固定丝印列除外。空间仍不足会给出建议尺寸，布线失败时也会保留底稿。

目前支持矩形双层板。自动尺寸依据已收录封装的局部占用估算和分区余量，并非求解理论最小面积。外接 OLED 模块本体、连接线弯折空间、外壳形状和安装孔位置需另行机械复核。板框检查覆盖 PCB 图纸尺寸，并不代表实物加工公差。

## 先看底稿，稍后布线

选择 **只看方案**，取消勾选自动布线，点击 **生成工程底稿**。界面停在第 4 步，显示待连接的飞线数量。点 **开始自动布线** 可继续执行第 5、6 步。续布不再请求 AI，也不会重新调用 CubeMX 或编译器。

底稿保存在 `idea-runs/Idea-*/Project`，布线结果保存在 `idea-runs/Routed-*/Project`。如果布线失败，下载底稿或回到对应目录查看。修改底稿文件、增删文件、加入铜线或变更焊盘会阻止续布。请保留原底稿供后续使用，对需要手工调整的部分另存副本。

关闭浏览器或重启服务后，可从源码目录运行以下命令。将引号内的路径换为底稿中 `START.html` 所在的目录。建议使用同版本生成的未布线底稿。若底稿被改动，请从原始 ZIP 另行解压。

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
