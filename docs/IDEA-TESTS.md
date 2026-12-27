# ChipPilot 1.0 复验记录

## 三个可重复生成的案例

在 Windows 项目根目录执行以下命令。不带 `--build` 时仅预览，带此参数会启动本机工具并建立独立工程。三个方案均为本地 JSON，复验时不需要 API 密钥。

```powershell
python -B -m chippilot.idea_cli --plan examples/idea/combo/station.json --build
python -B -m chippilot.idea_cli --plan examples/idea/combo/counter.json --build
python -B -m chippilot.idea_cli --plan examples/idea/combo/status.json --build
```

| 工程 | 本次实际结果 | 上板后应当观察到的行为，尚未实测 |
|---|---|---|
| station 环境监测站 | 128 KB，26 件板载和一块外接屏，15 网 84 接点，442.39 mm，27 过孔 | 每 3 秒采样，温度大于 28 ℃ 亮红灯，湿度大于 70% 亮黄绿灯。按键计数保存在 EEPROM，屏幕与串口显示数值 |
| counter 记忆计数器 | 64 KB，23 件板载，15 网 74 接点，378.40 mm，24 过孔 | 达到 10 次亮红灯，黄绿灯以 2 秒周期闪烁。串口输出计数，重启恢复最近有效值 |
| status 四路状态灯 | 64 KB，27 件板载，19 网 80 接点，398.54 mm，22 过孔 | 温度大于 30 ℃ 或湿度大于 75% 时 LED1 亮。两项都有效且均未超限时 LED2 亮。按键触发 LED3 亮 5 秒，传感故障触发 LED4 |

记忆计数器使用已连接的 DeepSeek 根据文字生成方案，随后复用该结构化方案验证优化后的布局。其余两套使用本机解析。也可用以下命令预览自定义组合。指定 `--ai` 时需要已配置的 CHIPPILOT_AI_PROVIDER 和对应提供商的环境密钥。

```powershell
python -B -m chippilot.idea_cli --text "每3秒测温湿度，温度低于18度亮绿灯，按键计数，OLED屏"
```

## 核验范围

- 上述三个工程均实际调用 CubeMX、ARMCC 5 和嘉立创专业版 CLI。ChipPilot 根据封装实测焊盘和功能区布局，用本地 A* 规划并筛选三轮候选。没有调用嘉立创自动布线。
- 保存后重新打开，三板 PCB DRC 均为 0，飞线均为 0。目标方案、原理图导出网表和 PCB 有网焊盘逐脚相符。重新核对走线、过孔、地铜连接和丝印。顶层信号均为 100%，底层参考地为 1 个连通区。SWCLK 和 SWDIO 按完整线宽检查回流通道。
- SWD 通孔焊盘会隔离周围的底层地铜。仅豁免与本段同网、在端点、尺寸受限的通孔焊盘开窗。异网开窗、跨槽、超大开窗和临近钻孔均有拦截回归。
- 三板直线段的转弯未检出直角或锐角，分支扇区单独检查补铜倒角。监测站优化前后 C2 至 U1.1 从 273.35 缩短至 139.00 mil，C9 至 U3.8 从 269.35 缩短至 134.50 mil。
- 以实测焊盘几何检查了 103 种不同布局组合的本地路径和位号避让，覆盖零路灯 15 种、一路到四路各 22 种。主控容量、灯色和触发逻辑不改变相同封装的几何形状。四路版额外预留侧边丝印空间后，22 种四路组合重新通过。仅上表三种完成本次真实 EDA 全流程。
- 三个 ZIP 解压后重编译，得到的 HEX 与交付文件逐字节一致。测试使用直接调用 ARMCC 5 的重建脚本，未改动 µVision 全局编译器路径。
- 原理图均有一组 ATTRMATCHCODE，涉及 C1、C2 和各路 LED。投板前应核对物料与封装、极性、接口方向和机械空间。另有并行线串扰提示，供电负载预算待定。几何检查不构成 SI、PI、EMC 仿真或硬件验证。

## 无需嘉立创的快速验证

```powershell
python -B -m chippilot.idea_cli --check examples/idea/checked
python -B -m unittest discover -s tests -v
node --test tests/chat_core.test.js
python -B -m chippilot.chat --check
```

首项从监测站快照复核 BOM、网络和实际铜线，预期为 15 个网络、84 个接点、27 件物料。换成已解压的 `ChipIdea-Project` 目录可复核自己的导出结果。快照只反映导出时状态。若已在编辑器改过工程，请用 **独立复查 PCB** 重新读取并运行 DRC。

本轮通过 298 个 Python 测试和 26 个 Node.js 测试，页面生成文件校验通过。浏览器测试包括 AI 规划、构建、压缩包下载与复查跳转，390 像素宽视口未发现对话框横向溢出。
