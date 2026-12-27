# v0.5 绘图入口

运行 chat.cmd 后在首页点「绘图与布线」，可在副本内画图、改名、按 .ioc 改脚并规划 PCB。详见 [设计操作](DESIGN.md)。聊天解释和工程对账不会自行改写文件。

---

# 聊天式工作台设计说明（v0.2 基础 + v0.3 实物检测）

[教学示例、引脚差异筛选、串口选择与记录导出](OPTIMIZATION.md) · 历史截图中的按钮和统计文案可能与当前页面略有不同。

v0.2 没有改变 v0.1 的工程判断：它把已经验证过的规则引擎（`chippilot/`）放进一段对话里。
核心转变不是「让模型猜答案」，而是把一次改脚核查拆成**可追问、可核对、可确认**的交流过程。

v0.3 在同一页上新增一条**可选的本地实物通路**：通过 `chat.cmd` 启动只监听 `127.0.0.1` 的实物桥，经 USB-TTL 与 F103 的 USART1（PA9/PA10）通信，读取真实设备身份、让板子扫描实际 JP1、运行一次真实回环实测，再与离线推演对照。**没有接实物时，页面仍然可以完全离线使用。**

打开方式：

- **带实物桥**：双击 `chat.cmd`（即 `python -B -m chippilot.live`），浏览器自动打开。必须已烧录 v0.3 串口固件并接好 USB-TTL；详见 [HARDWARE.md](HARDWARE.md)。
- **纯离线推演**：直接打开 [examples/chat/index.html](../examples/chat/index.html)，或双击 `chat-offline.cmd`。不需要服务器、依赖包、网络、模型或开发板。
- **可选 AI 解释**：在 `chat.cmd` 的 live 模式下，点标题右侧 `AI 解释 · 未配置`，在设置对话框里选择服务商、粘贴 API Key 并保存即可启用（无需重启；Key 只在本机 `live.py` 内存）；也可用 `--ai-provider deepseek|openai|ollama|compatible` / `CHIPPILOT_AI_*` 环境变量启动。默认关闭；只补充解释自由问题，不参与规则状态、检测、导出或烧录。详见 [AI.md](AI.md)。

![模拟设备返回 JP1 2-3：实验台自动同步为 2-3 + 旧固件并给出差异](images/chat-change.png)

> 截图为 1440 × 900，由 `tests/fake_device.py` 模拟串口设备 + `chippilot.live --simulated` 生成。
> 左侧是对话与硬件卡，右侧是「本次实验」；卡片与顶栏都标有「模拟设备（非实物）」。
> 真实设备路径与 fake 走同一协议，但**没有在真实 F103 上验证**。

---

## 1. 一段完整对话

以下对白与页面中的实际回复一致；`[卡片]` 表示对话里的结构化卡片。

> **你：** JP1 改到 2-3 了
>
> **芯航：** 记下了：**JP1 2-3**。
>
> JP1 2-3 已经把 PB0 经 R3 接到 PA7，但固件仍读 PB1；第 2 次输出拉高时会读成低（`CP_HIGH_MISMATCH`）。
>
> 我把最小差异放在下面了：只动 `CP_IN_PORT` / `CP_IN_PIN` 两行。**你确认后**我再生成新头文件，原文件不会动。
>
> `[推演卡]` 输出 PB0 → R3 1 kΩ → PA7，固件读取 PB1；2 次采样，第 2 列高亮；建议：保留两个下拉输入，仅修改采样端口和位号。
>
> `[差异卡]` `-#define CP_IN_PORT GPIOB` / `-#define CP_IN_PIN GPIO_PIN_1` → `+#define CP_IN_PORT GPIOA` / `+#define CP_IN_PIN GPIO_PIN_7`
> `[确认并导出 cp_map.h]` `[先不导出]`
>
> **你：** 确认并导出 cp_map.h
>
> **芯航：** 导出建议已生成，原文件没有动。先下载 `cp_map.h` 放到新目录，再重新编译并人工烧录；烧好以后回来告诉我「我已改用新固件」。
>
> `[下载卡]` `cp_map.h` · `cp_map.diff` · `review.json` —— 浏览器下载，不会自动写进你的工程目录。
>
> **你：** 我已改用新固件
>
> **芯航：** 收到，固件按 **『新固件 · 读 PA7』** 推演。
>
> 固件读取脚与 JP1 路由一致：PB0 经 R3 送到 **PA7**，固件也读 **PA7**，理想下拉模型下 10 次采样全部通过。
>
> `[推演卡]` `CP_PASS` / 10 次采样；右侧实验台同步显示「一致」。
>
> **你：** 下一步怎么实测？
>
> **芯航：** 最稳妥的顺序是这样，**接线和拔插跳帽都先断电**。U1 的封装脚号不是排针位置，接线以开发板丝印为准。
>
> `[首次实测清单]` 只接回环 → 先跑旧固件 → 改脚复现失配 → 看差异再导出 → 重新编译复测。

这段对话覆盖了核心闭环：

```
声明接线 → 推演/解释 → 审查 diff → 明确确认 → 下载新头文件 → 声明已换固件 → 验证一致
```

---

## 2. 聊天式，具体改变了什么

