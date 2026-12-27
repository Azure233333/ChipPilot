# ChipPilot v0.8 · AI 辅助 PCB 布线

## DeepLoop 多轮反馈

1. 用 Windows 和 Python 3.10+，安装嘉立创 EDA 专业版 CLI。双击 [chat.cmd](../chat.cmd)，进入「绘图与布线」并先选 DeepLoop。系统会填入配套 .ioc 和规则。打开「AI 辅助布线」。
2. 有密钥时，选「在线规划」并设置 DeepSeek。建议用「短直少弯」，请求上限 4 次。偏好可以填写“保留电源、地平面和高速回流，优先整理碎线和折返”。点击「开始反馈迭代」。完整运行可能需要数分钟。
3. 复现实测时，选择「离线复用 · DeepLoop 多轮 DRC 反馈」。程序读取保存的四轮建议，重新布线和运行编辑器检查，完全不请求模型。可直接打开 [离线复盘台](../examples/studio/index.html) 选择「DeepLoop · DeepSeek 多轮优化」，对照版本选「DeepLoop · 对称扇出」。
4. 复盘页中每轮列出建议、是否采用、PCB DRC 组数、飞线、回流缺口、关键通道违规和走线指标。点网络按钮查看最终板的对应位置。对照版本的粉色虚线显示改动前的走线。布线总轮次包含本地候选，反馈轮次只统计后续模型建议。

### 运行边界

- 在线选择 1 次沿用单次规划。选择 2–6 次启用多轮反馈，每轮最多一次 API 调用。单独测试接口另发一次虚拟数据。用户开启 AI 后，DeepLoop 默认上限 4 次。已有合格候选时，连续两轮无改善将提前结束。中途接口异常会记录原因并保留已通过检查的候选。首轮请求失败则停止。
- 先生成本地候选，在独立副本运行真实 PCB DRC。每轮将已保留的方案、历轮检查与匿名网络建议发给模型。只发送 DRC 类别计数、飞线、参考铜层、回流风险、平行风险及几何统计等摘要，不发送原始编辑器诊断。模型每轮最多选两条网络。未布通或与已有候选完全重复时，下一轮会收到失败类型，不会把缺失的 DRC 标成 0。
- 对可整理的普通信号与总线，程序尝试在网格上平移直段并合并多余折点，保留路径端点、网络连接、主干引导点和分叉。局部整理锁定电源、地、去耦、过孔、成组及高速敏感走线。没有合适的局部调整时可按偏好从布局重新寻路，再做完整检查。
- 硬约束在每次试布时生效。每个不同的可行板都独立写入并核验。已有合格方案时，禁止以增加线长、弯折、短段或过孔换取更低的综合代价。相同风险下综合比较长度、转弯、短段和过孔。没有合格方案时拒绝交付。保存后重开核对逐脚网表、铜线几何、地铜、DRC 与飞线。
- 任务目录中的 iterations.json 记录最新迭代进度。交付报告 report.json 与 engineering.json 的 aiRouting.cycles 保存各轮建议和检查结果。独立复盘页只显示最终板及其对照，不把被淘汰的候选当作成品。

### 多轮命令行

在项目根目录运行。第一条命令无需密钥。第二条要求已配置 CHIPPILOT_AI_PROVIDER 和相应密钥，最多发出四次计费请求。

~~~powershell
python -B -m chippilot.design examples/design-demo-complex/EDA/DeepLoop/DeepLoop.eprj3 --ioc examples/design-demo-complex/CubeMX/DeepLoop/DeepLoop.ioc --ai-replay examples/ai-routing/DeepLoop-Loop.json
python -B -m chippilot.design examples/design-demo-complex/EDA/DeepLoop/DeepLoop.eprj3 --ioc examples/design-demo-complex/CubeMX/DeepLoop/DeepLoop.ioc --ai-route --ai-goal compact --ai-rounds 4
~~~

## 用 R1 体验单次策略

1. 完整解压项目，在 Windows 下安装 Python 3.10 或更高版本及嘉立创 EDA 专业版 CLI。双击 [chat.cmd](../chat.cmd)，打开「绘图与布线」。直接打开静态聊天页无法运行设计任务。
2. 保持「R1 底板」和「原理图 + 双层 PCB 布线」，打开「AI 辅助布线」。
3. 选择「离线复用 · R1 的 DeepSeek 策略」，点击「复用策略并验证副本」。这一步无需 API Key，使用已保存的模型建议，重新跑本机布线与嘉立创检查。
4. 完成后点击「复盘当前 PCB」。点策略栏中的网络按钮定位相关走线。✓ 代表最终采用的建议，其他建议可能只在被淘汰的候选中生效。「寻路记录」列出每轮长度、过孔和淘汰原因。
5. 只想看结果时打开 [离线复盘台](../examples/studio/index.html)，选择「R1 · DeepSeek 引导」，将「对照版本」设为「R1 · 回环底板」。无需安装编辑器。

## 接入自己的 API

