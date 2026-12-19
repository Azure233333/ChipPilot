"""Standalone, script-free HTML. Only escaped values enter markup."""
from html import escape
from pathlib import Path

STYLE = Path(__file__).with_name("report.css")


def e(value):
    return escape(str(value))


def trace(samples):
    if not samples:
        return "<p>接线映射已改变，无法用旧配置可靠推演。</p>"
    drawing = ['<svg class="trace" viewBox="0 0 600 116" role="img" aria-label="输出与采样的数字波形">']
    for i in range(10):
        x = 82 + i * 51
        if i < len(samples) and samples[i][0] != samples[i][1]:
            drawing.append(f'<rect x="{x}" width="51" height="114" fill="#ffe0c6"/>')
        drawing.append(f'<path d="M{x} 20v88" stroke="#d4dfdf"/>'
                       f'<text x="{x+21}" y="14" fill="#597075">{i+1}</text>')
    for channel, label, base, color in [(0, "输出", 54, "#12756d"), (1, "采样", 102, "#2d56ad")]:
        path = "M82 " + str(base - 24 * samples[0][channel])
        for pair in samples:
            path += f" V{base - 24 * pair[channel]} h51"
        drawing.append(f'<text x="6" y="{base-6}">{label}</text>'
                       f'<path d="{path}" stroke="{color}" fill="none" stroke-width="3"/>')
    return "".join(drawing) + "</svg>"


def panel(case, idx):
    pred = case["prediction"]
    matched = case["state"] == "MATCH"
    pin = case["connected"] or "开路"
    return f"""<section class="panel p{idx}">
    <div class="flex"><div><small>JP1  /  {e(case['position'])}</small>
    <h2>{e(case['output'])} <i>→ 1 kΩ →</i> {e(pin)}</h2></div>
    <div><small>固件采样端</small><h2>{e(case['reads'])}</h2></div>
    <div><small>推演结果 · {pred['checks']} 次采样</small>
    <b class="{'pass' if matched else 'warn'}">{e(pred['result'])}</b></div></div>
    {trace(pred["samples"])}
    <p class="note">{e(case['advice'])}</p></section>"""


def html(data):
    current = data["current"]
    cases = data["steps"] or [current]
    buttons = []
    if data["steps"]:
        for i, case in enumerate(cases):
            checked = " checked" if i == 2 else ""
            buttons.append(f'<input type="radio" name="run" id="r{i}"{checked}>'
                           f'<label for="r{i}">0{i+1}　{e(case["title"])}</label>')
    panels = "".join(panel(c, i) for i, c in enumerate(cases))
    pins = "".join(f"<tr><td>{e(p['header'])}</td><td>{e(p['net'])}</td>"
                   f"<td>{e(p['name'])}</td><td>U1 · {e(p['pin'])}</td></tr>"
                   for p in sorted(data["pins"], key=lambda p: p["header"])
                   if p["role"] != "on_dev_board_power_reference")
    patch = ""
    if current["patch"]:
        lines = []
        for line in current["patch"].splitlines():
            css = {"+": "plus", "-": "minus"}.get(line[:1], "")
            lines.append(f'<span class="{css}">{e(line)}</span>')
        patch = '<section><small>HAL　/　cp_map.h</small><h3>JP1 为 ' + e(current["position"])
        patch += ' 时的修改建议</h3><pre>' + "\n".join(lines) + "</pre>"
        patch += "<p>仅供审查。未改写源文件，未执行烧录。</p></section>"
    review = ""
    if "review" in data:
        model = data["review"]
        review = (f'<section><small>非执行性建议 / {e(model["requested_model"])}</small>'
                  f'<h3>本地模型说明</h3><p>{e(model["comment"])}</p></section>')
    cfg = data["profile"]
    bus = "、".join(data["sensor_lines_open"]) + " 已声明断开" if data["sensor_lines_open"] else "两处跳帽均假设闭合"
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>ChipPilot 芯航 · 回环分析</title><style>{STYLE.read_text(encoding='utf-8')}</style></head>
<body><main>
<header><strong><em>CP</em> ChipPilot 芯航</strong><small>F103 BASE　/　R1　·　v0.1</small></header>
<h1>GPIO 回环分析</h1>
<p>STM32F103C8T6　·　{len(data['components'])} 个底板器件　·　离线推演，未经实物验证</p>
<div class="{'tabs' if buttons else 'single'}">{''.join(buttons)}{panels}</div>
<div class="columns">
<section><small>U1　/　LQFP48</small><h3>开发板信号对照</h3>
<table><thead><tr><th>接口</th><th>网络</th><th>GPIO</th><th>封装脚</th></tr></thead>
<tbody>{pins}</tbody></table><p>U1 为外接参考。按开发板丝印核对，封装脚号不能用于定位排针。</p></section>
<section><small>I²C1　/　100 kHz</small><h3>外设接线假设</h3>
<p>OLED · SSD1315<br><b>{e(' / '.join(cfg['oled_candidates_7bit']))}</b>　候选地址</p>
<p>AHT20<br><b>{e(cfg['sensor_7bit'])}</b>　预设地址</p>
<p>{e(bus)}。地址均为 7 位，尚未探测设备。</p></section></div>
{patch}{review}
<footer>JP1 由用户声明。模型假设理想下拉，不模拟接触不良、干扰或电气负载。先断电再改线。</footer>
</main></body></html>
"""
