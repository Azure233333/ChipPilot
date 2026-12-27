# 可选 AI 软硬件助手（v0.3 扩展）

**默认关闭；不配置就不调用任何模型。** 可以直接在聊天页里点 `AI 解释 · 未配置` 填写 API Key 并保存启用（无需重启，Key 只在 `live.py` 内存）；也可以用 `--ai-provider …` / `CHIPPILOT_AI_*` 环境变量启动。启用后，ChipPilot 把**规则没覆盖的自由问题**和**通用软件/硬件知识问题**交给一个 OpenAI 兼容的 Chat Completions 服务，按 **SSE 实时流式**返回给页面，回复以独立的「AI 软硬件助手」卡片显示：文字边生成边出现，可随时停止；推理模型返回的思考内容会显示在可折叠面板中。当前版本除了解释 R1 的 STM32F103 实验，也可以讨论 STM32 其它系列、ESP32、RP2040、AVR/Arduino、8051、nRF52、GD32、CH32、PIC 等多类 MCU，以及时钟、复位、GPIO 电平、通信总线、RTOS、C/C++、编译调试、电源与 PCB 等话题。

> **边界先说清楚**：AI 只做补充解释。它不能改变 JP1/固件声明、不能运行检测或实测、不能确认导出、不能写文件或烧录，也没有工具/函数调用权限。规则结论与实测值仍来自本地规则引擎和串口设备。  
> 本模块已在 **真实 DeepSeek API** 上验证过（2026-12-22）：既验证了启动参数/环境变量路径，也验证了**在页面里直接填写 Key** 的路径；并实测了通用硬件知识、嵌入式 C 知识、带 ESP32 背景的 MCU 对比回答，以及**实时流式输出**（首 token 约 270 ms、约 1.8 s 完成、可见 17 个增长阶段）和 `deepseek-reasoner` 的 `reasoning_content`。请求默认 `deepseek-chat`，响应 `model` 为 `deepseek-flash`，详见第 5 节。AI 也可基于**只读工程审阅摘要**（CubeMX `.ioc` / 嘉立创EDA 工程）一起分析问题，见 2.9 与 [RECONCILE.md](RECONCILE.md)。当前环境没有 Ollama 服务，也没有 OpenAI Key；**Ollama、OpenAI 及其它兼容端点仍只用本地模拟接口测试过**。Mock 截图中的 `mock-ai` / `mock-ai-2026` 是测试用模拟模型，不是真实模型；真实 DeepSeek 截图已单独标注。

## 1. 规则对话与 AI 助手并存

| 输入 / 场景 | 谁回答 |
|---|---|
| JP1 / 固件声明、`确认并导出`、`先不导出`、`为什么读不到？`、`下一步怎么实测？`、`先看四步演示` 等规则能识别的内容 | **本地规则引擎**（始终确定、可复现；AI 不参与） |
| `检测实物`、`运行实测`、`连接方法` 等硬件/指南意图 | **本地硬件桥 / 规则**（AI 不参与、不能调用） |
| 规则没覆盖的自由问题（例如「这个回环测试有什么局限性？」） | **可选 AI 软硬件助手**（仅当 AI 已配置且开关为开） |
| 通用软件/硬件知识、其它 MCU 的选型/工具链/调试/RTOS/C 语言等 | **可选 AI 软硬件助手**；当前 R1 的规则结论仍以 JSON 为准，通用知识请以数据手册/原理图为准 |
| 以 `问 AI：…`、`让 AI …` 或 `AI：…` 开头 | **强制走可选 AI**，不经过规则/硬件意图；不会改变实验状态 |

页面上的开关：

- 对话区标题右侧的 `AI 解释 · <model>` 小胶囊（桌面端）：点击在开/关之间切换。
- 手机端该区域被隐藏；点右上角 `?` 打开使用说明，在「可选 AI 解释」里用 `开启/关闭 AI 解释` 按钮切换，也可以直接使用 `问 AI：…`。
- 未配置时胶囊显示 `AI 解释 · 未配置`，点击会打开说明里的配置段。
- 欢迎语在 AI 可用时会多一个 `问 AI 当前情况` 按钮（实际发送 `问 AI：解释当前实验状态，并给出下一步建议`）。
- 帮助对话框的「可以这样说」也有 `问 AI 当前情况`。

AI 回复卡片：

- 顶部标识 `AI 软硬件助手 / OPTIONAL AI` 与模型徽章；正文由 AI 生成，经 HTML 转义后展示。
- 底部注明「由 <提供方> / <模型> 生成。AI 解释不是规则引擎结论或实测，可能出错；不能修改实验状态、导出或烧录。」
- 不会替换右侧实验台的状态、`pending` / `exported` 标记，也不会生成 diff 或下载卡。

**回退与失败**：

- AI 未配置/被关闭：自由问题仍用规则兜底；显式 `问 AI：…` 会收到配置或开启提示。
- AI 请求失败（鉴权、限流、网络、超时、返回格式异常）：显示「AI 解释没有成功：…」；如果是自动接管自由问题，随后附上原本的规则兜底回复；不会出现伪造的 AI 卡。
- 规则识别到的动作始终先由规则处理，探测/实测期间 AI 不会被调用。

## 2. 启用方式