| v0.1 | v0.2 对话版 |
|---|---|
| 用子命令和参数描述一次检查：`check --jp1 2-3` | 直接说「JP1 改到 2-3 了」；也可以点右侧实验台 |
| 一次只看到一个固定报告 | 每次检查都是一条可回看、可追问的消息 |
| 差异和导出是两段独立命令 | 先看两行 diff，点「确认并导出」才生成文件 |
| 四步演示是一排固定标签页 | 四步回环在对话里点开；每一步都带波形、建议和「照第 3 步试试」 |
| 结果只在一页静态 HTML 里 | 左侧对话 + 右侧实时实验台：JP1 路由、固件读取脚、推演结果同屏 |

**没有变的：**

- 判断仍由 v0.1 的确定性规则引擎完成（`analyze` / `simulate` / `Firmware`），不是 LLM 自由发挥。
- 离线模式下 `JP1` 必须由人声明；工具不猜跳帽位置，也不从波形倒推出唯一故障。**v0.3 只有收到设备的真实 `CP:SCAN` 计数时才自动同步 JP1**，并明确标注来源。
- 导出前必须经过明确的确认步骤。
- 不会自动烧录、不会改原文件、不会自动修改 EDA 工程。

---

## 3. 对话能做什么

### 3.1 听懂接线与固件声明

| 你说 | 芯航理解为 |
|---|---|
| `JP1 接在 1-2` / `JP1 回到 1-2` / `接 PB1` | JP1 = 1-2，接 PB1 |
| `JP1 改到 2-3 了` / `接 PA7` | JP1 = 2-3，接 PA7 |
| `拔掉跳帽` / `JP1 现在是 open` / `JP1 断开` | JP1 = open |
| `固件还是旧版本（读 PB1）` / `旧固件` | 固件 = 旧 · 读 PB1 |
| `改用新固件（读 PA7）` / `我已改用新固件` | 固件 = 新 · 读 PA7 |
| `我已按导出的头文件重新编译` | 固件切到「上次导出位置」对应的版本 |

- 一句话里同时带接法和固件（例如打开「四步演示」后的 **照第 3 步试试**）也可以。
- 一次只能短接一对：`1-3`、`1-2 和 2-3 都短接` 会被拦下并要求澄清。
- `JP2 断开可以吗` 属于 I²C 讨论，不会被误读成 JP1 断开。
- 引号和标点可有可无；支持全角数字、`1到2` 等写法。

### 3.2 推演与解释

- 每个组合的结果都来自 v0.1 引擎 (`data.analysis`)；聊天页只是把它放在对话里。
- **为什么读不到？**：按当前状态说明是「固件读 PB1、JP1 送到 PA7」等具体原因，
  并提醒失配本身区分不了断路、虚焊、错接和改脚。
- **四步回环**：只读演示，不改当前实验状态。四步结果固定为
  `CP_PASS(10)`、`CP_HIGH_MISMATCH(2)`、`CP_HIGH_MISMATCH(2)`、`CP_PASS(10)`。
- **I²C 呢？**：SSD1315 的两个候选地址 `0x3C` / `0x3D`、AHT20 的 `0x38`、PB6/PB7、100 kHz、
  JP2/JP3 默认 1-2；明确标注「尚未探测」。v0.3 的串口协议**不返回** I²C 结果，看到「已连接实物」不代表 I²C 外设正常。
- **下一步怎么实测？** / **哪些引脚不能用？** / **排针速查**：接线清单、保留脚与排针表。
- **能直接烧录吗？**：说明不自动烧录、不改原文件，需要人工构建与烧录。
- **v0.3 实物类问法**（`检测实物`、`运行实测`、`实物到货了吗`、`连接方法`）：见下文 3.5；静态离线页只会给出启动本地桥的说明，不会伪造检测。

![四步回环演示：点每一步查看推演与波形](images/chat-demo.png)

### 3.3 导出

- 只有 `CHANGE` 状态（协议与固件读取脚不一致）才会提供导出。
- 导出内容固定包含三个文件：
  - `cp_map.h`：当前 JP1 位置对应的新头文件；
  - `cp_map.diff`：这次改动的最小 unified diff；
  - `review.json`：当时生成的完整离线推演记录（与 v0.1 `report.json` 同结构）。
- 下载由浏览器完成；页面**不会**写入你的工程目录，也不会覆盖包内原文件。
- 先点「先不导出」后再说「确认」：不会直接导出，会重新展示 diff 让你再确认一次。
- `MATCH` 状态会说「没有需要改的地方」；`OPEN` 状态会拒绝导出。

### 3.4 右侧「实验台」

- **JP1 路由**：PB0 → R3 1 kΩ → JP1 → PB1 / PA7；虚线和琥珀点标出断路/当前「固件读」脚。
- **JP1 位置**：1-2 / 2-3 / open 三选一。点击等同于在对话里声明。
- **固件版本**：旧固件（读 PB1）/ 新固件（读 PA7）。新固件是「已按导出的头文件重新编译并人工烧录」的假设版本。
- **推演结果**：`CP_PASS` / `CP_HIGH_MISMATCH` / `待声明`，以及 2 次或 10 次采样、是否待确认、是否已生成建议。
- **四步演示 / 重置实验 / 引脚速查**：让第一次打开的人不用先读文档。
- 右上角 `?` 打开使用说明与边界；`重置实验` 清空当前对话和声明状态。

![下载新头文件与审查文件](images/chat-export.png)

### 3.5 实物检测、连接诊断与实测（v0.3 固件协议 / v0.4 更新）

