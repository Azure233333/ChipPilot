# DeepLoop 双层板验证示例

24 个器件、6 颗芯片、22 个网络、99 个已接引脚、130 个焊盘。输入是原理图和空白 PCB。程序先复制工程，再按示例 CubeMX 配置把 PROBE_IN 从 U1.17（PA7）移到 U1.19（PB1）。保留原始引脚时清空 .ioc 输入框，重新检查结果。本文数据对应 PB1 版本。

## 运行

1. 启动项目根目录下的 `chat.cmd`，进入 **绘图与布线**。
2. 在 **选择输入** 中选择 **DeepLoop · 24 器件**。检查已填入的 .ioc 和 `deeploop-rules.json`，保留双层 PCB 模式，改名留空。
3. 选择 **生成副本并验证**。比较多轮路径会花几分钟。报告中的 `project` 给出实际选中工程。按需查看 `engineering.json` 和 `pcb-check.json`。历史示例截图 `ui-01-dialog.png`、`ui-02-result.png` 仅记录旧版界面。
4. 也可在项目根目录运行下方命令。状态 `review` 返回退出码 2，查看提示和生成的工程。退出码 1 表示未完成。

```powershell
python -B -m chippilot.design examples/design-demo-complex/EDA/DeepLoop/DeepLoop.eprj3 --ioc examples/design-demo-complex/CubeMX/DeepLoop/DeepLoop.ioc --rules examples/design-demo-complex/deeploop-rules.json
```

[对比扩展口、主控、供电和回流](expected/return.html) · [切换泪滴与接点倒角](expected/copper.html) · [保存后的 PCB](expected/board.png) · [工程检查](expected/engineering.json) · [示例报告](expected/report.json)

## 分区与电源

| 功能区 | 器件 | 放置与走线 |
| --- | --- | --- |
| 输入与稳压 | J2、U6 AMS1117、C1、C2 | 左上角，电容分别靠近 U6.3 和 U6.2 |
| 主控 | U1 STM32F103C8T6、C3 | 中央，C3 接 U1.36，优先预留细脚扇出 |
| 传感与 I²C 存储 | U2 AHT20、U3 24LC256、R1、R2、R4、C4、C7 | 左侧，C4 对应 U3.8，C7 对应 U2.2 |
| SPI 闪存 | U4 W25Q64、R3、C5 | U4 旋转 180°，将 SCK 对齐主控。C5 靠近 U4.8 |
| I/O 扩展 | U5 PCF8574、C6、J3 | 左下，扩展端口就近扇出，C6 靠近 U5.16 |
| 调试与交互 | J1、R5、R6、SW1、LED1 | J1 移至闪存上方并旋转，串口向上出线，探测线沿按键外侧走顶层 |

本示例用已校验的器件坐标与旋转角度作约束。其他工程可省略坐标，按真实焊盘自动分区摆放。此板没有外接晶振。板框为 3200 × 2400 mil，5V 主干 / 支路为 28 / 22 mil，3V3 为 22 / 12 mil。未提供板厂线宽表和实际负载，以上是几何配置值。完整规则见 [布线说明](../../docs/ROUTING.md)。

## 2026-12-26 工程复验

共搜索五轮，选择第 3 轮。第 5 轮虽然略短，但有长距离平行邻线风险。第 1、2、4 轮无法安全连接 U4.7，均被淘汰。工程保存在任务目录的 `route-1/Copy`。输入工程和 .ioc 保持原样。

| 嘉立创保存并重开后 | 上版全顶层 | 本次 |
| --- | ---: | ---: |
| 实际铜线段 | 215 | 201 |
| 45° 转向 | 136 | 122 |
| 合并共线分割后短于 15 mil 的直段 | 27 | 16 |
| 铜线总长，不计铺铜 | 564.26 mm | 555.33 mm |
| 3V3 全网 | 174.89 mm | 171.29 mm |
| LED_RUN | 11.07 mm | 5.24 mm |
| SPI2_SCK | 3.175 mm | 3.175 mm |
| 直角转弯 / 锐角转弯 | 0 / 0 | 0 / 0 |
| 泪滴 / 分支倒角 | 94 / 26 | 103 / 25 |
| 地过孔 / 非地过孔 | 25 / 0 | 25 / 0 |
| 顶层信号缺铜点 / 有效采样 | 0 / 2627 | 0 / 2590 |
| 同网通孔引出区排除点 | 90 | 83 |
| PCB DRC 组数 / 飞线 | 0 / 0 | 0 / 0 |

U5 到 J3 的四路信号在顶层对称展开，节距从 50 到 100 mil，最大长度差 20.711 mil，低于示例为普通 I/O 设定的 21 mil。芯片的七条去耦支路线长 1.52 至 3.40 mm，均无过孔。所有地过孔均接入同一底层铜区。SPI2_SCK、SPI2_MOSI、SPI2_MISO、FLASH_CS 合计 16 段走线按实际线宽检查，未发现跨越地铜缺口或过孔钻孔。无同层信号平行段 3W 例外。全板信号均在顶层，此板没有相邻层信号交叉。

## 复核清单

- 当前 PCB 和副本原理图的 22 个网络、99 个已接引脚一致。相对输入原理图，只有示例 .ioc 指定的 PROBE_IN 由 U1.17 改到 U1.19。相对上版 PB1 工程，网表不变。
- 原理图保留一组 ATTRMATCHCODE，涉及 U2、C1、C2，另有两组 CHECKFLOATPIN。需复核器件属性与空脚。主控其他电源引脚的去耦数量需要结合规格书确认。
- 调整了 U3、LED1、SW1、部分电阻和电容。请核对面板与装配空间。5V、EEPROM_WP、FLASH_CS、I2C1_SDA 和两条探测线有小幅增加，各自增量不超过 0.23 mm。泪滴仅加在空间和净空允许的入口，详见 `layoutAudit.dropReport`。
- 25 ℃、1 oz 档位按指定规则保留。没有填写 5V 和 3V3 实际电流，线宽与压降尚未签核。几何预检不覆盖实际回流电流、受控阻抗、温升、SI/PI/EMC 仿真、板厂 DFM 或实板验证。报告保留 `review` 和 `productionApproved=false`。
