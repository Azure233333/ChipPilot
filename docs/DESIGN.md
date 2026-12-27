# 用工程文件生成设计副本

从项目根目录启动 `chat.cmd`，在首页点「绘图与布线」。本机服务只监听回环地址。页面把路径交给本机进程，不需要云端 AI、ST-Link 或串口。工程对账仍为只读，只有点击「生成副本并验证」或执行 `chippilot.design` 才启动设计任务。

## 选择输入

| 输入 | 处理方式 | 适用条件 |
| --- | --- | --- |
| 嘉立创 JSON 网表 | 从 `components` 读取 `props.Designator`、`Supplier Part`、`pinInfoMap` 的脚号和网络 | 参考 [R1 网表](../hardware/ChipPilot-netlist.json) |
| Protel 2.0 网表 | 按位号、型号或物料编号和引脚连接组装图纸 | 参考 [PA7 网表](../examples/reconcile/rerouted.net)，支持 HEADER2、HEADER3、HEADER4 别名 |
| `.eprj3` | 复制索引和同目录下的 `sch`、`pcb`、`panel` 文件树 | 独立项目目录，仅一个索引，不接受图纸树中的符号链接、目录联接。外置资源请另行保留 |
| `.epro2` | 从 ZIP 中读取单个 V3 `.epru` 设计流并生成独立 `Copy.eprj3` | 仅支持一个 BOARD、SCH、SCH_PAGE、PCB 和相应库记录。转换不保留拼板、额外配置、外置图片和附件，保留原工程归档 |
| `.eprj2` | 将关闭后的工程文件复制到新目录，由客户端打开副本 | 实验性兼容。带 WAL 或事务日志时拒绝运行。尚未用真实该格式工程验证写入，建议先另存为 `.eprj3` |
| `.ioc` | 作为第二份输入，指定同名 GPIO 网络对应的目标引脚 | 还需提供网表或 EDA 文件，不会改写固件工程 |

请使用可信的本地工程。先保存并关闭源文件。每个任务都使用新目录，运行前后核对输入文件的 SHA-256。生成失败的目录用于排查，不能用于生产。输出目录默认是 `design-runs`，命令行可用 `--out` 改到源工程目录外。

## 直接修改已有工程的副本

```powershell
python -B -m chippilot.design "D:\Projects\Base\Base.eprj3" --schematic-only --rename PROBE_OUT LOOP_TX
python -B -m chippilot.design "D:\Projects\Board.epro2" --schematic-only --ioc "D:\Firmware\Loopback.ioc"
python -B -m chippilot.design "D:\Projects\EmptyBoard.eprj3" --out "D:\ChipPilotRuns"
```

第一条仅改网络名。第二条按 GPIO 标签改脚。第三条使用已有原理图，在空白 PCB 上摆放封装、创建矩形板框并布线。以上路径为示例。现有 PCB 上的元件、铜线、过孔、板框、区域或覆铜会触发停止保护。仅原理图模式下，已有 PCB 暂不同步，报告会明确标记 `review`。

**改脚条件**　需要唯一的 STM32F103C8T6 主控、LQFP48 封装和匹配的 CubeMX 型号。按 `GPIO_Input` 或 `GPIO_Output` 的 `GPIO_Label` 精确匹配网络。仅迁移能唯一定位的单段引线。目标脚被占用、源脚在固件中仍使用、重复标签、保留脚或无法明确匹配时停止相关操作。不会自动交换两根已占用的线，也不会修正 GPIO 方向或推断电气功能。改名与改脚需分次执行。

## 三个演示与预期结果

在项目根目录运行。桌面客户端独立安装，`.\lceda.cmd status` 可检查是否识别。实测客户端为 JLCEDA Pro 4.1.128.eafc08c8。

```powershell
python -B -m chippilot.design
python -B -m chippilot.design hardware/ChipPilot-netlist.json --schematic-only --rename PROBE_OUT LOOP_TX
python -B -m chippilot.design examples/reconcile/rerouted.net --ioc examples/reconcile/firmware/Loopback.ioc
```