实物通路是可选的，不改变离线推演的状态机；它在上层增加了 UI 意图和一次「真实读数 → 同步实验台」的适配。详细协议、接线、构建和排查见 [HARDWARE.md](HARDWARE.md)。

**页面入口**

- 顶栏连接胶囊（离线推演 / 实物桥就绪 / 检测中 / 上次检测 / 未发现实物 / 异常）可点击检测。
- 右侧「实物检测」卡片：状态、摘要与 `检测实物` / `运行实测` / `连接诊断` 三个按钮（v0.4 新增连接诊断）。
- 欢迎语与帮助对话框有 `检测实物` / `运行实测` 示例；也可以直接对芯航说。

| 意图 | 示例说法 | 行为 |
|---|---|---|
| 检测 | `检测实物`、`再检测一次`、`扫描串口` | 调本地桥 `POST /api/hardware/detect`；未启动桥时说明 `chat.cmd` |
| 实测 | `运行实测`、`实测一下` | 先检测，再 `CP:START` 并轮询真实 `CP:STATUS`；与当前推演对照 |
| 状态 | `实物到货了吗`、`检测到实物了吗`、`板子在线吗` | 仅读上次检测结果。要重新扫描请点「检测实物」 |
| 记录 | `上次实测`、`读取实测`、`实测结果` | 只读本页面已有记录，不会启动回环 |
| 指南 | `怎么连接实物？`、`USB-TTL`、`连接方法` | 显示固件、PA9/PA10 接线、启动与边界 |
| 连接诊断 | `连接诊断`、`ST-Link 没有串口`、`为什么找不到串口` | 调 `POST /api/hardware/diagnose`；列出串口、ST-Link/DAPLink、有无虚拟串口与下一步；不改实验状态、不烧录 |

**检测卡会显示**：设备名 `ChipPilot-F103-R1`、MCU、固件版本、`UID`、固件实际读取脚 `IN`、实际扫描 `ROUTE`、`PB1_HIGH` / `PA7_HIGH` / `ROUNDS`，以及（实测时）回环 `RESULT` / `CHECKS` 与「与推演一致/不一致」。顶栏和工作台的状态同步显示。模拟设备会额外显示「模拟设备（非实物）」，静态离线页的卡片则显示「离线演示」。

**检测后的自动同步规则**（只对 `1-2` / `2-3` / `open` 且 `IN` 为 `PB1`/`PA7` 的情况）：

| 真实 `IN` | 真实 `ROUTE` | 自动同步到实验台 |
|---|---|---|
| PB1（旧固件） | 1-2 | 1-2 + 旧 → `MATCH` / `CP_PASS` 10 |
| PB1（旧固件） | 2-3 | 2-3 + 旧 → `CHANGE` / `CP_HIGH_MISMATCH` 2，展示 diff |
| PB1 / PA7 | open | open + 该固件 → `OPEN`，提示断电检查 |
| PA7（新固件） | 1-2 | 1-2 + 新 → `CHANGE` / `CP_HIGH_MISMATCH` 2 |
| PA7（新固件） | 2-3 | 2-3 + 新 → `MATCH` / `CP_PASS` 10 |
| 任意 | `both` / `uncertain` | 不自动同步；警告接线异常，先断电检查 JP1、R3 与接线 |
| 非 PB1/PA7 | 任意 | 不自动切换固件版本；提示不在本版映射范围 |

同步复用对话引擎：`CHANGE` 一样先给 diff、等确认才导出；`MATCH` / `OPEN` 仍不能导出；`OPEN` / `MATCH` 不会提供导出。检测/实测不会自动写工程文件或烧录。

**实测对照**：`运行实测` 完成后，页面把当前推演的 `prediction.result/checks` 与设备 `measured.result/checks` 对比；一致显示「与推演一致（推演 … / … 次）」，不一致时显示「与推演不一致」并提醒先核对固件、供电与接线。`both/uncertain` 或映射未知时不做对照。实测只是 `CP:STATUS` 的结果与采样次数，不是示波器波形。

**失败与离线**

- 本地桥不在运行（静态打开）时，检测/实测意图只返回「离线演示模式 + 如何启动 `chat.cmd`」，不会生成硬件卡或实测值。
- 本地桥在运行但无设备/错设备/端口被占用：显示 `found:false`、候选/跳过/错误摘要与连接建议；不伪造结果。
- **ST-Link 没有串口**：诊断/失败卡会显示发现 `STM32 STLink`、VID:PID（如 `0483:3748`）、`虚拟串口：无`，并说明 ChipPilot 检测走 UART（PA9/PA10）、ST-Link 是 SWD 调试器；给出 USB-TTL 接线与烧录分工。`--diagnose` 同逻辑（见 [HARDWARE.md](HARDWARE.md) 9.1）。
- 本地桥进程退出或 token 异常：页面显示「实物桥异常」，可点重试；重新运行 `chat.cmd` 即可。
- `--simulated` 是测试/演示用模式：主机端把结果标为 `simulated:true`，页面会在硬件卡、顶栏与工作台显示「模拟设备（非实物）」。虚拟串口 URL 会自动显示模拟标记。

![回环实测 CP_HIGH_MISMATCH / 2，与当前推演一致](images/chat-measured.png)

![新固件读取 PA7、真实扫描 2-3：同步为 MATCH 后实测 CP_PASS / 10](images/chat-new-match.png)