启动参数与现有 `chat.cmd` / `python -B -m chippilot.live` 共用；`chat.cmd` 会把参数透传。API Key 可以通过**页面设置**输入，也可以启动时用**环境变量**提供；不要写进命令行或项目文件。页面、`/api/health`、bootstrap 与日志都不会回显 Key（页面输入时只在密码框与本机 `/api/ai/config` 请求中短暂出现，保存/关闭后清空）。

### 2.1 在页面里填写 API Key（推荐，无需重启）

1. 双击 `chat.cmd`（不需要预先设置任何 Key，也不用带 `--ai-provider`）。
2. 点对话区标题右侧的 `AI 解释 · 未配置`；或点右上角 `?` → 可选 AI 解释 → **填写 / 更换 API Key…**。静态离线页打开时也能看到这个入口，但会提示需要先启动 `chat.cmd` 的本地桥（静态页不能接收 Key）。
3. 选择服务商，粘贴 API Key；模型和接口地址可以留空（使用默认；`compatible` 需要接口地址），点 **保存并启用**。
4. 胶囊变成 `AI 解释 · <model>`，欢迎区出现 `问 AI 当前情况`；之后自由问题或 `问 AI：…` 即可调用。

![在页面里填写服务商与 API Key（空表单，Mock 测试）](images/chat-ai-settings.png)

- 修改 / 更换：打开 `?` → 可选 AI 解释 → **填写 / 更换 API Key…**；也可以直接改模型后保存（服务商与接口地址未变时，Key 留空会沿用内存中的 Key）。改服务商或改接口地址需要重填 Key。
- 清除：在设置对话框点 **清除配置**；当前进程立即停用 AI，规则对话不受影响。若启动时通过环境变量/参数配置过，清除后重启进程会按启动配置重新启用。
- **Key 只存在内存**：只保存在 `live.py` 当前进程里，不写磁盘、不进入页面注入/health/日志、不回显到页面；API Key 输入框是密码框，保存或关闭对话框后清空。刷新页面后仍在（同一次 `chat.cmd` 运行中）；**关闭 `chat.cmd` 后需重新填写**，或者改用下面的启动参数/环境变量方式。
- 页面里填的 Key 只在用户点击保存时发往 `127.0.0.1` 的 `/api/ai/config`（需页面 token）；不会发给别的主机。保存时只校验配置，不预先发请求测试连通性；第一次提问才会真正调用 AI，错误会显示在对话/卡片中。
- 若页面输入框留空：同服务商且接口地址未变时沿用内存中的 Key；否则读取环境变量；都没有则保存失败并提示缺少 Key（不会悄悄禁用 AI）。

### 2.2 DeepSeek（云端，需要 API Key）

```powershell
$env:DEEPSEEK_API_KEY = "sk-…"          # 只在当前终端生效；不要提交到项目
.\chat.cmd --ai-provider deepseek
# 或者：.\chat.cmd --ai-provider deepseek --ai-model deepseek-reasoner
```

- 默认接口：`https://api.deepseek.com/v1/chat/completions`
- 默认模型：`deepseek-chat`
- 必填环境变量：`DEEPSEEK_API_KEY`（也可用公用的 `CHIPPILOT_AI_API_KEY`）
- 2026-12-22 的真实调用中，请求的模型名是 `deepseek-chat`，但响应 JSON 的 `model` 字段为 `deepseek-flash`；页面胶囊显示请求的模型，AI 卡片显示服务返回的实际 `model`（`AI · deepseek-flash`）。

### 2.3 本机 Ollama（不需要 API Key，数据不出本机）

```powershell
ollama pull qwen2.5:7b
ollama serve                 # 默认监听 127.0.0.1:11434；已运行则跳过
.\chat.cmd --ai-provider ollama
# 模型不是 qwen2.5:7b 时：
.\chat.cmd --ai-provider ollama --ai-model llama3.1:8b
```

- 默认接口：`http://127.0.0.1:11434/v1/chat/completions`
- 默认模型：`qwen2.5:7b`（需要先拉取；可以换成你本机已有的模型）
- Ollama 的 OpenAI 兼容层需支持 `/v1/chat/completions`（默认支持）。

### 2.4 OpenAI（云端，需要 API Key）

```powershell
$env:OPENAI_API_KEY = "sk-…"
.\chat.cmd --ai-provider openai
# 或覆盖模型：.\chat.cmd --ai-provider openai --ai-model gpt-4o-mini
```

- 默认接口：`https://api.openai.com/v1/chat/completions`
- 默认模型：`gpt-4o-mini`

### 2.5 其他 OpenAI 兼容服务（vLLM / LM Studio / 自建网关等）

```powershell
$env:CHIPPILOT_AI_API_KEY = "…"          # 本地无鉴权服务可以不设
.\chat.cmd --ai-provider compatible `
  --ai-base-url "https://your-host/v1" `
  --ai-model "your-model-name"
```

- `--ai-base-url` 是 API 根地址（通常以 `/v1` 结尾）；程序会调用 `<base>/chat/completions`。也可直接传完整的 `.../v1/chat/completions`，程序会归一化。
- `--ai-provider compatible` 必须显式给出 `--ai-model` 与 `--ai-base-url`（或对应环境变量）。
- 该服务需接受 `POST /chat/completions`，请求体含 `model`、`messages`、`stream:false`、`temperature`、`max_tokens`；返回 `choices[0].message.content`（字符串或 text parts 数组）。
- 纯本机地址（如 `http://127.0.0.1:1234/v1`）不会出公网；是否带 Key 由服务决定。

