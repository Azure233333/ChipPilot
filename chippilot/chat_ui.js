/* ChipPilot 芯航 v1.2 — reconciliation + chat + hardware bridge UI. All content escapes before markup. */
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
  var wbModelTag = document.getElementById("wb-model-tag");
  var connPill = document.getElementById("conn-pill");
  var connText = document.getElementById("conn-text");
  var connAction = document.getElementById("conn-action");
  var hwCard = document.getElementById("hw-card");
  var hwStateText = document.getElementById("hw-state-text");
  var hwDetail = document.getElementById("hw-detail");
  var hwDetect = document.getElementById("hw-detect");
  var hwPort = document.getElementById("hw-port");
  var hwMeasure = document.getElementById("hw-measure");
  var hwDiagnose = document.getElementById("hw-diagnose");
  var aiToggle = document.getElementById("ai-toggle");
  var aiStateText = document.getElementById("ai-state-text");
  var aiHelpToggle = document.getElementById("ai-help-toggle");
  var aiHelpState = document.getElementById("ai-help-state");
  var composerNote = document.getElementById("composer-note");
  var aiConfigOpen = document.getElementById("ai-config-open");
  var aiDialog = document.getElementById("ai-dialog");
  var aiForm = document.getElementById("ai-form");
  var aiProviderSelect = document.getElementById("ai-provider-select");
  var aiApiKey = document.getElementById("ai-api-key");
  var aiModelInput = document.getElementById("ai-model-input");
  var aiBaseUrlInput = document.getElementById("ai-base-url-input");
  var aiDialogStatus = document.getElementById("ai-dialog-status");
  var aiDialogStatic = document.getElementById("ai-dialog-static");
  var aiStaticActions = document.getElementById("ai-static-actions");
  var aiSaveBtn = document.getElementById("ai-save-btn");
  var aiClearBtn = document.getElementById("ai-clear-btn");
  var aiKeyHint = document.getElementById("ai-key-hint");
  var aiBaseHint = document.getElementById("ai-base-hint");
  var mcuToggle = document.getElementById("mcu-toggle");
  var mcuDialog = document.getElementById("mcu-dialog");
  var mcuGrid = document.getElementById("mcu-grid");
  var mcuNote = document.getElementById("mcu-note");
  var mcuFocusLabel = document.getElementById("mcu-focus-label");
  var mcuAskBtn = document.getElementById("mcu-ask-btn");
  var mcuClearBtn = document.getElementById("mcu-clear-btn");
  var mcuOpenHelp = document.getElementById("mcu-open-help");
  var reviewOpen = document.getElementById("review-open");
  var reviewOpenHelp = document.getElementById("review-open-help");
  var reviewDialog = document.getElementById("review-dialog");
  var reviewForm = document.getElementById("review-form");
  var reviewPath = document.getElementById("review-path");
  var reviewStartBtn = document.getElementById("review-start-btn");
  var reviewStatus = document.getElementById("review-status");
  var reviewReport = document.getElementById("review-report");
  var reviewAskBtn = document.getElementById("review-ask-btn");
  var reviewClearBtn = document.getElementById("review-clear-btn");
  var reviewStatic = document.getElementById("review-static");
  var reviewStaticActions = document.getElementById("review-static-actions");
  var reviewPickFiles = document.getElementById("review-pick-files");
  var reviewPickFolder = document.getElementById("review-pick-folder");
  var reviewFileInput = document.getElementById("review-file-input");
  var reviewFolderInput = document.getElementById("review-folder-input");
  var reviewDrop = document.getElementById("review-drop");
  var lcedaStrip = document.getElementById("lceda-strip");
  var lcedaStripText = document.getElementById("lceda-strip-text");
  var lcedaDot = document.getElementById("lceda-dot");
  var lcedaRefresh = document.getElementById("lceda-refresh");
  var lcedaOpen = document.getElementById("lceda-open");
  var lcedaOpenHelp = document.getElementById("lceda-open-help");
  var lcedaDialog = document.getElementById("lceda-dialog");
  var lcedaCliStrip = document.getElementById("lceda-cli-strip");
  var lcedaCliStripText = document.getElementById("lceda-cli-strip-text");
  var lcedaCliDot = document.getElementById("lceda-cli-dot");
  var lcedaCliRefresh = document.getElementById("lceda-cli-refresh");
  var lcedaOpenReconcile = document.getElementById("lceda-open-reconcile");
  var reconcileBox = document.getElementById("reconcile-box");
  var reconcileHwPath = document.getElementById("reconcile-hw-path");
  var reconcileHwPick = document.getElementById("reconcile-hw-pick");
  var reconcileNetInput = document.getElementById("reconcile-net-input");
  var reconcileStartBtn = document.getElementById("reconcile-start-btn");
  var reconcileStatus = document.getElementById("reconcile-status");
  var reconcileMcu = document.getElementById("reconcile-mcu");
  var exampleReport = document.getElementById("pin-example-report");
  var lastNetlist = null;
  var heroReconcile = document.getElementById("hero-reconcile");
  var heroDemo = document.getElementById("hero-demo");

  var params = new URLSearchParams(window.location.search);
  var SETTINGS = {
    instant: params.has("instant") || window.matchMedia("(prefers-reduced-motion: reduce)").matches,
    reduceMotion: window.matchMedia("(prefers-reduced-motion: reduce)").matches,
  };
  if (SETTINGS.instant) document.documentElement.classList.add("instant");

  var LIVE_INFO = window.__CHIP_LIVE__ || null;
  var hardware = {
    live: !!LIVE_INFO,
    token: (LIVE_INFO && LIVE_INFO.token) || "",
    state: LIVE_INFO ? "ready" : "offline",
    busyKind: null,
    lastResult: null,
    lastAction: null,
    error: null,
  };
  var AI_INFO = (LIVE_INFO && LIVE_INFO.ai) || null;
  var ai = {
    available: !!(AI_INFO && AI_INFO.enabled),
    provider: (AI_INFO && AI_INFO.provider) || "",
    label: (AI_INFO && AI_INFO.label) || "",
    model: (AI_INFO && AI_INFO.model) || "",
    enabled: !!(AI_INFO && AI_INFO.enabled && AI_INFO.chatEnabled!==false),
    revision: AI_INFO?.revision || "",
    busy: false,
    lastError: null,
  };
  var AI_DEFAULTS = {
    deepseek: { model: "deepseek-flash", base: "https://api.deepseek.com", keyHint: "必填；只保存在本机进程内存", keyOptional: false },
    openai: { model: "gpt-4o-mini", base: "https://api.openai.com/v1", keyHint: "必填；只保存在本机进程内存", keyOptional: false },
    ollama: { model: "qwen2.5:7b", base: "http://127.0.0.1:11434/v1", keyHint: "可选；本机 Ollama 通常不需要", keyOptional: true },
    compatible: { model: "", base: "", keyHint: "可留空（若服务不需要鉴权）", keyOptional: true },
  };
  var mcuFocusId = "";
  var currentReview = null;
  var currentReviewSource = null;
  var reviewRunning = false;
  var lcedaStatusInfo = null;
  var lcedaStatusLoading = false;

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
  var currentAiStream = null;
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
    return STATE_LABEL[state] || "待选择";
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

  /* ------------------------------------------------------------- hardware intents */
  function hc(label, text) {
    return { label: label, text: text || label };
  }

  function shortPort(port) {
    port = String(port || "");
    if (port.indexOf("socket://") === 0) return "TCP " + port.split(":").pop();
    return port;
  }

  function clearReading() {
    hardware.lastResult = hardware.lastAction = hardware.error = null;
    hardware.state = hardware.live ? "ready" : "offline";
  }

  function updatePorts(ports) {
    if (!LIVE_INFO || LIVE_INFO.serialPort) return;
    var selected = hwPort.value;
    var choices = ports.filter(function (p) { return LIVE_INFO.allPorts || p.kind !== "bluetooth"; });
    hwPort.replaceChildren(new Option(choices.length ? "自动选择串口" : "未发现可用串口", ""));
    choices.forEach(function (p) { hwPort.add(new Option(p.port + " · " + p.description, p.port)); });
    if (selected && !choices.some(function (p) { return p.port === selected; })) {
      hwPort.add(new Option(selected + " · 已断开", selected));
    }
    hwPort.value = selected;
    hwPort.hidden = false;
    var last = hardware.lastResult;
    if (last && last.found && !choices.some(function (p) { return p.port === last.port; })) clearReading();
  }

  hwPort.addEventListener("change", function () {
    clearReading();
    updateHardwareUI();
    updateWorkbench(engine.getView());
  });

  function hwRequest(action) {
    return new Promise(function (resolve, reject) {
      var controller = window.AbortController ? new AbortController() : null;
      var timer = window.setTimeout(function () {
        if (controller) controller.abort();
      }, 20000);
      fetch("/api/hardware/" + action, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-ChipPilot-Token": hardware.token },
        body: JSON.stringify(action !== "diagnose" && hwPort.value ? { port: hwPort.value } : {}),
        signal: controller ? controller.signal : undefined,
      }).then(function (response) {
        return response.json().catch(function () { return {}; }).then(function (payload) {
          if (!response.ok || !payload.ok) throw new Error(payload.error || ("HTTP " + response.status));
          return payload.result;
        });
      }).then(function (result) {
        window.clearTimeout(timer);
        resolve(result);
      }).catch(function (err) {
        window.clearTimeout(timer);
        reject(err);
      });
    });
  }

  function aiPrompt(raw) {
    var t = String(raw || "").trim();
    if (!t) return null;
    var m = t.match(/^(?:问\s*AI|请?\s*让\s*AI)\s*[：:，,]?\s*(.+)$/i);
    if (!m) m = t.match(/^AI\s*[：:]\s*(.+)$/i);
    if (!m || !m[1].trim()) return null;
    return { raw: t, question: m[1].trim() };
  }

  function aiRequest(payload) {
    return new Promise(function (resolve, reject) {
      var controller = window.AbortController ? new AbortController() : null;
      var timer = window.setTimeout(function () {
        if (controller) controller.abort();
      }, 60000);
      fetch("/api/ai/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-ChipPilot-Token": hardware.token },
        body: JSON.stringify(payload),
        signal: controller ? controller.signal : undefined,
      }).then(function (response) {
        return response.json().catch(function () { return {}; }).then(function (body) {
          if (!response.ok || !body.ok) throw new Error(body.error || ("HTTP " + response.status));
          return body.result;
        });
      }).then(function (result) {
        window.clearTimeout(timer);
        resolve(result);
      }).catch(function (err) {
        window.clearTimeout(timer);
        reject(err);
      });
    });
  }

  function aiStreamRequest(payload, handlers, controller) {
    handlers = handlers || {};
    return new Promise(function (resolve, reject) {
      var settled = false;
      var reader = null;
      var timer = window.setTimeout(function () {
        if (controller) { try { controller.abort(); } catch (err) {} }
      }, 180000);
      function finish(fn, value) {
        if (settled) return;
        settled = true;
        window.clearTimeout(timer);
        fn(value);
      }
      function cancelReader() {
        try {
          if (reader && reader.cancel) {
            var pendingCancel = reader.cancel();
            if (pendingCancel && pendingCancel.catch) pendingCancel.catch(function () {});
          }
        } catch (err) {}
      }
      fetch("/api/ai/chat/stream", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Accept": "text/event-stream",
          "X-ChipPilot-Token": hardware.token,
        },
        body: JSON.stringify(payload),
        signal: controller ? controller.signal : undefined,
      }).then(function (response) {
        if (!response.ok) {
          return response.json().catch(function () { return {}; }).then(function (body) {
            throw new Error(body.error || ("HTTP " + response.status));
          });
        }
        if (!response.body || !response.body.getReader || !window.TextDecoder) {
          throw new Error("当前浏览器不支持流式读取，请使用较新的 Edge 或 Chrome。");
        }
        reader = response.body.getReader();
        var decoder = new TextDecoder("utf-8");
        var buffer = "";
        var sawDone = false;
        function parseEvent(part) {
          var lines = String(part || "").split(/\r?\n/);
          var dataLines = [];
          lines.forEach(function (line) {
            if (line.indexOf("data:") === 0) dataLines.push(line.slice(5).replace(/^ /, ""));
          });
          if (!dataLines.length) return;
          var raw = dataLines.join("\n").trim();
          if (!raw) return;
          var ev;
          try { ev = JSON.parse(raw); } catch (err) { return; }
          if (!ev || typeof ev !== "object") return;
          if (ev.type === "start") {
            if (handlers.onStart) handlers.onStart(ev);
          } else if (ev.type === "reasoning") {
            if (handlers.onReasoning) handlers.onReasoning(String(ev.text || ""));
          } else if (ev.type === "delta") {
            if (handlers.onDelta) handlers.onDelta(String(ev.text || ""));
          } else if (ev.type === "done") {
            sawDone = true;
            if (handlers.onDone) handlers.onDone(ev);
          } else if (ev.type === "error") {
            throw new Error(ev.error || "AI 流式服务返回错误。");
          }
        }
        function handlePart(part) {
          if (part && part.trim()) parseEvent(part);
        }
        function pump() {
          return reader.read().then(function (chunk) {
            if (chunk.done) {
              buffer += decoder.decode();
              buffer.split(/\r?\n\r?\n/).forEach(handlePart);
              if (settled) return;
              if (!sawDone) throw new Error("AI 流式响应提前结束。");
              finish(resolve, { done: true });
              return;
            }
            buffer += decoder.decode(chunk.value, { stream: true });
            var parts = buffer.split(/\r?\n\r?\n/);
            buffer = parts.pop();
            parts.forEach(handlePart);
            if (settled) { cancelReader(); return; }
            return pump();
          });
        }
        return pump();
      }).catch(function (err) {
        if (settled) return;
        cancelReader();
        finish(reject, err);
      });
    });
  }

  function ensureAiStreamCard(state) {
    if (!state || state.row) return;
    clearTyping();
    state.row = appendBotMessage({
      text: "",
      cards: [{
        kind: "ai",
        text: "",
        model: state.model || ai.model,
        provider: state.provider || ai.label || ai.provider,
      }],
      suggestions: [],
    });
    state.el = state.row.querySelector(".card-ai");
    if (!state.el) return;
    state.el.classList.add("is-streaming");
    state.body = state.el.querySelector("[data-ai-body]");
    state.thinking = state.el.querySelector("[data-ai-thinking]");
    state.thinkingBody = state.el.querySelector("[data-ai-thinking-body]");
    state.thinkingLabel = state.el.querySelector("[data-ai-thinking-label]");
    state.status = state.el.querySelector("[data-ai-status]");
    state.statusText = state.el.querySelector("[data-ai-status-text]");
    state.stopBtn = state.el.querySelector("[data-ai-stop]");
    updateAiCardMeta(state.el, state.model || ai.model, state.provider || ai.label || ai.provider);
    if (state.status) state.status.hidden = false;
    setAiStreamStatus(state, "正在思考…");
    scrollBottom();
  }

  function setAiStreamStatus(state, text, kind) {
    if (!state || !state.status) return;
    var ended = kind === "stopped" || kind === "error" || kind === "done";
    state.status.hidden = false;
    state.status.classList.toggle("is-stopped", kind === "stopped");
    state.status.classList.toggle("is-error", kind === "error");
    state.status.classList.toggle("is-live", !ended);
    if (state.statusText) state.statusText.textContent = text || "";
    if (state.stopBtn) {
      state.stopBtn.hidden = ended;
      state.stopBtn.disabled = ended;
    }
  }

  function paintAiStream(state) {
    if (!state || !state.el) return;
    if (state.body && state.text !== state.paintedText) {
      state.body.innerHTML = richText(state.text);
      state.paintedText = state.text;
    }
    if (state.thinking && state.reasoning) {
      state.thinking.hidden = false;
      if (state.thinkingBody) {
        state.thinkingBody.textContent = state.reasoning;
        state.thinkingBody.scrollTop = state.thinkingBody.scrollHeight;
      }
    }
    var live = state.status && !state.status.hidden && state.status.classList.contains("is-live");
    if (live && state.statusText) {
      if (state.text) state.statusText.textContent = "正在生成回答… " + state.text.length + " 字";
      else if (state.reasoning) state.statusText.textContent = "正在思考… " + state.reasoning.length + " 字";
    }
  }

  function scheduleAiStreamPaint(state) {
    if (!state || state.paintQueued) return;
    state.paintQueued = true;
    window.requestAnimationFrame(function () {
      state.paintQueued = false;
      paintAiStream(state);
      autoFollowStream(false);
    });
  }

  function autoFollowStream(force) {
    var near = force || (logEl.scrollHeight - logEl.scrollTop - logEl.clientHeight) < 180;
    if (!near) return;
    window.requestAnimationFrame(function () {
      try { logEl.scrollTop = logEl.scrollHeight; } catch (err) {}
    });
  }

  function stopAiStream() {
    if (!currentAiStream || currentAiStream.stopped) return;
    currentAiStream.stopped = true;
    if (currentAiStream.status) {
      currentAiStream.status.classList.remove("is-error", "is-stopped");
      currentAiStream.status.classList.add("is-live");
    }
    if (currentAiStream.statusText) currentAiStream.statusText.textContent = "正在停止…";
    if (currentAiStream.stopBtn) {
      currentAiStream.stopBtn.disabled = true;
      currentAiStream.stopBtn.hidden = true;
    }
    try { if (currentAiStream.controller) currentAiStream.controller.abort(); } catch (err) {}
  }

  function finalizeAiDone(state, fallbackReply) {
    var result = state.result || {};
    state.text = String(result.reply || state.text || "");
    state.model = result.model || state.model || ai.model;
    state.provider = result.label || result.provider || state.provider || ai.label;
    ensureAiStreamCard(state);
    if (state.el) state.el.classList.remove("is-streaming");
    paintAiStream(state);
    if (state.el) updateAiCardMeta(state.el, state.model, state.provider);
    if (state.thinking) {
      state.thinking.open = false;
      state.thinking.hidden = !state.reasoning;
      if (state.thinkingLabel) state.thinkingLabel.textContent = "思考过程（模型推理）";
    }
    if (state.status) state.status.hidden = true;
    if (state.stopBtn) state.stopBtn.hidden = true;
    var suggestions = fallbackReply && fallbackReply.suggestions && fallbackReply.suggestions.length
      ? fallbackReply.suggestions : defaultAiSuggestions();
    appendSuggestions(state.row, suggestions);
    ai.busy = false;
    clearTyping();
    setBusy(false);
    updateWorkbench(engine.getView());
    updateAIUI();
    scrollNewReply(state.row);
  }

  function finalizeAiStopped(state, fallbackReply) {
    clearTyping();
    ai.busy = false;
    if (!state.row) {
      var stoppedRow = appendBotMessage({
        text: "已停止生成，尚未收到 AI 回答。",
        cards: [],
        suggestions: fallbackReply && fallbackReply.suggestions && fallbackReply.suggestions.length
          ? fallbackReply.suggestions : defaultAiSuggestions(),
      });
      setBusy(false);
      updateWorkbench(engine.getView());
      updateAIUI();
      scrollNewReply(stoppedRow);
      toast("已停止生成");
      return;
    }
    state.el.classList.remove("is-streaming");
    paintAiStream(state);
    if (state.thinking) {
      state.thinking.open = false;
      state.thinking.hidden = !state.reasoning;
      if (state.thinkingLabel) state.thinkingLabel.textContent = "思考过程（模型推理）";
    }
    setAiStreamStatus(state, (state.text || state.reasoning) ? "已停止生成 · 已保留当前内容" : "已停止生成", "stopped");
    var suggestions = fallbackReply && fallbackReply.suggestions && fallbackReply.suggestions.length
      ? fallbackReply.suggestions : defaultAiSuggestions();
    appendSuggestions(state.row, suggestions);
    setBusy(false);
    updateWorkbench(engine.getView());
    updateAIUI();
    scrollNewReply(state.row);
    toast("已停止生成 · 当前内容保留在对话里");
  }

  function failAiStream(state, fallbackReply, reason) {
    ai.busy = false;
    clearTyping();
    if (state && state.row) {
      state.el.classList.remove("is-streaming");
      paintAiStream(state);
      if (state.thinking) {
        state.thinking.open = false;
        state.thinking.hidden = !state.reasoning;
        if (state.thinkingLabel) state.thinkingLabel.textContent = "思考过程（模型推理）";
      }
      setAiStreamStatus(state, "生成中断：" + reason, "error");
      var suggestions = fallbackReply && fallbackReply.suggestions && fallbackReply.suggestions.length
        ? fallbackReply.suggestions : defaultAiSuggestions();
      appendSuggestions(state.row, suggestions);
      var extra = null;
      if (fallbackReply) {
        extra = appendBotMessage({
          text: "先给你规则回复：\n\n" + (fallbackReply.text || ""),
          cards: fallbackReply.cards || [],
          suggestions: [],
        });
      }
      setBusy(false);
      updateWorkbench(engine.getView());
      updateAIUI();
      scrollNewReply(extra || state.row);
      return;
    }
    var failText = "AI 解释没有成功：**" + reason + "**。";
    var cards = [];
    if (fallbackReply) {
      failText += "\n\n先给你规则回复：\n\n" + (fallbackReply.text || "");
      cards = fallbackReply.cards || [];
    } else {
      failText += "\n\n规则对话仍可使用。请检查 AI 服务是否启动、模型名与 API Key 是否正确，或点右上角「?」查看配置说明。";
    }
    var failRow = appendBotMessage({
      text: failText,
      cards: cards,
      suggestions: fallbackReply ? (fallbackReply.suggestions || []) : aiOffSuggestions(),
    });
    setBusy(false);
    updateWorkbench(engine.getView());
    updateAIUI();
    scrollNewReply(failRow);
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
      parts.push('<path d="M' + x + ' 20v88" stroke="#d7e4fa" stroke-width="1"/>' +
        '<text x="' + (x + 21) + '" y="14" text-anchor="middle">' + (i + 1) + "</text>");
    }
    [
      { ch: 0, label: "输出", base: 54, color: "#1269e6" },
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
      '<div class="welcome-step"><span class="welcome-num">01</span><div><b>选择接法</b><p>1–2 接 PB1，2–3 接 PA7。</p></div></div>' +
      '<div class="welcome-step"><span class="welcome-num">02</span><div><b>核对引脚</b><p>对比回环路径和固件读脚。</p></div></div>' +
      '<div class="welcome-step"><span class="welcome-num">03</span><div><b>确认差异</b><p>确认后再生成 cp_map.h。</p></div></div>';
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

  function diagnosisCard(result) {
    var el = document.createElement("div");
    el.className = "card card-hardware card-diagnosis";
    var r = result || {};
    var ports = r.ports || [];
    var probes = r.probes || [];
    var advice = r.advice || (r.diagnosis && r.diagnosis.advice) || [];
    var html = '<div class="card-top"><span class="card-kicker">连接诊断 / PORT &amp; PROBE CHECK</span><span class="badge is-warn">' + esc(r.title || "只读诊断") + "</span></div>" +
      '<p class="hw-fail-msg">' + esc(r.message || "没有可用的串口或调试器。") + "</p>";
    if (ports.length) {
      html += '<ul class="hw-ports"><li>串口：' + ports.map(function (p) {
        return "<code>" + esc(p.port) + "</code> " + esc(p.description || p.name || "") + " [" + esc(p.kind) + "]";
      }).join("；") + "</li></ul>";
    } else {
      html += '<ul class="hw-ports"><li>串口：没有发现任何串口。</li></ul>';
    }
    if (probes.length) {
      html += '<ul class="hw-ports">' + probes.map(function (p) {
        return "<li>调试器：<b>" + esc(p.label || p.kind) + "</b> · " + esc(p.name || "未命名") +
          " · VID:PID " + esc(p.vid || "?") + ":" + esc(p.pid || "?") +
          " · 虚拟串口：" + (p.has_comport ? "有" : "无") + "</li>";
      }).join("") + "</ul>";
    }
    if (advice.length) {
      html += '<div class="hw-tip"><b>下一步</b><ul class="hw-advice">' + advice.map(function (x) {
        return "<li>" + esc(x) + "</li>";
      }).join("") + "</ul></div>";
    }
    html += '<div class="card-foot"><span>只读诊断 · 不打开/烧录调试器</span><span>ST-Link 的 SWD 不是串口</span></div>';
    el.innerHTML = html;
    return el;
  }

  function hardwareCard(card) {
    var el = document.createElement("div");
    el.className = "card card-hardware";
    var r = card.result || {};
    var action = card.action || (r.measured ? "measure" : "detect");

    if (!r.found) {
      var extra = "";
      if ((r.candidates || []).length) {
        extra += "<li>已尝试：" + r.candidates.map(function (c) { return esc(shortPort(c.port)); }).join("、") + "</li>";
      }
      if ((r.skipped || []).length) {
        extra += "<li>已跳过：" + r.skipped.map(function (c) { return esc(shortPort(c.port)); }).join("、") + "（蓝牙串口默认跳过）</li>";
      }
      if ((r.errors || []).length) {
        extra += "<li>最后错误：" + esc(r.errors[r.errors.length - 1].error || "未知") + "</li>";
      }
      if ((r.probes || []).length) {
        extra += "<li>发现调试器：" + r.probes.map(function (p) {
          return esc((p.name || p.kind) + " · " + (p.label || "") + " · " + (p.vid || "?") + ":" + (p.pid || "?") + " · 虚拟串口：" + (p.has_comport ? "有" : "无"));
        }).join("；") + "</li>";
      }
      var failTip = "确认 v0.3 串口固件已烧录，PA9 → USB-TTL 的 RX、PA10 → TTL 的 TX、GND 共地（3.3 V TTL）；关闭串口助手等占用端口的程序后重试。也可用 <code>python -B -m chippilot.live --serial-port COMx</code> 指定端口。";
      if (r.diagnosis && r.diagnosis.code === "stlink-no-serial") {
        failTip = "ST-Link 是 SWD 调试/烧录器，不是串口。请保留它用于烧录，并另接 <b>USB-TTL</b> 到 PA9/PA10/GND（3.3V TTL）；点「连接诊断」看完整步骤。";
      }
      el.innerHTML =
        '<div class="card-top"><span class="card-kicker">实物检测 / SERIAL BRIDGE</span><span class="badge is-warn">' + (r.simulated ? "未发现模拟设备" : "未检测到实物") + '</span></div>' +
        '<p class="hw-fail-msg">' + esc(r.message || "没有检测到 ChipPilot 实物。") + "</p>" +
        (extra ? '<ul class="hw-ports">' + extra + "</ul>" : "") +
        '<div class="hw-tip">' + failTip + "</div>" +
        '<div class="card-foot"><span>没有设备回复时不伪造结果</span><span>不烧录 · 不改固件</span></div>';
      return el;
    }

    var d = r.device || {};
    var scan = r.scan || {};
    var meas = r.measured || null;
    var route = scan.route || "unknown";
    var routeValid = scan.valid === true;
    var routeLabel = route === "1-2" ? "1-2 → PB1" :
      route === "2-3" ? "2-3 → PA7" :
      route === "open" ? "open · 断路" :
      route === "both" ? "异常：PB1 与 PA7 都跟随" :
      route === "uncertain" ? "不确定（读数混杂）" : String(route);
    var sim = !!r.simulated;
    var badgeHtml = sim ? '<span class="badge is-blue">模拟设备（非实物）</span>' : '<span class="badge is-pass">已连接实物</span>';
    var html =
      '<div class="card-top"><span class="card-kicker">' + (sim ? "实物检测 / 协议模拟" : "实物检测 / 串口回读") + "</span>" + badgeHtml + "</div>" +
      '<div class="hw-device-head"><div class="hw-device-name">' + esc(d.name || "ChipPilot-F103-R1") + "</div>" +
      '<div class="hw-device-meta">' + esc(shortPort(r.port)) + " · " + esc(d.mcu || "STM32F103C8T6") + " · FW " + esc(d.firmware || "?") + "</div></div>" +
      '<p class="hw-device-uid">UID ' + esc(d.uid || "—") + " · 固件读取脚 <code>" + esc(d.input || "?") + "</code></p>" +
      '<div class="hw-scan-grid">' +
        '<div class="hw-scan-cell ' + (routeValid ? "" : "is-warn") + '"><small>JP1 ' + (sim ? "模拟扫描" : "串口扫描") + '</small><b>' + esc(routeLabel) + "</b><span>" +
          (routeValid ? "PB0 激励下读取 PB1 / PA7 的跟随结果" : "未自动同步实验台；请先断电检查 JP1 与 R3") + "</span></div>" +
        '<div class="hw-scan-cell"><small>采样计数</small><b>PB1 ' + esc(scan.pb1High) + " / PA7 " + esc(scan.pa7High) + " · " + esc(scan.rounds) + " 轮</b><span>" +
          (scan.countsConsistent === false ? "设备回报与计数矛盾，暂停同步与回环" : "每轮输出拉高后的高电平读数次数") + "</span></div>" +
      "</div>";

    if (action === "measure") {
      if (meas) {
        var pass = meas.result === "CP_PASS";
        var comp = card.comparison;
        var compHtml;
        if (comp) {
          compHtml = '<span class="hw-compare ' + (comp.consistent ? "is-pass" : "is-warn") + '">' +
            (comp.consistent ? "与推演一致" : "与推演不一致") + "（推演 " + esc(comp.predictedResult) + " / " +
            esc(comp.predictedChecks) + " 次）</span>";
        } else {
          compHtml = '<span class="hw-compare">未与当前推演对照</span>';
        }
        html += '<div class="hw-measure-row ' + (pass ? "is-pass" : "is-warn") + '">' +
          '<span class="hw-measure-label">' + (sim ? "模拟回环" : "回环实测") + '</span>' +
          '<b class="verdict ' + (pass ? "is-pass" : "is-warn") + '">' + esc(meas.result) + "</b>" +
          '<span class="checks">' + esc(meas.checks) + " 次采样</span>" + compHtml + "</div>";
      } else {
        html += '<div class="hw-measure-row is-warn"><span class="hw-measure-label">回环实测</span><span class="hw-compare is-warn">没有取得有效的实测结果</span></div>';
      }
    }

    if (!routeValid) {
      html += '<p class="hw-note">未同步实验台，未启动回环。请先断电检查跳帽和 R3。</p>';
    }
    html += '<div class="card-foot"><span>' + (sim ? "来自模拟串口设备 · 非实物" : "来自真实串口回复") +
      "</span><span>不烧录 · 不改固件 · 记录来自设备</span></div>";
    el.innerHTML = html;
    var save = document.createElement("button");
    save.type = "button";
    save.className = "file-btn";
    save.textContent = "保存本次记录 JSON";
    save.addEventListener("click", function () {
      var snapshot = { simulated: sim, checkedAt: r.checkedAt, port: shortPort(r.port),
        device: { name: d.name, mcu: d.mcu, firmware: d.firmware, input: d.input },
        scan: scan, measured: meas, comparison: card.comparison };
      downloadBlob({ name: "ChipPilot-" + (sim ? "simulated" : "serial") + ".json",
        mime: "application/json", content: JSON.stringify(snapshot, null, 2) });
    });
    el.appendChild(save);
    return el;
  }

  function updateAiCardMeta(cardEl, model, provider) {
    if (!cardEl) return;
    var safeModel = model || "AI";
    var badge = cardEl.querySelector("[data-ai-badge]");
    if (badge) badge.textContent = "AI · " + safeModel;
    var note = cardEl.querySelector(".ai-note");
    if (note) {
      note.innerHTML = "由 <b>" + esc(provider || "AI 服务") + "</b> / <code>" + esc(safeModel) +
        "</code> 生成。AI 解释不是规则引擎结论或实测，可能出错；不能修改实验状态、导出或烧录。";
    }
    cardEl.setAttribute("data-ai-model", safeModel);
  }

  function aiCard(card) {
    var el = document.createElement("div");
    el.className = "card card-ai";
    var model = card.model || "AI";
    var provider = card.provider || "";
    el.innerHTML =
      '<div class="card-top"><span class="card-kicker">AI 软硬件助手 / OPTIONAL AI</span>' +
      '<span class="badge is-ai" data-ai-badge>AI · ' + esc(model) + "</span></div>" +
      '<details class="ai-thinking" data-ai-thinking hidden><summary><span data-ai-thinking-label>思考过程（模型推理）</span></summary><div class="ai-thinking-body" data-ai-thinking-body></div></details>' +
      '<div class="ai-body" data-ai-body>' + richText(card.text || "") + "</div>" +
      '<div class="ai-live-status" data-ai-status hidden><span class="typing-dots" aria-hidden="true"><i></i><i></i><i></i></span><span data-ai-status-text>AI 正在思考…</span><button type="button" class="ai-stop-btn" data-ai-stop>停止生成</button></div>' +
      '<p class="ai-note">由 <b>' + esc(provider || "AI 服务") + "</b> / <code>" + esc(model) +
      "</code> 生成。AI 解释不是规则引擎结论或实测，可能出错；不能修改实验状态、导出或烧录。</p>" +
      '<div class="card-foot"><span>可选 AI · 补充解释 / 知识问答</span><span>非规则结论 · 非实测</span></div>';
    el.setAttribute("data-ai-model", model);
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
      case "hardware": return hardwareCard(card);
      case "diagnosis": return diagnosisCard(card.result);
      case "ai": return aiCard(card);
      default: return null;
    }
  }

  /* ------------------------------------------------------------- messages */
  function suggestionsEl(list) {
    if (!list || !list.length) return null;
    var wrap = document.createElement("div");
    wrap.className = "suggestions";
    list.forEach(function (s) {
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "chip";
      btn.setAttribute("data-send", s.text);
      btn.textContent = s.label;
      wrap.appendChild(btn);
    });
    return wrap;
  }

  function appendSuggestions(row, list) {
    if (!row || !list || !list.length) return;
    var body = row.querySelector(".msg-body");
    if (!body || body.querySelector(".suggestions")) return;
    var wrap = suggestionsEl(list);
    if (wrap) body.appendChild(wrap);
  }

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
      var wrap = suggestionsEl(message.suggestions);
      body.appendChild(wrap);
    }
    row.appendChild(av);
    row.appendChild(body);
    logEl.appendChild(row);
    return row;
  }

  function showTyping(text) {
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
    bubble.innerHTML = '<span class="typing-dots" aria-hidden="true"><i></i><i></i><i></i></span><span>' +
      esc(text || "芯航正在看你的接法…") + "</span>";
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
      var anchor = row.querySelector(".card-hardware, .card-ai, .card-demo, .card-diff, .card-export, .card-analysis") || row;
      var aRect = anchor.getBoundingClientRect();
      var top = logEl.scrollTop + (aRect.top - logRect.top) - 12;
      logEl.scrollTo({ top: Math.max(0, top), behavior: behavior });
    });
  }

  /* ------------------------------------------------------------- workbench */
  function wireSvg(v) {
    const pos=v.jp1, read=v.reads, selected=pos==="1-2" ? 1 : pos==="2-3" ? 3 : 0;
    const input=selected===1 ? "PB1" : selected===3 ? "PA7" : pos==="open" ? "断路" : "未指定";
    const aria="PB0 经 R3（1 kΩ）到 JP1 的 2 脚，回环输入"+input+"，固件读 "+read;
    function line(y,n,name) {
      const on=selected===n, reading=read===name;
      return '<g class="pin-route'+(on?' connected':'')+(reading?' reading':'')+'" transform="translate(0 '+y+')">'+
        '<path d="M176 0H244" class="path-wire"/><circle class="io-port" cx="248" r="4"/>'+
        '<text x="262" y="-1" class="pin-name">'+name+'</text>'+
        (reading ? '<circle cx="266" cy="10" r="2.5" class="probe"/><text x="273" y="13" class="pin-detail">固件读</text>'
                 : '<text x="262" y="13" class="pin-detail">'+(n===1?'默认输入':'备用输入')+'</text>')+'</g>';
    }
    function pad(n,y) {
      return '<g transform="translate(172 '+y+')" class="socket'+(selected && (selected===n || n===2)?' linked':'')+'">'+
        '<circle r="5.7"/><text x="0" y="3.3" text-anchor="middle">'+n+'</text></g>';
    }
    return '<svg viewBox="0 0 324 104" role="img" aria-label="'+esc(aria)+'">'+
      '<g class="source'+(selected?' connected':'')+'">'+
        '<path d="M53 52H81M125 52H166" class="path-wire"/>'+
        '<circle cx="53" cy="52" r="4" class="io-port"/>'+
        '<text class="pin-name" x="5" y="50">PB0</text><text class="pin-detail" x="5" y="65">推挽输出</text>'+
        '<rect x="81" y="41" width="44" height="22" rx="4" class="resistor"/>'+
        '<text class="pin-detail" x="103" y="34" text-anchor="middle">R3</text>'+
        '<text class="resistor-label" x="103" y="56" text-anchor="middle">1 kΩ</text></g>'+
      line(19,1,"PB1")+line(85,3,"PA7")+
      '<rect x="159" y="6" width="26" height="92" rx="8" class="jp-housing"/>'+
      (selected ? '<rect class="link-bridge" x="162" y="'+(selected===1?9:42)+'" width="20" height="53" rx="6"/>' : '')+
      pad(1,19)+pad(2,52)+pad(3,85)+
      '<text class="pin-detail jp-name" x="194" y="56">JP1</text>'+
      (pos==="open" ? '<path class="broken-link" d="M144 28l10 10m0-10-10 10M144 64l10 10m0-10-10 10"/>' : '')+
      '</svg>';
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
      wbResult.textContent = "请选择 JP1 接法";
      wbStateBadge.textContent = "JP1";
      wbResultNote.textContent = "选择 JP1 和固件，检查回环信号能否被读到。";
    } else {
      wbResult.textContent = v.result;
      wbStateBadge.textContent = state === "CHANGE" ? "读错脚" : stateLabel(state);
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
    if (wbModelTag) {
      var hwLast = hardware.lastResult;
      var hwFound = hwLast && hwLast.found && hwLast.scan.valid &&
        hwLast.scan.route === v.jp1 && hwLast.device.input === v.reads;
      wbModelTag.textContent = !hwFound ? "软件模型 · 未实测" : hwLast.simulated ? "模拟设备 · 非实物"
        : hwLast.measured ? "软件推演 · 已对照实物" : "软件推演 · 已读取实物";
    }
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
    updateHardwareUI();
    updateAIUI();
    updateMcuUI();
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
    clearReading();
    if (pendingTimer) {
      window.clearTimeout(pendingTimer);
      pendingTimer = null;
    }
    clearTyping();
    setBusy(false);
    logEl.innerHTML = "";
    (result.replies || []).forEach(appendBotMessage);
    addWelcomeHardwareChip();
    addWelcomeAiChip();
    updateWorkbench(engine.getView());
    scrollBottom(true);
  }

  function sendText(raw) {
    if (busy) return;
    var text = String(raw == null ? "" : raw).trim();
    if (!text) return;
    input.value = "";
    autoGrow();
    if (/^(?:建工程|生成工程|想法建工程|我想(?:要)?做|帮我做|我想(?:要)?设计|帮我设计|我要做)/.test(text)) {
      if(ideaBusy) {input.value=text;autoGrow();openIdea();return}
      openIdea(text.replace(/^(?:想法建工程|建工程|生成工程)[：:\s]*/,""));
      return;
    }
    var aiAsk = aiPrompt(text);
    if (aiAsk) {
      runAiIntent(aiAsk.raw, aiAsk.question, null);
      return;
    }
    var hwKind = Core.hardwareIntent(text, LIVE_INFO && LIVE_INFO.simulated);
    if (hwKind) {
      runHardwareIntent(text, hwKind);
      return;
    }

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
    var firstReply = result.replies[0];
    if (firstReply && firstReply.aiCandidate && ai.available && ai.enabled) {
      runAiIntent(text, text, firstReply);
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
    clearReading();
    setBusy(false);
    logEl.innerHTML = "";
    input.value = "";
    autoGrow();
    appendBotMessage(engine.greeting());
    addWelcomeHardwareChip();
    addWelcomeAiChip();
    updateWorkbench(engine.getView());
    scrollBottom(true);
    if (window.matchMedia("(min-width: 1021px) and (pointer: fine)").matches) {
      input.focus({ preventScroll: true });
    }
  }

  /* ------------------------------------------------------------- hardware flow */
  function addWelcomeHardwareChip() {
    var wrap = logEl.querySelector(".msg.bot .suggestions");
    if (!wrap || wrap.querySelector('[data-send="检测实物"]')) return;
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "chip";
    btn.setAttribute("data-send", "检测实物");
    btn.textContent = LIVE_INFO && LIVE_INFO.simulated ? "检测模拟设备" : "检测实物";
    wrap.insertBefore(btn, wrap.firstChild);
  }

  function mergeSuggestions() {
    var out = [], seen = {};
    for (var i = 0; i < arguments.length; i++) {
      var list = arguments[i] || [];
      for (var j = 0; j < list.length; j++) {
        var s = list[j];
        if (!s || seen[s.text]) continue;
        seen[s.text] = true;
        out.push(s);
      }
    }
    return out;
  }

  function offlineHardwareMessage(kind) {
    if (kind === "guide") return hardwareGuideMessage();
    if (kind === "diagnose") {
      return {
        text: "当前页面是**离线演示模式**，不能读取串口或调试器列表。\n\n运行 `chat.cmd` 后点「连接诊断」，或在终端运行：\n\n`python -B -m chippilot.hardware --diagnose`\n\n它会列出 USB 串口与 ST-Link/DAPLink，并解释为什么没有串口（只读，不烧录）。",
        cards: [],
        suggestions: [hc("连接方法", "怎么连接实物？"), hc("先看四步演示", "先看四步演示")],
      };
    }
    return {
      text: "当前页面是**离线演示模式**，不能访问串口。\n\n要检测实物：关闭本页，双击项目根目录的 `chat.cmd`（或运行 `python -B -m chippilot.live`）启动本地实物桥，页面会自动重新打开。烧录 v0.3 串口固件、接好 USB-TTL 后，点「检测实物」或直接说「检测实物」即可。",
      cards: [],
      suggestions: [hc("连接方法", "怎么连接实物？"), hc("先看四步演示", "先看四步演示")],
    };
  }

  function hardwareGuideMessage() {
    return {
      text: "要检测实物，需要先把 **v0.3 串口固件**烧进 F103，并接好 **USB-TTL**；**ST-Link 不能直接当串口用**：\n\n- **ST-Link 的作用（SWD）**：用来烧录/调试，例如 Keil、STM32CubeProgrammer、pyOCD；接线 SWCLK→PA14、SWDIO→PA13、GND、3V3。普通 ST-Link/V2（如 PID 3748）没有虚拟串口；带 VCP 的 V2-1/V3 才可能有 COM 口，且仍需把 UART 接到 PA9/PA10。\n- **ChipPilot 检测走 UART**：用 USB-TTL（CH340/CP2102/FT232 等）——PA9(TX)→USB-TTL 的 RX，PA10(RX)→USB-TTL 的 TX，GND 共地；使用 3.3V TTL。PA9/PA10 需从开发板引出，先断电再接线。\n- **串口固件**：`firmware/src/cp_link.c` 使用 USART1（PA9/PA10），115200 8N1；v0.2 及更早固件不会响应。\n- **启动实物桥**：`chat.cmd`，点「检测实物」；如果没发现串口，点 **连接诊断**（或运行 `python -B -m chippilot.hardware --diagnose`），它会说明发现了 ST-Link/DAPLink 还是 USB-TTL、以及缺什么。\n- **检测范围**：设备标识、固件读取脚、JP1 实际接线、一次真实回环实测；**不会烧录、不会修改固件**。\n\n更完整的接线、故障排查和协议说明见 `docs/HARDWARE.md`。",
      cards: [],
      suggestions: [hc("检测实物", "检测实物"), hc("连接诊断", "连接诊断"), hc("先看四步演示", "先看四步演示")],
    };
  }

  function syncHardwareToEngine(result) {
    if (!result || !result.found || !result.scan || !result.scan.valid || !result.device) return null;
    var route = result.scan.route;
    if (route !== "1-2" && route !== "2-3" && route !== "open") return null;
    var input = result.device.input;
    var fwId = input === "PB1" ? "old" : input === "PA7" ? "new" : null;
    var synth = route === "open" ? "把跳帽拔掉，JP1 现在是 open"
      : route === "1-2" ? "JP1 接回 1-2 了" : "JP1 改到 2-3 了";
    if (fwId === "new") synth += "，改用新固件（读 PA7）";
    else if (fwId === "old") synth += "，固件还是旧版本（读 PB1）";
    try {
      var res = engine.submit(synth);
      var reply = res && res.replies && res.replies[0];
      if (!reply) return null;
      return { reply: reply, route: route, fwId: fwId, fwKnown: !!fwId, input: input };
    } catch (err) {
      console.error(err);
      return null;
    }
  }

  function compareWithPrediction(syncInfo, result) {
    if (!syncInfo || !syncInfo.fwKnown || !result || !result.measured) return null;
    var analysis = engine.getView().analysis;
    if (!analysis) return null;
    var meas = result.measured;
    return {
      consistent: analysis.prediction.result === meas.result && analysis.prediction.checks === meas.checks,
      predictedResult: analysis.prediction.result,
      predictedChecks: analysis.prediction.checks,
      measuredResult: meas.result,
      measuredChecks: meas.checks,
    };
  }

  function buildDiagnosisMessage(result) {
    result = result || {};
    return {
      text: "**连接诊断**：" + (result.message || "没有发现串口或调试器。"),
      cards: [{ kind: "diagnosis", result: result }],
      suggestions: [hc("再检测一次", "再检测一次"), hc("连接方法", "怎么连接实物？"), hc("先看四步演示", "先看四步演示")],
    };
  }

  function buildHardwareMessage(kind, result) {
    var isMeasure = kind === "measure";
    var action = isMeasure ? "measure" : "detect";
    result = result || {};
    var sim = !!result.simulated;
    var hardwareMsgCard = { kind: "hardware", action: action, result: result, comparison: null };
    var cards = [hardwareMsgCard];
    var suggestions = [];

    if (!result.found) {
      return {
        text: (isMeasure ? (sim ? "模拟设备没有返回可实测结果。" : "没有找到可实测的实物。")
          : (sim ? "没有检测到模拟设备。" : "没有检测到实物。")) + "\n\n" + (result.message || "没有设备回复。"),
        cards: cards,
        suggestions: [hc("连接诊断", "连接诊断"), hc("再检测一次", "再检测一次"), hc("连接方法", "怎么连接实物？")],
      };
    }

    var d = result.device || {};
    var scan = result.scan || {};
    var route = scan.route;
    var routeValid = scan.valid === true;
    var lead = (sim ? "已检测到模拟设备（非实物）：**" : "已检测到实物：**") + (d.name || "ChipPilot-F103-R1") + "**（" + shortPort(result.port) +
      " · FW " + (d.firmware || "?") + " · 读取脚 " + (d.input || "?") + "）。";

    if (!routeValid) {
      return {
        text: lead + "\n\n但 JP1 扫描结果是 **" + (route || "unknown") + "**（PB1 高 " +
          (scan.pb1High == null ? "?" : scan.pb1High) + " / PA7 高 " +
          (scan.pa7High == null ? "?" : scan.pa7High) +
          "），接线异常或读数不确定，**没有自动更新实验台**。先断电检查 JP1、R3 与接线。",
        cards: cards,
        suggestions: [hc("再检测一次", "再检测一次"), hc("连接方法", "怎么连接实物？"), hc("下一步怎么接？", "下一步怎么接？")],
      };
    }

    var syncInfo = syncHardwareToEngine(result);
    if (syncInfo) {
      lead += "\n\n" + (syncInfo.reply.text || "");
      cards = cards.concat(syncInfo.reply.cards || []);
      suggestions = isMeasure
        ? mergeSuggestions(syncInfo.reply.suggestions || [])
        : mergeSuggestions([hc(sim ? "运行模拟回环" : "运行实测", "运行实测")], syncInfo.reply.suggestions || []);
    } else {
      lead += "\n\n未能把这次扫描写入实验台，请重试。";
      suggestions = [hc("再检测一次", "再检测一次"), hc("连接方法", "怎么连接实物？")];
    }
    if (!syncInfo || !syncInfo.fwKnown) {
      lead += "\n\n固件读取脚为 **" + (d.input || "?") + "**，不在本版支持的 PB1 / PA7 映射内；没有自动切换固件版本，下方推演仍按原本声明的固件。";
    }

    var text = lead;
    if (isMeasure) {
      var meas = result.measured;
      if (meas) {
        var comparison = compareWithPrediction(syncInfo, result);
        hardwareMsgCard.comparison = comparison;
        var measureLead = (sim ? "模拟回环完成：" : "回环实测完成：") + "**" + meas.result + "**（" + meas.checks + " 次采样）。";
        if (comparison) {
          measureLead += comparison.consistent
            ? "与当前推演一致。"
            : "与当前推演**不一致**（推演为 " + comparison.predictedResult + " / " +
              comparison.predictedChecks + " 次）；先核对固件、供电与接线，不要只凭一次结果改脚。";
        } else {
          measureLead += "当前没有可用于对照的推演（接线或固件映射未同步）。";
        }
        text = measureLead + "\n\n" + text;
      } else {
        text = (sim ? "模拟设备没有返回有效的回环结果。" : "检测到实物，但没有取得有效的回环实测结果。") + "\n\n" + text;
      }
    }
    return { text: text, cards: cards, suggestions: suggestions };
  }

  function hardwareProgress(kind) {
    if (kind === "diagnose") return ["连接诊断中…", "正在读取串口与 USB 调试器列表（只读）…"];
    if (LIVE_INFO && LIVE_INFO.simulated) {
      return kind === "measure" ? ["模拟回环中…", "正在等待模拟设备返回回环结果…"]
        : ["模拟检测中…", "正在读取模拟设备标识与 JP1 接线…"];
    }
    return kind === "measure" ? ["实物实测中…", "正在等待实物运行回环实测并读取结果…"]
      : ["实物检测中…", "正在扫描串口、读取设备标识与 JP1 接线…"];
  }

  function updateHardwareUI() {
    if (!connPill || !hwCard) return;
    var state = hardware.state;
    var busyHw = state === "busy";
    var disabled = busy || busyHw;
    var last = hardware.lastResult || {};
    var cls = "offline-pill";
    var pillText = "离线推演 · 未连接实物";
    var actionText = "检测";
    var hwText = "离线演示";
    var hwClass = "hw-card";
    var detail = "用 chat.cmd 启动本地实物桥后，可检测串口上的 F103 并读取实测。";
    var detectLabel = "检测实物";

    if (state === "ready") {
      cls += " is-live";
      pillText = "实物桥就绪 · 待检测";
      hwText = LIVE_INFO.simulated ? "模拟模式" : "待检测";
      if (LIVE_INFO.simulated) pillText = "模拟模式 · 非实物";
      hwClass += " is-live";
      detail = LIVE_INFO.serialPort || hwPort.value
        ? "指定端口 · " + shortPort(LIVE_INFO.serialPort || hwPort.value)
        : "优先检测 USB 串口。点击「连接诊断」可刷新并选择串口。";
    } else if (state === "busy") {
      var progress = hardwareProgress(hardware.busyKind);
      cls += " is-live is-busy";
      pillText = progress[0];
      actionText = "…";
      hwText = progress[0];
      hwClass += " is-live is-busy";
      detail = progress[1];
      detectLabel = "检测实物";
    } else if (state === "found") {
      var simFound = !!last.simulated;
      cls += simFound ? " is-live" : " is-found";
      pillText = (simFound ? "模拟设备 · " : "上次检测 · ") + shortPort(last.port);
      actionText = "重检";
      hwText = simFound ? "模拟设备" : "已检测";
      hwClass += simFound ? " is-live" : " is-found";
      var d = last.device || {};
      var s = last.scan || {};
      var m = last.measured;
      var route = s.route || "?";
      detail = (simFound ? "模拟（非实物） · " : "") + shortPort(last.port) + " · 读 " + (d.input || "?") + " · JP1 " + route;
      if (!s.valid) detail += " · 读数异常，回环暂停";
      if (m) detail += (simFound ? " · 模拟 " : " · 实测 ") + m.result + " / " + m.checks + " 次";
      detectLabel = "重新检测";
    } else if (state === "notfound") {
      cls += " is-live";
      hwText = last.simulated ? "未发现模拟设备" : "未发现实物";
      pillText = hwText + " · 重试";
      hwClass += " is-live";
      detail = (last.message || "未找到响应 ChipPilot 协议的设备。").slice(0, 130);
      detectLabel = "重新检测";
    } else if (state === "error") {
      cls += " is-error";
      pillText = "实物桥异常";
      actionText = "重试";
      hwText = "桥接错误";
      hwClass += " is-error";
      detail = (hardware.error || "无法连接本地实物桥。").slice(0, 130);
      detectLabel = "重试检测";
    }

    connPill.className = cls;
    connText.textContent = pillText;
    connAction.textContent = actionText;
    connPill.disabled = disabled;
    hwCard.className = hwClass;
    hwStateText.textContent = hwText;
    hwDetail.textContent = detail;
    hwDetect.textContent = LIVE_INFO && LIVE_INFO.simulated ? "检测模拟设备" : detectLabel;
    hwMeasure.textContent = LIVE_INFO && LIVE_INFO.simulated ? "运行模拟回环" : "运行实测";
    hwPort.disabled = disabled;
    hwDetect.disabled = disabled;
    hwMeasure.disabled = disabled;
    if (hwDiagnose) {
      hwDiagnose.textContent = "连接诊断";
      hwDiagnose.disabled = disabled;
    }
  }

  function waitMs(ms) {
    return new Promise(function (resolve) { window.setTimeout(resolve, ms); });
  }

  async function runHardwareIntent(raw, kind) {
    if (busy) return;
    var text = String(raw == null ? "" : raw).trim();
    if (!text) return;
    input.value = "";
    autoGrow();
    appendUserMessage(text);
    setBusy(true);
    updateWorkbench(engine.getView());

    if (kind === "last" || kind === "skip" || kind === "status") {
      var prev = hardware.lastResult;
      var note = kind === "skip" ? "本次没有向设备发送命令。"
        : kind === "status" ? (prev
          ? "上次检测（" + prev.checkedAt + "）" + (prev.simulated ? "【模拟设备】" : "") + (prev.message || "没有返回设备信息。")
          : "当前没有检测记录。") + " 本次未扫描串口。"
        : prev && prev.measured ? (prev.simulated ? "上次模拟回环" : "上次实测") + "（" +
          shortPort(prev.port) + "，" + prev.checkedAt + "）：**" + prev.measured.result + "**，" +
          prev.measured.checks + " 次采样。本次未重新运行。"
        : "当前没有可用的回环记录。本次未启动实测。";
      setBusy(false);
      var historyRow = appendBotMessage({ text: note, cards: [], suggestions: kind === "status"
        ? [hc(LIVE_INFO && LIVE_INFO.simulated ? "检测模拟设备" : "检测实物", "检测实物")] : [hc("连接诊断", "连接诊断")] });
      updateWorkbench(engine.getView());
      scrollNewReply(historyRow);
      return;
    }

    if (kind === "guide") {
      if (!SETTINGS.instant) {
        typingEl = showTyping("正在整理实物连接步骤…");
        scrollBottom();
        await waitMs(260);
        clearTyping();
      }
      setBusy(false);
      var guideRow = appendBotMessage(hardwareGuideMessage());
      updateWorkbench(engine.getView());
      updateHardwareUI();
      scrollNewReply(guideRow);
      return;
    }

    if (!hardware.live) {
      if (!SETTINGS.instant) {
        typingEl = showTyping("检查本地实物桥…");
        scrollBottom();
        await waitMs(260);
        clearTyping();
      }
      setBusy(false);
      var offlineRow = appendBotMessage(offlineHardwareMessage(kind));
      updateWorkbench(engine.getView());
      updateHardwareUI();
      scrollNewReply(offlineRow);
      return;
    }

    var prevHwState = hardware.state;
    hardware.state = "busy";
    hardware.busyKind = kind === "measure" ? "measure" : (kind === "diagnose" ? "diagnose" : "detect");
    hardware.error = null;
    updateHardwareUI();
    typingEl = showTyping(hardwareProgress(hardware.busyKind)[1]);
    scrollBottom();

    try {
      var action = kind === "measure" ? "measure" : (kind === "diagnose" ? "diagnose" : "detect");
      var result = await hwRequest(action);
      if (kind === "diagnose") {
        hardware.state = prevHwState === "busy" ? "ready" : prevHwState;
        updatePorts(result.ports || []);
        hardware.error = null;
        clearTyping();
        setBusy(false);
        var diagRow = appendBotMessage(buildDiagnosisMessage(result));
        updateWorkbench(engine.getView());
        updateHardwareUI();
        scrollNewReply(diagRow);
        return;
      }
      hardware.lastResult = result;
      hardware.lastAction = action;
      hardware.state = result && result.found ? "found" : "notfound";
      hardware.error = null;
      var message = buildHardwareMessage(kind, result);
      clearTyping();
      setBusy(false);
      var row = appendBotMessage(message);
      updateWorkbench(engine.getView());
      updateHardwareUI();
      scrollNewReply(row);
    } catch (err) {
      console.error(err);
      clearReading();
      hardware.state = "error";
      hardware.error = err && err.message ? err.message : String(err);
      clearTyping();
      setBusy(false);
      updateWorkbench(engine.getView());
      updateHardwareUI();
      var failRow = appendBotMessage({
        text: "没能连接本地实物桥：**" + hardware.error + "**。请确认 `chat.cmd` 的窗口还开着，再重试一次。",
        cards: [],
        suggestions: [hc("再检测一次", "再检测一次"), hc("连接方法", "怎么连接实物？"), hc("先看四步演示", "先看四步演示")],
      });
      scrollNewReply(failRow);
    }
  }

  /* ------------------------------------------------------------- optional AI */
  function addWelcomeAiChip() {
    if (!ai.available) return;
    var wrap = logEl.querySelector(".msg.bot .suggestions");
    if (!wrap || wrap.querySelector("[data-ai-chip]")) return;
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "chip";
    btn.setAttribute("data-ai-chip", "1");
    btn.setAttribute("data-send", "问 AI：解释当前实验状态，并给出下一步建议");
    btn.textContent = "问 AI 当前情况";
    wrap.appendChild(btn);
  }

  function defaultAiSuggestions() {
    return [
      hc("问 AI：下一步建议是什么？", "问 AI：下一步建议是什么？"),
      hc("下一步怎么实测？", "下一步怎么实测？"),
      hc("先看四步演示", "先看四步演示"),
    ];
  }

  function aiOffSuggestions() {
    return [hc("下一步怎么实测？", "下一步怎么实测？"), hc("先看四步演示", "先看四步演示")];
  }

  function buildAiContext() {
    var v = engine.getView();
    var h = hardware.lastResult || null;
    var hsummary = null;
    var focus = currentMcuFocus();
    var focusSummary = null;
    if (focus) {
      focusSummary = {
        id: focus.id,
        name: focus.name,
        vendor: focus.vendor,
        family: focus.family,
        core: focus.core,
        voltage: focus.voltage,
        clock: focus.clock,
        debug: focus.debug,
        toolchain: focus.toolchain,
        highlights: focus.highlights,
        watch: focus.watch,
      };
    }
    if (h) {
      hsummary = { action: hardware.lastAction || null, simulated: !!h.simulated, found: !!h.found };
      if (h.found) {
        var d = h.device || {};
        var s = h.scan || {};
        hsummary.port = shortPort(h.port || "");
        hsummary.device = { name: d.name || "", firmware: d.firmware || "", input: d.input || "" };
        hsummary.scan = {
          route: s.route || "", pb1High: s.pb1High, pa7High: s.pa7High,
          rounds: s.rounds, valid: s.valid,
        };
        hsummary.measured = h.measured
          ? { result: h.measured.result, checks: h.measured.checks, sawRunning: !!h.measured.sawRunning }
          : null;
      } else {
        hsummary.message = String(h.message || "").slice(0, 240);
      }
    }
    return {
    product: "ChipPilot 芯航 v1.2",
      jp1: v.jp1,
      firmware: v.firmware,
      firmwareLabel: v.firmwareLabel,
      state: v.state,
      stateLabel: stateLabel(v.state),
      result: v.result,
      checks: v.checks,
      pending: !!v.pending,
      exported: !!v.exported,
      prediction: v.analysis && v.analysis.prediction
        ? { result: v.analysis.prediction.result, checks: v.analysis.prediction.checks }
        : null,
      advice: v.analysis && v.analysis.advice ? String(v.analysis.advice).slice(0, 500) : null,
      hardwareState: hardware.state,
      hardware: hsummary,
      mcuFocus: focusSummary,
      projectReview: currentReview && currentReview.context ? currentReview.context : null,
    };
  }

  function collectAiHistory() {
    var rows = Array.prototype.slice.call(logEl.querySelectorAll(".msg:not(.msg-typing)"));
    var out = [];
    rows.slice(-8).forEach(function (row) {
      var isUser = row.classList.contains("user");
      var parts = [];
      var userBubble = row.querySelector(".user-bubble");
      if (userBubble) parts.push(userBubble.textContent);
      if (!isUser) {
        var bubble = row.querySelector(".bubble");
        if (bubble) parts.push(bubble.textContent);
        var aiBody = row.querySelector(".card-ai .ai-body");
        if (aiBody) parts.push(aiBody.textContent);
      }
      var content = parts.join("\n").trim();
      if (!content) return;
      out.push({ role: isUser ? "user" : "assistant", content: content.slice(0, 1200) });
    });
    return out.slice(-6);
  }

  function updateAIUI() {
    if (!aiToggle) return;
    var cls = "ai-pill";
    var text = "AI 解释 · 未配置";
    var title = "可选 AI 未配置；点击填写 API Key 启用（通过本机桥）";
    if (ai.available) {
      var who = (ai.label || ai.provider || "AI") + " / " + (ai.model || "?");
      if (ai.busy) {
        cls += " is-on is-busy";
        text = "AI 解释 · 思考中…";
        title = "正在请求 " + who;
      } else if (ai.enabled) {
        cls += " is-on";
        text = "AI 解释 · " + (ai.model || ai.provider);
        title = "可选 AI 解释已开启（" + who + "）；点击关闭";
      } else {
        cls += " is-off";
        text = "AI 解释 · 关";
        title = "可选 AI 解释已关闭（" + who + "）；点击开启";
      }
    }
    aiToggle.className = cls;
    aiToggle.title = title;
    aiToggle.disabled = !!busy;
    aiStateText.textContent = text;
    if (aiHelpToggle) {
      aiHelpToggle.hidden = !ai.available;
      aiHelpToggle.textContent = ai.enabled ? "关闭 AI 解释" : "开启 AI 解释";
      aiHelpToggle.disabled = !!busy;
    }
    if (aiConfigOpen) aiConfigOpen.disabled = !!busy;
    if (aiHelpState) {
      aiHelpState.textContent = ai.available
        ? "当前已配置：" + (ai.label || ai.provider) + " / " + ai.model + (ai.enabled ? "（已开启）" : "（已关闭）") + "。API Key 只保留在本机服务进程，不会注入浏览器。"
        : "当前未配置 AI 服务（仅本地规则）。点「填写 / 更换 API Key…」选择服务商并在本机启用；Key 只保存在 live.py 内存，不写盘。";
    }
    if (composerNote) {
      composerNote.textContent = ai.available && ai.enabled
        ? "AI 解释已开启 · 自由问题会发给已配置的 AI 服务 · 不自动烧录"
        : ai.available
          ? "AI 解释已关闭 · 仅使用规则对话 · 不自动烧录"
          : "只按你声明的接线推演 · 不自动改文件 · 不烧录";
    }
  }

  function toggleAi() {
    if (busy) return;
    if (!ai.available) {
      openAiSettings();
      return;
    }
    ai.enabled = !ai.enabled;
    if (ai.enabled) addWelcomeAiChip();
    updateAIUI();
    toast(ai.enabled ? "AI 解释已开启 · 仅补充解释，不改变规则结论" : "AI 解释已关闭 · 仅使用规则对话");
  }

  function aiDefaults(provider) {
    return AI_DEFAULTS[provider] || AI_DEFAULTS.deepseek;
  }

  function setAiDialogStatus(text, isError) {
    if (!aiDialogStatus) return;
    aiDialogStatus.textContent = text || "";
    aiDialogStatus.classList.toggle("is-error", !!isError);
    aiDialogStatus.hidden = !text;
  }

  function syncAiFormPlaceholders() {
    var provider = aiProviderSelect.value || "deepseek";
    var defs = aiDefaults(provider);
    var same = ai.available && ai.provider === provider;
    aiModelInput.placeholder = defs.model || "模型名（compatible 必填）";
    aiBaseUrlInput.placeholder = same ? "留空沿用当前接口地址" : (defs.base || "https://your-host/v1（必填）");
    aiKeyHint.textContent = same ? "留空沿用当前内存 Key / 环境变量；改接口地址需重填" : defs.keyHint;
    aiBaseHint.textContent = same ? "可选；留空沿用当前接口地址（改地址需重填 Key）" : (defs.base ? "可选；留空使用默认地址" : "compatible 需要填写");
  }

  function removeWelcomeAiChips() {
    Array.prototype.slice.call(logEl.querySelectorAll("[data-ai-chip]")).forEach(function (btn) { btn.remove(); });
  }

  function applyAiPublic(info) {
    info = info || {};
    ai.available = !!info.enabled;
    ai.enabled = !!info.enabled && info.chatEnabled!==false;
    ai.revision = info.revision || "";
    ai.provider = info.provider || "";
    ai.label = info.label || "";
    ai.model = info.model || "";
    ai.busy = false;
    ai.lastError = null;
    if (ai.enabled) addWelcomeAiChip();
    else removeWelcomeAiChips();
    updateAIUI();
    field("probe-state").textContent="仅发送虚拟网络";
    field("probe-state").dataset.error="false";
    if(!ai.available)field("ai").checked=false;
    if(designDialog.open){invalidateDesign();designFields()}
  }

  function aiConfigRequest(action, payload) {
    return new Promise(function (resolve, reject) {
      var controller = window.AbortController ? new AbortController() : null;
      var timer = window.setTimeout(function () { if (controller) controller.abort(); }, action==="route-probe"?185000:20000);
      fetch("/api/ai/" + action, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-ChipPilot-Token": hardware.token },
        body: JSON.stringify(payload || {}),
        signal: controller ? controller.signal : undefined,
      }).then(function (response) {
        return response.json().catch(function () { return {}; }).then(function (body) {
          if (!response.ok || !body.ok) throw new Error(body.error || ("HTTP " + response.status));
          return body.session ? {...body.result,...body.session} : body.result;
        });
      }).then(function (result) {
        window.clearTimeout(timer);
        resolve(result);
      }).catch(function (err) {
        window.clearTimeout(timer);
        reject(err);
      });
    });
  }

  function openAiSettings() {
    if (!aiDialog) return;
    var live = !!hardware.live;
    if (aiForm) aiForm.hidden = !live;
    if (aiStaticActions) aiStaticActions.hidden = live;
    if (aiDialogStatic) aiDialogStatic.hidden = live;
    if (aiApiKey) aiApiKey.value = "";
    if (live) {
      var provider = ai.provider && AI_DEFAULTS[ai.provider] ? ai.provider : "deepseek";
      aiProviderSelect.value = provider;
      aiModelInput.value = ai.available ? (ai.model || "") : "";
      aiBaseUrlInput.value = "";
      aiClearBtn.hidden = !ai.available;
      syncAiFormPlaceholders();
      setAiDialogStatus(ai.available
        ? "当前已配置：" + (ai.label || ai.provider) + " / " + ai.model + "。可修改后保存；Key 留空且服务商/接口地址未变时沿用内存中的 Key，否则读取环境变量或需要重新填写。"
        : "当前未配置 AI。选择服务商并填写 API Key 即可在本机启用。", false);
    } else if (aiDialogStatus) {
      aiDialogStatus.hidden = true;
    }
    openDialog(aiDialog);
    if (live) {
      try { aiApiKey.focus({ preventScroll: true }); } catch (err) {}
    }
  }

  async function saveAiSettings(event) {
    if (event) event.preventDefault();
    if (busy) return;
    var provider = aiProviderSelect.value || "deepseek";
    var model = aiModelInput.value.trim();
    var baseUrl = aiBaseUrlInput.value.trim();
    var apiKey = aiApiKey.value.trim();
    var sameProvider = ai.available && ai.provider === provider;
    if (provider === "compatible" && !baseUrl && !sameProvider) {
      setAiDialogStatus("compatible 需要填写接口地址（例如 https://your-host/v1）。", true);
      aiBaseUrlInput.focus();
      return;
    }
    var payload = { provider: provider, model: model, base_url: baseUrl,
      chatEnabled: !designDialog.open || ai.enabled };
    if (apiKey) payload.api_key = apiKey;
    aiSaveBtn.disabled = true;
    if (aiClearBtn) aiClearBtn.disabled = true;
    setAiDialogStatus("正在保存配置并启用 AI…", false);
    try {
      var result = await aiConfigRequest("config", payload);
      aiApiKey.value = "";
      applyAiPublic(result);
      closeDialog(aiDialog);
      toast("AI 接口已配置 · " + (result.label || result.provider) + " / " + result.model);
    } catch (err) {
      setAiDialogStatus("保存失败：" + (err && err.message ? err.message : String(err)), true);
    } finally {
      aiSaveBtn.disabled = false;
      if (aiClearBtn) aiClearBtn.disabled = false;
    }
  }

  async function clearAiSettings() {
    if (busy) return;
    aiSaveBtn.disabled = true;
    aiClearBtn.disabled = true;
    setAiDialogStatus("正在清除 AI 配置…", false);
    try {
      var result = await aiConfigRequest("clear", {});
      aiApiKey.value = "";
      applyAiPublic(result || { enabled: false });
      closeDialog(aiDialog);
      toast("AI 配置已清除 · 规则对话不受影响");
    } catch (err) {
      setAiDialogStatus("清除失败：" + (err && err.message ? err.message : String(err)), true);
    } finally {
      aiSaveBtn.disabled = false;
      aiClearBtn.disabled = false;
    }
  }

  function onAiProviderChange() {
    var provider = aiProviderSelect.value || "deepseek";
    aiModelInput.value = (ai.available && ai.provider === provider) ? (ai.model || "") : "";
    aiBaseUrlInput.value = "";
    aiApiKey.value = "";
    syncAiFormPlaceholders();
  }

  function mcuFamilies() {
    return (DATA && DATA.mcu && DATA.mcu.families) || [];
  }

  function mcuById(id) {
    var list = mcuFamilies();
    for (var i = 0; i < list.length; i++) {
      if (list[i].id === id) return list[i];
    }
    return null;
  }

  function currentMcuFocus() {
    return mcuFocusId ? mcuById(mcuFocusId) : null;
  }

  function renderMcuCards() {
    if (!mcuGrid || mcuGrid.getAttribute("data-rendered") === "1") return;
    var list = mcuFamilies();
    if (!list.length) {
      mcuGrid.innerHTML = '<p class="dialog-note">MCU 数据未加载。</p>';
      return;
    }
    mcuGrid.innerHTML = list.map(function (m) {
      return '<article class="mcu-card" data-mcu-id="' + esc(m.id) + '">' +
        "<h4>" + esc(m.name) + (m.r1 ? ' <span class="mcu-badge">当前 R1</span>' : "") + "</h4>" +
        '<div class="mcu-family">' + esc(m.vendor) + " · " + esc(m.family) + "</div>" +
        '<dl class="mcu-facts">' +
          "<dt>内核</dt><dd>" + esc(m.core) + "</dd>" +
          "<dt>电压/时钟</dt><dd>" + esc(m.voltage) + " · " + esc(m.clock) + "</dd>" +
          "<dt>下载</dt><dd>" + esc(m.debug) + "</dd>" +
          "<dt>工具链</dt><dd>" + esc(m.toolchain) + "</dd>" +
          "<dt>特点</dt><dd>" + esc(m.highlights) + "</dd>" +
        "</dl>" +
        '<p class="mcu-watch"><b>常见坑</b> ' + esc(m.watch) + "</p>" +
        '<button class="mcu-select-btn" type="button" data-mcu-select="' + esc(m.id) + '" aria-pressed="false">设为 AI 背景</button>' +
        "</article>";
    }).join("");
    mcuGrid.setAttribute("data-rendered", "1");
  }

  function updateMcuUI() {
    var focus = currentMcuFocus();
    if (mcuToggle) {
      mcuToggle.textContent = "MCU · " + (focus ? focus.short : "通用");
      mcuToggle.title = focus ? ("当前 AI 讨论背景：" + focus.name + "；点击打开 MCU 速查") : "多 MCU 速查与 AI 讨论背景";
    }
    if (mcuFocusLabel) mcuFocusLabel.textContent = focus ? focus.name : "通用（不限定 MCU）";
    if (mcuAskBtn) mcuAskBtn.disabled = !focus || !!busy;
    if (mcuClearBtn) mcuClearBtn.disabled = !focus || !!busy;
    if (mcuOpenHelp) mcuOpenHelp.disabled = !!busy;
    if (mcuGrid) {
      Array.prototype.slice.call(mcuGrid.querySelectorAll(".mcu-card")).forEach(function (card) {
        var on = card.getAttribute("data-mcu-id") === mcuFocusId;
        card.classList.toggle("is-selected", on);
        var btn = card.querySelector(".mcu-select-btn");
        if (btn) {
          btn.textContent = on ? "已选为 AI 背景" : "设为 AI 背景";
          btn.setAttribute("aria-pressed", on ? "true" : "false");
        }
      });
    }
  }

  function openMcuDialog() {
    if (!mcuDialog) return;
    renderMcuCards();
    if (mcuNote) mcuNote.textContent = (DATA && DATA.mcu && DATA.mcu.note) || "";
    updateMcuUI();
    openDialog(mcuDialog);
  }

  function setMcuFocus(id) {
    var focus = mcuById(id);
    mcuFocusId = focus ? focus.id : "";
    if (focus) toast("AI 讨论背景：" + focus.short + "（仅本次页面）");
    updateMcuUI();
  }

  function askMcuFocus() {
    var focus = currentMcuFocus();
    if (!focus || busy) return;
    closeDialog(mcuDialog);
    sendText("问 AI：请结合 " + focus.name + " 的软硬件协同要点，介绍它的典型工具链、下载调试方式和最容易踩的坑；如果和 STM32F103 有区别也请说明。");
  }

  function reviewRequest(path) {
    return new Promise(function (resolve, reject) {
      var controller = window.AbortController ? new AbortController() : null;
      var timer = window.setTimeout(function () { if (controller) controller.abort(); }, 240000);
      fetch("/api/project/review", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-ChipPilot-Token": hardware.token },
        body: JSON.stringify({ path: path }),
        signal: controller ? controller.signal : undefined,
      }).then(function (response) {
        return response.json().catch(function () { return {}; }).then(function (payload) {
          if (!response.ok || !payload.ok) throw new Error(payload.error || ("HTTP " + response.status));
          return payload.result;
        });
      }).then(function (result) {
        window.clearTimeout(timer);
        resolve(result);
      }).catch(function (err) {
        window.clearTimeout(timer);
        reject(err);
      });
    });
  }

  function reviewFileText(file) {
    return new Promise(function (resolve, reject) {
      var reader = new FileReader();
      reader.onload = function () { resolve(String(reader.result || "")); };
      reader.onerror = function () { reject(new Error("读取文件失败：" + file.name)); };
      reader.readAsText(file, "utf-8");
    });
  }

  function reviewFileBase64(file) {
    return new Promise(function (resolve, reject) {
      var reader = new FileReader();
      reader.onload = function () {
        var s = String(reader.result || "");
        var comma = s.indexOf(",");
        resolve(comma >= 0 ? s.slice(comma + 1) : s);
      };
      reader.onerror = function () { reject(new Error("读取文件失败：" + file.name)); };
      reader.readAsDataURL(file);
    });
  }

  function reviewImportRequest(files, name) {
    return new Promise(function (resolve, reject) {
      var controller = window.AbortController ? new AbortController() : null;
      var timer = window.setTimeout(function () { if (controller) controller.abort(); }, 300000);
      fetch("/api/project/review-import", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-ChipPilot-Token": hardware.token },
        body: JSON.stringify({ files: files, name: name || "导入工程" }),
        signal: controller ? controller.signal : undefined,
      }).then(function (response) {
        return response.json().catch(function () { return {}; }).then(function (payload) {
          if (!response.ok || !payload.ok) throw new Error(payload.error || ("HTTP " + response.status));
          return payload.result;
        });
      }).then(function (result) {
        window.clearTimeout(timer);
        resolve(result);
      }).catch(function (err) {
        window.clearTimeout(timer);
        reject(err);
      });
    });
  }

  function reconcileRequest(software, hwSource) {
    return new Promise(function (resolve, reject) {
      var controller = window.AbortController ? new AbortController() : null;
      var timer = window.setTimeout(function () { if (controller) controller.abort(); }, 360000);
      fetch("/api/project/reconcile", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-ChipPilot-Token": hardware.token },
        body: JSON.stringify({ software: software, hardware: hwSource, mcuDesignator: reconcileMcu.value.trim() }),
        signal: controller ? controller.signal : undefined,
      }).then(function (response) {
        return response.json().catch(function () { return {}; }).then(function (payload) {
          if (!response.ok || !payload.ok) throw new Error(payload.error || ("HTTP " + response.status));
          return payload.result;
        });
      }).then(function (result) {
        window.clearTimeout(timer);
        resolve(result);
      }).catch(function (err) {
        window.clearTimeout(timer);
        reject(err);
      });
    });
  }

  function setReconcileStatus(text, isError) {
    if (!reconcileStatus) return;
    reconcileStatus.textContent = text || "";
    reconcileStatus.classList.toggle("is-error", !!isError);
    reconcileStatus.hidden = !text;
  }

  function setReconcileBusy(flag) {
    reconcileMcu.disabled = !!flag;
    if (reconcileStartBtn) reconcileStartBtn.disabled = !!flag;
    if (reconcileHwPick) reconcileHwPick.disabled = !!flag;
    if (reconcileHwPath) reconcileHwPath.disabled = !!flag;
  }

  function updateReconcileUI() {
    if (!reconcileBox) return;
    var live = !!hardware.live;
    var kind = currentReview && currentReview.kind;
    var can = !!(live && currentReviewSource && currentReview &&
      (kind === "cubemx" || kind === "reconcile"));
    reconcileBox.hidden = !can;
    if (!can) setReconcileStatus("", false);
    if (can) setReconcileBusy(false);
  }

  function softwareSourcePayload() {
    if (!currentReviewSource) return null;
    if (currentReviewSource.kind === "path") return { path: currentReviewSource.path };
    if (currentReviewSource.kind === "files") {
      return { files: currentReviewSource.files, name: currentReviewSource.name };
    }
    return null;
  }

  async function runReconcile(hardwareSource) {
    if (reviewRunning || busy) return;
    var software = softwareSourcePayload();
    if (!software) {
      setReconcileStatus("请先完成软件工程（CubeMX）审阅，再添加硬件工程做对账。", true);
      return;
    }
    if (!hardwareSource || (!hardwareSource.path && !(hardwareSource.netlistFiles || []).length)) return;
    reviewRunning = true;
    setReviewImportBusy(true);
    setReconcileBusy(true);
    setReconcileStatus("正在读取硬件工程并做引脚级对账…" +
      (hardwareSource.path ? "（嘉立创EDA CLI 可能需要 5–30 秒）" : "（解析网表并匹配 CubeMX 引脚库）"), false);
    try {
      var report = await reconcileRequest(software, hardwareSource);
      currentReview = report;
      renderReviewReport(report);
      var cross = report.extra.cross;
      var outcome = cross.available ? "引脚覆盖 " + cross.matched_pins + " / " + cross.expected_pins : "引脚对账未完成";
      if (!cross.available && cross.mcu_candidates.length) outcome += " · 候选位号 " + cross.mcu_candidates.join("、");
      setReconcileStatus(outcome + " · 错误 " + report.summary.errors + " / 警告 " + report.summary.warnings, !cross.available);
      setReviewStatus("已切换为工程对账结果：软件工程 ↔ 硬件工程；上方可更换硬件文件重新对账。", false);
      toast(outcome);
    } catch (err) {
      var reason = err && err.name === "AbortError" ? "对账超过 360 秒" : (err && err.message ? err.message : String(err));
      setReconcileStatus("对账失败，下方保留上次结果。" + reason, true);
      // Keep the previous software report so the user can adjust hardware input and retry.
    } finally {
      reviewRunning = false;
      setReviewImportBusy(false);
      setReconcileBusy(false);
      updateReconcileUI();
    }
  }

  function runReconcileFromPath() {
    var p = reconcileHwPath ? reconcileHwPath.value.trim() : "";
    if (!p && lastNetlist) return runReconcile(lastNetlist);
    if (!p) {
      setReconcileStatus("请填写嘉立创EDA 工程路径（.eprj2/.eprj3），或点「选择 .net 网表…」。", true);
      return;
    }
    runReconcile({ path: p });
  }

  async function runReconcileFromNetlist(file) {
    if (!file) return;
    if (file.size > 8 * 1024 * 1024) {
      setReconcileStatus("网表文件过大（上限 8 MB）。", true);
      return;
    }
    try {
      var data = await reviewFileBase64(file);
      lastNetlist = { netlistFiles: [{ path: file.name, data: data, encoding: "base64" }] };
      reconcileHwPath.value = "";
      reconcileHwPath.placeholder = "已选 " + file.name + " · 可改填路径";
      await runReconcile(lastNetlist);
    } catch (err) {
      setReconcileStatus("读取网表失败，请重新选择文件。", true);
    }
  }

  async function collectReviewFiles(fileList) {
    var files = Array.prototype.slice.call(fileList || []);
    if (!files.length) throw new Error("没有选择文件。");
    var epros = files.filter(function (f) { return /\.epro2$/i.test(f.name); });
    var zips = files.filter(function (f) { return /\.zip$/i.test(f.name); });
    var chosen = [];
    var name = "导入工程";
    var binary = "";
    if (epros.length) {
      chosen = [epros[0]];
      name = epros[0].name;
      binary = "epro2";
    } else if (zips.length) {
      if (zips.length > 1) throw new Error("一次只导入一个工程 ZIP。");
      chosen = [zips[0]];
      name = zips[0].name.replace(/\.zip$/i, "");
      binary = "zip";
    } else {
      var textExt = /\.(ioc|c|h|cpp|hpp|s|uvprojx|uvproj|sct|ld|icf|txt|json|md)$/i;
      var skipParts = /(^|\/)(Drivers|Middlewares|RTE|Objects|Listings|Debug|build|\.git|\.vscode)(\/|$)/i;
      chosen = files.filter(function (f) {
        var rel = f.webkitRelativePath || f.name;
        return textExt.test(f.name) && !skipParts.test(rel) && f.size <= 2 * 1024 * 1024;
      });
      if (!chosen.length) throw new Error("没有可导入的 .ioc / 源码文件。请选择 CubeMX 工程目录、.ioc + Core 源码，或 ZIP。");
      if (chosen.length > 500) throw new Error("文件过多（" + chosen.length + " 个）；请只选工程目录或打包成 ZIP（最多 800 个）。");
      if (!chosen.some(function (f) { return /\.ioc$/i.test(f.name); })) {
        throw new Error("没有找到 .ioc。软件审阅需要 CubeMX 的 .ioc；请把 .ioc 和 Core 源码一起选，或选择整个工程目录/ZIP。");
      }
      var first = chosen[0].webkitRelativePath || "";
      name = first ? first.split("/")[0] : "导入工程";
    }
    var out = [];
    var total = 0;
    for (var i = 0; i < chosen.length; i++) {
      var f = chosen[i];
      var isBinary = binary === "zip" || binary === "epro2";
      if (isBinary && f.size > 32 * 1024 * 1024) throw new Error("导入文件过大（上限 32 MB）：" + f.name);
      var data = isBinary ? await reviewFileBase64(f) : await reviewFileText(f);
      total += f.size;
      if (total > 30 * 1024 * 1024) throw new Error("导入内容过大（上限约 30 MB）；请只导入必要文件或精简 ZIP。");
      out.push({ path: f.webkitRelativePath || f.name, data: data, encoding: isBinary ? "base64" : "utf-8" });
    }
    return { files: out, name: name };
  }

  function setReviewImportBusy(flag) {
    setReconcileBusy(flag);
    [reviewStartBtn, reviewPickFiles, reviewPickFolder].forEach(function (btn) {
      if (btn) btn.disabled = !!flag;
    });
    if (reviewAskBtn) reviewAskBtn.disabled = !!flag || !currentReview;
    if (reviewClearBtn) reviewClearBtn.disabled = !!flag || !currentReview;
  }

  async function runReviewImport(fileList) {
    if (reviewRunning || busy) return;
    if (!hardware.live) {
      setReviewStatus("静态离线页不能解析工程文件，请先运行 chat.cmd。", true);
      return;
    }
    reviewRunning = true;
    if (reviewPath) reviewPath.value = "";
    setReviewImportBusy(true);
    if (reviewReport) reviewReport.hidden = true;
    setReviewStatus("正在读取导入文件并解析软件工程…（含 ZIP/工程目录时请稍候）", false);
    try {
      var bundle = await collectReviewFiles(fileList);
      var report = await reviewImportRequest(bundle.files, bundle.name);
      currentReview = report;
      clearHardwareSource();
      currentReviewSource = { kind: "files", files: bundle.files, name: bundle.name };
      renderReviewReport(report);
      setReconcileStatus("", false);
      updateReconcileUI();
      setReviewStatus("审阅完成（导入）：" + report.title + "（错误 " + report.summary.errors + " / 警告 " + report.summary.warnings + " / 提示 " + report.summary.infos + "）", false);
      toast("工程导入审阅完成：" + report.summary.errors + " 错误 / " + report.summary.warnings + " 警告");
    } catch (err) {
      currentReview = null;
      currentReviewSource = null;
      updateReconcileUI();
      var reason = err && err.name === "AbortError" ? "导入/解析超过 300 秒" : (err && err.message ? err.message : String(err));
      setReviewStatus("导入审阅失败：" + reason, true);
      if (reviewAskBtn) reviewAskBtn.disabled = true;
      if (reviewClearBtn) reviewClearBtn.disabled = true;
    } finally {
      reviewRunning = false;
      setReviewImportBusy(false);
    }
  }

  function setReviewStatus(text, isError) {
    if (!reviewStatus) return;
    reviewStatus.textContent = text || "";
    reviewStatus.classList.toggle("is-error", !!isError);
    reviewStatus.hidden = !text;
  }

  function reviewStatText(value) {
    if (Array.isArray(value)) return value.join("、");
    if (value && typeof value === "object") return "";
    return String(value == null ? "" : value);
  }

  function pinStatusClass(status) {
    if (status === "code-diff") return "is-error";
    if (status === "matched") return "is-ok";
    if (status === "net-unconfigured") return "is-error";
    if (status === "net-unconnected" || status === "name-diff") return "is-warn";
    return "is-muted";
  }

  function pinNeedsReview(row) {
    return ["net-unconfigured", "net-unconnected", "name-diff", "no-compare"].includes(row.status) ||
      ["missing", "mismatch", "label-invalid"].includes(row.mainh) ||
      ["missing", "unparsed", "mode-mismatch", "pull-mismatch"].includes(row.gpio);
  }

  function exportPins(report, format) {
    var rows = report.extra.pinTable;
    var content, mime;
    if (format === "csv") {
      function cell(value) {
        var text = String(value == null ? "" : value);
        if (/^\s*[=+\-@]/.test(text)) text = "'" + text;
        return '"' + text.replace(/"/g, '""') + '"';
      }
      var values = [["主控", "引脚", "脚号", "网络", "信号", "标签", "main.h", "GPIO 初始化", "对账状态"]];
      rows.forEach(function (row) {
        values.push([report.extra.cross.hardware_mcu_designator, row.pin, row.position, row.net,
          row.signal, row.label, row.mainhText, row.gpioText, row.statusText]);
      });
      content = "\uFEFF" + values.map(function (row) { return row.map(cell).join(","); }).join("\r\n");
      mime = "text/csv";
    } else {
      content = JSON.stringify({ title: report.title, summary: report.summary, stats: report.stats,
        cross: report.extra.cross, pins: rows, issues: report.issues, limitations: report.limitations }, null, 2);
      mime = "application/json";
    }
    downloadBlob({ name: "ChipPilot-" + (report === currentReview ? "pins" : "example") + "." + format,
      mime: mime, content: content });
  }

  function bindPinTools(container, report) {
    var filter = container.querySelector("[data-pin-filter]");
    if (!filter) return;
    filter.addEventListener("click", function () {
      var only = filter.getAttribute("aria-pressed") !== "true";
      filter.setAttribute("aria-pressed", String(only));
      filter.textContent = only ? "显示全部" : "只看待核对";
      container.querySelectorAll(".pin-row").forEach(function (tr, i) {
        tr.hidden = only && !pinNeedsReview(report.extra.pinTable[i]);
      });
    });
    container.querySelectorAll("[data-pin-export]").forEach(function (button) {
      button.addEventListener("click", function () { exportPins(report, button.dataset.pinExport); });
    });
  }

  function showPinExample(key) {
    var report = DATA.pinExamples[key];
    var cross = report.extra.cross;
    document.querySelectorAll("[data-sample]").forEach(function (btn) {
      btn.setAttribute("aria-pressed", String(btn.dataset.sample === key));
    });
    exampleReport.innerHTML = '<p class="dialog-note"><b>' + cross.matched_pins + ' / ' + cross.expected_pins +
      ' 个引脚已覆盖。</b> ' + (cross.unconnected_pins
        ? "网表的输入已移至 PA7，固件仍读 PB1。请核对这两个引脚。"
        : "网表与固件都使用 PB1 作为输入。") + "</p>" + reviewPinTableHtml(report);
    bindPinTools(exampleReport, report);
  }

  function reviewPinTableHtml(report) {
    var extra = report.extra || {};
    var rows = extra.pinTable || [];
    if (!rows.length) return "";
    var count = rows.filter(pinNeedsReview).length;
    var html = '<div class="pin-table-head"><b>引脚对账表</b><span>硬件接线 ↔ .ioc 配置 ↔ 生成代码</span></div>' +
      '<div class="pin-tools"><span>待核对 ' + count + ' 项</span>' +
      '<button type="button" data-pin-filter aria-pressed="false"' + (count ? "" : " disabled") + '>只看待核对</button>' +
      '<button type="button" data-pin-export="csv">完整表格 CSV</button>' +
      '<button type="button" data-pin-export="json">对账报告 JSON</button></div>' +
      '<div class="pin-table-wrap"><table class="pin-table"><thead><tr>' +
      '<th>引脚</th><th>硬件网络</th><th>.ioc 配置</th><th>固件对应</th><th>对账状态</th>' +
      "</tr></thead><tbody>";
    rows.forEach(function (row) {
      var cfg = "";
      if (row.signal) cfg += "<code>" + esc(row.signal) + "</code>";
      if (row.label) cfg += (cfg ? " " : "") + '<span class="pin-label">' + esc(row.label) + "</span>";
      if (!cfg) cfg = '<span class="pin-muted">未配置</span>';
      var fwBits = [];
      if (row.mainhText && row.mainh !== "ok" && row.mainh !== "no-label") fwBits.push(esc(row.mainhText));
      else if (row.mainh === "ok") fwBits.push("main.h ✓");
      if (row.gpioText) fwBits.push(esc(row.gpioText));
      var fw = fwBits.length ? fwBits.join("<br>") : '<span class="pin-muted">—</span>';
      var pinCell = "<b>" + esc(row.pin || "?") + "</b>" +
        (row.position ? '<small>脚 ' + esc(row.position) + "</small>" : "");
      var netCell = row.net ? "<code>" + esc(row.net) + "</code>" +
        (row.netPins > 1 ? '<small>' + esc(row.netPins) + " 个连接点</small>" : "") :
        '<span class="pin-muted">—</span>';
      var codeDiff = row.status === "matched" && pinNeedsReview(row);
      var cls = pinStatusClass(codeDiff ? "code-diff" : row.status);
      html += '<tr class="pin-row ' + cls + '">' +
        "<td>" + pinCell + "</td>" +
        "<td>" + netCell + "</td>" +
        "<td>" + cfg + "</td>" +
        "<td>" + fw + "</td>" +
        '<td><span class="pin-badge ' + cls + '">' + esc(codeDiff ? "已接线，需核对固件" : row.statusText || row.status || "") + "</span></td>" +
        "</tr>";
    });
    html += "</tbody></table></div>";
    return html;
  }

  function renderReviewReport(report) {
    if (!reviewReport) return;
    var sevNames = { error: "错误", warning: "警告", info: "提示" };
    var statLabels = {
      mcu: "MCU", package: "封装", pins: "引脚", gpio: "GPIO", labels: "标签",
      peripherals: "外设", components: "元件", missing_designators: "空位号",
      duplicate_designator_groups: "重复位号组", named_nets: "网络",
      sch_drc: "原理图 DRC", pcb_drc: "PCB DRC", bom_rows: "BOM 行", documents: "文档",
      boards: "板卡", source_files: "源文件", code_lines: "代码行", keil_device: "Keil 芯片",
      keil_target: "Keil 目标", keil_missing_sources: "Keil 缺失源文件",
      gpio_init_blocks: "GPIO 初始化块", gpio_expected: "待对照 GPIO",
      software_mcu: "软件 MCU", hardware_mcu: "硬件主控", hardware_mcu_designator: "主控位号",
      hardware_board: "硬件板卡", hardware_nets: "硬件网络", matched_pins: "已匹配引脚",
      expected_pins: "待对账引脚", unconfigured_pins: "硬件接、.ioc 未配",
      unconnected_pins: ".ioc 配、未接硬件",
    };
    var html = '<div class="review-summary">' +
      '<span class="review-title">' + esc(report.title || "工程") + "</span>" +
      '<span class="review-stat is-error">错误 ' + esc(report.summary.errors) + "</span>" +
      '<span class="review-stat is-warn">警告 ' + esc(report.summary.warnings) + "</span>" +
      '<span class="review-stat is-info">提示 ' + esc(report.summary.infos) + "</span>" +
      "</div>";
    if (report.summary.total === 0) {
      html += '<div class="review-clean">本工具没有发现可识别的静态问题。这不等同于设计正确：仍需在 CubeMX / LCEDA 中核对 DRC、编译与实物测试。</div>';
    }
    var extra = report.extra || {};
    if (report.kind === "reconcile") {
      var cross = extra.cross || {};
      var chips = [];
      if (cross.hardware_mcu_designator) {
        chips.push('<span class="recon-chip is-strong"><b>硬件主控</b> ' +
          esc(cross.hardware_mcu_designator) + (cross.hardware_mcu ? " · " + esc(cross.hardware_mcu) : "") +
          (cross.pinout_package ? " · " + esc(cross.pinout_package) : "") + "</span>");
      }
      if (typeof cross.hardware_nets === "number") {
        chips.push('<span class="recon-chip"><b>网表</b> ' + esc(cross.hardware_components) + " 器件 / " + esc(cross.hardware_nets) + " 网络</span>");
      }
      if (cross.available) {
        chips.push('<span class="recon-chip"><b>接线覆盖</b> ' + esc(cross.matched_pins) + " / " + esc(cross.expected_pins) + " 个 .ioc 引脚</span>");
        if (cross.name_diffs) chips.push('<span class="recon-chip is-warn">名称待确认 ' + esc(cross.name_diffs) + '</span>');
        if (cross.unconfigured_pins) chips.push('<span class="recon-chip is-error"><b>硬件接、.ioc 未配</b> ' + esc(cross.unconfigured_pins) + "</span>");
        if (cross.unconnected_pins) chips.push('<span class="recon-chip is-warn"><b>.ioc 配、未接硬件</b> ' + esc(cross.unconnected_pins) + "</span>");
      } else {
        chips.push('<span class="recon-chip is-warn"><b>未完成引脚级自动对账</b></span>');
      }
      html += '<div class="recon-chips">' + chips.join("") + "</div>";
      if (!cross.available) {
        html += '<p class="recon-hint">这次只完成了软件侧（或工程）体检，没有把硬件引脚与 .ioc 对上。请看下方问题里的 cross-* 提示，补一份含网表的 EDA 工程或 Protel 网表后可重试。</p>';
      }
      html += reviewPinTableHtml(report);
    }
    (report.issues || []).forEach(function (issue) {
      var sev = issue.severity || "info";
      html += '<div class="review-issue is-' + esc(sev) + '">' +
        '<div class="review-issue-head"><span class="review-sev">' + esc(sevNames[sev] || sev) + "</span>" +
        "<span>" + esc(issue.title || "") + "</span></div>" +
        (issue.detail ? "<p>" + esc(issue.detail) + "</p>" : "") +
        (issue.evidence ? '<p class="review-evidence"><b>证据</b> ' + esc(issue.evidence) + "</p>" : "") +
        (issue.suggestion ? '<p class="review-suggestion"><b>建议</b> ' + esc(issue.suggestion) + "</p>" : "") +
        "</div>";
    });
    var stats = report.stats && typeof report.stats === "object" ? report.stats : {};
    var statBits = [];
    Object.keys(statLabels).forEach(function (key) {
      if (!(key in stats)) return;
      var text = reviewStatText(stats[key]);
      if (!text) return;
      statBits.push("<span><b>" + esc(statLabels[key]) + "</b> " + esc(text) + "</span>");
    });
    if (statBits.length) html += '<div class="review-stats-grid">' + statBits.join("") + "</div>";
    var notes = (report.notes || []).concat(report.limitations || []);
    if (notes.length) {
      html += '<ul class="review-notes">' + notes.map(function (line) { return "<li>" + esc(line) + "</li>"; }).join("") + "</ul>";
    }
    reviewReport.innerHTML = html;
    bindPinTools(reviewReport, report);
    reviewReport.hidden = false;
    if (reviewAskBtn) reviewAskBtn.disabled = false;
    if (reviewClearBtn) reviewClearBtn.disabled = false;
  }

  function setLcedaStatusView(cls, text, title) {
    [[lcedaStrip, lcedaStripText], [lcedaCliStrip, lcedaCliStripText]].forEach(function (pair) {
      var strip = pair[0], textEl = pair[1];
      if (!strip) return;
      strip.hidden = false;
      strip.className = "lceda-strip " + cls;
      strip.title = title || "";
      if (textEl) textEl.textContent = text;
    });
    [lcedaRefresh, lcedaCliRefresh].forEach(function (btn) {
      if (btn) btn.disabled = cls === "is-loading";
    });
  }

  function loadLcedaStatus(force) {
    if (!hardware.live || (!lcedaStrip && !lcedaCliStrip)) return Promise.resolve(null);
    if (lcedaStatusLoading) return Promise.resolve(lcedaStatusInfo);
    lcedaStatusLoading = true;
    setLcedaStatusView("is-loading", "嘉立创EDA CLI · 检查本机客户端…", "");
    return fetch("/api/lceda/status", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-ChipPilot-Token": hardware.token },
      body: JSON.stringify({ refresh: !!force }),
    }).then(function (response) {
      return response.json().catch(function () { return {}; }).then(function (payload) {
        if (!response.ok || !payload.ok) throw new Error(payload.error || ("HTTP " + response.status));
        return payload.result;
      });
    }).then(function (result) {
      lcedaStatusInfo = result;
      if (!result || !result.found) {
        setLcedaStatusView("is-error", "嘉立创EDA CLI 未找到 · .eprj2/.eprj3 需要桌面客户端 4.1.70+；.epro2 可直接解析", (result && result.error) || "");
      } else {
        var ready = !!result.bridgeConnected;
        var text = "嘉立创EDA CLI 已内嵌 · " + (result.product || "JLCEDA Pro") + " " + (result.version || "?") +
          (ready ? " · 桥接已连接" : " · 桥接未连接");
        var n = (result.activeSessions || []).length;
        if (n) text += " · 会话 " + n;
        setLcedaStatusView(ready ? "is-ok" : "is-warn", text,
          (result.path || "") + (result.docsDir ? " · 文档: " + result.docsDir : ""));
      }
      return result;
    }).catch(function (err) {
      setLcedaStatusView("is-error", "嘉立创EDA CLI 状态检查失败：" + ((err && err.message) || String(err)), "");
      return null;
    }).then(function (result) {
      lcedaStatusLoading = false;
      if (lcedaRefresh) lcedaRefresh.disabled = false;
      if (lcedaCliRefresh) lcedaCliRefresh.disabled = false;
      return result;
    });
  }

  function openLcedaDialog() {
    if (!lcedaDialog) return;
    var live = !!hardware.live;
    if (live) {
      if (lcedaCliStrip) lcedaCliStrip.hidden = false;
      loadLcedaStatus(false);
    } else if (lcedaCliStrip) {
      lcedaCliStrip.hidden = true;
    }
    openDialog(lcedaDialog);
    if (live) {
      try { lcedaOpenReconcile.focus({ preventScroll: true }); } catch (err) {}
    }
  }

  function openReviewDialog() {
    if (!reviewDialog) return;
    var live = !!hardware.live;
    if (reviewFileInput) reviewFileInput.value = "";
    if (reviewFolderInput) reviewFolderInput.value = "";
    if (reconcileNetInput) reconcileNetInput.value = "";
    if (reviewDrop) reviewDrop.classList.remove("is-over");
    if (reviewForm) reviewForm.hidden = !live;
    if (reviewStatic) reviewStatic.hidden = live;
    if (reviewStaticActions) reviewStaticActions.hidden = live;
    if (reviewAskBtn) reviewAskBtn.hidden = !live;
    if (reviewClearBtn) reviewClearBtn.hidden = !live;
    if (!live) {
      if (lcedaStrip) lcedaStrip.hidden = true;
      if (reviewStatus) reviewStatus.hidden = true;
      if (reviewReport) reviewReport.hidden = true;
    } else {
      if (lcedaStrip) {
        lcedaStrip.hidden = false;
        if (!lcedaStatusInfo) loadLcedaStatus(false);
      }
      if (reviewReport) reviewReport.hidden = !currentReview;
      if (currentReview) renderReviewReport(currentReview);
      setReviewImportBusy(false);
      updateReconcileUI();
    }
    openDialog(reviewDialog);
    if (live) {
      try { reviewPath.focus({ preventScroll: true }); } catch (err) {}
    }
  }

  async function runProjectReview(event) {
    if (event) event.preventDefault();
    if (reviewRunning || busy) return;
    var path = reviewPath ? reviewPath.value.trim() : "";
    if (!path) {
      setReviewStatus("请先填写本机工程路径（.ioc / .epro2 / .eprj2 / .eprj3 或工程目录）。", true);
      return;
    }
    if (!hardware.live) {
      setReviewStatus("静态离线页不能读取工程文件，请先运行 chat.cmd。", true);
      return;
    }
    reviewRunning = true;
    setReviewImportBusy(true);
    if (reviewReport) reviewReport.hidden = true;
    setReviewStatus("正在读取并审阅工程…（.eprj2/.eprj3 会调用本机 LCEDA CLI，可能需要 5–30 秒）", false);
    try {
      var report = await reviewRequest(path);
      currentReview = report;
      clearHardwareSource();
      currentReviewSource = { kind: "path", path: path };
      renderReviewReport(report);
      setReconcileStatus("", false);
      updateReconcileUI();
      setReviewStatus("审阅完成：" + report.title + "（错误 " + report.summary.errors + " / 警告 " + report.summary.warnings + " / 提示 " + report.summary.infos + "）", false);
      toast("工程审阅完成：" + report.summary.errors + " 错误 / " + report.summary.warnings + " 警告");
    } catch (err) {
      currentReview = null;
      currentReviewSource = null;
      updateReconcileUI();
      var reason = err && err.name === "AbortError" ? "读取超过 240 秒" : (err && err.message ? err.message : String(err));
      setReviewStatus("审阅失败：" + reason, true);
      if (reviewAskBtn) reviewAskBtn.disabled = true;
      if (reviewClearBtn) reviewClearBtn.disabled = true;
    } finally {
      reviewRunning = false;
      setReviewImportBusy(false);
    }
  }

  function askReviewWithAi() {
    if (!currentReview || busy) return;
    closeDialog(reviewDialog);
    if (currentReview.kind === "reconcile") {
      sendText("问 AI：请根据刚完成的工程对账报告，先按严重程度解释最需要处理的 3 个问题（重点是硬件接线、.ioc 配置与固件引脚/初始化是否一致），给出判断依据和下一步核实/修复顺序；如果证据不足，请指出还需要我确认什么。不要声称已修改工程或已重新运行 DRC/编译。");
    } else {
      sendText("问 AI：请根据刚读取的工程审阅报告，先按严重程度解释最需要处理的 3 个问题、判断依据和下一步核实/修复顺序；如果证据不足，请列出还需要我补充什么文件或信息。");
    }
  }

  function clearHardwareSource() {
    lastNetlist = null;
    reconcileMcu.value = reconcileHwPath.value = "";
    reconcileHwPath.placeholder = "嘉立创 EDA 工程或 .net 文件路径";
  }

  function clearProjectReview() {
    if (reviewRunning) return;
    clearHardwareSource();
    currentReview = null;
    currentReviewSource = null;
    if (reviewReport) { reviewReport.hidden = true; reviewReport.innerHTML = ""; }
    if (reviewStatus) reviewStatus.hidden = true;
    if (reconcileStatus) reconcileStatus.hidden = true;
    if (reconcileHwPath) reconcileHwPath.value = "";
    if (reconcileNetInput) reconcileNetInput.value = "";
    updateReconcileUI();
    if (reviewAskBtn) reviewAskBtn.disabled = true;
    if (reviewClearBtn) reviewClearBtn.disabled = true;
    toast("已清除当前对账/审阅结果（工程文件未改动）");
  }

  async function runAiIntent(raw, question, fallbackReply) {
    if (busy) return;
    var text = String(raw == null ? "" : raw).trim();
    if (!text) return;
    input.value = "";
    autoGrow();
    var history = collectAiHistory();
    appendUserMessage(text);

    if (!ai.available || !ai.enabled) {
      var why = !ai.available
        ? "当前页面没有配置 AI 解释，只能使用本地规则对话。\n\n若想启用：点击对话区右上角「AI 解释 · 未配置」，或点右上角 `?` 打开说明里的「填写 / 更换 API Key…」；选择服务商并粘贴 API Key 后点「保存并启用」。也可以在启动时用 `chat.cmd --ai-provider deepseek`（先设置 `DEEPSEEK_API_KEY`）等方式。配置与隐私说明见 `docs/AI.md`。"
        : "AI 解释当前处于关闭状态，规则对话不受影响。\n\n点击对话区右上角的「AI 解释 · 关」开启后再问；手机端可点右上角 `?` 打开说明，在「可选 AI 解释」里开启。";
      var offRow = appendBotMessage({ text: why, cards: [], suggestions: aiOffSuggestions() });
      updateWorkbench(engine.getView());
      updateAIUI();
      scrollNewReply(offRow);
      return;
    }

    setBusy(true);
    updateWorkbench(engine.getView());
    ai.busy = true;
    ai.lastError = null;
    updateAIUI();
    typingEl = showTyping("AI 正在思考…（实时流式，可随时停止）");
    scrollBottom();

    var controller = window.AbortController ? new AbortController() : null;
    var stream = {
      controller: controller,
      stopped: false,
      row: null,
      el: null,
      body: null,
      thinking: null,
      thinkingBody: null,
      thinkingLabel: null,
      status: null,
      statusText: null,
      stopBtn: null,
      text: "",
      reasoning: "",
      paintedText: "",
      paintQueued: false,
      model: ai.model,
      provider: ai.label || ai.provider || "",
      result: null,
    };
    currentAiStream = stream;
    try {
      await aiStreamRequest({
        message: question,
        context: buildAiContext(),
        history: history,
      }, {
        onStart: function (ev) {
          stream.model = ev.model || stream.model;
          stream.provider = ev.label || ev.provider || stream.provider;
          if (stream.el) updateAiCardMeta(stream.el, stream.model, stream.provider);
        },
        onReasoning: function (piece) {
          ensureAiStreamCard(stream);
          stream.reasoning += piece;
          if (stream.thinking) {
            stream.thinking.hidden = false;
            stream.thinking.open = true;
          }
          if (stream.thinkingLabel) stream.thinkingLabel.textContent = "思考过程（模型推理 · 实时）";
          if (stream.statusText && !stream.text) stream.statusText.textContent = "正在思考… " + stream.reasoning.length + " 字";
          scheduleAiStreamPaint(stream);
        },
        onDelta: function (piece) {
          ensureAiStreamCard(stream);
          stream.text += piece;
          if (stream.statusText) stream.statusText.textContent = "正在生成回答… " + stream.text.length + " 字";
          scheduleAiStreamPaint(stream);
        },
        onDone: function (ev) {
          stream.result = ev;
        },
      }, controller);
      if (stream.stopped) {
        finalizeAiStopped(stream, fallbackReply);
        return;
      }
      if (!stream.result) throw new Error("AI 流式响应提前结束。");
      finalizeAiDone(stream, fallbackReply);
    } catch (err) {
      if (stream.stopped) {
        finalizeAiStopped(stream, fallbackReply);
        return;
      }
      var reason = err && err.name === "AbortError"
        ? "AI 服务超过 180 秒没有回复"
        : (err && err.message ? err.message : String(err));
      ai.lastError = reason;
      failAiStream(stream, fallbackReply, reason);
    } finally {
      if (currentAiStream === stream) currentAiStream = null;
    }
  }

  /* ------------------------------------------------------------- downloads */
  function downloadFile(exportKey, fileName) {
    var bundle = DATA.exports[exportKey];
    if (!bundle) { toast("找不到这份导出建议。"); return; }
    var file = (bundle.files || []).filter(function (f) { return f.name === fileName; })[0];
    if (!file) { toast("找不到文件 " + fileName + "。"); return; }
    downloadBlob(file);
  }

  function downloadBlob(file) {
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
    if (target.closest("[data-ai-stop]")) {
      stopAiStream();
      return;
    }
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
  hwDetect.addEventListener("click", function () {
    if (!busy) runHardwareIntent(hwDetect.textContent, "detect");
  });
  hwMeasure.addEventListener("click", function () {
    if (!busy) runHardwareIntent(hwMeasure.textContent, "measure");
  });
  if (hwDiagnose) {
    hwDiagnose.addEventListener("click", function () {
      if (!busy) runHardwareIntent("连接诊断", "diagnose");
    });
  }
  connPill.addEventListener("click", function () {
    if (!busy) runHardwareIntent(hwDetect.textContent, "detect");
  });
  aiToggle.addEventListener("click", toggleAi);
  if (aiHelpToggle) aiHelpToggle.addEventListener("click", toggleAi);
  aiProviderSelect.addEventListener("change", onAiProviderChange);
  aiForm.addEventListener("submit", saveAiSettings);
  aiClearBtn.addEventListener("click", clearAiSettings);
  aiDialog.addEventListener("close", function () { aiApiKey.value = ""; });
  if (aiConfigOpen) {
    aiConfigOpen.addEventListener("click", function () {
      closeDialog(helpDialog);
      openAiSettings();
    });
  }
  if (mcuToggle) mcuToggle.addEventListener("click", openMcuDialog);
  if (mcuGrid) {
    mcuGrid.addEventListener("click", function (event) {
      var target = event.target;
      var btn = target && target.closest ? target.closest("[data-mcu-select]") : null;
      if (btn) setMcuFocus(btn.getAttribute("data-mcu-select"));
    });
  }
  if (mcuAskBtn) mcuAskBtn.addEventListener("click", askMcuFocus);
  if (mcuClearBtn) {
    mcuClearBtn.addEventListener("click", function () {
      mcuFocusId = "";
      updateMcuUI();
      toast("AI 讨论背景已切回通用");
    });
  }
  if (mcuOpenHelp) {
    mcuOpenHelp.addEventListener("click", function () {
      closeDialog(helpDialog);
      openMcuDialog();
    });
  }
  if (reviewOpen) reviewOpen.addEventListener("click", openReviewDialog);
  if (lcedaOpen) lcedaOpen.addEventListener("click", openLcedaDialog);
  if (lcedaOpenHelp) {
    lcedaOpenHelp.addEventListener("click", function () {
      closeDialog(helpDialog);
      openLcedaDialog();
    });
  }
  if (lcedaOpenReconcile) {
    lcedaOpenReconcile.addEventListener("click", function () {
      closeDialog(lcedaDialog);
      openReviewDialog();
    });
  }
  if (lcedaCliRefresh) {
    lcedaCliRefresh.addEventListener("click", function () {
      if (!lcedaStatusLoading) loadLcedaStatus(true);
    });
  }
  if (reviewOpenHelp) {
    reviewOpenHelp.addEventListener("click", function () {
      closeDialog(helpDialog);
      openReviewDialog();
    });
  }
  if (reviewForm) reviewForm.addEventListener("submit", runProjectReview);
  if (reviewAskBtn) reviewAskBtn.addEventListener("click", askReviewWithAi);
  if (reviewClearBtn) reviewClearBtn.addEventListener("click", clearProjectReview);
  if (lcedaRefresh) lcedaRefresh.addEventListener("click", function () {
    if (!lcedaStatusLoading) loadLcedaStatus(true);
  });
  if (reviewPickFiles && reviewFileInput) {
    reviewPickFiles.addEventListener("click", function () {
      if (!reviewRunning) reviewFileInput.click();
    });
    reviewFileInput.addEventListener("change", function () {
      var list = Array.prototype.slice.call(reviewFileInput.files || []);
      reviewFileInput.value = "";
      if (list.length) runReviewImport(list);
    });
  }
  if (reviewPickFolder && reviewFolderInput) {
    reviewPickFolder.addEventListener("click", function () {
      if (!reviewRunning) reviewFolderInput.click();
    });
    reviewFolderInput.addEventListener("change", function () {
      var list = Array.prototype.slice.call(reviewFolderInput.files || []);
      reviewFolderInput.value = "";
      if (list.length) runReviewImport(list);
    });
  }
  if (reviewDrop) {
    ["dragenter", "dragover"].forEach(function (name) {
      reviewDrop.addEventListener(name, function (event) {
        event.preventDefault();
        event.stopPropagation();
        reviewDrop.classList.add("is-over");
      });
    });
    reviewDrop.addEventListener("dragleave", function (event) {
      event.preventDefault();
      reviewDrop.classList.remove("is-over");
    });
    reviewDrop.addEventListener("drop", function (event) {
      event.preventDefault();
      event.stopPropagation();
      reviewDrop.classList.remove("is-over");
      var files = event.dataTransfer && event.dataTransfer.files ? Array.prototype.slice.call(event.dataTransfer.files) : [];
      if (files.length) runReviewImport(files);
      else setReviewStatus("没有收到文件。文件夹请用「选择工程目录…」；或者把工程打包成 ZIP 再拖入。", true);
    });
  }
  if (heroReconcile) heroReconcile.addEventListener("click", openReviewDialog);
  if (heroDemo) {
    heroDemo.addEventListener("click", function () {
      if (wbDemo) wbDemo.click();
    });
  }
  document.querySelectorAll("[data-sample]").forEach(function (btn) {
    btn.addEventListener("click", function () { showPinExample(btn.dataset.sample); });
  });
  document.getElementById("pin-example").addEventListener("toggle", function () {
    if (this.open && !exampleReport.firstChild) showPinExample("rerouted");
  });
  if (reconcileStartBtn) reconcileStartBtn.addEventListener("click", runReconcileFromPath);
  if (reconcileHwPath) {
    reconcileHwPath.addEventListener("keydown", function (event) {
      if (event.key === "Enter") {
        event.preventDefault();
        runReconcileFromPath();
      }
    });
  }
  if (reconcileHwPick && reconcileNetInput) {
    reconcileHwPick.addEventListener("click", function () {
      if (!reviewRunning) reconcileNetInput.click();
    });
    reconcileNetInput.addEventListener("change", function () {
      var files = Array.prototype.slice.call(reconcileNetInput.files || []);
      reconcileNetInput.value = "";
      if (files.length) runReconcileFromNetlist(files[0]);
    });
  }

  const ideaField = key => document.getElementById("idea-"+key);
  let ideaBusy=false, ideaDraft=null, ideaResult=null;
  function ideaMessage(msg,error=false) {
    ideaField("status").textContent=msg;
    ideaField("status").classList.toggle("warning",error);
  }
  function ideaNotice(){
    const api=ideaField("source").value==="api";
    ideaField("notice").textContent=!hardware.live?"请双击 chat.cmd 启用本机工程助手。":
      api?(ai.available?"将仅向 "+ai.model+" 发送想法和功能范围。默认自动选型与布线。请勿输入密钥或私人信息。":"请先连接 AI，或使用本机规则。"):
      "当前使用本机规则。连接 AI 后可直接说用途，由模型选型。想先了解配置或暂停布线，可选“只看方案”。";
    ideaField("launch").textContent=api?"AI 选型并生成完整工程 →":"一键生成完整工程 →";
    ideaField("launch").disabled=ideaField("plan").disabled=ideaBusy || !hardware.live || (api&&!ai.available);
  }
  function ideaProgress(n,mode="running"){
    const steps=ideaField("steps");
    steps.hidden=!n;
    Array.from(steps.children).forEach((item,i)=>{
      item.className=i+1<n?"done":i+1===n?mode:"";
      if(i+1===n)item.setAttribute("aria-current","step");
      else item.removeAttribute("aria-current");
    });
  }
  ideaField("auto").onchange=()=>{
    const auto=ideaField("auto").checked;
    ideaField("build").textContent=auto?"生成并自动布线":"生成工程底稿";
    ideaField("explain").textContent=auto?
      "先保存原理图、PCB 布局、CubeMX、Keil 5 和立创采购单，再用 ChipPilot A* 布线并复核。两份工程可分别下载。":
      "生成完整工程后先停在布局阶段。可下载未布线底稿，或点击“开始自动布线”继续，保留现有布局和代码。";
  };
  function ideaReset(){
    ideaProgress(0);
    ideaDraft=null;ideaResult=null;
    ideaField("preview").hidden=ideaField("result").hidden=true;
    ideaMessage("");ideaNotice();
  }
  function openIdea(text){
    if(!ideaBusy && typeof text==="string"){
      ideaField("text").value=text;
      ideaReset();
    }
    if(!ideaBusy && !ideaDraft)ideaField("source").value=ai.available?"api":"local";
    ideaNotice();openDialog(ideaField("dialog"));
    if(!ideaBusy)ideaField("text").focus();
  }
  function ideaLock(active){
    ideaBusy=active;
    for(const el of ideaField("dialog").querySelectorAll("button:not([data-close-dialog]),textarea,select,input"))el.disabled=active;
    ideaNotice();
  }
  async function ideaRequest(action,data){
    const response=await fetch("/api/idea/"+action,{method:"POST",
      headers:{"Content-Type":"application/json","X-ChipPilot-Token":hardware.token},body:JSON.stringify(data)});
    if(action==="download" && response.ok)return await response.blob();
    const json=await response.json();
    if(!response.ok||!json.ok)throw Object.assign(Error(json.error||"请检查本机连接"),{layout:json.layout});
    return json.result;
  }
  document.getElementById("hero-idea").onclick=()=>openIdea();
  ideaField("settings").onclick=()=>{
    closeDialog(ideaField("dialog"));
    aiDialog.addEventListener("close",()=>{
      if(!ideaDraft)ideaField("source").value=ai.available?"api":"local";
      openIdea();
    },{once:true});
    openAiSettings();
  };
  ideaField("text").oninput=ideaReset;
  ideaField("source").onchange=ideaReset;
  for(const b of ideaField("dialog").querySelectorAll("[data-example]"))b.onclick=()=>{
    ideaField("text").value=b.dataset.example;ideaReset();ideaField("text").focus();
  };
  for(const b of ideaField("add").querySelectorAll("[data-add]"))b.onclick=()=>{
    const input=ideaField("text"),prev=input.value.trim();
    if(!prev.split("，").includes(b.dataset.add)){
      input.value=prev?prev+"，"+b.dataset.add:b.dataset.add;ideaReset();
    }
    input.focus();
  };
  async function planIdea(){
    if(ideaBusy)return;
    ideaReset();
    const text=ideaField("text").value.trim(),source=ideaField("source").value;
    if(!text)return ideaMessage("先写一句想法，或点选上方示例。",true);
    ideaLock(true);ideaMessage(source==="api"?"正在请 AI 理解功能与参数…":"正在解析功能…");
    try{
      const draft=await ideaRequest("plan",{text,source,revision:ai.revision});
      ideaDraft=draft;
      ideaField("title").textContent=draft.title;
      ideaField("model").textContent=draft.source;
      ideaField("summary").textContent=draft.summary;
      const size=draft.outline;
      ideaField("size").textContent=(size.mode==="auto"?"自动板框":"指定板框")+"　"+size.mm.join(" × ")+" mm　·　"+size.count+" 个板载器件　·　"+(size.rotation?"旋转布局适配　·　":"")+"预留板边 "+size.clearanceMm+" mm";
      ideaField("desc").textContent=draft.behavior+"。";
      ideaField("parts").replaceChildren(...draft.selected.map(p=>{
        const row=document.createElement("div"),label=document.createElement("b"),code=document.createElement("code"),note=document.createElement("span");
        label.textContent=p.name;code.textContent=p.code;note.textContent=p.reason;
        row.append(label,code,note);return row;
      }));
      ideaField("pins").replaceChildren(...draft.pins.map(p=>{
        const cell=document.createElement("div"),port=document.createElement("b");
        port.textContent=p.port;cell.append(port,"  "+p.use);return cell;
      }));
      ideaField("preview").hidden=false;ideaMessage("");
      ideaField("preview").scrollIntoView({block:"nearest"});
      return draft;
    }catch(e){ideaMessage(e.message,true);ideaField("status").scrollIntoView({block:"nearest"})}
    finally{ideaLock(false)}
  }
  ideaField("plan").onclick=planIdea;
  ideaField("launch").onclick=async()=>{
    if(ideaBusy)return;
    if(!ideaDraft && !await planIdea())return;
    ideaField("auto").checked=true;
    ideaField("auto").onchange();
    await runIdea(false);
  };
  function showIdea(r){
    ideaResult=r;
    const pending=r.stage==="layout";
    ideaProgress(pending?4:6,"done");
    ideaField("heading-result").textContent=pending?"底稿已保存 · 尚未布线":"自动布线与复核完成";
    ideaField("path").textContent=r.directory;
    ideaField("check").textContent="板框实测 "+r.board.measuredMm.join(" × ")+" mm · "+r.nets+" 个网络 · "+r.connections+" 个接点已核对 · "+r.groups+" 种物料共 "+r.parts+" 件。"+r.build.note+"。";
    ideaField("metrics").textContent=pending?
      "待连接 "+r.board.unrouted+" 条飞线 · 图纸、代码和采购单已生成":
      "飞线 "+r.routing.initialUnrouted+" → "+r.board.unrouted+"　·　PCB DRC "+r.board.drc+"　·　网表一致　·　顶层信号 "+r.board.top+"%　·　"+r.board.mm+" mm　·　"+r.board.vias+" 个过孔";
    ideaField("warn").textContent=[r.review,...r.board.warnings,pending?"底稿禁止投板":"尚未投板或实测"].join("。");
    ideaField("route").hidden=!pending;
    ideaField("download").hidden=pending;
    ideaField("layout").hidden=!pending&&!r.layoutId;
    ideaField("next").hidden=pending;
    for(const [key,v] of [["board",r.boardImage],["image",r.image]]){
      ideaField(key).hidden=!v;
      if(v)ideaField(key).src="data:image/png;base64,"+v;
    }
    ideaField("result").hidden=false;
    ideaField("result").scrollIntoView({block:"start"});
  }
  async function runIdea(resume){
    if(ideaBusy||!ideaDraft||(resume&&ideaResult?.stage!=="layout"))return;
    let step=resume?5:1,active=true;
    ideaLock(true);ideaProgress(step);
    ideaField("result").hidden=true;
    ideaMessage(resume?"正在复核底稿并准备布线副本…":"正在启动本机工具，完整流程可能需要几分钟…");
    ideaField("steps").scrollIntoView({block:"nearest"});
    const poll=setInterval(async()=>{
      try{
        const r=await fetch("/api/design/status",{headers:{"X-ChipPilot-Token":hardware.token}});
        const data=await r.json(),n=Number(/^([1-6])\/6/.exec(data.stage)?.[1]);
        if(active&&n>=step){step=n;ideaProgress(step);ideaMessage(data.stage)}
      }catch(_){}
    },1500);
    try{
      const r=resume?await ideaRequest("route",{id:ideaResult.id}):
        await ideaRequest("build",{plan:ideaDraft.plan,autoRoute:ideaField("auto").checked});
      ideaMessage("");showIdea(r);
    }catch(e){
      if(e.layout||resume){showIdea(e.layout||ideaResult);step=Math.max(5,step)}
      ideaProgress(step,"failed");ideaMessage(e.message,true);
      ideaField("steps").scrollIntoView({block:"nearest"});
    }finally{active=false;clearInterval(poll);ideaLock(false)}
  }
  ideaField("build").onclick=()=>runIdea(false);
  ideaField("route").onclick=()=>runIdea(true);
  async function saveIdea(layout){
    try{
      const id=layout?(ideaResult.layoutId||ideaResult.id):ideaResult.id;
      const blob=await ideaRequest("download",{id});
      const a=document.createElement("a");a.href=URL.createObjectURL(blob);
      a.download="ChipPilot-1.2-"+ideaResult.plan.mcu+(layout?"-Layout":"-Routed")+".zip";
      a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000);
    }catch(e){ideaMessage(e.message,true)}
  }
  ideaField("download").onclick=()=>saveIdea(false);
  ideaField("layout").onclick=()=>saveIdea(true);
  ideaField("next").onclick=()=>{
    if(!ideaResult)return;
    closeDialog(ideaField("dialog"));
    field("source").value="local";field("source").dispatchEvent(new Event("change"));
    field("file").value=ideaResult.project;
    for(const k of ["from","to","ioc","rules"])field(k).value="";
    field("mode").value="inspect";field("ai").checked=false;
    openDesign();
  };

  // No design jobs are triggered by chat or model output.
  const designDialog = document.getElementById("design-dialog");
  const field = name => document.getElementById("design-" + name);
  const designState = field("status"), designRun = field("run");
  let lastDesign = null;
  const studioLink=field("studio"), pre=field("pre"), result=field("pre-result");
  if(hardware.live){
    studioLink.href="/studio";
    field("studio-tip").textContent="查看历史工程、定位网络、对比版本并下载验证包";
  }else pre.disabled=true;
  document.getElementById("hero-studio").onclick=()=>studioLink.click();
  let revision=0;
  function invalidateDesign(){
    revision++;
    result.hidden=true;
    field("output").hidden=true;
  }
  designDialog.addEventListener("input",e=>{if(!e.target.readOnly)invalidateDesign()});
  field("align-example").addEventListener("click",invalidateDesign);
  if(hardware.live)for(const btn of designDialog.querySelectorAll("[data-pick]")){
    btn.hidden=false;
    btn.onclick=async()=>{
      const ticket=++revision,kind=btn.dataset.pick;
      const controls=[...designDialog.querySelectorAll("[data-pick]"),pre,designRun];
      controls.forEach(c=>c.disabled=true);
      designState.textContent="请在本机窗口选择文件…";
      try{
        const resp=await fetch("/api/design/pick/"+kind,{method:"POST",headers:{"X-ChipPilot-Token":hardware.token}});
        const r=await resp.json();
        if(ticket!==revision){designState.textContent="输入已改变，保留当前内容";return}
        if(!resp.ok)throw Error(r.error||"选择失败");
        if(r.path){
          field(kind).value=r.path;
          if(kind==="file"){field("ai").checked=false;field("note").value="";designFields()}
          invalidateDesign();
        }
        designState.textContent=r.path?"已选择文件，可先只读预检":"已取消选择";
      }catch(err){designState.textContent=err.message}
      finally{controls.forEach(c=>c.disabled=false)}
    };
  }
  pre.onclick=async()=>{
    const clean=id=>field(id).value.trim().replace(/^"|"$/g,"");
    const source=field("source").value==="local"?clean("file"):field("source").value;
    if(field("source").value==="local"&&!source){designState.textContent="请填写本机工程路径";return}
    const restoring=field("mode").value==="restore",existing=restoring||field("mode").value==="inspect";
    const baseline=restoring?field("baseline").value:null;
    const from=existing?"":clean("from"),to=existing?"":clean("to"),route=field("mode").value==="pcb";
    const ticket=++revision;
    pre.disabled=true;result.hidden=true;designState.textContent="只读检查文件和规则…";
    try{
      const aiRouting=routeOptions(route);
      const resp=await fetch("/api/design/preflight",{method:"POST",headers:{
        "Content-Type":"application/json","X-ChipPilot-Token":hardware.token},
        body:JSON.stringify({source,route,existing,baseline,aiRouting,rename:from||to?[from,to]:null,ioc:existing?"":clean("ioc"),rules:route?clean("rules"):""})});
      const r=await resp.json();
      if(ticket!==revision)return;
      if(!resp.ok)throw Error(r.error||"预检失败");
      result.replaceChildren();
      for(const row of r.checks){
        const line=document.createElement("div");line.dataset.level=row.level;
        const head=document.createElement("strong");
        head.textContent=({pass:"通过",warn:"提示",stop:"阻断"})[row.level]+" · "+row.title;
        line.append(head,document.createTextNode(row.detail));result.append(line);
      }
      result.hidden=false;
      result.scrollIntoView({block:"center"});
      designState.textContent=r.ready?"预检通过，实际连通和 DRC 待验证":"请先处理阻断项";
    }catch(e){if(ticket===revision)designState.textContent=e.message}
    finally{pre.disabled=designRun.disabled}
  };
  function routeOptions(route){
    if(!route||!field("ai").checked)return null;
    if(field("origin").value!=="api")return {replay:field("origin").value};
    if(!ai.available)throw Error("请先设置 API，或选择与工程相符的离线策略。");
    return {revision:ai.revision,rounds:Number(field("rounds").value),goal:field("goal").value,note:field("note").value.trim()};
  }
  function showStrategy(a,attempts){
    const box=field("strategy");
    box.hidden=!a;
    box.replaceChildren();
    if(!a)return;
    const titles={short:"缩短路径",straight:"减少转弯",quiet:"加强隔离",top:"顶层少过孔"};
    const title=document.createElement("strong"),text=document.createElement("p"),list=document.createElement("div");
    title.textContent=a.decision;
    text.textContent=(a.source==="replay"?"离线复用 · ":"")+a.model+" · AI 追加 "+a.extraPasses+" 轮，"+a.feasible+" 轮通过寻路检查，新增 "+a.unique+" 种走线。最终选用第 "+a.selectedPass+" 轮。";
    if(a.cycles){
      text.textContent=a.model+" · "+(a.source==="replay"?"离线复用":a.requests+" 次请求")+" · 转弯 "+a.initial.turns+" → "+a.final.turns+" 处，短段 "+a.initial.shortSpans+" → "+a.final.shortSpans+" 段。";
      for(const c of a.cycles){
        const line=document.createElement("p"),v=c.result;
        line.textContent="第 "+c.number+" 轮 · "+c.focus.map(f=>f.net).join("、")+" · "+
          (v.checked?"PCB DRC "+v.drc+" 组，飞线 "+v.unrouted+"，转弯 "+v.turns+" 处 · ":"")+c.status;
        list.append(line);
      }
      list.classList.add("cycle-lines");
      if(a.stopped){const stop=document.createElement("p");stop.textContent=a.stopped;list.append(stop)}
    }
    for(const f of a.cycles?[]:a.focus){
      const chip=document.createElement("span");
      chip.textContent=(a.selectedFocus?.includes(f.net)?"✓ ":"")+f.net+" · "+titles[f.mode];list.append(chip);
    }
    box.append(title,text,list);
    const initial=attempts.find(p=>p.passNumber===a.baseline);
    const chosen=attempts.find(p=>p.passNumber===a.selectedPass);
    if(initial&&chosen){
      const compare=document.createElement("p");
      const describe=p=>(p.length*.0254).toFixed(2)+" mm，"+p.vias+" 个过孔";
      compare.textContent="本地试布 "+describe(initial)+" → 最终 "+describe(chosen)+"。"+
        (!a.cycles&&a.selectedFocus?.length?"✓ 标记最终一轮采用的寻路偏好。":"");
      box.append(compare);
    }
  }
  field("config").onclick=()=>{
    aiSaveBtn.textContent="保存接口设置";
    openAiSettings();
  };
  aiDialog.addEventListener("close",()=>{
    aiSaveBtn.textContent="保存并启用";
    aiApiKey.value="";
  });
  field("rounds").onchange=field("ai").onchange=field("origin").onchange=()=>{invalidateDesign();designFields()};
  field("probe").onclick=async()=>{
    const status=field("probe-state"),key=ai.revision,btn=field("probe");
    btn.disabled=true;status.dataset.error="false";status.textContent="正在验证策略格式…";
    try{
      await aiConfigRequest("route-probe",{revision:key});
      if(key===ai.revision)status.textContent="接口与策略格式验证通过";
    }catch(err){
      if(key===ai.revision){status.dataset.error="true";status.textContent=err.message}
    }finally{btn.disabled=!ai.available||designRun.disabled}
  };
  function designFields() {
    const local = field("source").value === "local", pcb = field("mode").value === "pcb";
    const restoring=field("mode").value==="restore",existing=restoring||field("mode").value==="inspect";
    const baseline=restoring?field("baseline").value:null;
    field("restore").hidden=!restoring;
    field("from").closest(".design-row").hidden=existing;
    field("pin-settings").hidden=existing;
    designRun.textContent=restoring?"新建补线副本并验证":existing?"开始只读体检":"生成副本并验证";
    field("local").hidden = !local;
    field("routing").hidden = !pcb;
    if(!pcb)field("ai").checked=false;
    field("assist").hidden=!pcb;
    const replay=field("ai").checked&&field("origin").value!=="api";
    field("plan").hidden=!field("ai").checked;
    field("options").hidden=!field("ai").checked||replay;
    field("offline-note").hidden=!replay;
    field("ai").disabled=!hardware.live||designRun.disabled;
    field("config").disabled=!hardware.live||designRun.disabled;
    field("config").hidden=replay;
    field("probe").disabled=!ai.available||designRun.disabled;
    field("provider").textContent=!hardware.live?"使用 chat.cmd 启用":replay?"离线复用 · 不请求 API":ai.available?
      ((field("ai").checked?"":"当前仅本地 · ")+ai.label+" / "+ai.model):
      (field("ai").checked?"请先配置接口":"当前仅本地 · 可选接入 API");
    const rounds=Number(field("rounds").value);
    field("round-info").textContent=rounds>1?
      "最多 "+rounds+" 次。先跑本地 DRC，每轮根据检查结果重新规划。连续两轮没有改善且已有合格方案时提前结束。":
      "请求一次策略，本地 A* 最多追加 3 轮。选择 2 次或以上可开启 DRC 多轮反馈。";
    if(field("ai").checked)designRun.textContent=replay?"复用策略并验证副本":rounds>1?"开始反馈迭代 · 最多 "+rounds+" 次":"AI 规划并验证副本";
    field("tip").textContent = restoring?"需要原始布局和相符的已验证基准。未找到可恢复的单一缺口时停止。":existing
      ? "仅检查单图页工程，原件保持不变。体检报告包含焊盘、直线段和网络信息，请按需分享。" : pcb
      ? "ChipPilot 自主规划路径，嘉立创 CLI 逐段画线。需要空白 PCB，已有布局或走线会停止。"
      : "已有 EDA 工程需指定网络改名或 .ioc 改脚。仅修改副本原理图，已有 PCB 需另行同步。";
    if (!hardware.live) {
      designRun.disabled = true;
      designState.textContent = "使用 chat.cmd 启动本机桥后可生成工程。";
    }
  }
  async function refreshBaselines(){
    if(!hardware.live)return;
    try{
      const response=await fetch("/api/studio/history",{headers:{"X-ChipPilot-Token":hardware.token}});
      if(!response.ok)return;
      const select=field("baseline"),selected=select.value;
      const jobs=await response.json();
      while(select.options.length>2)select.remove(2);
      for(const job of jobs)if(job.available&&job.canRestore)
        select.add(new Option(job.name+" · "+job.id,job.id));
      if(Array.from(select.options).some(o=>o.value===selected))select.value=selected;
    }catch(_){}
  }
  function openDesign() { designFields(); openDialog(designDialog);refreshBaselines(); }
  field("open").addEventListener("click",openDesign);
  document.getElementById("hero-design").addEventListener("click",openDesign);
  field("source").addEventListener("change", function () {
    const demo=field("source").value.includes("design-demo-complex/");
    field("rounds").value=demo?"4":"1";
    field("goal").value=demo?"compact":"balanced";
    field("note").value="";
    field("origin").value="api";
    field("note").placeholder=demo?"例如，优先减少短段和转弯，保护高速回流":"例如，缩短总线并减少转弯";
    field("ai").checked=false;
    const inspectDemo=field("source").value.includes("examples/board-check/");
    if(inspectDemo){field("mode").value="inspect";field("baseline").value="R1"}
    else if(["inspect","restore"].includes(field("mode").value)&&field("source").value!=="local")field("mode").value="pcb";
    const preset="examples/design-demo-complex/";
    field("ioc").value=demo ? preset+"CubeMX/DeepLoop/DeepLoop.ioc" : "";
    if (demo || field("rules").value===preset+"deeploop-rules.json") {
      field("rules").value=demo ? preset+"deeploop-rules.json" : "";
    }
    if (demo) {
      field("mode").value="pcb";
      field("from").value=field("to").value="";
      field("pin-settings").open=field("routing").open=true;
    }
    if (hardware.live) designState.textContent=demo ?
      "只改副本 · PROBE_IN 从 PA7 移到 PB1。比较 5 轮路径，完成后回读网表和 DRC。" :
      "输出到工程下的 design-runs 文件夹";
    field("output").hidden=true;
    designFields();
  });
  field("align-example").addEventListener("click", function () {
    field("ai").checked=false;
    field("note").value="";
    field("origin").value="api";
    field("source").value="examples/reconcile/rerouted.net";
    field("rules").value="";
    field("ioc").value="examples/reconcile/firmware/Loopback.ioc";
    field("from").value=field("to").value="";
    field("output").hidden=true;
    designState.textContent="示例会将 PROBE_IN 移到 PB1。未使用的主控引脚会产生 DRC 提示。";
    designFields();
  });
  field("mode").addEventListener("change", function () { if(["inspect","restore"].includes(field("mode").value)&&!field("source").value.startsWith("examples/board-check/")){
      field("source").value="local";
    }else if(!["inspect","restore"].includes(field("mode").value)&&field("source").value.startsWith("examples/board-check/")){
      field("source").value="";
    }
    invalidateDesign();designFields();
  });
  function showDesignAudit(r) {
    const audit=r.layoutAudit, check=r.screening;
    field("audit").hidden=!audit || !check;
    if (!audit || !check) return;
    const names={ground:"地",power:"电源",clock:"时钟",pair:"差分",highSpeed:"高速",
      sensitive:"敏感",bus:"总线",signal:"信号"};
    const mm=value=>(value*.0254).toFixed(2);
    const plane=check.reference;
    field("numbers").textContent=(r.restored?"补回 "+mm(r.restored.lengthMil)+" mm 顶层线":("共 "+r.attempts.length+" 轮规划，选用第 "+r.selected+" 轮"))+" · 铜线 "+mm(audit.length)+
      " mm · "+(r.netlistVerified ? "逐脚网表与铜线连通一致" : "网表待核验");
    const turns=audit.corners;
    const caps=audit.decoupling || [];
    const zones=Object.keys(r.zones || {});
    const drops=audit.verifiedGroundDrops || 0;
    const metrics=check.routing, taper=audit.dropReport;
    const fanouts=(audit.matches || []).filter(g=>g.mode==="fanout");
    const missingLoads=audit.supply?.missingLoads || [];
    field("physical").textContent=(zones.length ? zones.length+" 个区 · "+zones.join("、")+"。" : "")+
      (metrics ? "信号顶层占比 "+(metrics.topSignalPercent==null ? "无信号" : metrics.topSignalPercent+"%")+
        "，同层间距例外 "+metrics.pitchExceptions.length+" 对，跨层近邻平行 "+metrics.layerParallel.length+
        " 对，正交 / 斜交 "+metrics.orthogonalCrossings+" / "+metrics.obliqueCrossings.length+" 处。" : "")+
      (taper && !taper.disabled ? "泪滴 "+taper.count+" 处，其中过孔入口 "+taper.viaEntries+" 处。" : "")+
      (Number.isInteger(audit.shortSpans) ? "短于 15 mil 的直段 "+audit.shortSpans+" 段。" : "")+
      (Number.isInteger(turns?.turns45) ? "45° 转向 "+turns.turns45+" 处。" : "")+
      fanouts.map(g=>g.nets.length+" 线对称扇出，节距 "+g.pitch+" → "+g.endPitch+
        " mil，最大长度差 "+mm(g.skew)+" mm。").join("")+
      (missingLoads.length ? missingLoads.join("、")+" 未指定负载电流，需复核线宽和压降。" : "")+
      (turns ? "转弯直角 "+turns.rightAngles+" 处，锐角 "+turns.acuteAngles+" 处。" : "")+
      (turns && Number.isInteger(turns.beveledSectors) ?
        turns.junctions+" 个分支接点，实心铜倒角 "+turns.beveledSectors+" 处，锐角分叉 "+turns.junctionAcute+
        " 处，未倒角 "+turns.unbeveledSectors+" 处。" : "")+
      (caps.length ? "去耦 "+caps.length+" 路，最长 "+mm(Math.max(...caps.map(c=>c.lengthMil)))+" mm。" : "")+
      (drops ? drops+" 个地过孔已核实接入同一底层铜区。" : "");
    const corridors=Object.entries(plane.criticalCorridors || {});
    const criticalIssues=corridors.filter(([,v])=>v.violations).map(([n])=>n);
    field("return").textContent=(plane.referenceOnly ? "底层地铜专用，已核验 "+plane.regions+" 个连通铜区。" : "")+
      (corridors.length ? (criticalIssues.length ? "高速回流需复核 "+criticalIssues.join("、")+"。" :
       "高速及敏感网络 "+corridors.length+" 条，按线宽检查未发现跨越地铜缺口或过孔钻孔的线段。") : "")+
      (plane.status==="screened"
      ? "顶层信号线下方的 "+plane.samples+" 个抽样点均有地铜，排除 "+plane.excludedPadEscapes+" 个通孔引出区采样点。"
      : (plane.reason||("底层信号 "+(plane.bottomSignals||[]).length+" 条，地铜投影缺口 "+
        Object.values(plane.uncovered||{}).reduce((a,b)=>a+b,0)+" 个采样点，需复核回流。")))+
      "已核对 "+check.silkscreen.checked+" 个位号，"+check.silkscreen.issues.length+
      " 个丝印提示，"+check.parallelRisks.length+" 处长距离平行风险。";
    const body=field("rows");
    body.replaceChildren();
    for (const n of r.order) {
      const rule=r.ruleSummary[n], stat=audit.stats[n], row=document.createElement("tr");
      const rank=(audit.priority || {})[n];
      for (const value of [n,names[rule.class],rank && rank.criticalRefs.join("、") || "—",
                           rank ? rank.density : "—",rule.width+" / "+rule.branch,mm(stat.length),stat.vias]) {
        const cell=document.createElement("td");
        cell.textContent=value;
        row.appendChild(cell);
      }
      body.appendChild(row);
    }
    field("caution").textContent=(check.warnings.length ? check.warnings.join("。")+"。" : "")+
      (check.unbudgeted.length ? "尚无完整电流与压降预算的网络有 "+check.unbudgeted.join("、")+"。" : "")+
      "SI、PI、EMC 只做布线预检。阻抗、温升、辐射与绝缘仍需专项验证。";
  }
  field("copy").addEventListener("click",async function () {
    field("path").select();
    try { await navigator.clipboard.writeText(field("path").value); toast("已复制路径"); }
    catch (_) { toast("路径已选中，按 Ctrl+C 复制"); }
  });
  field("save").addEventListener("click",function () {
    if (lastDesign) downloadBlob({name:"ChipPilot-design.json",mime:"application/json",content:JSON.stringify(lastDesign,null,2)});
  });
  designRun.addEventListener("click",async function () {
    if (!hardware.live || designRun.disabled) return;
    const local = field("source").value === "local";
    const source = local ? field("file").value.trim().replace(/^"|"$/g,"") : field("source").value;
    const restoring=field("mode").value==="restore",existing=restoring||field("mode").value==="inspect";
    const baseline=restoring?field("baseline").value:null;
    const from = existing?"":field("from").value.trim(), to = existing?"":field("to").value.trim();
    const ioc = existing?"":field("ioc").value.trim().replace(/^"|"$/g,"");
    if (ioc && (from || to)) { designState.textContent = "改脚与改名请分开执行，请清空其中一项。"; return; }
    field("output").hidden = true;
    if (local && !source) { designState.textContent = "请填写本机文件的完整路径。"; return; }
    if (Boolean(from)!==Boolean(to)) { designState.textContent = "请同时填写原网络名和新名称。"; return; }
    const route = field("mode").value === "pcb";
    const headers = {"Content-Type":"application/json","X-ChipPilot-Token":hardware.token};
    revision++;
    let aiRouting;
    try{aiRouting=routeOptions(route)}catch(e){designState.textContent=e.message;return}
    const controls = [pre,field("config"),field("probe"),...designDialog.querySelectorAll("select, input:not([readonly]), #design-align-example, [data-pick]"),designRun];
    controls.forEach(el=>el.disabled=true);
    const started = Date.now();
    designState.textContent="准备独立工程…";
    const ticker = setInterval(async function () {
      try {
        const progress = await (await fetch("/api/design/status",{headers})).json();
        if (progress.stage && designRun.disabled) designState.textContent=progress.stage+" · "+Math.round((Date.now()-started)/1000)+" 秒";
      } catch (_) {}
    },1600);
    try {
      const response = await fetch("/api/design/build",{method:"POST",headers,
        body:JSON.stringify({source,route,existing,baseline,aiRouting,ioc,rules:route?field("rules").value.trim().replace(/^"|"$/g,""):"",rename:from ? [from,to] : null})});
      const data = await response.json();
      if (!response.ok || !data.ok) throw Error(data.error || "生成失败");
      const r = lastDesign = data.result;
      field("pathname").textContent=existing&&!restoring?"离线体检报告路径":"生成的工程路径";
      field("copy").textContent=existing&&!restoring?"复制报告路径":"复制工程路径";
      field("review").textContent=existing&&!restoring?"查看问题与飞线 · 导出体检报告 ↗":"复盘当前 PCB · 导出工程包 ↗";
      designState.textContent = restoring?"已保存补线副本 · 重开验证通过":existing?"体检完成 · "+r.issues+" 条问题记录":r.status==="checked" ? "已重开验证 · 本地检查通过" : "已生成 · 请复核报告";
      const task=r.directory.split(/[\\/]/).pop();
      field("review").hidden=!r.geometryVerified&&!existing;
      field("review").href="/studio#"+encodeURIComponent(task);
      showStrategy(r.aiRouting,r.attempts);
      showDesignAudit(r);
      field("path").value=r.project;
      field("output").dataset.status=r.status;
      field("facts").textContent = r.nets+" 个网络  ·  "+r.pins+" 个引脚"+(route||existing ?
        "  ·  "+r.lines+" 段铜线  ·  "+r.vias+" 个过孔  ·  "+r.unrouted+" 条飞线" : "");
      const moved = r.moves ? (r.moves.length ? r.moves.map(m=>m.net+" 由 "+m.old+" 移到 "+m.new).join("，")+"。" : "匹配的 GPIO 引脚已一致。") : "";
      field("check").textContent = moved+"原理图 DRC "+r.schematicDRC.length+" 组"+
        (route||existing ? "，PCB DRC "+r.pcbDRC.length+" 组。" : "。")+(r.notice||"")+" 请在投板前人工复核。";
      const rules = [...new Set([...r.schematicDRC, ...(r.pcbDRC || [])].map(x=>x.rule||x.name).filter(Boolean))];
      if (rules.length) field("check").textContent += " 需复核的规则包括 "+rules.slice(0,5).join("、")+"。";
      const pictures=field("pictures");
      pictures.replaceChildren();
      for (const name of ["schematic.png","board.png"]) {
        if (!data.images[name]) continue;
        const img = document.createElement("img");
        img.alt = name==="board.png" ? "PCB 双层走线" : "原理图";
        img.src = "data:image/png;base64,"+data.images[name];
        pictures.appendChild(img);
      }
      field("output").hidden=false;
      field("output").scrollIntoView({block:"start"});
    } catch (err) { designState.textContent=err.message; }
    finally {
      clearInterval(ticker);controls.forEach(el=>el.disabled=false);
      field("probe").disabled=!ai.available;
      // An API call always requires explicit opt-in for the next job.
      field("ai").checked=false;
      designFields();
    }
  });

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

  document.getElementById("wb-guide").addEventListener("click", function () {
    openDialog(document.getElementById("loop-help"));
  });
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

  [helpDialog, pinsDialog, aiDialog, mcuDialog, reviewDialog, lcedaDialog].forEach(function (dialog) {
    if (!dialog) return;
    dialog.addEventListener("click", function (event) {
      if (event.target === dialog) closeDialog(dialog);
    });
  });

  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && currentAiStream && !currentAiStream.stopped) {
      stopAiStream();
    }
  });

  /* ------------------------------------------------------------- boot */
  function init() {
    pinsDialogTable.innerHTML = pinsTableHtml();
    appendBotMessage(engine.greeting());
    addWelcomeHardwareChip();
    addWelcomeAiChip();
    updateWorkbench(engine.getView());
    updateHardwareUI();
    updateAIUI();
    updateMcuUI();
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
    hardware: hardware,
    detect: function () { return runHardwareIntent("检测实物", "detect"); },
    measure: function () { return runHardwareIntent("运行实测", "measure"); },
    diagnose: function () { return runHardwareIntent("连接诊断", "diagnose"); },
    ai: ai,
    toggleAi: toggleAi,
    openAiSettings: openAiSettings,
    openMcuDialog: openMcuDialog,
    mcuFocusId: function () { return mcuFocusId; },
    stopAi: stopAiStream,
    isStreaming: function () { return !!currentAiStream; },
    review: function () { return currentReview; },
    reviewSource: function () {
      if (!currentReviewSource) return null;
      return {
        kind: currentReviewSource.kind,
        path: currentReviewSource.path || "",
        name: currentReviewSource.name || "",
      };
    },
    lcedaStatus: function () { return lcedaStatusInfo; },
    openLceda: openLcedaDialog,
    openReview: openReviewDialog,
  };

  init();
})();