![移除设备后如实显示未检测到实物](images/chat-notfound.png)

> 以上三张图均为模拟设备（`--simulated`）的 live 页面。请同时注意卡片上的「模拟设备（非实物）」标记。

### 3.6 可选 AI 解释（默认关闭）

页面本身仍是确定性规则对话；AI 是**显式启用**后的补充层，不是新的决策者。完整配置、隐私与排查见 [AI.md](AI.md)。

- **启用（页面）**：未配置时点标题右侧 `AI 解释 · 未配置`（或 `?` → 可选 AI 解释 → **填写 / 更换 API Key…**）→ 选服务商、粘贴 Key → 保存并启用。`compatible` 还需接口地址；模型/地址可留空用默认。Key 只保存在本机 `live.py` 进程内存，不写盘、不回显；刷新仍在，重启 `chat.cmd` 后需重填。页面里也能清除配置、更换服务商/模型；同服务商/同接口地址时，改模型可留空 Key 沿用内存中的 Key。
- **启用（启动参数 / 环境变量，适合持久配置）**：`chat.cmd --ai-provider deepseek`（先设 `DEEPSEEK_API_KEY`）、`--ai-provider openai`（`OPENAI_API_KEY`）、`--ai-provider ollama`（本机 Ollama，默认 `qwen2.5:7b`），或 `--ai-provider compatible --ai-base-url … --ai-model …`；也可用 `CHIPPILOT_AI_*` 环境变量。
- **状态与开关**：配置后，对话区标题右侧显示 `AI 解释 · <model>` 胶囊（点击开关）；未配置显示 `AI 解释 · 未配置`，点击打开 AI 设置对话框（填 Key）。手机端标题区隐藏，用右上角 `?` → 填写 / 更换 API Key… 进入设置或开关。欢迎语在 AI 可用时多一个 `问 AI 当前情况` chip。
- **设置对话框**：服务商（DeepSeek / OpenAI / Ollama / 兼容）、密码框 API Key、模型、接口地址；内联错误提示；`保存并启用` / `清除配置` / `取消`。静态离线页点它会显示需要 `chat.cmd` 的提示，不接收 Key。手机端从 `?` → 填写 / 更换 API Key… 进入。
- **路由**：
  - 规则能识别的动作/问答（JP1/固件声明、确认导出、为什么读不到、四步演示、检测/实测等）**永远走确定性规则/硬件**，不调用 AI；
  - AI 开启时，规则未识别的自由问题自动交给 AI；原规则兜底文案被 AI 卡替代；
  - `问 AI：…`、`让 AI …` 或 `AI：…` 开头会强制走 AI，绕过规则/硬件意图（因此也不会改状态或触发检测）；
  - AI 关闭时，自由问题回到规则兜底；`问 AI：…` 给开启/配置提示。
- **AI 卡**：独立 `.card-ai`，标 `AI 软硬件助手 / OPTIONAL AI`、模型徽章、提供方/模型与「不是规则引擎结论或实测」说明；正文经转义渲染。流式时有 `[data-ai-body]`、`[data-ai-status]`、`[data-ai-stop]` 与可选 `[data-ai-thinking]` 面板；`pending`/`exported`/实验台/`实时桥` 状态不会被 AI 修改。
- **上下文**：用户问题、最近最多 6 条可见对话（每条 ≤1200 字符）、当前实验摘要（JP1、固件、状态、推演/实测摘要、硬件 `simulated` 标记等）。**不发送 UID、API Key、工程文件**。
- **失败**：鉴权/404/429/网络/超时/上游格式异常都显示可读错误；自动接管的自由问题还会附上原规则兜底；不会出现假的 AI 卡。

![AI 解释已开启（Mock 模型）](images/chat-ai-enabled.png)

![自由问题由 AI 软硬件助手解释；规则状态不变](images/chat-ai-answer.png)

![AI 上下文带实测与模拟标记，但不含 UID](images/chat-ai-context.png)

![AI 解释设置对话框（空表单，Mock 测试）](images/chat-ai-settings.png)

> 以上 AI 截图都是 **Mock OpenAI 兼容服务（`mock-ai` / `mock-ai-2026`）** + **模拟串口设备（`--simulated`）** 的结果，不是真实模型或真实硬件；界面已分别标注。真实 DeepSeek API 的验证截图见 [AI.md](AI.md)（设备仍为模拟）。

### 3.7 多 MCU 速查与通用软硬件知识（v0.3 扩展）

AI 角色从「只解释当前 R1 实验」扩宽为**软硬件助手**：可以正常回答通用嵌入式软件/硬件知识（C/C++、中断/DMA、时钟、GPIO 电平、UART/I²C/SPI、ADC/PWM、RTOS、调试、电源/PCB、受潮/焊接排查、选型等），也可以讨论更多 MCU。规则引擎、实验台和导出仍只针对 STM32F103C8T6 + R1；其它 MCU 的答案是通用知识/方案建议，不是本页规则结论或实测，详见 [MCU.md](MCU.md)。

