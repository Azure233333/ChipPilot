# v0.5 的设计入口

用 [绘图与布线](DESIGN.md) 或根目录的 design.cmd 生成独立副本。设计模块使用本机 CLI 在副本内写入图元并回读校验。下方 lceda.cmd 和工程对账仍提供只读查询。

---

# 内嵌嘉立创EDA专业版 CLI 驱动

> **“内嵌”的是驱动，不是 1 GB 的桌面客户端本体。** 嘉立创EDA专业版的 CLI 内置于桌面客户端（4.1.70+，官方说明：需要桌面版；浏览器/在线版不支持会话与桥接），由 `lceda-pro.exe`（国际版 `easyeda-pro.exe`）同时承担 GUI 与 CLI。它体积约 1 GB、受桌面软件许可约束，不能当作普通库复制进 ChipPilot。
>
> ChipPilot v0.4 现在把**完整驱动** `chippilot/lceda.py`、根目录 `lceda.cmd`、状态接口与页面状态条都放进项目；自动定位并只读调用本机客户端。**本机 4.1.128 实测**：`JLCEDA Pro 4.1.128.eafc08c8`、桥接已连接、会话列表可读。

![标题旁「嘉立创CLI」弹窗：内嵌状态、命令、页面用法；不需要 ST-Link/串口](images/chat-lceda-cli.png)

> **找不到入口？** 标题旁有 **`嘉立创CLI`** 胶囊（手机端：`?` → 工程对账 → 嘉立创CLI 怎么用…）。弹窗里直接给出 `lceda.cmd status/report` 和页面两步入法。**「检测实物 / 连接诊断」是 R1 串口/ST-Link 的事，和嘉立创CLI 无关。**

## 1. 在哪儿

| 位置 | 作用 |
|---|---|
| `chippilot/lceda.py` | 内嵌驱动：查找客户端、`--help` 版本解析、`doctor`/会话、headless 打开工程、执行只读 JS、保证关闭会话、清理临时文件；还带 CLI 子命令 |
| `lceda.cmd` | 根目录一键入口（等价于 `python -B -m chippilot.lceda`） |
| `chippilot/project_review.py` | 工程审阅/对账中的 `.eprj2/.eprj3` 读取改用 `lceda.extract_project()`；不再自己拼 subprocess/JS |
| `chippilot/live.py` | `POST /api/lceda/status`（token、只读）→ 客户端版本/桥接/会话/文档目录 |
| `chat_ui.js` / `chat_template.html` | 工程对账对话框顶部 **嘉立创EDA CLI 已内嵌 · …** 状态条 + 刷新；读取 `.eprj2/.eprj3` 时自动经该驱动 |
| `tests/test_lceda.py` | 驱动单测：版本解析、查找、状态、会话清理、`--json`、live 端点 |
| `docs/HARDWARE.md`、`docs/RECONCILE.md`、本文件 | 使用说明与边界 |

## 2. 自动定位（不要求用户先配 PATH）

`find_cli()` 按顺序找：

1. `--exe <path>`；
2. 环境变量 `CHIPPILOT_LCEDA_EXE`；
3. `PATH` 里的 `lceda-pro` / `easyeda-pro`；
4. 常见安装位置：`D:\lceda-pro\lceda-pro.exe`、`C:\Program Files\lceda-pro\lceda-pro.exe`、`C:\Program Files (x86)\lceda-pro\lceda-pro.exe`、EasyEDA Pro 国际版，以及 `%LOCALAPPDATA%\Programs\{lceda-pro,easyeda-pro}`。

找不到时返回可读建议：安装桌面客户端 4.1.70+，或用 `CHIPPILOT_LCEDA_EXE` / `--exe` 指定；`.epro2` 页仍可独立解析。**不会自动下载/安装 LCEDA 客户端。**

## 3. 命令

```powershell
# 在项目根目录
.\lceda.cmd status
.\lceda.cmd --json status          # 全局 --json 放在子命令前
.\lceda.cmd sessions
.\lceda.cmd close <session-id> --keep-window
.\lceda.cmd extract D:\项目\Board.eprj3
.\lceda.cmd report D:\项目\Board.eprj3
.\lceda.cmd --json report D:\项目\Board.eprj3

# 等价的 Python 入口
python -B -m chippilot.lceda status
python -B -m chippilot.lceda status --help
```