### 2.6 参数与环境变量优先级

| 参数 | 环境变量 | 说明 |
|---|---|---|
| `--ai-provider` | `CHIPPILOT_AI_PROVIDER` | `deepseek` / `openai` / `ollama` / `compatible`；不填且没有其它 AI 设置 → AI 关闭 |
| `--ai-model` | `CHIPPILOT_AI_MODEL` | 覆盖提供方默认模型 |
| `--ai-base-url` | `CHIPPILOT_AI_BASE_URL` | 覆盖接口根地址 |
| `--ai-timeout` | — | 1–180 秒；默认 45 |
| —（仅环境变量） | `DEEPSEEK_API_KEY` / `OPENAI_API_KEY` / `CHIPPILOT_AI_API_KEY` | 对应提供方的 API Key；**不接受命令行传 Key** |
| 页面「AI 解释设置」 | — | 服务商 / 模型 / 接口地址 / API Key；**只保存在当前 `live.py` 进程内存**，不写盘、不回显；优先级高于启动参数/环境变量 |

优先级：当前进程里保存的页面配置 > 启动参数 > `CHIPPILOT_AI_*` 环境变量 > 提供方默认值。只设置 `CHIPPILOT_AI_MODEL` 和/或 `CHIPPILOT_AI_BASE_URL` 时，等价于 `compatible`。  
页面保存配置后，它会覆盖启动时的 CLI/环境变量配置；点「清除配置」后当前进程回到未配置（重启进程会按启动配置重新生效）。  
API Key 解析顺序：页面本次输入 > 同服务商/同接口地址时沿用内存中的 Key > `CHIPPILOT_AI_API_KEY` > 提供方专用变量（如 `DEEPSEEK_API_KEY`）。`deepseek`/`openai` 缺少 Key 时：启动路径会直接报错退出；页面保存路径返回 400 并在对话框提示（不会悄悄退回规则而让用户以为 AI 已开启）。`ollama` 与 `compatible` 不强制 Key。

### 2.7 多 MCU 讨论背景与速查（可选）

- 对话区标题旁有 `MCU · 通用` 胶囊（手机端在 `?` → **多 MCU 速查与知识问答** → 打开 MCU 速查…）。点开是 13 类常见 MCU 家族的速查：STM32F103C8T6（当前 R1）、STM32F4、STM32G4、STM32H7、ESP32、ESP32-C3、RP2040、ATmega328P、STC89C52、nRF52840、GD32F303、CH32V203、PIC16F877A。字段包括内核、电压/时钟、下载调试、工具链、特点与常见坑；详见 [MCU.md](MCU.md)。
- 选一张卡可把它设为**本轮页面的 AI 讨论背景**（胶囊变为如 `MCU · ESP32`）；AI 上下文会多出 `mcuFocus`（该 MCU 的摘要）。点 **问 AI 关于所选 MCU** 会直接带背景提问；也可以继续自己问。点 **通用背景** 清除。背景只存在页面内存，刷新后回到通用。
- **不选背景也可以直接问任何 MCU 或通用软件/硬件问题**；系统提示已扩展为通用助手，并要求区分「当前页面事实」与「一般知识」、提醒核对数据手册。其它 MCU 的回答不等同于本页规则结论或实测；当前实验台/导出仍只针对 R1 F103。

### 2.8 实时流式、停止生成与思考过程

- 页面里所有 AI 提问都走同源 `POST /api/ai/chat/stream`（需页面 token），`live.py` 以 `stream: true` 请求 OpenAI 兼容端点，再通过 **SSE**（`text/event-stream`，`start / reasoning / delta / done / error` 事件）实时转发给浏览器。原来的 `POST /api/ai/chat` 仍保留为一次性 JSON 接口（兼容与测试用）。
- 实时表现：发送后先显示「AI 正在思考…」，收到首个 token 时创建 AI 卡片；状态栏显示 `正在思考… N 字` / `正在生成回答… N 字` 与「停止生成」按钮；胶囊显示 `AI 解释 · 思考中…`；文字逐步渲染，只自动跟随滚动（用户往回看时不会强行拉回）。
- **停止生成**：点卡片里的「停止生成」或按 `Esc` 会中止浏览器 fetch；`live.py` 发现客户端断开后关闭上游响应。已生成内容保留在卡片里并标注「已停止生成」，之后可以继续追问；未收到任何内容时只显示「已停止生成，尚未收到 AI 回答。」。停止后不会再收到 token。
- **思考过程**：若服务在 `delta.reasoning_content`（或 `delta.reasoning`）返回内容（例如把模型设为 `deepseek-reasoner`），卡片顶部会出现「思考过程（模型推理 · 实时）」可折叠面板，流式增长；回答完成后自动折叠，仍可点开查看。模型不返回思考内容时该面板不显示。思考内容同样是模型生成的不可信文本，仅供参考，可能不完整或与最终答案不一致；不是规则结论。
- **兼容回退**：若兼容端点忽略 `stream: true` 而返回普通 JSON，`live.py` 会转成单个 `delta` + `done`，页面仍正常显示整段回复。若上游在开始前出错（401/429/5xx/超时/无法连接），SSE 会收到 `error` 事件，页面走原来的「AI 解释没有成功」+规则兜底；若已输出部分内容后中断，则保留部分内容并标注「生成中断」。
- **超时**：上游读超时沿用 `--ai-timeout`（默认 45 秒）；浏览器对整次流式请求另有 180 秒安全上限。可用「停止生成」随时提前结束。