- **MCU 速查入口**：对话区标题旁 `MCU · 通用` 胶囊 →「多 MCU 软硬件协同速查」；手机端 `?` → 多 MCU 速查与知识问答 → 打开 MCU 速查…。
- **13 类家族**：STM32F103C8T6（当前 R1）、STM32F4、STM32G4、STM32H7、ESP32、ESP32-C3、RP2040、ATmega328P、STC89C52、nRF52840、GD32F303、CH32V203、PIC16F877A。卡片含内核、电压/时钟、下载调试、工具链、特点与常见坑。
- **讨论背景**：点 **设为 AI 背景**（或 **问 AI 关于所选 MCU**）→ `mcuFocus` 进入 AI 上下文；胶囊显示 `MCU · ESP32` 等；**通用背景** 清除；背景仅存在当前页面，刷新回通用。不设置背景也可以直接问任何 MCU / 通用问题。
- **提示词**：系统提示要求区分当前页面事实与一般知识；AI 需提醒核对数据手册/参考手册/原理图/SDK，不编造数据手册数值；仍不执行操作、不改实验状态、不检测/导出/烧录。



> 真实 DeepSeek 页面链路截图（live 不传 AI 参数 → 页面填 Key → 选 ESP32 / 清背景）；设备仍为 `--simulated` 模拟设备。验证记录见 [AI.md](AI.md) 5.2；Mock CDP 使用同一 UI，另行验证。

### 3.8 实时流式、停止生成与思考过程（v0.3 扩展）

- 所有 AI 提问走同源 `POST /api/ai/chat/stream`（需 token）；`live.py` 向 OpenAI 兼容端点发 `stream: true`，以 SSE 转发 `start / reasoning / delta / done / error` 事件；原 `/api/ai/chat` 保留为 JSON 兼容接口。上游若忽略 streaming 返回整段 JSON，会自动回退为单个 delta + done。
- 发送后先显示「AI 正在思考…」；首个 token 到达时生成 AI 卡片，文字边生成边渲染（`[data-ai-body]`）。状态栏 `[data-ai-status]` 实时显示 `正在思考… N 字` / `正在生成回答… N 字`，胶囊显示 `AI 解释 · 思考中…`。
- **停止生成**：卡片内「停止生成」按钮或 `Esc` → 中止 fetch；`live.py` 断开上游；已生成内容保留并标「已停止生成」，不完整内容仍留在当前对话；之后可继续追问。未收到内容时提示「已停止生成，尚未收到 AI 回答。」。
- **思考过程**：服务返回 `delta.reasoning_content` / `delta.reasoning` 时，卡片顶部出现 `<details class="ai-thinking">` 可折叠面板（流中展开并实时增长，完成后折叠）。例如模型填 `deepseek-reasoner`。普通 `deepseek-chat` 通常没有思考内容；思考文本只作参考，不是规则结论。
- **错误/中断**：首个 token 前失败 → 原有「AI 解释没有成功」+ 规则兜底，不生成 AI 卡；已输出部分后中断 → 保留部分内容并在状态栏标「生成中断：…」，有规则兜底时追加规则回复。停止/错误后都会释放输入框和 AI 胶囊。
- 超时：上游由 `--ai-timeout`（默认 45 s）约束；页面整次请求 180 s 安全上限。停止按钮在触摸端同样可用（标题旁 AI 胶囊在流式时禁用，避免并发）。


![Mock SSE：推理内容实时进入思考过程面板](images/chat-ai-reasoning.png)

> 前者是真实 DeepSeek 流式页面（设备为模拟）；后者是 Mock SSE 返回 `reasoning_content` 的界面（不是真实模型）。**停止生成/思考面板**的交互由 `stream_cdp_v04.mjs` 验证；真实 `deepseek-reasoner` 的 `reasoning_content` 另做直连验证。

### 3.9 工程对账：CubeMX 软件 ↔ 嘉立创EDA 硬件（v0.4 主线，只读）

- 首页主线：标题 `改完板子，固件还对吗？` + **导入工程，开始对账** / **看 R1 改脚演示** 两个 CTA；标题旁 **`工程对账`**（手机端 `?` → 工程对账）打开同一个对话框。R1 实验台保留为“验证案例”。
- **步骤 1 软件工程**：选文件/目录/ZIP/拖入或粘贴路径；`.ioc` + `Core/Inc/main.h` / `main.c` / `gpio.c` + 可选 Keil `.uvprojx`。检查 SWD/引脚/信号/标签、`main.h` 宏、`gpio.c` 的 `HAL_GPIO_Init` 方向/上下拉/缺失、`main.c` 初始化/主循环、Keil 芯片/源文件。
- **步骤 2 硬件工程（可选）**：嘉立创EDA `.eprj2/.eprj3` 路径（本机 LCEDA CLI，只读，运行 DRC/BOM/网表）或导入 `.net` 网表；芯片脚号经本机 CubeMX 引脚库（`db/mcu`）映射到端口名，与 `.ioc` 对账。
- **内嵌嘉立创EDA CLI 状态条**：对话框顶部 `POST /api/lceda/status` → 显示 `嘉立创EDA CLI 已内嵌 · JLCEDA Pro 4.1.128.eafc08c8 · 桥接已连接`（或未找到/未连接原因）；可点刷新。驱动自动定位客户端，桌面客户端本体不入包；详见 [LCEDA_CLI.md](LCEDA_CLI.md)。
- **报告**：`kind=reconcile`；顶部 chips（硬件主控 / 网表数 / 匹配 / 未配置 / 未连接）、**引脚对账表**（引脚、网络、`.ioc` 配置、固件对应、状态）、问题列表、统计、限制；`extra.pinTable` 与 `extra.cross` 供 UI/调试。AI 摘要 `kind=reconcile` 含硬件主控和匹配/未配置/未连接统计（最多 12 条问题），不含完整源码/网表。
- **只读**：`live.py` 不写工程、不保存、不导出到工程、不烧录；导入文件到本机临时目录解析后清理；不上传外网。`.epro2` 直接解析不运行 DRC；`.eprj2/.eprj3` 才调用 LCEDA CLI。`/api/project/reconcile` 与 `/api/project/review*` 均需 token。**本机尚无真实 CubeMX `.ioc`**；用你提供的工程文件读取。完整算法/边界见 [RECONCILE.md](RECONCILE.md)。

