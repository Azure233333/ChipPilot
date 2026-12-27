# 工程对账：改完板子，固件还对吗？

[优化后复验与演示步骤](OPTIMIZATION.md) · [原接线网表](../examples/reconcile/original.net) · [改线网表](../examples/reconcile/rerouted.net)

当前共 140 项 Python 测试，其中 14 项覆盖引脚对账。第 5 节保留原测试基线。

> ChipPilot v0.4 的主线从“聊天/审阅工具”收敛为一个具体问题：**改脚、改板或改配置之后，硬件实际接线、CubeMX `.ioc`、生成代码/Keil 是否还对得上？**
>
> 解析在本机只读完成，可手动下载结果。启用 AI 并要求解读时，报告摘要会发往指定服务。静态检查仍需结合编译、EDA DRC 和实测。

![工程对账：步骤 1 软件工程 + 步骤 2 硬件网表，引脚级对账表与问题证据](images/chat-project-review.png)

![v0.4 首页：一句话说明 + “导入工程，开始对账” + R1 改脚实证入口](images/chat-home.png)

## 1. 它到底做什么

把三类事实放在一起对账：

| 层 | 来源 | 回答的问题 |
|---|---|---|
| **硬件实际接线** | 嘉立创EDA 网表（Protel 2.0，可由 `.eprj2/.eprj3` 经本机 LCEDA CLI 导出，或直接导入 `.net`） | MCU 的哪个封装脚接了哪个网络？ |
| **芯片引脚配置** | CubeMX `.ioc` + 本机 CubeMX MCU 引脚库（`db/mcu/*.xml`） | 这个封装脚对应哪个 GPIO（如 PA7）？`.ioc` 有没有配置它？ |
| **固件实际用法** | `Core/Inc/main.h`、`Core/Src/gpio.c`、`Core/Src/main.c`、Keil `.uvprojx` | 生成代码的宏、GPIO 方向/上下拉、初始化调用、Keil 芯片/源文件与 `.ioc` 是否一致？ |

最后给出：

- **对账结论**：硬件接、但 `.ioc` 没配的引脚；`.ioc` 配了、但硬件网表没接的引脚；软件侧 `main.h`/`gpio.c`/`main.c`/Keil 问题；
- **引脚对账表**：`引脚(封装脚号) / 硬件网络 / .ioc 配置 / 固件对应 / 对账状态`；
- 每条问题的证据与建议；可让 AI 解读（AI 只拿到摘要，不接触完整工程文件）。

它**不是**：完整 EDA 替代品、全自动改代码工具、通用电气验证工具、自动烧录器。

## 2. 使用方式

1. 运行 `chat.cmd` 打开实时页；点标题旁 **`工程对账`**（或首页 **导入工程，开始对账**）。
2. **步骤 1：软件工程**
   - 选择 `.ioc` / 源码 / ZIP、选择工程目录、拖入文件，或粘贴本机路径；
   - 可包含 `Core/Inc/main.h`、`Core/Src/main.c`、`Core/Src/gpio.c`、`MDK-ARM/*.uvprojx`；
   - 先完成软件自洽对账：`.ioc` ↔ `main.h` / `gpio.c` / `main.c` / Keil。
3. **步骤 2：加硬件工程（可选）**
   - 粘贴嘉立创EDA `.eprj2/.eprj3` 路径（调用本机 LCEDA CLI，运行 DRC/BOM/网表，5–30 秒）；或
   - 点「选择 .net 网表…」导入 ProTel 网表（`.net/.txt/.netlist`）；或
   - 也可只读 `.epro2` / `.eprj2/.eprj3` 做工程检查（没有网表时不做引脚级对账）。
4. 有多个候选主控时填写位号，再点「开始引脚级对账」。可只看待核对的引脚，也可导出完整 CSV 或 JSON。
5. 点 **让 AI 解读对账**：AI 收到只读 `projectReview` 摘要（`kind=reconcile` 含硬件主控、匹配/未配置/未连接统计、最多 12 条问题）；AI 不会改工程或重新运行 DRC/编译。

`工程对账` 仍支持原来“只审阅单个工程”的用法；这些是它的子集。

## 3. 引脚级对账怎么算

