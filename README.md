# ChipPilot 芯航 v0.1

**STM32 软硬件协同开发助手 · F103 回环原型**

改线后，程序还能编译，为什么读不到信号？芯航把嘉立创 EDA 导出的底板网表、外接开发板引脚表、人工声明的跳帽位置与 HAL 引脚头文件放在一起核对。以 PB1 改到 PA7 为例，工具会定位旧固件仍在读取的引脚，展示最小代码差异，等用户确认后再生成新文件。

本版以本地规则完成核对和代码生成。可选本机模型只解释结果。**原理图已完成，硬件尚未到货。未做 PCB、烧录或实物验证。**

[打开四场景离线报告](examples/demo/report.html) · [接线与验收](docs/WIRING.md) · [构建固件](docs/BUILD.md) · [测试结论](docs/TESTS.md) · [原理图](hardware/ChipPilot-F103.svg) · [文件清单](FILES.md)

## 先看演示

1. 完整解压 ZIP。直接用浏览器打开 `examples/demo/report.html`，无需安装依赖。切换四个场景，可查看输出与采样波形、对应网络和 HAL 修改建议。
2. 需要重新计算时，在 Windows 双击 `demo.cmd`，或在项目根目录运行下方命令。使用 Python 3.10+ 标准库，无需 pip、网络、模型或开发板。

```powershell
python -B -m chippilot demo --out build/demo
```

每次指定一个**尚不存在的目录**，避免覆盖先前记录。不带 `--out` 的 demo 或 check 只打印结果。报告包括 `report.html` 和 `report.json`，有代码差异时另附 `cp_map.diff`。演示中的差异固定对应第 3 步到第 4 步。

| 场景 | 声明的 JP1 | 接收脚 | 固件读取 | 理想下拉模型的预期结果 |
|---|---|---|---|---|
| 1 正常回环 | 1-2 | PB1 | PB1 | CP_PASS，10 次 |
| 2 断路 | open | 无 | PB1 | CP_HIGH_MISMATCH，第 2 次 |
| 3 改脚后仍用旧固件 | 2-3 | PA7 | PB1 | CP_HIGH_MISMATCH，第 2 次 |
| 4 生成新配置后 | 2-3 | PA7 | PA7 | CP_PASS，10 次 |

两个失败场景的采样结果相同。只凭失配不能断定是断路、虚焊还是改脚，芯航依靠明确的接线记录区分它们。

## 用自己的接线复现

在项目根目录逐条执行。第 2、3 行故意演示异常，会返回退出码 1。审查第 3 行的差异后，才运行带 `--confirm` 的导出命令。

```powershell
python -B -m chippilot check --jp1 1-2
python -B -m chippilot check --jp1 open
python -B -m chippilot check --jp1 2-3 --out build/review
python -B -m chippilot export --jp1 2-3 --confirm --out build/pa7
python -B -m chippilot check --jp1 2-3 --firmware build/pa7/cp_map.h
```

- 最后一行应显示 `MATCH` 和 `CP_PASS (10)`。切换到 PA7 只需更改 `CP_IN_PORT` 和 `CP_IN_PIN`，两个候选输入都已设为下拉。
- `export` 只向新目录写 `cp_map.h` 和审查报告，不会改动原头文件、EDA 工程或业务代码。断路、保留脚冲突、映射错误、非标准头文件都会阻止导出。
- 退出码 0 表示命令成功，1 表示 check 发现断路或配置不符，2 表示参数、输入、服务或输出目录异常。demo 的 0 表示演示已生成。
- 主机模拟测试用 `python -B -m unittest discover -s tests -v`。如已配置 C 编译器，运行 `python -B tools/test_host.py`。构建真正的 F103 固件见 [构建说明](docs/BUILD.md)。

## 换成自己的导出文件

`hardware/ChipPilot-netlist.json` 保留真实网表 2.0.0 的器件、脚号、网络和相关属性，去除了工程标识、库内部字段和无关元数据。底板共有 13 个器件。外接 U1 仅在原理图作引脚参考，由 `hardware/ChipPilot-pinmap.json` 补充。`hardware/lqfp48.json` 根据图中 U1 符号整理，用来校验芯片封装脚号。发布版 SVG 已移除内部图元和分组编号，图形与标注保持不变。

将待比较资料另存为新文件。以下示例默认以包内 R1 为旧版本，`new` 下的文件需要自行提供。

```powershell
python -B -m chippilot diff --netlist new/netlist.json --pinmap new/pinmap.json --out build/changes
python -B -m chippilot check --netlist new/netlist.json --pinmap new/pinmap.json --profile config/board.json --jp1 1-2
```

`diff` 还可用 `--old-netlist` 和 `--old-pinmap` 指定旧版。比较范围包括位号、型号、标称值、引脚名与网络、外接 U1 映射及跳帽定义。`changes.json` 中的新增、删除或变更仅用于审查。只有符合 R1 电路约束的数据才能进入代码生成。**移动实体跳帽不会改变 EDA 网表**，每次 check 或 export 须指定实际 JP1 位置。

## 可选的本机模型解释

仅当已运行可信的本机兼容服务时使用。将示例中的模型名称和端口改成实际值。

```powershell
python -B -m chippilot check --jp1 2-3 --local-model local-model --port 11434 --out build/explain
```

仅此选项会向 `127.0.0.1` 的 `/v1/chat/completions` 发送提示和回环摘要，不发送工程文件，不读取凭据，不执行模型输出。答复仅供审查。模型服务自身如何处理数据取决于所选服务。本版只用模拟响应测试接口，未验证任何真实模型或厂商。

## 范围与目录

| 目录 | 内容 |
|---|---|
| `chippilot/` | 命令行、数据校验、版本比较、回环推演、报告和可选模型解释 |
| `hardware/`、`config/` | 原理图、精简网表、封装对照、引脚表及可配置假设 |
| `firmware/` | HAL 回环、可选 I²C 应答检查、独立启动入口与链接配置 |
| `tools/`、`tests/` | 本机 C 测试、F103 构建和自动化测试 |
| `examples/demo/`、`docs/` | 可直接打开的演示、变更建议和验证文档 |

仅支持 STM32F103C8T6、当前底板拓扑和本项目格式的 `cp_map.h`。未接入 EDA 实时会话，不直接解析原生工程、任意 C 工程或 CubeMX 配置。未实现自动烧录、OLED 绘图、温湿度解码、G030 迁移或自主修复。项目包不含厂商 SDK、编译器、编译产物和原始会话资料。

#嘉立创EDA AI生态热身赛