- 在「绘图与布线」点「设置 API」。选择 DeepSeek 并在密码框填写有效密钥。默认使用 deepseek-flash。若重新配置同一服务商且之前填过自定义地址，请确认地址。可先清除配置再按默认值设置。
- 也支持 OpenAI、Ollama 本机模型或提供 chat/completions 的兼容服务。自定义服务填写完整根地址和模型 ID。远端布线接口需要 HTTPS，本机 HTTP 限 localhost、127.0.0.1 或 ::1。服务必须能输出指定的 JSON。旧版模型名或兼容性异常时，以服务商实际提供的模型为准。
- 选择「在线规划」，先点「测试接口」。这会发起一次模型请求，使用虚拟网络检查返回格式。只读预检不访问模型。选择优先目标，填写可选偏好，再点「AI 规划并验证副本」。按所选上限请求策略。测试与生成均可能产生费用。
- R1 偏好示例为“缩短 [I2C1_SDA] 和 [I2C1_SCL]，尽量保持总线平行”。DeepLoop 可填“保护 [SPI2_SCK]，优先降低长距离并行风险”。方括号内写改名后的准确网名。地网、整组平行走线、单端点网络由本地统一处理。
- 布线开关与聊天问答分开控制。保存接口并不会自动布线。关闭本机服务后，网页填写的密钥不再保留。每次新任务需重新勾选 AI 辅助布线。

## 数据与约束

在线规划向配置的模型发送编号化的独立网络摘要，包括类别、线宽与间距、优先级、端点数、跨度、密度、约束及试布统计。方括号引用会替换为编号，**其余偏好文字原样发送**。请勿填写账号、密钥、项目路径或保密信息。匿名摘要仍可能包含敏感的设计特征。敏感工程可使用本地部署模型或关闭 AI 开关。

自动摘要不含工程文件、完整网表、原始网络名、位号、焊盘坐标、用户对话或串口数据。密钥只用于接口鉴权。报告保存在本机，会包含真实网名、建议、模型名、分轮结果及电路设计数据。分享前请确认披露范围。不会保存偏好原文、完整模型回复或密钥。

### 规则怎样生效

1. 先在副本核对原理图和焊盘，按本地规则布局并进行常规多轮试布。器件上限 32，焊盘上限 300。该模式面向受支持的网表或单板单图页且 PCB 为空的工程。已布线的工程可以使用「只读体检」。
2. 从试布中选出参考方案。AI 从已知编号里选择最多 12 条重点网络，按优先顺序给每条网络一个模式。short 提高长度代价，straight 提高转弯代价，top 提高底层和过孔代价，quiet 提高邻线和非正交跨层代价。只有类别、指定优先级、关键器件及密度并列时，模型排序才参与决定先后。
3. 单次模式下，本地 A* 额外搜索最多 3 轮。若前两轮没有改善且模型给出三个以上目标，第三轮仅保留优先级最高的两个，在原参考方案的条件下重试。模型不能写入坐标、修改线宽或间距、取消禁布区与转角限制、执行脚本或直接操作编辑器。需要硬约束时，在布线规则 JSON 中设置并核实材料参数。
4. 剔除违反本地硬约束的结果，合并相同走线。可行候选分别在独立副本写入，由嘉立创 CLI 检查。优先比较飞线、PCB DRC、丝印、参考铜层及邻线风险，再比较寻路代价。最终从磁盘重开并核对网表、铜线和过孔。全程使用 ChipPilot 寻路，不调用嘉立创自动布线。
5. 单次模式下，如果 API 异常或策略格式不合格，本次停止。若有效建议无法改善结果，保留可行的本地方案。出现 review 时需查看警告。DRC 和逐脚比对不代表已完成制造、电流温升、阻抗、SI、PI 或 EMC 签核。

## 命令行

以下命令在项目根目录运行。在线模式通过当前进程的 CHIPPILOT_AI_PROVIDER 与相应服务的密钥环境变量读取配置。DeepSeek 使用 DEEPSEEK_API_KEY。请勿把密钥写入命令行、批处理或版本库。网页设置只在对应的本机服务进程内生效。

~~~powershell
python -B -m chippilot.design --ai-replay examples/ai-routing/R1.json
python -B -m chippilot.design examples/design-demo-complex/EDA/DeepLoop/DeepLoop.eprj3 --ioc examples/design-demo-complex/CubeMX/DeepLoop/DeepLoop.ioc --ai-replay examples/ai-routing/DeepLoop.json
$env:CHIPPILOT_AI_PROVIDER = "deepseek"
python -B -m chippilot.design --ai-route --ai-goal compact --ai-note "缩短 [I2C1_SDA] 和 [I2C1_SCL]"
~~~

已生成的 v0.8 报告也可交给 --ai-replay。复用会检查网络、焊盘位置及规则摘要，并再次校验策略格式。摘要用于发现输入变化，不证明策略来源。不同软件版本可能导致布局摘要不一致。退出码 0 表示本地检查通过，2 表示已生成但需复核，1 表示失败。输出在 design-runs 下，主要文件为 report.json、engineering.json、routes.json 与 review.html。

[DeepSeek 官方接口说明](https://api-docs.deepseek.com/zh-cn/) · [JSON 输出说明](https://api-docs.deepseek.com/zh-cn/guides/json_mode) · [布线规则](DESIGN.md)