1. **软件侧**（`project_review.py`）：
   - 解析 `.ioc` 的 `Mcu.PinN`、`.Signal`、`.GPIO_Label`、上下拉；
   - 对照 `main.h` 的 `<Label>_Pin` / `<Label>_GPIO_Port`；
   - 优先解析 `gpio.c`，缺失时读取 `main.c`。支持常见引脚与端口宏，并检查 `GPIO_InitStruct.Pin/Mode/Pull` + `HAL_GPIO_Init(GPIOx, …)` 块；
   - 检查 `main.c` 的 `HAL_Init`/`SystemClock_Config`/`MX_GPIO_Init`/主循环；
   - 解析 Keil `.uvprojx` 的 Device/Target/FilePath，对照 MCU 与源文件存在性；
   - 输出每引脚 `pinTable`（main.h / gpio 状态）。
2. **硬件侧**（`reconcile.py`）：
   - 若来自 `.eprj2/.eprj3`：本机 LCEDA CLI headless 打开，导出原理图 BOM/Protel 网表、PCB 网表、原理图 DRC、PCB DRC；优先用原理图网表。
   - 解析 Protel 2.0：器件块（`[ … * ]`）、网络块（`( name … )`）、`U1-17` 形式的引脚引用；
   - 自动识别含 `STM32...` 的主控器件；
   - 读取 **CubeMX 安装目录的 MCU 引脚库 XML**（`db/mcu/`；如 `STM32F103C(8-B)Tx.xml`、`STM32G030C(6-8)Tx.xml`；可用 `CHIPPILOT_CUBEMX_DB` 指定目录），把封装脚号（Position）映射为端口名（如 `PA7`）。
3. **对账**：
   - 对每个已接网络的主控 I/O 脚：`.ioc` 无配置 → `cross-pin-unconfigured`（警告）；
   - 对每个 `.ioc` 配置的 GPIO/外设脚（跳过 `SYS_*`、`RCC_*`）：网表无连接 → `cross-pin-unconnected`（警告）；
   - 两边都有：标 `matched`；若网络名与 User Label 不同，标记为需人工确认（仅表格提示，不直接判错）；
   - 主控系列（`STM32F103C` 等）与 `.ioc` 不一致 → `cross-mcu-mismatch`（错误）；
   - 网表没有可识别 STM32 → `cross-no-mcu`；无 MCU 引脚库 → `cross-no-pinout`；无网表 → `cross-no-netlist`；符号引脚号映射不上 → `cross-unmapped-pins` / `cross-low-map-rate`。

**边界（重要）**：
- 自动对账假设 EDA 主控符号的**引脚号 = 封装脚号**。自定义符号/逻辑脚号会导致映射失败或不可靠（工具会提示映射率问题）；此时只能人工核对或改用标准 MCU 符号。
- 仅判断“是否配置/是否连接”和软件侧初始化/芯片/源文件一致性；**不验证** AF 复用、时钟树数学、外设参数、电气特性、外围器件选型、PCB 制造规则。
- 软件 `.ioc` 与硬件网表必须来自同一版工程；否则发现的不一致可能来自版本混用。
- `.epro2` 若为 PCB-only（无原理图、无网络）不能做引脚级对账；需要另存 `.eprj2/.eprj3` 或导出 `.net`。
- 只在候选唯一时自动选择。多个候选时可在页面填写位号，或在 API 请求顶层传 `"mcuDesignator": "U1"`。指定的位号不存在时停止匹配。多板卡仍需人工确认。

## 4. 只读、安全与隐私

- `live.py` 只绑定 `127.0.0.1`；`/api/project/review`、`/api/project/review-import`、`/api/project/reconcile`、`/api/lceda/status` 都需页面 token（缺/错 403）。
- 页面导入的文件写到本机临时目录解析并自动清理；不写入工程、不持久保存、不上传外网。`.epro2`/ZIP 也仅以 base64 发到本机桥。
- `.eprj2/.eprj3` 由本机 LCEDA CLI 只读打开（脚本只做查询、导出 BOM/网表与 DRC，不调用保存）；CLI 会话用后即关。仍建议先备份工程，正在编辑时优先用副本。
- AI 仅收到 `projectReview` 摘要（最多 12 条问题、统计与标题），不含完整源码/网表；API Key 只在本机 `live.py` 内存。
- 不自动烧录、不改 `cp_map.h` 原文件、不自动修复代码。