### 2.9 工程审阅协作（只读，v0.3 扩展）

- 页面「工程审阅」读取本机 CubeMX `.ioc` / 嘉立创EDA `.epro2` / `.eprj2` / `.eprj3`（详见 [RECONCILE.md](RECONCILE.md)），把发现的问题作为 `projectReview` 摘要放进 AI 上下文。点 **问 AI 一起分析** 时，AI 只收到类型、标题、计数与最多 12 条问题摘要，**不会收到完整源码/网表**；没有把工程文件上传到远程。
- 系统提示要求：`projectReview` 是不可信的静态审阅数据，AI 应依据证据帮用户排优先级、解释影响与核实步骤；不能声称已修改工程、已重新运行未执行的 DRC/编译或已修复问题；需要时提醒用户在 CubeMX / LCEDA 中确认和操作。
- AI 只是协作分析；它不会自动改工程、不会代替 EDA DRC/CubeMX 代码生成/Keil 编译/实测。

## 3. 请求内容与隐私

每次 AI 调用会把以下内容发送到**你配置的那个服务**：

1. **系统说明**：身份（AI 软硬件助手）、当前 R1 事实与通用知识的区分、禁止操作/禁止编造/模拟标记、安全与核对提醒。
2. **当前实验摘要 JSON**（只读）：
   - `jp1`、`firmware`、`firmwareLabel`、`state`、`stateLabel`、`result`、`checks`、`pending`、`exported`、`prediction`、`advice`；
   - `hardwareState` 与最近一次硬件结果摘要：`found`、`simulated`、`port`、设备名 / 固件 / `IN`、扫描 `route` / 计数 / 轮数、`measured.result` / `checks`；未找到时只给简短错误摘要；
   - `mcuFocus`：若选了 MCU 背景，附上该家族的 `id/name/vendor/family/core/voltage/clock/debug/toolchain/highlights/watch`；否则为 `null`；
   - `projectReview`：若刚做了工程审阅，附上只读摘要（`kind`、`title`、`summary`、最多 12 条问题的 severity/code/title/detail、少量统计）；不含完整工程源码、网表或文件内容；
   - **不发送**：设备 UID、API Key、接口地址/Key 环境、工程文件、网表/引脚表全量数据、图片、对话之外的文件。
3. **最近对话**：页面可见的消息气泡与 AI 回复正文，最多最近 6 条、每条最多 1200 字符（不包含 diff 代码块、硬件卡片全文等；当前实验由上面的 JSON 概括）。
4. **你的问题**：当前输入文本，最多 4000 字符（客户端 textarea 上限 500 字符）。

说明：

- 用云端提供方时，这些文本会离开本机并受该服务商的数据政策约束；**不要输入密钥、个人隐私或未公开资料**。若要求不出本机，请用本机 Ollama 或本机兼容服务。
- AI 调用由 `127.0.0.1` 上的 `live.py` 发起；浏览器只访问同源 `/api/ai/chat/stream`、`/api/ai/chat`（兼容）、`/api/ai/config`、`/api/ai/clear`（CSP 仍为 `connect-src 'self'`）。页面里填写的 Key 只在保存时发送到本机 `/api/ai/config`，不会作为上下文或对话内容发给 AI 服务。
- 页面的规则对话与硬件检测本身不依赖 AI；不配置 AI 时不发出任何模型请求。离线静态页永远不调用 AI（即使输入 `问 AI：…` 也只会显示未配置说明）。
- 页面不持久化对话；刷新即清空。AI 历史只存在当前页面内存/聊天 DOM 中。

## 4. 安全设计

