# ChipPilot 芯航 v0.2 · 对话版

**STM32 软硬件协同开发助手 · 把改脚核查收进一段对话**

改线后，程序还能编译，为什么读不到信号？芯航把嘉立创 EDA 导出的底板网表、外接开发板引脚表、人工声明的跳帽位置和 HAL 引脚头文件放在一起核对。**v0.2 新增聊天式工作台**：你先说清 JP1 现在接在哪一组，它对照固件推演采样；有差异时先给你看两行 diff，**只有你确认后**才准备新的 `cp_map.h`。

本版仍是离线原型：规则驱动，不需要安装依赖、联网、模型或开发板。**原理图已完成，硬件尚未到货；未做 PCB、烧录或实物验证。**

![对话工作台：左侧推演与 diff，右侧是实验台和 JP1 路由](docs/images/chat-change.png)

## 先看演示

1. **直接打开 [`examples/chat/index.html`](examples/chat/index.html)**（或双击根目录的 `chat.cmd`）。单文件、完全离线，不需要服务器或依赖。
2. 按下面的顺序走一遍，约 30 秒：

   | 步骤 | 你做什么 | 芯航回应 |
   |---|---|---|
   | 1 | 点 **JP1 改到 2-3 了** | 声明确认：PB0 经 R3 到了 PA7，但旧固件仍读 PB1；推演 `CP_HIGH_MISMATCH`（第 2 次），给出两行最小 diff |
   | 2 | 看 diff，点 **确认并导出 cp_map.h** | 生成下载包：`cp_map.h`、`cp_map.diff`、`review.json`；原文件不动 |
   | 3 | 点 **我已改用新固件** | 声明固件切到读 PA7；`CP_PASS` / 10 次采样；右侧实验台同步变为「一致」 |

3. 也可以问「为什么读不到？」「下一步怎么实测？」「I²C 和传感器呢？」，或点 **四步演示**；
   右侧「实验台」可随时切换 JP1 / 固件并查看接线图、推演结果。顶栏 `?` 有完整规则与边界说明。
4. 想重新来一遍，点右侧 **重置实验**；刷新页面也会回到初始状态。页面不保存历史，不会修改任何工程文件。

完整设计说明与更长示例对话见 [docs/CHAT.md](docs/CHAT.md)。

## v0.2 对话版做了什么

- **聊天优先**：支持声明 JP1（`1-2` / `2-3` / `open`）、切换旧/新固件、检查、追问原因、看 demo、确认导出等自然表达。
- **实验台同屏**：PB0 → R3 → JP1 → 输入脚的 SVG 路由图会随声明点亮；标出「固件读取」脚与当前推演结果，失配时一眼能看出读取脚和实际接法不一致。
- **每次推演有据可查**：波形、采样次数、建议都来自 v0.1 的规则引擎；四步回环演示是只读的，不改当前实验状态。
- **确认后才导出**：先生成两行 diff；点确认后才出现下载卡。下载由浏览器完成，**不会写入原工程目录**；`OPEN` 或 `MATCH` 状态不会提供导出。
- **把边界说清楚**：`PA6`、`PB8`、`0Ω`、换 G030、重映射等越界修改会被拒绝；不自动烧录、不改 EDA 工程、不接实时 EDA 会话；未验证的部分会明确说「还没有实测」。
- **完全离线、自包含**：HTML 内联全部 CSS/JS/数据与 SVG，CSP 禁止外部请求；无第三方库、无网络字体、无 telemetry。

v0.2 保留 v0.1 的命令行和四场景离线报告作为底层引擎与回退入口（见下）；v0.1 目录保持原样。

## 对话规则（速查）

| 你说 | 会发生什么 |
|---|---|
| `JP1 接在 1-2` / `接 PB1` | 声明 JP1 1-2；旧固件 → `MATCH` / `CP_PASS` 10 次 |
| `JP1 改到 2-3 了` / `接 PA7` | 旧固件 → `CHANGE` / `CP_HIGH_MISMATCH` 第 2 次；给出 diff 等待确认 |
| `拔掉跳帽` / `JP1 open` | `OPEN`；`CP_HIGH_MISMATCH`；拒绝导出，提示断电排查 |
| `改用新固件（读 PA7）` / `我已改用新固件` | 声明固件读 PA7；与 JP1 2-3 一致 → `CP_PASS` 10 次 |
| `为什么读不到？` | 结合当前 JP1、固件读取脚和波形解释；提醒失配不能单独证明故障根因 |
| `确认并导出 cp_map.h` | 只有在已展示差异的 `CHANGE` 状态下才生成下载卡 |
| `先不导出` | 撤销当前待确认；之后再说「确认」会重新展示 diff，不会盲导出 |
| `先看四步演示` | 打开只读四步回环：`PASS(10)`、`HIGH_MISMATCH(2)`、`HIGH_MISMATCH(2)`、`PASS(10)` |
| `下一步怎么实测？` / `哪些引脚不能用？` / `排针速查` | 首次实测清单 / 保留脚与 R1 限制 / J1·J2 排针表 |
| `能直接烧录吗？` / `实物到货了吗？` | 说明不自动烧录、不改原文件；目前没有实物验证 |
| `1-3`、`1-2 和 2-3 都短接` | 拦下：JP1 一次只能短接一对，不改变状态 |