![工程对账报告：软件 + 硬件网表、对账 chips、引脚表与 PA7/FAN 问题](images/chat-project-review.png)

---

## 4. 状态与安全边界

对话状态是一个很小的显式状态机（`chippilot/chat_core.js`）：

```
jp1: null | "1-2" | "2-3" | "open"
firmware: "old" | "new"
pending: 当前已展示差异、等待确认的 key（仅 CHANGE 状态）
exported: 已生成导出建议的 key 列表
lastExport: 最近一次导出位置（用于「已按导出的头文件重新编译」）
```

v0.3 另有一个独立的 **硬件状态**：`hardware.live`（是否存在本地桥）、`state = offline | ready | busy | found | notfound | error`、`lastResult`（设备、扫描、实测、`simulated`）与 `lastAction`。只有设备回复（或测试标记的模拟设备）才会令 `state=found`；检测/实测失败不会改动实验台的 JP1/固件声明。重置实验清空对话和声明，但保留当前硬件连接状态；刷新页面后需重新检测。

可选 AI 同样独立：`ai.available`（本机桥是否配置了提供方）、`ai.enabled`（页面开关，配置后默认开）、`ai.busy`。它不写入上面的实验状态，也不参与 `pending`/`exported` 判断。

六种声明组合的推演结果（全部来自 v0.1 `analyze`）：

| JP1 | 固件读取 | 状态 | 推演 |
|---|---|---|---|
| 1-2 → PB1 | PB1（旧） | MATCH | `CP_PASS` · 10 次 |
| 1-2 → PB1 | PA7（新） | CHANGE | `CP_HIGH_MISMATCH` · 第 2 次 |
| 2-3 → PA7 | PB1（旧） | CHANGE | `CP_HIGH_MISMATCH` · 第 2 次 |
| 2-3 → PA7 | PA7（新） | MATCH | `CP_PASS` · 10 次 |
| open | PB1 或 PA7 | OPEN | `CP_HIGH_MISMATCH` · 第 2 次 |

规则里刻意保留了六条底线：

1. **不猜 JP1**：未声明时只问位置，不给推演。
2. **不盲目导出**：导出前展示 diff；取消后再确认会再次审查；`OPEN`/`MATCH` 不导出。
3. **不越界改硬件**：`PA6`、`PB8`、`0Ω`、`G030`、重映射等直接拒绝并解释；
   保留脚与 I²C 约束写在对话和「引脚速查」里。
4. **不冒充实测**：离线推演卡明确标「离线模型 / 未实测」；只有收到串口协议回复才显示硬件卡与 `CP:STATUS` 实测值，模拟设备另标「模拟设备（非实物）」。检测不到设备就不显示成功/实测，**不会编造**。不自动烧录、不改 EDA 工程、不接实时 EDA 会话。
5. **不越权控制硬件**：`CP:INFO` / `CP:SCAN` / `CP:STATUS` 只读；`CP:SCAN` 与 `CP:START` 按回环电路驱动 PB0、读取 PB1/PA7；不会写 Flash、改固件或改板卡配置。检测成功后仍需你确认才会生成导出。
6. **AI 只解释/问答，不决策**：默认不调用模型；启用后也只接管规则未覆盖的自由问题、通用软硬件知识或 `问 AI：…`，规则动作与硬件流程优先。AI 没有工具/文件/硬件权限，不能改状态、确认导出或烧录；Key 只在服务进程，输出经转义。其它 MCU 的讨论属于通用知识，不改变 R1 规则结果。

> 说明：这是规则驱动的对话原型。**默认不调用任何模型**；v0.1 CLI 的可选
> `--local-model` 解释能力仍保留在命令行，不影响对话页结果。只有显式启用 v0.3 的可选 AI 后，
> 页面才经同源 `/api/ai/chat/stream`（或 JSON 兼容 `/api/ai/chat`）访问你配置的 AI 服务；硬件数据仍只走 `/api/hardware/*` 本机桥。

---

## 5. 页面与实现