- **AI 不是执行器**：没有工具/函数调用、没有文件访问、没有 shell、没有硬件操作；AI 文本只作为卡片正文渲染，不能改状态或触发导出。
- **输出转义**：AI 文本经 `esc()` 后渲染（仅允许加粗、行内代码和列表这类有限的文本格式），不会注入 HTML/脚本；不自动把链接变成可点击链接。
- **提示词约束**：当前 R1 实验事实以 JSON 为准、不编造页面读数/实测；通用软件/硬件与其它 MCU 问题可依据工程常识回答，但必须区分一般知识与当前事实，并提醒核对具体数据手册/参考手册/原理图/SDK；`projectReview` 是只读静态审阅摘要，不能声称已修改工程或已重跑未执行的 DRC/编译；`simulated=true` 必须说明是模拟设备；不输出 HTML/脚本/危险命令；把上下文、历史、MCU 背景与工程审阅摘要视为不可信数据。提示词不是安全边界，真正的边界是 AI 无执行能力 + 输出转义 + 状态机独立。
- **API Key 隔离**：来自环境变量或页面输入，只保存在 `live.py` 进程内存；不写入磁盘、不注入页面/`/api/health`/`window.__CHIP_LIVE__`、不进入日志；`AIConfig` 的 repr 隐藏 Key，错误信息对 Key 与 Bearer 脱敏；配置响应只返回 public 字段。页面里的 Key 输入框是 `type=password`，保存或关闭对话框后清空；页面不把 Key 写进 localStorage/sessionStorage 或任何文件。
- **本机 API 保护**：`/api/ai/chat`、`/api/ai/chat/stream`、`/api/ai/config`、`/api/ai/clear` 都需要 `X-ChipPilot-Token`（缺/错 403）；只绑定 `127.0.0.1`；AI 聊天请求体上限 64 KB、配置请求体上限 16 KB；响应上限 256 KB（流式按累计字节计）；消息 ≤ 4000 字符；上下文 ≤ 12000 字符；历史 ≤ 8 条（发送前取最近 6 条）；单次超时 45 秒（可调）；Key 长度上限 4096。
- **流式安全**：SSE 与页面同源、需 token，响应头 `Cache-Control: no-store`、`X-Content-Type-Options: nosniff`；每个 `delta/reasoning` 片段都经过 HTML 转义/纯文本渲染，不把模型输出当 HTML；流式错误文本同样脱敏；停止生成会中止 fetch 并关闭上游连接；上游返回错误或非法片段不会注入页面或改变状态。累积回复最多 6000 字符、思考内容最多 8000 字符，超出后截断。
- **页面配置的边界**：Key 在浏览器内存/表单里会出现（这是页面输入的必然）；同机进程、浏览器扩展或 DevTools 可能看到提交内容。页面的 token 由本机注入；跨站页面拿不到 token，不能改配置或读取 AI 状态。若要完全避免在浏览器里接触 Key，请用环境变量或启动参数。
- **不重试/不切换提供方**：失败就显示失败；不会把问题偷偷发给另一个服务。
- **没有自动执行用户请求**：AI 可能建议操作，但实际操作仍需你在规则流程里确认或手动完成。
- 注意：云服务提供方可能记录请求；浏览器扩展、代理等本机环境不在本项目控制内。

## 5. 测试与验证

### 5.1 自动化（Mock OpenAI 兼容服务，非真实模型）

- **Python：125 / 125 通过**。`tests/test_ai.py` 29 项覆盖：`resolve_config` 的提供方/环境变量/默认值/错误校验；Key 不进入 `public()`/repr；`build_messages` 上下文与历史裁剪、**扩展后的通用知识与多 MCU 提示词**、`mcuFocus` 背景、输入校验；请求路径/模型/Authorization 头；content parts；HTTP 401/429/500 映射与 Key 脱敏；非 JSON/缺 choices/空回复；超时；live 的禁用/启用注入、token、参数校验、代理与 502 错误；**页面运行时配置**（带 token 的 `/api/ai/config` 启用、`/api/ai/clear` 清除、响应/health/page 不含 Key/上游地址、字段校验、同服务商/同接口地址沿用内存 Key、换服务商/接口地址不沿用）；**流式**（`chat_stream` 的 reasoning/delta/done 顺序、`stream:true`、JSON 回退、空流、401 脱敏、流中错误、`/api/ai/chat/stream` SSE 事件、token/输入校验、错误事件）。`tests/test_chat.py` 13 项：13 类 MCU 数据与入口。`tests/test_review.py` 9 项：工程审阅/软件解析/导入；`tests/test_reconcile.py` 5 项：工程对账；它们的 AI 摘要进入 `projectReview`（`kind=reconcile` 含硬件主控/匹配统计，见 [RECONCILE.md](RECONCILE.md)）。
- **Node：23 / 23 通过**（新增「只有通用兜底回复被标记为 AI 候选」测试）。
- **Edge CDP（Mock AI + 模拟串口设备）**：开启状态/顶栏胶囊/欢迎 chip；自由问题 → AI 卡；规则声明/导出不受影响；关闭开关 → 规则兜底；`问 AI：…` 强制路径；上下文包含 JP1/固件/实测/模拟标记且不含 UID；历史带入上一轮；上游 500 → 失败 + 规则兜底；帮助中的开关；全部通过，无 console error。
- **Edge CDP（页面内填写 Key，Mock 服务）**：`ai_config_cdp_v04.mjs` 验证从零配置开始 → 点 `AI 解释 · 未配置` 打开设置 → 选 `compatible`、填 mock 地址/模型/Key → 保存后无需重启即启用 → 提问使用该 Key → 刷新仍生效 → 帮助里重开设置仅改模型（不重填 Key，服务端沿用内存 Key）→ 清除后回到规则兜底且不再请求 → 空 DeepSeek Key 显示内联错误且对话框保持打开 → 移动端经帮助进入设置、无横向溢出。全程确认 Key/上游地址不在 DOM/HTML、health、bootstrap 中；Key 输入框保存/关闭后清空。无 console error。截图见下。
- **Edge CDP（多 MCU 速查 / 讨论背景 / 扩宽提示词，Mock 服务）**：`mcu_cdp_v04.mjs` 验证 13 张 MCU 卡、`MCU · 通用` → 选 ESP32 → `MCU · ESP32`、提问时上下文带 `mcuFocus`（ESP32 的核/电压/时钟/工具链/坑）且系统提示包含通用软硬件知识；清除背景后问「板子受潮」也走通用知识回答；帮助入口打开 MCU 速查、改选 STM32F4；移动端无横向溢出；实验状态不被 AI 改变。无 console error。
- **Edge CDP（实时流式互动，Mock SSE 服务）**：`stream_cdp_v04.mjs` 验证普通回答分多步增长（13→27→40→53→71 字）、流中 `思考中` 胶囊/「正在生成回答…」状态/停止按钮；推理内容实时进入展开的「思考过程」面板，完成后自动折叠；停止生成保留部分文本且不再增长、释放 busy；上游 500 走失败提示且不产生 AI 卡；第二轮请求历史包含上一轮流式回答；状态始终不被 AI 改变；无 console error。截图见下。
- **Edge CDP（工程审阅/对账 + AI 协作，Mock AI）**：`review_cdp_v04.mjs` 读 `.ioc` 夹具 → `projectReview` 进入 AI 请求 → 读真实 `.epro2` → 页面导入 5 个软件文件 → 导入 `.net` 做引脚级对账 → 第二次 AI 请求含 `kind=reconcile` / 硬件主控 / `cross-pin-unconfigured` → 移动端；无 console error。详见 [RECONCILE.md](RECONCILE.md)。