细节、状态表与安全约束见 [docs/CHAT.md](docs/CHAT.md)。

## 保留的 v0.1 命令行与离线报告

`chippilot/` 的确定性引擎、命令行和四场景报告仍然可用（Python 3.10+ 标准库）：

```powershell
python -B -m chippilot demo --out build/demo
python -B -m chippilot check --jp1 1-2
python -B -m chippilot check --jp1 open
python -B -m chippilot check --jp1 2-3 --out build/review
python -B -m chippilot export --jp1 2-3 --confirm --out build/pa7
python -B -m chippilot check --jp1 2-3 --firmware build/pa7/cp_map.h
```

- 直接打开 [examples/demo/report.html](examples/demo/report.html) 可看 v0.1 的四场景离线报告；双击 `demo.cmd` 也可重新计算。
- `export` 只向新目录写 `cp_map.h` 与审查报告，不改原头文件；`--confirm` 必填。退出码：0 成功、1 `check` 发现断路/配置不符、2 输入/输出/服务异常。
- 可用 `diff` 比较新旧网表与引脚表；可用 `--local-model` 请求本机模型**解释**结果（仅命令行可选，聊天页不调用模型、不发送工程文件）。
- 自定义网表/引脚表/配置文件与主机 C、F103 构建说明见 [docs/WIRING.md](docs/WIRING.md)、[docs/BUILD.md](docs/BUILD.md)、[docs/TESTS.md](docs/TESTS.md)。

### 重建聊天页与测试

```powershell
python -B -m chippilot.chat            # 重建 examples/chat/index.html 与 chat-data.json
python -B -m chippilot.chat --check    # 只检查页面是否与源码/引擎一致
python -B -m unittest discover -s tests -v
node --test tests/chat_core.test.js    # Node 18+；对话核心 22 项测试
```

修改 `chippilot/chat_core.js`、`chat_ui.js`、`chat.css` 或 `chat_template.html` 后需重建；
`tests/test_chat.py` 会检查已提交 HTML/JSON 是否为最新，并验证导出头文件能通过 v0.1 的 `Firmware.read` 回读。

## 本次验证

- **Python 44 / 44 通过**：v0.1 原有 32 项（接线校验、变更比较、回环推演、确认导出、本机模型接口模拟等）+ v0.2 新增 12 项（6 组声明结果、导出内容与头文件回读、四步演示、自包含 HTML/CSP、构建一致性等）。
- **Node 22 / 22 通过**：对话状态机、声明解析、确认/取消、拒绝越界、导出回退与四步演示。
- **Edge（Chromium）离线页面**：在 1440×900 与 390×844 视口下通过全流程冒烟——从欢迎语到 2-3 失配 → 解释 → 确认导出 → 切换新固件 → 四步演示 → 对话框 → 重置 → open → 下载；控制台无错误，无横向溢出；下载的 `cp_map.h` 为 PA7 映射。
- **沿用 v0.1 记录，本次未重跑**：设计输入核对、主机 C 模拟与三组 F103 目标构建（见 [docs/TESTS.md](docs/TESTS.md)）。
- **未验证**：硬件到货、PCB 打样、烧录、上电实测、示波器波形、真实 I²C 设备；未接入真实模型或 EDA 实时会话。详见 [docs/TESTS.md](docs/TESTS.md)。

## 目录

| 目录/文件 | 内容 |
|---|---|
| `examples/chat/` | **v0.2 离线对话工作台**（`index.html` 单文件 + 数据 JSON） |
| `chippilot/chat*` | 对话核心、界面、样式、模板与数据构建器 |
| `chippilot/` | v0.1 规则引擎：数据校验、比较、回环推演、报告、本机模型解释适配器 |
| `hardware/`、`config/` | 原理图、精简网表、封装对照、引脚表、默认假设 |
| `firmware/`、`tools/` | HAL 回环、可选 I²C 检查、F103 构建与本机 C 测试 |
| `docs/`、`examples/demo/` | 设计说明、接线/构建/测试文档、v0.1 四场景离线报告与 v0.2 截图 |
| `tests/` | Python 与 Node 自动化测试 |

仅支持 STM32F103C8T6、当前 R1 底板拓扑和本项目格式的 `cp_map.h`。未实现自动烧录、OLED 绘图、温湿度解码、G030 迁移或自主修复；项目包不含厂商 SDK、编译器、编译产物和原始会话资料。

#嘉立创EDA AI生态热身赛