| 文件 | 作用 |
|---|---|
| `chippilot/chat.py` | 从 v0.1 引擎生成 `chat-data.json` 并内联为单文件 `index.html` |
| `chippilot/chat_core.js` | 纯对话状态机：意图解析、状态迁移、安全约束；Node 可直接测试 |
| `chippilot/chat_ui.js` | DOM、卡片渲染、实验台、下载、对话框、演示标签页 |
| `chippilot/chat.css` | 完整视觉与响应式样式（无外部字体/图片/库） |
| `chippilot/chat_template.html` | 页面骨架、内联 CSP、无脚本时的提示 |
| `chippilot/hardware.py` | 串口枚举（默认跳过蓝牙）、`CP:*` 协议主机、扫描/实测与 CLI |
| `chippilot/live.py` | 只监听 `127.0.0.1` 的本地 HTTP 桥、token 注入与 `/api/hardware/*` |
| `chippilot/ai.py` | 可选 OpenAI 兼容 AI 配置、提示词、上下文/历史限制、调用与 Key 脱敏 |
| `docs/AI.md` | 可选 AI 的启用方式、隐私、安全边界、排查与未验证声明 |
| `chippilot/mcu_data.py`、`docs/MCU.md` | 13 类 MCU 速查数据 + 多 MCU 知识/边界说明（内联进 `chat-data.json`） |
| `chippilot/project_review.py`、`chippilot/reconcile.py`、`docs/RECONCILE.md` | 只读工程审阅/工程对账：`.ioc`+源码/Keil 解析、页面导入/ZIP、`.epro2` 直接解析、`.eprj2/.eprj3` 经本机 CLI 跑 DRC/BOM/网表；Protel 网表 + CubeMX 引脚库映射与引脚级对账；`/api/project/review*` 与 `/api/project/reconcile` |
| `chippilot/lceda.py`、`lceda.cmd`、`docs/LCEDA_CLI.md` | **内嵌嘉立创EDA CLI 驱动**：自动定位客户端、版本/桥接/会话、headless 打开+只读导出/DRC+关会话；`/api/lceda/status`；CLI 子命令 |
| `chippilot/_vendor/serial/` | 内置 pyserial 3.5（BSD），无需 pip 安装 |
| `firmware/src/cp_link.c`、`include/cp_link.h` | F103 的 USART1 行协议、真实 JP1 扫描与 `CP:START`；上电自检保留 |
| `docs/HARDWARE.md` | 实物接线、协议、构建/烧录、排查与未验证声明 |
| `examples/chat/index.html` | 可直接打开的离线成品（单文件，所有 JS/CSS/数据内联） |
| `examples/chat/chat-data.json` | 同一份数据的可读 JSON（测试与二次开发生成源） |

数据流：

```
R1 网表 + U1 引脚表 + config/board.json + cp_map.h
        │  read_board / Firmware / analyze / report  （v0.1 规则引擎）
        ▼
   chat.py: build_data() → chat-data.json → build_html() 内联进 index.html
        ▼
   chat_core.js: 解析用户声明/意图 → 状态机 → 回复卡片
        ▼
   chat_ui.js: 渲染对话框 + 实验台 + 下载
```

可选 AI 分支（默认关闭）：

```
自由问题 / “问 AI：…” → chat_ui.js 收集当前实验摘要 + 最近 6 条对话
                         → live.py POST /api/ai/chat（token）
                         → ai.py POST <base-url>/chat/completions
                         → AI 卡（仅解释；不改状态、不触发检测/导出）
```

- 带实物桥时在页面加载前注入 `window.__CHIP_LIVE__`（含一次性 token）；`hardwareIntent()` 在 `sendText()` 调规则引擎之前拦截检测/实测意图，通过 `fetch('/api/hardware/detect|measure')` 访问同源本地桥。返回后 `syncHardwareToEngine()` 把真实 `IN`/`ROUTE` 转成一条合成声明送进 `engine.submit()`；`buildHardwareMessage()` 组合硬件卡、推演/diff 与对照。
- `firmware/src/cp_link.c` 的串口协议与主机 `hardware.py` 的检测/实测流程见 [HARDWARE.md](HARDWARE.md)；两者都只读或驱动回环，不烧录。

```
F103 cp_link.c  ──USART1/115200──  USB-TTL  ──  pyserial/hardware.py
                                                        │
                                            live.py (127.0.0.1 + token)
                                                        │ /api/hardware/*
                                       chat_ui.js 硬件卡 + 实验台同步 + 对照
```

- 页面 CSP 为 `default-src 'none'; connect-src 'self'`：离线静态页不发起任何请求；只有通过本地 live 桥打开时才允许同源 `/api/hardware/*`、`/api/ai/chat*`、`/api/project/*` 与 `/api/lceda/*`。所有资源（样式、脚本、SVG、数据）内联，`file://` 即可离线运行。
- `/api/hardware/*`、`/api/ai/chat`、`/api/ai/chat/stream`、`/api/ai/config`、`/api/ai/clear`、`/api/project/review`、`/api/project/review-import`、`/api/project/reconcile`、`/api/lceda/status` 都必须带 `X-ChipPilot-Token`；token 由本地桥在返回首页时注入，跨站页面拿不到，缺少/错误 token 返回 403。页面填写的 API Key 只在本机 `live.py` 进程内存，不写盘、不注入页面/health/bootstrap；页面输入框保存或关闭后清空。
- 数据内联时把 `</` 转成 `<\/`，避免 JSON 提前关闭 `<script>`；用户输入以 `textContent`
  写入，动态数据在模板中统一 `esc()`。
- 下载使用浏览器 Blob + `<a download>`；不会获得任何写文件权限。
- 浏览器通过 CDP 验证过：流程、下载、控制台无错误、桌面与移动端无横向溢出。

### 重建

```powershell
python -B -m chippilot.chat            # 写 examples/chat/index.html 与 chat-data.json
python -B -m chippilot.chat --check    # 只检查是否最新
node --test tests/chat_core.test.js    # Node 18+，26 项对话核心测试
```