1. **R1 底板**。对照 `report.json` 确认 13 个器件、10 个网络、34 个有效引脚。主控位于外接开发板。规划 60 段，客户端在分支点分段，实测重开 67 段、2 个接地过孔、0 飞线，双侧 DRC 都为空。`geometryVerified`、`formatVerified` 和 `originalUnchanged` 均应为 `true`。
2. **改名**。打开 `schematic.net` 检查 J2 和 R3 的相应引脚都属于 LOOP_TX。源 JSON 仍为 PROBE_OUT。无 PCB 检查。
3. **自动改脚**。对照 `before.net` 和 `schematic.net`，U1-17 改为 U1-19，J1-2 不变。其余连接不变。实测 4 个网络、8 个已接引脚、22 段铜线、0 个过孔、0 飞线。教学工程省略了电源等连接，`CHECKFLOATPIN` 会触发 `review`。此例用于检验改脚逻辑，禁止直接投板。

另用 R1 的 V3 `.epro2` 验证了网络改名与空板布线，用已有 `.eprj3` 验证了仅原理图改脚及非空板保护。结果来自软件与客户端回读，未制板或烧录。

## 如何画图与布线

- [eda_source.py](../chippilot/eda_source.py) 按网表读取本地符号和封装库，生成没有导线的图页，给每个元件分配新标识和位置。R1 采用显示、传感、回环分组，其余采用网格。CLI 脚本按实际引脚坐标绘制导线，同名网络跨区连接，随后导出网表逐脚比对。针对 4.1.128 保存新标题时省略删除线属性的情况，程序仅在从网表新建的工程中补全缺省的 `strikeout` 字段，并在重开前复验文件格式。
- [place.js](../chippilot/eda/place.js) 检查空板，使用 `importChanges` 同步封装并逐个写入指定位置，再读取实际焊盘几何。R1 底板为 2300 × 1600 mil。其他器件按信号关联度分配相邻网格，请检查本体边界、朝向和接插件位置。
- [routing.py](../chippilot/routing.py) 用 5 或 10 mil 网格在上下两层进行 A* 搜索。优先处理地、电源和关键网，由主干向分支生长，多轮选择低代价路径。线宽、禁布区、等长、过孔、载流及压降预算见 [布线规则](ROUTING.md)。
- [route.js](../chippilot/eda/route.js) 按计算结果创建线段、过孔和底层参考铜，不调用嘉立创自动布线。关闭工程并从磁盘重开，再比对网表、焊盘、各网各层的铜线覆盖区间、线宽、过孔位置和孔径，检查飞线及 DRC。共线段合并或拆分不会误报，错层、错网、断开和位移会被检出。

新建网表上限 8 MiB，物料库来自 R1 工程中的 10 种器件。支持 C8734、C5248080、C2757850、C7501582、C7501581、C7501580、C17673、C17513、C15850、C49678。其他物料优先使用自带符号和封装的工程副本。仅支持小型单板单页设计，布线最多 32 个器件、300 个焊盘，焊盘需正交并采用受支持的矩形、椭圆或长圆形。无可用路径时停止，不会降级调用其他布线器。

目前支持简单直通差分组和等长筛查。完整机械碰撞、阻抗求解、信号与电源完整性仿真、EMC 和绝缘测试仍需专项验证。

## 读报告

| 文件 | 作用 |
| --- | --- |
| `report.json` | 阶段、状态、源文件校验、变更、DRC 和错误信息 |
| `route-N/ChipPilot/` 或 `route-N/Copy/`（仅原理图时无 route-N） | 可在嘉立创中继续编辑的项目目录 |
| `schematic.net`、`before.net` | 回读网表，改脚时额外保留改动前版本 |
| `constraints.json`、`engineering.json` | 布线约束及电气预检 |
| `placement.json`、`routes.json`、`pcb-check.json` | 实际焊盘和布局、规划路径、保存后重开取得的铜线和过孔 |
| `schematic.png`、`board.png` | 客户端成功导出的预览，工程文件为准 |

命令行退出码为 `0`（通过）、`2`（生成但待复核）或 `1`（运行失败）。页面只允许在本机选择输入路径。可将结果复制到新目录继续编辑。报告可能含本机绝对路径，向外分享前请检查。

参考 [嘉立创专业版 CLI 文档](https://prodocs.easyeda.com/en/api/guide/cli.html) 和 [EPRJ3 格式说明](https://github.com/easyeda/easyeda-eprj3-format)。