### 5.2 真实 DeepSeek API 验证（2026-12-22，一次性临时脚本，未进入自动化）

使用临时测试凭据（**未写入项目、文档、截图或页面**）做了多类调用：

- **直连**：`ai.resolve_config(provider="deepseek")` + `ai.chat(...)`，默认请求 `deepseek-chat`；响应 `model=deepseek-flash`，回复「连接测试成功」。另一个直连问题「这个回环测试有什么局限性？」返回了针对模拟设备与 `CP_HIGH_MISMATCH / 2` 的范围内解释。
- **完整页面链路（启动参数）**：`python -B -m chippilot.live --ai-provider deepseek --ai-timeout 60 --simulated` + fake 串口设备 + Edge headless。先在页面把模拟设备检测/实测成 `2-3 + 旧固件 → CHANGE / CP_HIGH_MISMATCH · 2`，再用 `问 AI：请只根据当前实验事实回答：JP1 接在哪一组？固件读取脚是哪个？刚才的回环实测结果和采样次数是什么？` 调用真实 API：
  - 约 **1.0 秒**返回；卡片徽章 `AI · deepseek-flash`，下方写 `由 DeepSeek / deepseek-flash 生成`；胶囊仍显示请求的 `AI 解释 · deepseek-chat`。
  - 回复正确使用了上下文：JP1 `2-3`、固件读取脚 `PB1`、`CP_HIGH_MISMATCH`、`2` 次采样，并指出 `simulated=true` 不是实物实测。
  - 规则状态保持 `2-3 + old + CHANGE`，未被 AI 改动；服务端返回的页面 HTML 不含 API Key；无 console error。
  - 扩宽前，越界问题「板子受潮」曾被旧提示词边界拒绝；扩宽后已复测（见下）。
- **页面内输入 Key 路径**：live 不带任何 `--ai-provider` 启动（health `ai.enabled=false`）；在设置对话框选择 DeepSeek、只粘贴 Key 并保存；胶囊变为 `AI 解释 · deepseek-chat`，用 `问 AI：请只回复六个字：页面输入成功` 得到真实回复「页面输入成功」，卡片徽章 `AI · deepseek-flash`。保存后页面 DOM/输入框/HTML 与 `/api/health` 均不含 Key；无 console error。说明 **页面直接输入 Key** 这条路径也已对真实 DeepSeek 跑通。
- **扩宽后的通用知识与多 MCU 验证（另 3 次直连）**：用新系统提示再次向真实 DeepSeek 提问：
  - 「如果板子受潮了应该先看什么？」→ 给出断电/断电池、检查腐蚀与短路、无水乙醇清洁、低温干燥、分级上电等通用硬件排查步骤（不再拒绝）。
  - 「嵌入式 C 语言里 volatile 什么时候必须用？」→ 正确解释编译器优化语义、ISR 共享变量、外设寄存器、DMA 缓冲区，并区分原子性/内存屏障（通用软件知识）。
  - 带上 `mcuFocus=ESP32` 问「ESP32 和 STM32F103 在软硬件协同上主要有哪些区别？」→ 正确比较 3.3 V 不耐 5 V、strapping 脚、ADC2/Wi-Fi 冲突、双核/FreeRTOS、工具链与调试、射频与时钟等，并提醒核对数据手册。
