# ChipPilot 芯航 v0.1 文件清单

共 35 个文件。路径均相对于项目根目录。先阅读 README.md，或直接打开 examples/demo/report.html。

## 入口与清单（4）

- [README.md](README.md)
- [demo.cmd](demo.cmd)
- [.gitignore](.gitignore)
- [FILES.md](FILES.md)

## 接线、构建与验收（3）

- [docs/WIRING.md](docs/WIRING.md)
- [docs/BUILD.md](docs/BUILD.md)
- [docs/TESTS.md](docs/TESTS.md)

## 电路与配置（5）

- [hardware/ChipPilot-F103.svg](hardware/ChipPilot-F103.svg)
- [hardware/ChipPilot-netlist.json](hardware/ChipPilot-netlist.json)
- [hardware/ChipPilot-pinmap.json](hardware/ChipPilot-pinmap.json)
- [hardware/lqfp48.json](hardware/lqfp48.json)
- [config/board.json](config/board.json)

## 分析工具（7）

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

## 构建和测试（5）

- [tools/build_f103.py](tools/build_f103.py)
- [tools/test_host.py](tools/test_host.py)
- [tests/test_chippilot.py](tests/test_chippilot.py)
- [tests/host/stm32f1xx_hal.h](tests/host/stm32f1xx_hal.h)
- [tests/host/test_probe.c](tests/host/test_probe.c)

## 离线演示（3）

- [examples/demo/report.html](examples/demo/report.html)
- [examples/demo/report.json](examples/demo/report.json)
- [examples/demo/cp_map.diff](examples/demo/cp_map.diff)
