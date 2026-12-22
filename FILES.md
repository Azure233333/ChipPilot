# ChipPilot 芯航 v0.2 文件清单

共 50 个文件。路径均相对于项目根目录。先打开 [examples/chat/index.html](examples/chat/index.html) 体验对话工作台，或阅读 [README.md](README.md)；v0.1 的四场景离线报告仍在 [examples/demo/report.html](examples/demo/report.html)。

## 入口与清单（5）

- [README.md](README.md)
- [chat.cmd](chat.cmd) — 双击打开 v0.2 离线对话页
- [demo.cmd](demo.cmd) — 重新计算并打开 v0.1 四场景报告
- [.gitignore](.gitignore)
- [FILES.md](FILES.md)

## 设计说明与截图（8）

- [docs/CHAT.md](docs/CHAT.md) — 对话设计、状态表、安全边界与示例对话
- [docs/WIRING.md](docs/WIRING.md) — F103 接线与实物验收
- [docs/BUILD.md](docs/BUILD.md) — 主机测试、F103 构建、聊天页重建
- [docs/TESTS.md](docs/TESTS.md) — v0.2 测试结论与未验证边界
- [docs/images/chat-change.png](docs/images/chat-change.png)
- [docs/images/chat-export.png](docs/images/chat-export.png)
- [docs/images/chat-demo.png](docs/images/chat-demo.png)
- [docs/images/chat-mobile.png](docs/images/chat-mobile.png)

## 电路与配置（5）

- [hardware/ChipPilot-F103.svg](hardware/ChipPilot-F103.svg)
- [hardware/ChipPilot-netlist.json](hardware/ChipPilot-netlist.json)
- [hardware/ChipPilot-pinmap.json](hardware/ChipPilot-pinmap.json)
- [hardware/lqfp48.json](hardware/lqfp48.json)
- [config/board.json](config/board.json)

## 离线演示（5）

- [examples/chat/index.html](examples/chat/index.html) — **v0.2 聊天工作台（单文件、离线）**
- [examples/chat/chat-data.json](examples/chat/chat-data.json) — 对话页同一份数据的可读版本
- [examples/demo/report.html](examples/demo/report.html) — v0.1 四场景离线报告
- [examples/demo/report.json](examples/demo/report.json)
- [examples/demo/cp_map.diff](examples/demo/cp_map.diff)

## 对话工作台源码（5）

- [chippilot/chat.py](chippilot/chat.py) — 数据构建、HTML 内联与 `--check`
- [chippilot/chat_core.js](chippilot/chat_core.js) — 纯对话状态机与安全约束
- [chippilot/chat_ui.js](chippilot/chat_ui.js) — 对话、实验台、卡片、下载与对话框
- [chippilot/chat.css](chippilot/chat.css) — 视觉与响应式样式
- [chippilot/chat_template.html](chippilot/chat_template.html) — 页面骨架与 CSP

## v0.1 分析工具（7）

- [chippilot/__init__.py](chippilot/__init__.py)
- [chippilot/__main__.py](chippilot/__main__.py)
- [chippilot/board.py](chippilot/board.py)
- [chippilot/engine.py](chippilot/engine.py)
- [chippilot/report.py](chippilot/report.py)
- [chippilot/report.css](chippilot/report.css)
- [chippilot/reviewer.py](chippilot/reviewer.py)

## HAL 固件（8）

- [firmware/include/cp_map.h](firmware/include/cp_map.h)
- [firmware/include/cp_probe.h](firmware/include/cp_probe.h)
- [firmware/include/cp_i2c.h](firmware/include/cp_i2c.h)
- [firmware/src/cp_probe.c](firmware/src/cp_probe.c)
- [firmware/src/cp_i2c.c](firmware/src/cp_i2c.c)
- [firmware/standalone/main.c](firmware/standalone/main.c)
- [firmware/standalone/f103c8.sct](firmware/standalone/f103c8.sct)
- [firmware/standalone/stm32f1xx_hal_conf.h](firmware/standalone/stm32f1xx_hal_conf.h)

## 构建和测试（7）

- [tools/build_f103.py](tools/build_f103.py)
- [tools/test_host.py](tools/test_host.py)
- [tests/test_chippilot.py](tests/test_chippilot.py) — v0.1 核心 32 项
- [tests/test_chat.py](tests/test_chat.py) — v0.2 数据、页面与导出一致性 12 项
- [tests/chat_core.test.js](tests/chat_core.test.js) — 对话核心 22 项（Node 18+）
- [tests/host/stm32f1xx_hal.h](tests/host/stm32f1xx_hal.h)
- [tests/host/test_probe.c](tests/host/test_probe.c)