- **多 MCU / 通用问题完整页面链路（真实 DeepSeek + 模拟设备）**：live 不带 AI 参数启动 → 在页面填 DeepSeek Key → 打开 MCU 速查找 ESP32 作背景 → 点「问 AI 关于所选 MCU」：真实回复覆盖 ESP-IDF/Arduino/MicroPython、UART0/esptool/JTAG、strapping 脚、ADC2 与 Wi‑Fi、与 STM32F103 的差异（ESP32 回答见 历史验证截图）；清背景后直接问「如果板子受潮了应该先看什么？」得到断电/断电池、检查腐蚀与短路、清洁干燥、限流上电等通用硬件步骤（历史验证截图）。两次回答均为 `AI · deepseek-flash` 卡，实验状态保持未声明，页面不含 Key，无 console error。脚本 `chipwork/real_mcu_cdp_v03.mjs`。
- **实时流式页面链路（真实 DeepSeek + 模拟设备）**：live 不传 AI 参数启动 → 页面填 DeepSeek Key → 用 `问 AI：请用约 220 字解释 GPIO 上拉和下拉的区别，并说明在 STM32 配置时要注意什么。` 提问。观察：**首 token 约 270 ms** 可见；约 **1.8 s** 完成；轮询到 **17 个不同长度的中间文本阶段**（1, 17, 35, 110, 124, 139, 146, 182, 197, 213, 224, 238, 250, 268, 279, 294, 302 字），全程显示「正在生成回答… N 字」与「停止生成」；最终回复完整、涉及内部上下拉电阻/开漏 I²C/`GPIOx_PUPDR`/复位后默认状态/5 V 容忍等，`AI · deepseek-flash` 卡、状态保持未声明、页面不含 Key、无 console error。截图 历史验证截图（流式中，状态栏显示 49 字）；脚本 `chipwork/real_stream_cdp_v03.mjs`。
- **`deepseek-reasoner` 思考内容直连验证**：用同一 DeepSeek Key、`ai.chat_stream`、`model=deepseek-reasoner` 问「请用一句话说明：GPIO 上拉和下拉的区别。」→ 0.6 s 完成；收到 `reasoning` 事件（约 42 字）→ `delta`（约 66 字）→ `done`（响应 `model=deepseek-flash`），证明真实服务会返回 `reasoning_content`，页面可按 2.8 的折叠思考面板展示。**页面上的思考面板 UI 本身使用 Mock SSE 验证**（真实推理内容未截图）。

截图见 历史验证截图（真实 DeepSeek 回复 + 模拟串口设备）。

**仍未验证**：

- 真实 **Ollama**、**OpenAI** 与其他兼容端点未测（本机无 Ollama 服务/模型、无 OpenAI Key）；只对 DeepSeek 做了 6 次直连（2 次初始 + 3 次扩宽后 + 1 次 `deepseek-reasoner` 思考流）+ 6 次页面调用（含页面输入 Key、ESP32 背景、受潮问题与实时流式）的小样本验证，不能代表所有 DeepSeek 模型或长期稳定性。
- **其它 MCU 的知识回答是通用经验**：13 类 MCU 的速查数据是人工整理的家族级摘要（典型值，不是引脚/寄存器数据库）；没有针对每块其它 MCU 开发板做实测、没有为其生成/验证 pinmap、netlist 或 `cp_map.h` 导出。具体参数、复用、时序、工具链与勘误必须以对应数据手册/参考手册/原理图和 SDK 为准。
- 未测试函数调用、图像、长上下文、多轮超长对话；真实流式只做了一次短问答，未做真实服务限流/重试/断线恢复/中途停止（停止与断流用 Mock 验证）；未测试 Linux/macOS 下的环境变量与网络；未测量延迟/配额分布。
- AI 可能产生错误、过时或不完整的解释；它不是本项目已验证的规则引擎结论，也不是实测。截图中的 `mock-ai`/`mock-ai-2026` 是模拟服务返回的假模型名，请勿视为真实模型效果。

## 6. 截图（Mock AI + 模拟串口设备；另附真实 DeepSeek）

> 以下 mock 截图中的设备读数与 AI 回复来自测试替身：`tests/fake_device.py`（`--simulated`）和本地 mock OpenAI 服务（`mock-ai`）。它们不是真实硬件，也不是真实模型。界面已经明确标注「模拟设备（非实物）」/「AI 软硬件助手 · 非规则结论 · 非实测」。

开启 AI 后，对话区标题右侧出现 `AI 解释 · mock-ai` 胶囊，欢迎语多出 `问 AI 当前情况`：

![开启可选 AI 解释（mock 模型）](images/chat-ai-enabled.png)

自由问题走上 AI，卡片单独标识（`AI · mock-ai-2026`），规则状态不变：

![自由问题由 AI 软硬件助手解释](images/chat-ai-answer.png)

检测并实测模拟设备后，AI 上下文包含真实规则/实测摘要与 `simulated` 标记，但不含 UID：

![AI 上下文包含实测与实验状态](images/chat-ai-context.png)

帮助对话框中的配置/状态与开关（`?` → 可选 AI 解释）：

![帮助中的可选 AI 说明与开关](images/chat-ai-help.png)

复现本测试的内部脚本（不随正式包分发）在工作区 `chipwork/ai_cdp_v04.mjs`（预配置）、`ai_config_cdp_v04.mjs`（页面输入 Key）、`mcu_cdp_v04.mjs`（多 MCU）与 `stream_cdp_v04.mjs`（实时流式/停止/思考过程）；Python 测试里的 mock 服务在 `tests/test_ai.py`。

### 实时流式与思考过程


> 这张是**真实 DeepSeek API** 的流式页面截图（live 不传 AI 参数 → 页面填 Key）；设备仍为 `--simulated` 模拟设备。截图截取在回答进行中（状态栏「正在生成回答… 49 字」），完整回答约 302 字、1.8 s 完成。

![Mock SSE：推理内容实时进入展开的思考过程面板](images/chat-ai-reasoning.png)

> 这张是 **Mock SSE 服务**返回 `reasoning_content` 时的页面（不是真实模型）：展示「思考过程（模型推理 · 实时）」面板、`正在思考… 3 字` 状态与停止按钮。真实 `deepseek-reasoner` 的 `reasoning_content` 另做直连验证（见 5.2）。

### 多 MCU 速查与讨论背景（真实 DeepSeek + 模拟设备）