## 5. 优化前的历史验证（2026-12-22）

- **Python 125 / 125 通过**（3.12.14 与 3.10.8）。
  - `tests/test_reconcile.py` 5 项：Protel 2.0 解析（空值 + `*` 结束标记）；合成 F103 工程对账（4 个匹配 / PA7 硬件接但 `.ioc` 未配 / PA2 `.ioc` 配但网表未接；引脚表状态；电源脚不算未映射）；无 STM32 与主控系列不一致；上传文件 + `.net`；`/api/project/reconcile` 端点与 token。
  - `tests/test_review.py` 9 项：`.ioc`/`.main.h`/`gpio.c`/`main.c`/Keil、导入/ZIP/`.epro2`、CLI 结果解析、`/api/project/review*`。
- **Edge CDP（v0.4）**：9 套全部通过（含真实硬件 `real_hw_cdp_v04.mjs`）。`review_cdp_v04.mjs` 在页面导入 5 个软件文件 → 再导入合成 Protel 网表 → 对账报告 **1 错误 / 2 警告 / 1 提示**（`PA7/FAN` 硬件接但 `.ioc` 未配）、主控 `U1 / STM32F103C8T6 / LQFP48`、匹配 4/4、引脚表 7 行；让 AI 解读 → 第二次请求含 `"kind":"reconcile"`、`"hardware_mcu":"STM32F103C8T6"`、`cross-pin-unconfigured`；手机 390×844 无横向溢出。
- **真实 CubeMX 引脚库**：本机 CubeMX 数据库 `STM32F103C(8-B)Tx.xml` 与 `STM32G030C(6-8)Tx.xml` 均成功解析（48 pin）；合成测试用独立最小 XML，未依赖本机数据库。
- **真实 LCEDA CLI 4.1.128 + 官方示例 `.eprj2`**：对账路径跑通（33 器件 / 16 网络；无 STM32 → 正确给出 `cross-no-mcu`，保留 DRC/BOM 结果：1 sch warning + 1 PCB netlist error）。**本机没有真实 CubeMX `.ioc` 工程，也没有“带 STM32 的完整 EDA 工程”用于真实双端对账**；这需要用户提供或制作样例后确认。
- **真实 `.epro2`（NFC 校园卡，PCB-only）**：仍可做结构/DRC 之外检查 → 3 错误/2 警告/1 提示（7 空位号、10 组重复位号/45 元件、0 网络、缺原理图页）；因无网表，正确提示 `cross-no-netlist`，不伪造引脚级结果。
- **未验证**：完整 R1 PCB 与 PA7 物理接线、真实 CubeMX `.ioc` 与真实 EDA 网表的双端对账、`.eprj3` 实机（`.eprj2` 已测）、硬件符号脚号与封装脚号不一致场景、多主控工程。

## 6. 代码与接口

- `chippilot/reconcile.py` — Protel 网表解析、CubeMX 引脚库解析、引脚级对账、报告合并（`parse_protel_netlist`, `find_cubemx_pinout`, `reconcile`, `reconcile_reports`）。
- `chippilot/project_review.py` — `.ioc`/源码/Keil 审阅、`.epro2` 解析；`.eprj2/.eprj3` 经内嵌驱动抽取 DRC/BOM/网表；返回 `extra.pinTable`。
- `chippilot/lceda.py` — **内嵌嘉立创EDA CLI 驱动**：自动定位客户端、版本/桥接/会话、headless 打开与只读导出、强制关会话、`lceda.cmd` 命令；详见 [LCEDA_CLI.md](LCEDA_CLI.md)。
- `chippilot/live.py` — 新端点 `POST /api/project/reconcile`（token、48MB 上限、只读）与 `POST /api/lceda/status`（token、只读）→ 与 `/api/project/review`、`/api/project/review-import` 并存。
- `chat_ui.js` / `chat_template.html` / `chat.css` — 首页主线、两步对账工作台、引脚对账表、AI 摘要；`window.__chipPilot.review()` 保留当前报告。
- CubeMX 库缺失时，STM32F103C8Tx / STM32F103C8T6 可使用 `hardware/lqfp48.json`。其他无映射型号提示 `cross-no-pinout`。LCEDA CLI 仅在 `.eprj2/.eprj3` 路径需要；`.net` 导入与软件对账不依赖 EDA 客户端。