| 子命令 | 做什么 |
|---|---|
| `status`（默认）/ `doctor` | 只读：客户端 product/version、路径、桥接是否连接、会话列表、内置文档目录；不打开工程、不写文件 |
| `sessions` | 调 `session list`，只读列出编辑器会话 |
| `close <id>` | 关闭指定会话（默认 `--destroy`；`--keep-window` 不销毁窗口）；只对确实由你指定的会话使用 |
| `extract <path>` | headless 打开工程（不保存），导出 BOM、原理图/PCB Protel 网表、原理图/PCB DRC，打印摘要或完整 JSON |
| `report <path>` | 对单个 `.eprj2/.eprj3`（或 `.epro2`）生成 ChipPilot 审阅报告；与页面/`project_review` 同一逻辑 |

`status` 输出示例（本机真实）：

```
嘉立创EDA CLI：已嵌入驱动 chippilot.lceda
  客户端: JLCEDA Pro 4.1.128.eafc08c8
  路径: D:\lceda-pro\lceda-pro.EXE
  桥接: 已连接
  会话: 0
  内置文档目录: D:\lceda-pro\docs
```

## 4. 驱动内部流程

`lceda.extract_project(path)`（`project_review`/`reconcile` 共用）：

1. `find_cli()` 定位客户端；解析工程绝对路径（**不复制工程**；此前复制到 `%TEMP%` 时客户端未加载，故 open-in-place 是当前可靠方式）；
2. `lceda-pro open --path <project> --headless true` → 拿到 `sessionId`；
3. 将 `EXTRACT_JS` 写入临时文件，`lceda-pro invoke --session <id> --code-file … --timeout 120000`；
   - JS 内 `dmt_Project.waitForReady` → `getCurrentProjectInfo` → 打开原理图页/PCB → `sch_ManufactureData.getBomFile('csv')` / `getNetlistFile('Protel2')` → `sch_Drc.check` / `pcb_Drc.check` → `pcb_ManufactureData.getNetlistFile('pnet','Protel2')`；
   - `open` 返回时工程可能尚未就绪：对“未就绪/未加载”最多重试 12 次（每次 2 s），其余错误立即失败；
4. **无论成功失败** `finally` 调 `session close --destroy`，删除临时脚本目录；**从不调用保存**；
5. 返回的 `value` 交给 `project_review._lceda_report_from_value()` 生成统一报告；`reconcile.py` 再解析其中的 Protel 网表做引脚级对账。

本机实测：真实官方示例 `quickstart.eprj2`（波形变换电路，33 器件/16 网络）能读取 BOM/网表与 DRC；与本机 `STM32F103C(8-B)Tx` 引脚库做对账时因示例无 STM32 正确给出 `cross-no-mcu`。

## 5. 页面集成

- 点标题旁 **工程对账** → 对话框顶部显示 **嘉立创EDA CLI 已内嵌 · JLCEDA Pro 4.1.128.eafc08c8 · 桥接已连接**（找不到/未连接时显示原因；可点刷新）。
- 步骤 2 填入 `.eprj2/.eprj3` 路径 → 「开始引脚级对账」→ 后端经 `lceda.extract_project` 只读获取 BOM/网表/DRC；没有任何额外 CLI 手动步骤。
- `.epro2` 仍走直接解析（无需客户端）；`.net` 网表可直接导入；`.eprj` 旧 V2 若 CLI 不支持会返回提示，请另存副本。
- 状态只读，不会打开新会话；只有真正执行对账时才临时创建一个 headless 会话，结束后关闭。

## 6. 只读、安全与边界

- 驱动只发送查询/导出/DRC 相关命令，**不发送任何保存、写入、修改设计、烧录命令**；不调用 GUI 会话。
- 不复制桌面客户端进项目，也不修改其安装；`.eprj3` 是双向同步工程，若你在 GUI 同时编辑，建议先另存 `.eprj2/.eprj3` 副本再对账（本工具不会保存，但客户端自身可能同步磁盘改动，请先备份）。
- **CLI 是桌面客户端内置、会随版本变化**；我们已固定用 `--help`/`doctor` 探测，并用实际 4.1.128 验证。若未来命令/API 变化，先看 `.\lceda.cmd status` 与 `D:\lceda-pro\docs\easyeda-cli.md`（官方说明）。
- 仍需真实工程验证：本机已验证 `.eprj2` 示例；`.eprj3` 与真实 STM32 EDA+`ioc` 双端对账仍待提供工程。
- 桌面客户端本身不随项目分发；只支持 CLI 可用的桌面版。项目内没有复制任何 LCEDA 二进制或专有资源。
