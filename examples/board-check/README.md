# 已有板体检样例

三份工程基于同一份 R1。请保持各自文件夹独立。故障样例仅供软件测试，不能用于生产。

| 目录 | 内容 |
| --- | --- |
| reference | 正常对照工程 |
| open | PROBE_IN 缩短一段，留下 125 mil 缺口 |
| wrong-pin | J2.2 的 PCB 网络改为 PROBE_ALT，原理图未变 |

R1-baseline.json 和 DeepLoop-baseline.json 为已回读工程的几何基准，供补线校验使用。[查看复现步骤](../../docs/BOARD-CHECK.md)。
