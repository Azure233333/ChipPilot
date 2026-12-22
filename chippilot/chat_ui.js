/* ChipPilot 芯航 v0.2 — chat UI. No external resources; all content escapes before markup. */
(function () {
  "use strict";

  var Core = window.ChipPilotChatCore;
  var DATA = JSON.parse(document.getElementById("cp-data").textContent);
  if (!Core) throw new Error("chat core missing");
  var engine = Core.createEngine(DATA);

  var logEl = document.getElementById("chat-log");
  var form = document.getElementById("composer");
  var input = document.getElementById("chat-input");
  var sendBtn = document.getElementById("send-btn");
  var helpDialog = document.getElementById("help-dialog");
  var pinsDialog = document.getElementById("pins-dialog");
  var pinsDialogTable = document.getElementById("pins-dialog-table");
  var wireEl = document.getElementById("wire-diagram");
  var wbStatus = document.getElementById("wb-status");
  var wbStatusText = document.getElementById("wb-status-text");
  var jp1Btns = Array.prototype.slice.call(document.querySelectorAll("[data-jp1]"));
  var fwBtns = Array.prototype.slice.call(document.querySelectorAll("[data-fw]"));
  var fwNote = document.getElementById("fw-note");
  var resultCard = document.getElementById("result-card");
  var wbResult = document.getElementById("wb-result");
  var wbStateBadge = document.getElementById("wb-state-badge");
  var wbResultNote = document.getElementById("wb-result-note");
  var wbDemo = document.getElementById("wb-demo");
  var wbReset = document.getElementById("wb-reset");
  var wbPins = document.getElementById("wb-pins");
  var toastEl = document.getElementById("toast");

  var params = new URLSearchParams(window.location.search);
  var SETTINGS = {
    instant: params.has("instant") || window.matchMedia("(prefers-reduced-motion: reduce)").matches,
    reduceMotion: window.matchMedia("(prefers-reduced-motion: reduce)").matches,
  };
  if (SETTINGS.instant) document.documentElement.classList.add("instant");

  var DEFAULT_PLACEHOLDER = input.getAttribute("placeholder") || "";
  var STATE_LABEL = { MATCH: "一致", CHANGE: "需修改", OPEN: "断路", REMAP: "需审查", UNKNOWN: "无法推演" };
  var STATE_BADGE = { MATCH: "is-pass", CHANGE: "is-warn", OPEN: "is-open", REMAP: "is-warn", UNKNOWN: "" };
  var RESULT_CLASS = { MATCH: "is-pass", CHANGE: "is-warn", OPEN: "is-open", REMAP: "is-warn", UNKNOWN: "is-muted" };
  var JP1_MSG = { "1-2": "JP1 接在 1-2", "2-3": "JP1 改到 2-3 了", "open": "把跳帽拔掉，JP1 现在是 open" };
  var FW_MSG = { old: "固件还是旧版本（读 PB1）", new: "改用新固件（读 PA7）" };
  var NET_ROLE = {
    GND: "共地", "3V3": "3.3 V 电源参考",
    PROBE_OUT: "输出 · 初始低", PROBE_IN: "默认输入 · 下拉", PROBE_ALT: "备用输入 · 下拉",
    I2C1_SCL: "I²C 时钟", I2C1_SDA: "I²C 数据",
  };

  var busy = false;
  var pendingTimer = null;
  var typingEl = null;
  var toastTimer = null;
  var demoUid = 0;
  var composing = false;

  /* ------------------------------------------------------------- helpers */
  function esc(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function inline(value) {
    var s = esc(value);
    s = s.replace(/`([^`]+)`/g, "<code>$1</code>");
    s = s.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    return s;
  }

  function richText(value) {
    var blocks = String(value == null ? "" : value).split(/\n{2,}/);
    return blocks.map(function (block) {
      var lines = block.split("\n");
      if (lines.length && lines.every(function (line) { return /^\s*-\s+/.test(line); })) {
        return "<ul>" + lines.map(function (line) {
          return "<li>" + inline(line.replace(/^\s*-\s+/, "")) + "</li>";
        }).join("") + "</ul>";
      }
      return "<p>" + lines.map(function (line) { return inline(line); }).join("<br>") + "</p>";
    }).join("");
  }

  function formatBytes(count) {
    if (count < 1024) return count + " B";
    return (count / 1024).toFixed(1) + " KB";
  }

  function stateLabel(state) {
    return STATE_LABEL[state] || "待声明";
  }

  function badge(state) {
    var cls = STATE_BADGE[state] || "";
    return '<span class="badge ' + cls + '">' + esc(stateLabel(state)) + "</span>";
  }

  function toast(text) {
    toastEl.textContent = text;
    toastEl.classList.add("show");
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(function () { toastEl.classList.remove("show"); }, 2600);
  }

  /* ------------------------------------------------------------- pins */
  function pinsTableHtml() {
    var rows = DATA.board.headerPins.map(function (p) {
      var role = NET_ROLE[p.net] || (p.power ? "电源参考" : p.role || "");
      return "<tr>" +
        "<td>" + esc(p.header) + "</td>" +
        "<td>" + esc(p.net) + "</td>" +
        '<td class="pin-role ' + (p.power ? "role-power" : "") + '">' + esc(role) + "</td>" +
        "<td>" + esc(p.name) + " · U1." + esc(p.pin) + "</td>" +
        "</tr>";
    }).join("");
    return '<table class="pin-table">' +
      "<thead><tr><th>接口</th><th>网络</th><th>作用</th><th>U1 参考</th></tr></thead>" +
      "<tbody>" + rows + "</tbody></table>";
  }

  /* ------------------------------------------------------------- waveform */
  function traceSvg(samples) {
    if (!samples || !samples.length) {
      return '<p class="muted-text">接线映射已改变，无法用旧配置可靠推演。</p>';
    }
    var parts = ['<svg class="trace" viewBox="0 0 600 116" role="img" aria-label="输出与采样的数字波形">'];
    for (var i = 0; i < 10; i++) {
      var x = 82 + i * 51;
      if (i < samples.length && samples[i][0] !== samples[i][1]) {
        parts.push('<rect x="' + x + '" width="51" height="114" fill="#ffe1c7" opacity="0.9"/>');
      }
      parts.push('<path d="M' + x + ' 20v88" stroke="#d7e4de" stroke-width="1"/>' +
        '<text x="' + (x + 21) + '" y="14" text-anchor="middle">' + (i + 1) + "</text>");
    }
    [
      { ch: 0, label: "输出", base: 54, color: "#12756d" },
      { ch: 1, label: "采样", base: 102, color: "#2d56ad" },
    ].forEach(function (ch) {
      var path = "M82 " + (ch.base - 24 * samples[0][ch.ch]);
      samples.forEach(function (pair) {
        path += " V" + (ch.base - 24 * pair[ch.ch]) + " h51";
      });
      parts.push('<text x="14" y="' + (ch.base - 6) + '">' + ch.label + "</text>" +
        '<path d="' + path + '" stroke="' + ch.color + '" fill="none" stroke-width="3" stroke-linejoin="round"/>');
    });
    parts.push("</svg>");
    return parts.join("");
  }

  function analysisInner(a) {
    var connectedText = a.connected || "开路";
    var readsWarn = a.connected !== a.reads;
    var connectedCls = a.connected ? "" : "is-muted";
    var verdictCls = RESULT_CLASS[a.state] || "is-muted";
    return '<div class="analysis-route">' +
        '<div class="route-cell"><small>输出</small><b>' + esc(a.output) + "</b></div>" +
        '<span class="route-arrow">→</span>' +
        '<div class="route-cell"><small>串联</small><b>R3 · 1 kΩ</b></div>' +
        '<span class="route-arrow">→</span>' +
        '<div class="route-cell"><small>声明接至</small><b class="' + connectedCls + '">' + esc(connectedText) + "</b></div>" +
        '<span class="route-divider"></span>' +
        '<div class="route-cell"><small>固件读取</small><b class="' + (readsWarn ? "is-warn" : "") + '">' + esc(a.reads) + "</b></div>" +
      "</div>" +
      '<div class="verdict-row">' +
        '<div><span class="verdict-label">推演结果</span><b class="verdict ' + verdictCls + '">' + esc(a.prediction.result) + "</b></div>" +
        '<span class="checks">' + esc(a.prediction.checks) + " 次采样" + (a.prediction.result === "CP_PASS" ? " · 全部通过" : " · 见高亮") + "</span>" +
      "</div>" +
      '<div class="trace-scroll">' + traceSvg(a.prediction.samples) + "</div>" +
      '<p class="advice">' + esc(a.advice) + "</p>";
  }

  /* ------------------------------------------------------------- cards */
  function welcomeCard() {
    var el = document.createElement("div");
    el.className = "card card-welcome";
    el.innerHTML =
      '<div class="welcome-step"><span class="welcome-num">01</span><div><b>说清接线</b><p>JP1 是 1-2、2-3 还是 open？</p></div></div>' +
      '<div class="welcome-step"><span class="welcome-num">02</span><div><b>看推演</b><p>对照固件，给出采样结果与失配原因。</p></div></div>' +
      '<div class="welcome-step"><span class="welcome-num">03</span><div><b>确认才改</b><p>先审两行 diff，确认后再生成 cp_map.h。</p></div></div>';
    return el;
  }

  function analysisCard(a) {
    var el = document.createElement("div");
    el.className = "card card-analysis";
    el.innerHTML =
      '<div class="card-top"><span class="card-kicker">回环推演 / OFFLINE MODEL</span>' + badge(a.state) + "</div>" +
      analysisInner(a) +
      '<div class="card-foot"><span>理想下拉模型 · 按声明推演</span><span>未连接实物 · 非实测</span></div>';
    return el;
  }

  function diffCard(card) {
    var el = document.createElement("div");
    el.className = "card card-diff";
    var lines = String(card.case.patch || "").split("\n").map(function (line) {
      var cls = "";
      if (line.indexOf("+++") === 0 || line.indexOf("---") === 0) cls = "meta";
      else if (line.indexOf("@@") === 0) cls = "hunk";
      else if (line.charAt(0) === "+") cls = "plus";
      else if (line.charAt(0) === "-") cls = "minus";
      return '<span class="diff-line ' + cls + '">' + (esc(line) || " ") + "</span>";
    }).join("");
    var actions = (card.actions || []).map(function (a) {
      return '<button type="button" class="' + (a.primary ? "btn-primary" : "btn-ghost") + '" data-send="' + esc(a.send) + '">' + esc(a.label) + "</button>";
    }).join("");
    el.innerHTML =
      '<div class="card-top"><span class="card-kicker">HAL 修改建议 / 待确认</span><span class="badge is-warn">仅两行</span></div>' +
      '<div class="diff-file">firmware/include/cp_map.h</div>' +
      '<pre class="diff" aria-label="cp_map.h 的 unified diff">' + lines + "</pre>" +
      '<p class="diff-note">只动 <code>CP_IN_PORT</code> / <code>CP_IN_PIN</code>；原文件不会被改动。确认后才生成可下载的新文件。</p>' +
      '<div class="card-actions">' + actions + "</div>" +
      '<div class="card-foot"><span>unified diff · a/firmware/include/cp_map.h</span><span>审查用 · 未写入</span></div>';
    return el;
  }

  function extLabel(name) {
    if (name === "cp_map.h") return "CPH";
    if (name === "cp_map.diff") return "DIFF";
    if (name === "review.json") return "JSON";
    return "FILE";
  }

  function exportCard(card) {
    var el = document.createElement("div");
    el.className = "card card-export";
    var files = card.files || [];
    var bundle = DATA.exports[card.key] || { files: files };
    var header = (bundle.files || []).filter(function (f) { return f.name === "cp_map.h"; })[0];
    var pos = String(card.key || "").split("|")[0];
    var fileRows = files.map(function (f) {
      return '<div class="file-row">' +
        '<div class="file-ext">' + esc(extLabel(f.name)) + "</div>" +
        '<div class="file-info"><div class="file-name">' + esc(f.name) + "</div>" +
        '<div class="file-hint">' + esc(f.hint || "") + " · " + esc(formatBytes((f.content || "").length)) + "</div></div>" +
        '<button type="button" class="file-btn" data-download="1" data-export-key="' + esc(card.key) + '" data-file-name="' + esc(f.name) + '">下载</button>' +
        "</div>";
    }).join("");
    var flow = ["01 下载", "02 放到新目录", "03 重新编译", "04 人工烧录", "05 回来核对"]
      .map(function (label) { return "<span>" + label + "</span>"; }).join("<i>→</i>");
    var preview = header
      ? '<details class="export-preview"><summary>预览生成的 cp_map.h</summary><pre>' + esc(header.content) + "</pre></details>"
      : "";
    el.innerHTML =
      '<div class="card-top"><span class="card-kicker">EXPORT / 下载包</span><span class="badge is-pass">已生成</span></div>' +
      "<h3>JP1 " + esc(pos) + " 的 cp_map.h 已准备好</h3>" +
      '<p class="export-lead">下载到新目录再重新编译；原文件没有动。这里只是浏览器下载，不会自动写进你的工程目录。</p>' +
      '<div class="file-list">' + fileRows + "</div>" +
      '<div class="export-flow">' + flow + "</div>" +
      preview +
      '<div class="card-foot"><span>原文件未改动</span><span>浏览器下载 · 不自动写入工程</span></div>';
    return el;
  }

  function demoCard(card) {
    var el = document.createElement("div");
    el.className = "card card-demo";
    var uid = ++demoUid;
    var steps = card.steps || [];
    var tabs = steps.map(function (s, i) {
      var num = "0" + (i + 1);
      return '<button type="button" class="demo-tab" role="tab" id="demo-tab-' + uid + "-" + i + '"' +
        ' aria-controls="demo-panel-' + uid + "-" + i + '"' +
        ' aria-selected="' + (i === 0 ? "true" : "false") + '"' +
        ' tabindex="' + (i === 0 ? "0" : "-1") + '"' +
        ' data-demo-tab="' + i + '"><span>' + num + "</span>" + esc(s.title) + "</button>";
    }).join("");
    var panels = steps.map(function (s, i) {
      return '<div class="demo-panel" role="tabpanel" id="demo-panel-' + uid + "-" + i + '"' +
        ' aria-labelledby="demo-tab-' + uid + "-" + i + '" data-demo-panel="' + i + '"' + (i === 0 ? "" : " hidden") + ">" +
        '<div class="demo-step-head"><span class="demo-step-title"><small>第 ' + (i + 1) + " 步</small>" + esc(s.title) + "</span>" + badge(s.state) + "</div>" +
        analysisInner(s) +
        "</div>";
    }).join("");
    el.innerHTML =
      '<div class="card-top"><span class="card-kicker">DEMO / 四步回环</span><span class="badge is-blue">只读演示</span></div>' +
      '<div class="demo-tabs" role="tablist" aria-label="四步回环演示">' + tabs + "</div>" +
      '<div class="demo-panels">' + panels + "</div>" +
      '<div class="demo-foot"><span class="demo-note">' + esc(card.note || "") + "</span>" +
      '<button type="button" class="btn-soft" data-send="JP1 改到 2-3 了，固件还是旧的">照第 3 步试试</button></div>';
    return el;
  }

  function i2cCard() {
    var el = document.createElement("div");
    el.className = "card card-i2c";
    var i2c = DATA.board.i2c;
    var openLines = i2c.openLines || [];
    var jumperNote = "JP2 = " + esc(i2c.jp2) + " · JP3 = " + esc(i2c.jp3) +
      (openLines.length ? " · 已声明断开 " + esc(openLines.join("、")) : "（均假设闭合）");
    el.innerHTML =
      '<div class="card-top"><span class="card-kicker">I²C1 / 设计假设</span><span class="badge">尚未探测</span></div>' +
      '<div class="i2c-grid">' +
        '<div class="i2c-device"><span class="device-tag">U2 · OLED</span><h4>' + esc(i2c.oled.model) + " / " + esc(i2c.oled.controller) + " · " + esc(i2c.oled.resolution) + "</h4>" +
        '<div class="addr-pills"><span>' + esc(i2c.oled.candidates[0]) + "</span><span>" + esc(i2c.oled.candidates[1]) + "</span></div>" +
        "<p>两个 7 位候选地址；先核对模块电源极性与控制器。</p></div>" +
        '<div class="i2c-device"><span class="device-tag">U3 · 温湿度</span><h4>' + esc(i2c.sensor.model) + "</h4>" +
        '<div class="addr-pills"><span>' + esc(i2c.sensor.address) + "</span></div>" +
        "<p>7 位预设地址；按裸片设计，模块到货须按丝印重新映射。</p></div>" +
      "</div>" +
      '<dl class="kv">' +
        "<dt>总线</dt><dd>" + esc(i2c.bus) + " · " + esc(i2c.scl) + " SCL / " + esc(i2c.sda) + " SDA · " + esc(i2c.speed) + "</dd>" +
        "<dt>电气</dt><dd>" + esc(i2c.electrical) + " · " + esc(i2c.pullups) + " · " + esc(i2c.decoupling) + "</dd>" +
        "<dt>跳帽</dt><dd>" + jumperNote + "</dd>" +
      "</dl>" +
      '<p class="i2c-note">' + esc(i2c.note) + "</p>" +
      '<div class="card-foot"><span>按当前 config/board.json 的默认假设展示</span><span>聊天原型不修改 profile · 未探测实物</span></div>';
    return el;
  }

  function checklistCard() {
    var el = document.createElement("div");
    el.className = "card card-checklist";
    var steps = [
      ["先只接回环", "断电后，在同一块开发板上把 <b>PB0 经 1 kΩ 接 PB1</b>（JP1 1-2）。PA7 与 PB1 都设为下拉输入，PB0 初始低；只选一个输入。"],
      ["先跑旧固件", "用包内 <code>cp_map.h</code>（读 PB1）编译并人工烧录。复位约 1 秒后，在 Watch 里看 <code>cp_result</code> 与 <code>cp_checks</code>。"],
      ["改脚，复现失配", "断电把 JP1 切到 2-3。旧固件应报 <code>CP_HIGH_MISMATCH</code>（第 2 次采样）；这一步就是「改脚后还能编译，却读不到信号」的现场。"],
      ["看差异，再导出", "回到对话，声明 JP1 2-3、旧固件。审查两行 diff 后说「确认并导出」，下载新 <code>cp_map.h</code> 到新目录。"],
      ["重新编译 → 复测", "用新头文件重新编译并人工烧录；回来说「我已改用新固件」。推演应为 <code>CP_PASS</code>（10 次）；实物按验收表记录。"],
    ];
    var html = steps.map(function (item, i) {
      return '<li class="check-item"><span class="check-num">0' + (i + 1) + "</span><div><b>" + item[0] + "</b><p>" + item[1] + "</p></div></li>";
    }).join("");
    el.innerHTML =
      '<div class="card-top"><span class="card-kicker">首次实测 / 回环顺序</span><span class="badge">待实物</span></div>' +
      '<ol class="checklist">' + html + "</ol>" +
      '<p class="check-warn">所有接线与拔插跳帽都先断电。U1 封装脚号不是排针位置，以开发板丝印为准；R3 必须保持 1 kΩ。</p>' +
      '<div class="card-foot"><span>完整步骤见 docs/WIRING.md · docs/BUILD.md</span><span>离线建议 · 未实测</span></div>';
    return el;
  }

  function pinsCard() {
    var el = document.createElement("div");
    el.className = "card card-pins";
    el.innerHTML =
      '<div class="card-top"><span class="card-kicker">PINOUT / R1 排针速查</span><span class="badge">F103 BASE</span></div>' +
      '<div class="pins-table-wrap">' + pinsTableHtml() + "</div>" +
      '<p class="diff-note">U1 为外接开发板参考，封装脚号不能用于定位排针；请按板上丝印核对。J1 / J2 是底板接口。</p>' +
      '<div class="card-foot"><span>数据：hardware/ChipPilot-pinmap.json</span><span>JP1 位置仍需单独声明</span></div>';
    return el;
  }

  function renderCard(card) {
    if (!card) return null;
    switch (card.kind) {
      case "welcome": return welcomeCard();
      case "analysis": return analysisCard(card.case);
      case "diff": return diffCard(card);
      case "export": return exportCard(card);
      case "demo": return demoCard(card);
      case "i2c": return i2cCard();
      case "checklist": return checklistCard();
      case "pins": return pinsCard();
      default: return null;
    }
  }

  /* ------------------------------------------------------------- messages */
  function appendUserMessage(text) {
    var row = document.createElement("div");
    row.className = "msg user";
    var bubble = document.createElement("div");
    bubble.className = "user-bubble";
    bubble.textContent = text;
    row.appendChild(bubble);
    logEl.appendChild(row);
    return row;
  }

  function appendBotMessage(message) {
    var row = document.createElement("div");
    row.className = "msg bot";
    var av = document.createElement("div");
    av.className = "avatar";
    av.setAttribute("aria-hidden", "true");
    av.textContent = "CP";
    var body = document.createElement("div");
    body.className = "msg-body";
    if (message.text) {
      var bubble = document.createElement("div");
      bubble.className = "bubble";
      bubble.innerHTML = richText(message.text);
      body.appendChild(bubble);
    }
    (message.cards || []).forEach(function (card) {
      var node = renderCard(card);
      if (node) body.appendChild(node);
    });
    if (message.suggestions && message.suggestions.length) {
      var wrap = document.createElement("div");
      wrap.className = "suggestions";
      message.suggestions.forEach(function (s) {
        var btn = document.createElement("button");
        btn.type = "button";
        btn.className = "chip";
        btn.setAttribute("data-send", s.text);
        btn.textContent = s.label;
        wrap.appendChild(btn);
      });
      body.appendChild(wrap);
    }
    row.appendChild(av);
    row.appendChild(body);
    logEl.appendChild(row);
    return row;
  }

  function showTyping() {
    var row = document.createElement("div");
    row.className = "msg bot msg-typing";
    var av = document.createElement("div");
    av.className = "avatar";
    av.setAttribute("aria-hidden", "true");
    av.textContent = "CP";
    var body = document.createElement("div");
    body.className = "msg-body";
    var bubble = document.createElement("div");
    bubble.className = "typing-bubble";
    bubble.innerHTML = '<span class="typing-dots" aria-hidden="true"><i></i><i></i><i></i></span><span>芯航正在看你的接法…</span>';
    body.appendChild(bubble);
    row.appendChild(av);
    row.appendChild(body);
    logEl.appendChild(row);
    return row;
  }

  function scrollBottom(forceInstant) {
    var behavior = (SETTINGS.instant || SETTINGS.reduceMotion || forceInstant) ? "auto" : "smooth";
    window.requestAnimationFrame(function () {
      try {
        logEl.scrollTo({ top: logEl.scrollHeight, behavior: behavior });
      } catch (err) {
        logEl.scrollTop = logEl.scrollHeight;
      }
    });
  }

  function scrollNewReply(row) {
    var behavior = (SETTINGS.instant || SETTINGS.reduceMotion) ? "auto" : "smooth";
    window.requestAnimationFrame(function () {
      if (!row || !row.isConnected) {
        scrollBottom();
        return;
      }
      var logRect = logEl.getBoundingClientRect();
      var rowHeight = row.getBoundingClientRect().height;
      if (rowHeight <= logEl.clientHeight - 18) {
        logEl.scrollTo({ top: logEl.scrollHeight, behavior: behavior });
        return;
      }
      var anchor = row.querySelector(".card-demo, .card-diff, .card-export, .card-analysis") || row;
      var aRect = anchor.getBoundingClientRect();
      var top = logEl.scrollTop + (aRect.top - logRect.top) - 12;
      logEl.scrollTo({ top: Math.max(0, top), behavior: behavior });
    });
  }

  /* ------------------------------------------------------------- workbench */
  function wireSvg(v) {
    var pos = v.jp1;
    var connected = v.connected;
    var reads = v.reads;
    var pb1Active = connected === "PB1";
    var pa7Active = connected === "PA7";
    var pb1Read = reads === "PB1";
    var pa7Read = reads === "PA7";
    var jp1Class = function (active) { return "wire-line" + (active ? " is-active" : ""); };
    var padClass = function (active, read) {
      return "wire-io" + (active ? " is-active" : "") + (read ? " is-reading" : "");
    };
    var labelClass = function (active, read) {
      return "wire-label" + (active ? " is-active" : "") + (read ? " is-reading" : "");
    };
    var jumper = "";
    if (pos === "1-2") jumper = '<path class="wire-jumper" d="M156 40 Q 138 62 156 84"/>';
    else if (pos === "2-3") jumper = '<path class="wire-jumper" d="M156 88 Q 138 110 156 132"/>';
    else if (pos === "open") {
      jumper = '<path class="wire-jumper-off" d="M156 44 Q 140 62 156 82"/><path class="wire-jumper-off" d="M156 94 Q 140 112 156 130"/>';
    }
    var pin1On = pos === "1-2";
    var pin2On = pos === "1-2" || pos === "2-3";
    var pin3On = pos === "2-3";
    var pb1Sub = pb1Read ? '<text class="wire-read" x="241" y="54">● 固件读</text>' : '<text class="wire-sub" x="241" y="54">默认输入</text>';
    var pa7Sub = pa7Read ? '<text class="wire-read" x="241" y="150">● 固件读</text>' : '<text class="wire-sub" x="241" y="150">备用输入</text>';
    var badgeText = pos ? ("JP1 · " + (pos === "open" ? "open 断路" : pos)) : "JP1 · 待声明";
    var aria = "JP1 " + (pos || "待声明") + "；PB0 经 R3 1 kΩ 接到 " + (connected || "开路") + "；固件读取 " + reads;
    return '<svg viewBox="0 0 300 176" role="img" aria-label="' + esc(aria) + '">' +
      '<rect x="154" y="23" width="20" height="122" rx="10" fill="rgba(141,229,201,0.035)" stroke="rgba(141,229,201,0.14)" stroke-width="1"/>' +
      '<path class="wire-line is-drive" d="M54 86H76M120 86H160"/>' +
      '<rect class="wire-resistor" x="76" y="75" width="44" height="22" rx="4"/>' +
      '<text class="wire-sub" x="98" y="68" text-anchor="middle">R3</text>' +
      '<text class="wire-resistor-text" x="98" y="90" text-anchor="middle">1 kΩ</text>' +
      '<circle class="wire-io is-drive" cx="52" cy="86" r="3.6"/>' +
      '<text class="wire-label" x="6" y="82">PB0</text>' +
      '<text class="wire-sub" x="6" y="95">推挽输出</text>' +
      jumper +
      '<circle class="wire-io' + (pin1On ? " is-active" : "") + '" cx="164" cy="38" r="4.4"/>' +
      '<circle class="wire-io' + (pin2On ? " is-active" : "") + '" cx="164" cy="86" r="4.4"/>' +
      '<circle class="wire-io' + (pin3On ? " is-active" : "") + '" cx="164" cy="134" r="4.4"/>' +
      '<path class="' + jp1Class(pb1Active) + '" d="M168 38H228"/>' +
      '<path class="' + jp1Class(pa7Active) + '" d="M168 134H228"/>' +
      '<circle class="' + padClass(pb1Active, pb1Read) + '" cx="232" cy="38" r="3.6"/>' +
      '<circle class="' + padClass(pa7Active, pa7Read) + '" cx="232" cy="134" r="3.6"/>' +
      '<text class="' + labelClass(pb1Active, pb1Read) + '" x="241" y="42">PB1</text>' +
      pb1Sub +
      '<text class="' + labelClass(pa7Active, pa7Read) + '" x="241" y="138">PA7</text>' +
      pa7Sub +
      '<rect class="wire-badge-bg' + (pos === "open" ? " is-open" : "") + '" x="116" y="152" width="96" height="17" rx="8.5"/>' +
      '<text class="wire-badge-text" x="164" y="163.5" text-anchor="middle">' + esc(badgeText) + "</text>" +
      "</svg>";
  }

  function updateWorkbench(v) {
    var state = v.state;
    var stateClass = state === "MATCH" ? "is-match" : state === "CHANGE" || state === "REMAP" ? "is-change" : state === "OPEN" ? "is-open" : "";
    wbStatus.classList.remove("is-match", "is-change", "is-open");
    if (stateClass) wbStatus.classList.add(stateClass);
    wbStatusText.textContent = stateLabel(state);

    wireEl.innerHTML = wireSvg(v);

    jp1Btns.forEach(function (btn) {
      var on = v.jp1 === btn.getAttribute("data-jp1");
      btn.setAttribute("aria-pressed", on ? "true" : "false");
      btn.disabled = busy;
    });
    fwBtns.forEach(function (btn) {
      var on = v.firmware === btn.getAttribute("data-fw");
      btn.setAttribute("aria-pressed", on ? "true" : "false");
      btn.disabled = busy;
    });
    var fwInfo = DATA.firmware[v.firmware] || DATA.firmware.old;
    fwNote.textContent = fwInfo.note || "";

    var rc = "result-card";
    if (state === "MATCH") rc += " is-pass";
    else if (state === "CHANGE" || state === "REMAP") rc += " is-warn";
    else if (state === "OPEN") rc += " is-open";
    else rc += " is-idle";
    resultCard.className = rc;

    if (!v.analysis) {
      wbResult.textContent = "待声明";
      wbStateBadge.textContent = "JP1";
      wbResultNote.textContent = "先告诉芯航 JP1 接在哪一组，就能开始推演。";
    } else {
      wbResult.textContent = v.result;
      wbStateBadge.textContent = stateLabel(state);
      var note = v.checks + " 次采样 · PB0 → " + (v.connected || "开路") + " · 固件读 " + v.reads;
      if (v.pending) note += " · 差异待确认";
      else if (v.exported) note += " · 已生成导出建议";
      else if (state === "MATCH") note += " · 无需改代码";
      else if (state === "OPEN") note += " · 不能导出";
      wbResultNote.textContent = note;
    }
    wbDemo.disabled = busy;
    wbReset.disabled = busy;
    wbDemo.classList.toggle("is-disabled", busy);
    wbReset.classList.toggle("is-disabled", busy);
  }

  /* ------------------------------------------------------------- busy state */
  function setBusy(flag) {
    busy = !!flag;
    sendBtn.disabled = busy;
    form.classList.toggle("is-busy", busy);
    input.placeholder = busy ? "芯航正在看你的接法…" : DEFAULT_PLACEHOLDER;
    logEl.setAttribute("aria-busy", busy ? "true" : "false");
    jp1Btns.forEach(function (b) { b.disabled = busy; });
    fwBtns.forEach(function (b) { b.disabled = busy; });
    wbDemo.disabled = busy;
    wbReset.disabled = busy;
  }

  /* ------------------------------------------------------------- send flow */
  function autoGrow() {
    input.style.height = "auto";
    var next = Math.min(input.scrollHeight, 118);
    input.style.height = next + "px";
    input.style.overflowY = input.scrollHeight > 118 ? "auto" : "hidden";
  }

  function clearTyping() {
    if (typingEl) {
      typingEl.remove();
      typingEl = null;
    }
  }

  function applyReset(result) {
    if (pendingTimer) {
      window.clearTimeout(pendingTimer);
      pendingTimer = null;
    }
    clearTyping();
    setBusy(false);
    logEl.innerHTML = "";
    (result.replies || []).forEach(appendBotMessage);
    updateWorkbench(engine.getView());
    scrollBottom(true);
  }

  function sendText(raw) {
    if (busy) return;
    var text = String(raw == null ? "" : raw).trim();
    if (!text) return;
    input.value = "";
    autoGrow();

    var result;
    try {
      result = engine.submit(text);
    } catch (err) {
      console.error(err);
      toast("芯航刚刚走神了，请再试一次。");
      return;
    }
    if (!result || !result.replies || !result.replies.length) return;
    if (result.reset) {
      applyReset(result);
      return;
    }

    appendUserMessage(text);
    setBusy(true);
    updateWorkbench(engine.getView());
    typingEl = showTyping();
    scrollBottom();

    var delay = SETTINGS.instant ? 0 : Math.min(650, 280 + Math.min(text.length, 30) * 8);
    pendingTimer = window.setTimeout(function () {
      pendingTimer = null;
      clearTyping();
      var newRows = result.replies.map(appendBotMessage);
      setBusy(false);
      updateWorkbench(engine.getView());
      scrollNewReply(newRows[newRows.length - 1]);
    }, delay);
  }

  function resetConversation() {
    if (pendingTimer) {
      window.clearTimeout(pendingTimer);
      pendingTimer = null;
    }
    clearTyping();
    engine.reset();
    setBusy(false);
    logEl.innerHTML = "";
    input.value = "";
    autoGrow();
    appendBotMessage(engine.greeting());
    updateWorkbench(engine.getView());
    scrollBottom(true);
    if (window.matchMedia("(min-width: 1021px) and (pointer: fine)").matches) {
      input.focus({ preventScroll: true });
    }
  }

  /* ------------------------------------------------------------- downloads */
  function downloadFile(exportKey, fileName) {
    var bundle = DATA.exports[exportKey];
    if (!bundle) { toast("找不到这份导出建议。"); return; }
    var file = (bundle.files || []).filter(function (f) { return f.name === fileName; })[0];
    if (!file) { toast("找不到文件 " + fileName + "。"); return; }
    try {
      var blob = new Blob([file.content], { type: (file.mime || "text/plain") + ";charset=utf-8" });
      var url = URL.createObjectURL(blob);
      var a = document.createElement("a");
      a.href = url;
      a.download = file.name;
      a.style.display = "none";
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.setTimeout(function () { URL.revokeObjectURL(url); }, 4000);
      toast("已开始下载 " + file.name + "（请放到新目录）");
    } catch (err) {
      console.error(err);
      toast("浏览器没有允许下载，请检查下载权限。");
    }
  }

  /* ------------------------------------------------------------- demo tabs */
  function switchDemoTab(cardEl, index, focusTab) {
    var tabs = Array.prototype.slice.call(cardEl.querySelectorAll("[data-demo-tab]"));
    var panels = Array.prototype.slice.call(cardEl.querySelectorAll("[data-demo-panel]"));
    tabs.forEach(function (tab) {
      var on = Number(tab.getAttribute("data-demo-tab")) === index;
      tab.setAttribute("aria-selected", on ? "true" : "false");
      tab.tabIndex = on ? 0 : -1;
      if (on && focusTab) tab.focus();
    });
    panels.forEach(function (panel) {
      panel.hidden = Number(panel.getAttribute("data-demo-panel")) !== index;
    });
  }

  /* ------------------------------------------------------------- events */
  logEl.addEventListener("click", function (event) {
    var target = event.target;
    if (!target || !target.closest) return;
    var demoTab = target.closest("[data-demo-tab]");
    if (demoTab) {
      var demoCardEl = demoTab.closest(".card-demo");
      if (demoCardEl) switchDemoTab(demoCardEl, Number(demoTab.getAttribute("data-demo-tab")), false);
      return;
    }
    var download = target.closest("[data-download]");
    if (download) {
      downloadFile(download.getAttribute("data-export-key"), download.getAttribute("data-file-name"));
      return;
    }
    var sender = target.closest("[data-send]");
    if (sender) {
      sendText(sender.getAttribute("data-send"));
    }
  });

  logEl.addEventListener("keydown", function (event) {
    var target = event.target;
    if (!target || !target.closest) return;
    var tab = target.closest("[data-demo-tab]");
    if (!tab) return;
    var key = event.key;
    if (key !== "ArrowLeft" && key !== "ArrowRight" && key !== "Home" && key !== "End") return;
    var demoCardEl = tab.closest(".card-demo");
    if (!demoCardEl) return;
    var tabs = Array.prototype.slice.call(demoCardEl.querySelectorAll("[data-demo-tab]"));
    var current = Number(tab.getAttribute("data-demo-tab"));
    var next = current;
    if (key === "ArrowLeft") next = (current + tabs.length - 1) % tabs.length;
    if (key === "ArrowRight") next = (current + 1) % tabs.length;
    if (key === "Home") next = 0;
    if (key === "End") next = tabs.length - 1;
    event.preventDefault();
    switchDemoTab(demoCardEl, next, true);
  });

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    sendText(input.value);
  });

  input.addEventListener("input", autoGrow);
  input.addEventListener("compositionstart", function () { composing = true; });
  input.addEventListener("compositionend", function () { composing = false; });
  input.addEventListener("keydown", function (event) {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing && !composing) {
      event.preventDefault();
      if (!busy) sendText(input.value);
    }
  });

  jp1Btns.forEach(function (btn) {
    btn.addEventListener("click", function () {
      if (busy) return;
      sendText(JP1_MSG[btn.getAttribute("data-jp1")]);
    });
  });
  fwBtns.forEach(function (btn) {
    btn.addEventListener("click", function () {
      if (busy) return;
      sendText(FW_MSG[btn.getAttribute("data-fw")]);
    });
  });

  wbDemo.addEventListener("click", function () {
    if (!busy) sendText("先看四步演示");
  });
  wbReset.addEventListener("click", resetConversation);

  function openDialog(dialog) {
    if (!dialog) return;
    if (typeof dialog.showModal === "function") dialog.showModal();
    else dialog.setAttribute("open", "");
  }
  function closeDialog(dialog) {
    if (!dialog) return;
    if (typeof dialog.close === "function") dialog.close();
    else dialog.removeAttribute("open");
  }

  document.getElementById("help-open").addEventListener("click", function () { openDialog(helpDialog); });
  wbPins.addEventListener("click", function () {
    pinsDialogTable.innerHTML = pinsTableHtml();
    openDialog(pinsDialog);
  });

  document.addEventListener("click", function (event) {
    var target = event.target;
    if (!target || !target.closest) return;
    var closer = target.closest("[data-close-dialog]");
    if (closer) {
      closeDialog(closer.closest("dialog"));
      return;
    }
    var dialogSend = target.closest("[data-dialog-send]");
    if (dialogSend) {
      var dlg = dialogSend.closest("dialog");
      closeDialog(dlg);
      sendText(dialogSend.getAttribute("data-dialog-send"));
      return;
    }
    if (target.tagName === "DIALOG") {
      closeDialog(target);
    }
  });

  [helpDialog, pinsDialog].forEach(function (dialog) {
    if (!dialog) return;
    dialog.addEventListener("click", function (event) {
      if (event.target === dialog) closeDialog(dialog);
    });
  });

  /* ------------------------------------------------------------- boot */
  function init() {
    pinsDialogTable.innerHTML = pinsTableHtml();
    appendBotMessage(engine.greeting());
    updateWorkbench(engine.getView());
    autoGrow();
    scrollBottom(true);
    if (!SETTINGS.instant && window.matchMedia("(min-width: 1100px) and (pointer: fine)").matches) {
      input.focus({ preventScroll: true });
    }
  }

  window.__chipPilot = {
    data: DATA,
    engine: engine,
    send: function (text) { sendText(text); },
    reset: resetConversation,
    getView: function () { return engine.getView(); },
    isBusy: function () { return busy; },
    openHelp: function () { openDialog(helpDialog); },
    openPins: function () { pinsDialogTable.innerHTML = pinsTableHtml(); openDialog(pinsDialog); },
    download: downloadFile,
  };

  init();
})();