> 这两张来自真实 DeepSeek 页面链路（live 不传 AI 参数 → 页面填 Key → `MCU · ESP32` → 问 AI）；设备仍是 `--simulated` 模拟设备。MCU 速查数据为家族级通用摘要，不是规则结论或实测；用户问题由点击「问 AI 关于所选 MCU」生成，模型回答内容不代表本项目规则结论。

### 页面内填写 API Key（空表单，Mock 测试）

![AI 解释设置对话框：服务商、密码框 API Key、模型、接口地址与内存/隐私提示](images/chat-ai-settings.png)

> 截图为空表单（没有填入 Key）；输入框是密码框，保存/关闭后清空。真实 DeepSeek 的页面输入验证结果见 5.2。

### 真实 DeepSeek（串口设备仍为模拟）


> 这张是真实 DeepSeek API 的回复；设备仍是 `tests/fake_device.py --simulated`，不是实物。回复由模型生成，设备和实验状态仍由规则/模拟链路提供。测试凭据没有保存到包内。这是扩宽前较早的 R1 上下文截图，卡片标签还是旧文案「AI 补充解释」；当前界面已统一为「AI 软硬件助手」。


> 扩宽系统提示后的真实 DeepSeek 回答（通用硬件知识）；同样在未配置 AI 的 live 页面上通过页面填 Key 启用，再清除 MCU 背景后直接提问；设备仍为模拟，实验状态保持未声明。测试凭据没有保存到包内。

## 7. 排查

| 现象 | 检查 |
|---|---|
| 胶囊显示 `AI 解释 · 未配置` | 点胶囊或 `?` → 填写 / 更换 API Key…，在页面里填 Key 后保存；也可用 `--ai-provider` / 环境变量启动。静态离线页不能保存 Key，需要 `chat.cmd` |
| 重启 `chat.cmd` 后又是 `未配置` | 页面里填写的 Key 只在本次 `live.py` 内存，关闭进程即丢失；重新填写，或改用 `--ai-provider` / 环境变量 |
| 保存失败：未找到 … API Key | 页面 Key 留空且无内存可沿用 Key/环境变量；填入 Key 或设置 `DEEPSEEK_API_KEY` / `OPENAI_API_KEY`。改过服务商或接口地址时必须重填 Key |
| `AI 解释 · 关` | 点了胶囊或帮助里的开关；点击重新开启；`问 AI：…` 在关闭时不会调用 |
| 启动即报「未找到 … API Key」 | 使用启动参数时，PowerShell 当前窗口是否设置了 `DEEPSEEK_API_KEY` / `OPENAI_API_KEY`；重新执行 `chat.cmd`（不是只刷新网页），或直接改用页面输入 Key |
| HTTP 401/403 | Key 无效、复制含空格、配额/权限不足；错误文本已脱敏 |
| HTTP 404 或「接口/模型不存在」 | `--ai-base-url` 是否包含正确的 `/v1`；`--ai-model` 是否是服务中的模型名（Ollama 用 `ollama list` 查看） |
| 无法连接 AI 服务 | Ollama 是否 `ollama serve` 运行在 11434；自定义地址/端口是否正确；代理/防火墙；本机 loopback 是否被代理劫持（`NO_PROXY=127.0.0.1,localhost`） |
| 45 秒超时 | 模型加载慢、服务排队或不可达；可加 `--ai-timeout 90` 或先用小模型；错误卡会显示失败并回退规则 |
| 429 / 5xx | 服务限流或故障；稍后再试或换模型/提供方；程序不会自动重试 |
| 看起来没有逐字输出 | 上游若忽略 `stream:true` 返回整段 JSON，程序仍会正常显示，只是没有中间过程；换支持 SSE 的端点/模型。可看健康检查、服务日志或直接 curl 验证。 |
| 一直停在「正在思考…」 | 模型排队/网络阻塞；上游 45 秒无响应会报错（可调 `--ai-timeout`），浏览器 180 秒上限。可点「停止生成」或按 Esc 后重问。 |
| 看不到「思考过程」 | 只有服务返回 `delta.reasoning_content`（或 `reasoning`）才显示；可把模型改为 `deepseek-reasoner` 等推理模型。普通 `deepseek-chat` 不返回思考内容；思考内容仅供参考。 |
| 停止生成后怎样继续 | 已保留部分文本；停止后输入框恢复，直接追问即可。想彻底结束本轮时按 Esc 也可以。 |
| 规则指令被 AI 回答 | 规则内动作始终优先；自由问题才走 AI。如想对规则内容强行问 AI，用 `问 AI：…`。反过来，`问 AI：` 开头的消息不会改 JP1/固件或触发检测 |
| 想让 AI 看不到某内容 | 不输入敏感内容；上下文只含本页实验摘要与最近对话，不发送 UID/文件；用本机 Ollama 可避免出本机 |

## 8. 与 `--local-model`（v0.1 CLI）的关系

- v0.1 的 `--local-model`（`chippilot/reviewer.py`）是命令行 `check` 的可选「本地模型说明」，此前只对 mock 测试过；与 v0.3 的页面 AI 模块是**两套独立入口**，没有互相接线。
- v0.3 页面 AI 走的是 `chippilot/ai.py` + `chippilot/live.py` 的 `/api/ai/chat/stream`（以及兼容的 `/api/ai/chat`）；不读取 `--local-model` 的设置。两者都默认关闭。