修改 `chippilot/chat_core.js` / `chat_ui.js` / `chat.css` / `chat_template.html` 后必须重建；
`tests/test_chat.py` 会检查提交的 HTML/JSON 是否与源代码一致。

---

## 6. 已知限制

- 对话页使用包内固定的 **R1 / 默认 profile / 两个固件变体**；不提供上传任意网表、任意 profile
  或任意 `cp_map.h` 的界面。需要换成自己的导出文件时，请用 v0.1 的 CLI `--netlist` / `--pinmap`
  / `--profile` / `--firmware`（见 README「换成自己的导出文件」）。
- 聊天页不修改 `config/board.json`；I²C 卡片按 2026-12-21 的默认假设展示（JP2、JP3 均 1-2）。
  部分支持（例如 JP2 断开）仍需 CLI `--profile` 重算；页面会明确标注「未探测、按默认假设」。
- 没有账号、云端同步或跨刷新持久化；对话记录与实验状态刷新后重置。页面内填写的 AI 配置保存在本机 `live.py` 进程内存，刷新仍生效（重启 `chat.cmd` 后需重填）；MCU 讨论背景刷新后回到通用。
- 规则对话是确定性的，不是开放域聊天；偏离支持范围的输入会被引导回支持的问法。启用可选 AI 后，这类自由问题、通用软硬件知识及其它 MCU 问题可交给 AI 补充解释/回答，但 AI 仍不能执行操作、改状态或代替实测；已用真实 DeepSeek 做过 R1 上下文、页面输入 Key、通用硬件、嵌入式 C 与 ESP32 对比验证，其它服务未验证。
- **多 MCU 是知识与速查扩展**：AI 可讨论其它 MCU 与通用软硬件知识并带 `mcuFocus` 背景；但确定性实验台/导出仍只支持 R1 F103，没有为其它 MCU 建立/验证 pinmap、netlist 或工程。13 类速查为家族级典型摘要，具体参数以数据手册为准；已用真实 DeepSeek 做过通用硬件、嵌入式 C 与 ESP32 对比的直连验证（详见 [AI.md](AI.md)）。
- **实时流式边界**：只对会返回 SSE 的上游有逐字效果；忽略 streaming 的兼容端点会回退为整段显示。真实流式只做过一次短问答验证；停止/中途断流/推理面板用 Mock SSE 验证，真实推理内容仅直连验证过 `reasoning_content`。流式仍不执行任何操作，状态机独立。
- **工程对账边界**：`.ioc` 检查是静态规则 + `main.h` 对照，未实现完整时钟树/外设/NVIC/DMA 解析；`.epro2` 直接解析不运行编辑器 DRC；`.eprj2/.eprj3` 的 DRC 来自本机 LCEDA CLI，仍需人工核对。引脚级对账依赖 EDA 主控符号脚号 = 封装脚号 + 本机 CubeMX 引脚库；不验证 AF 复用/电气参数/外围器件；无 STM32/网表/引脚库时明确提示而不是猜。不自动修改工程、不自动生成/修复 HAL 工程、不自动烧录。AI 只基于摘要讨论，不接触完整工程文件。
- 没有实现语音、流式输出或多轮上下文指代（例如「那换成另一个呢」）；所有操作以明确的
  JP1/固件声明为入口。
- **真实硬件已验证**：F103C8T6 + 4 针 OLED + ST-Link/V2 + CH340 USB-TTL 的 `bench_oled` 自检已实机烧录并读回；正式 v0.3 实机烧录后 CH340 COM3 检测/实测通过（`ChipPilot-F103-R1 / FW 0.3 / IN=PB1`、`SCAN 1-2`、`CP_PASS 10`），页面检测/实测与推演一致（`MATCH / CP_PASS`，无模拟标记）；R1 PCB/JP1 实物、PA7/2-3、AHT20 未测；v0.3 串口协议不返回 I²C 结果；未接入 EDA 实时接口。详见 [USB_TTL_TEST.md](USB_TTL_TEST.md)。
- **AI 验证边界**：已用真实 DeepSeek API 验证启动参数/环境变量路径、页面输入 Key 路径、R1 上下文、通用硬件、嵌入式 C 与多 MCU 对比（请求 `deepseek-chat`，响应 `model=deepseek-flash`）；Ollama、OpenAI 及其它兼容端点只用 Mock 接口测试过。启用 AI 后会把问题、最近对话、实验摘要与可选 `mcuFocus` 发给所配置的服务；不发送 UID、Key 或工程文件。AI 可能出错，不能替代规则结论或实测；其它 MCU 的知识答复也未经板级验证。
- v0.3 的自动同步依赖设备 `CP:INFO` 的 `IN` 与 `CP:SCAN` 计数；`both/uncertain` 或非 PB1/PA7 的映射不会自动同步。同步结果仍只是回环模型/采样结论，不是示波器实测。
- 尚未在 Firefox/Safari 上做完整回归；已在 Windows Edge（Chromium）1440×900 与 390×844
  视口验证。

移动端 390×844（v0.3 live 页面，检测到模拟设备后的单列布局；卡片带「模拟设备（非实物）」标记）：

![移动端对话与实验台](images/chat-mobile.png)

![移动端工作台：实物检测状态、扫描摘要与实测入口](images/chat-mobile-workbench.png)
