/*
 * ChipPilot 芯航 v0.6 — chat dialogue core (R1 case + free questions).
 *
 * Pure state machine + intent parsing; no DOM and no network.  It is UMD-like
 * so the same file powers the browser page and the Node test-suite.
 *
 * Safety contract (mirrors the v0.1 CLI):
 *   - JP1 is always declared by the user; the jumper is never guessed.
 *   - The engine only produces analysis; export happens after an explicit
 *     confirmation and never overwrites a project file.
 *   - No flashing, no EDA mutation, no real-model call.
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory();
  } else {
    root.ChipPilotChatCore = factory();
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  function hardwareIntent(raw, simulated) {
    var t = String(raw || "").trim();
    if (!t) return null;
    if (/(?:不要|先别|不用|别|无需|取消|停止|暂不|先不|不想|不必|禁止|不再|do not|don't|don’t|never).*?(?:检测|扫描|实测|回环|串口|设备|板子|measure|detect|scan)/i.test(t)) return "skip";
    if (/实测结果|读取实测|实测了吗|有没有实测|上次实测|最近一次实测|上次回环|查看实测|上次模拟回环/i.test(t)) return "last";
    if (/上次检测|实物状态|硬件状态|设备状态|实物在线吗|检测到实物了吗|板子在线吗|实物到货了吗|有实物吗|有板子吗|板子连上了吗|connected device/i.test(t)) return "status";
    if (/怎么.*(?:连接|接).*(?:实物|板子|串口|电脑)|如何.*(?:连接|接).*(?:实物|板子|串口|电脑)|实物.*怎么接|连接方法|接线方法|USB.?TTL|USB转串口|串口驱动/i.test(t)) return "guide";
    if (/连接诊断|诊断串口|诊断.*(?:调试器|串口|ST.?Link)|ST.?Link|STLink|DAPLink|CMSIS.?DAP|没有.*串口|找不到.*串口|为什么.*串口|未发现.*串口|串口.*(?:没有|不见)|probe.*serial/i.test(t)) return "diagnose";
    if (/^(?:运行模拟回环|检测模拟设备)$/.test(t)) {
      if (!simulated) return "skip";
      return t === "运行模拟回环" ? "measure" : "detect";
    }
    var cmd = t.replace(/^(?:请帮我|请|帮我|现在|麻烦你)\s*/, "").replace(/[。！!]$/, "");
    if (/^(?:运行实测|开始实测|实测一下|测一下板子|测一下实物|实物实测|实测|run measurement|measure hardware)$/i.test(cmd)) return "measure";
    if (/^(?:下一步|接着)怎么实测[?？]?$/.test(t)) return null; // Use the offline checklist.
    if (/(?:怎么|如何|能否|为什么|是否|可以|需要|会不会|想知道|[?？]|吗$)/.test(t) && /(?:实测|检测|扫描|回环|measure|detect|scan)/i.test(t)) return "guide";
    if (/^(?:检测实物|检测一下实物|实物检测|硬件检测|检测硬件|找板子|找实物|连接实物|扫描串口|搜索串口|扫描设备|检测设备|重新检测|再检测|detect hardware|scan hardware)(?:一下|一次)?$/i.test(cmd)) return "detect";
    if (/接好.{0,6}(?:实物|板子|串口)|连上.{0,6}(?:实物|板子|串口)|实物.{0,4}(?:接好|连上|插上)/.test(t)) return "status";
    return null;
  }


  var POS_TEXT = { "1-2": "1-2", "2-3": "2-3", "open": "open（断开）" };
  var STATE_LABELS = {
    MATCH: "一致",
    CHANGE: "需修改",
    OPEN: "断路",
    REMAP: "需审查",
    UNKNOWN: "无法推演",
    IDLE: "待声明",
  };

  var RE = {
    reset: /(?:重置|清空|重新开始|从头|重来|reset)/i,
    jp1Compare: /(?:1-2|2-3).{0,12}(?:区别|哪个|选哪|怎么选|对比|比较)|(?:区别|哪个好|怎么选).{0,12}(?:1-2|2-3)/,
    demo: /四步|四个场景|四步回环|演示|走一遍|\bdemo\b/i,
    i2c: /i2c|i²c|iic|oled|aht20|传感器|温湿度|外设|0x3c|0x3d|0x38|jp2|jp3/i,
    flash: /烧录|烧进|烧写|烧入|st-?link|stlink|flasher|\bflash\b|自动改|自动修改|直接改(?:我的|工程|文件|代码)|(?:改|动)(?:我的)?(?:工程|eda)|连(?:接)?\s*eda|实时(?:会话|接口)|自动下载|自动修复/i,
    verify: /到货|实物|实测|测过|测了吗|验证过|验证了吗|示波器|上电|板子到|真实板|真实硬件|能测吗|跑过吗/i,
    next: /下一步|怎么接|怎么测|怎么开始|先做什么|从哪开始|入门|指南|步骤|怎么焊|首次|开始测|怎么验证|验收/i,
    why: /为什么|为啥|原因|读不到|失配|mismatch|cp_high|cp_low|怎么不行|怎么回事|错在哪/i,
    pins: /引脚表|引脚对照|pin\s*map|排针|接线表|哪个脚|脚号|j1|j2|速查|对照表/i,
    reserved: /保留|不能用|哪些脚|占用|pa13|pa14|pa15|pb3|pb4|pb2|pa11|pa12|边界|范围|支持哪些|限制|r3|1\s*k/i,
    check: /检查|核对|推演|复测|重新算|再算|再看|看看|状态|结果|怎么样|如何|行不行|可以吗|对吗|匹配吗|一致吗|有没有问题|对不对/i,
    export: /导出|生成|补丁|差异|diff|改(?:一下|改)?(?:固件|头文件|代码|配置)|帮我改|改写|保存|cp_map/i,
    cancel: /取消|先不|暂不|先别|不要|不用|算了|再想想|不改了|别导|停一下/,
    strongConfirm: /(?:确认|确定|同意|批准).{0,8}(?:导出|生成|修改|改|执行)|(?:就按这个|按这个|按这个来).{0,4}(?:改|来|导出|生成)|(?:导出|生成)(?:吧|确认)|直接导出|可以导出|开始导出/,
    shortAffirm: /^(?:好|好的|好呀|可以|行|行吧|没问题|嗯+|是的|对|就这样|确认|确定|ok|okay|yes|go)[。.!！~～]*$/i,
    help: /帮助|怎么用|能做什么|会做什么|会什么|你是谁|介绍一下|你能干|help/i,
    greet: /\b(?:hi|hello|hey)\b|你好|您好|嗨|哈喽|在吗|早上好|晚上好|下午好/i,
    thanks: /谢谢|感谢|辛苦|多谢|thank/i,
    ack: /^(?:好|好的|嗯+|哦|收到|ok|okay)[。.!！~～]*$/i,
    exportFollow: /(?:按|用|照)[^，。；\n]{0,10}(?:导出|刚才|生成)[^，。；\n]{0,10}(?:头文件|cp_map|映射)|(?:导出|生成)的(?:头文件|cp_map)[^，。；\n]{0,14}(?:编译|烧录|烧入|改用|用了)/,
  };

  function normalize(raw) {
    return String(raw == null ? "" : raw)
      .replace(/[\uFF10-\uFF19]/g, function (ch) {
        return String.fromCharCode(ch.charCodeAt(0) - 0xFEE0);
      })
      .replace(/[\u2010-\u2015\u2212\uFF0D]/g, "-")
      .replace(/\u3000/g, " ")
      .replace(/[ \t]+/g, " ")
      .trim();
  }

  function chip(label, text) {
    return { label: label, text: text || label };
  }

  function jp1Chips() {
    return [
      chip("1-2（接 PB1）", "JP1 接在 1-2"),
      chip("2-3（接 PA7）", "JP1 改到 2-3 了"),
      chip("open（拔掉跳帽）", "把跳帽拔掉，JP1 现在是 open"),
    ];
  }

  function parseDeclarations(raw, state, data) {
    var text = normalize(raw);
    var result = { jp1: null, firmware: null, invalid: null };

    /* ---------------- firmware ---------------- */
    var negNew =
      /(?:还没|还没有|没有|没|未|先不|不打算|不用)[^，。；\n]{0,8}(?:换成|改用|改成|升级|烧录|烧入|换)[^，。；\n]{0,6}(?:新|PA7)/.test(text) ||
      /(?:还没|还没有|没有|没|未)[^，。；\n]{0,6}(?:用|换|改|烧录|编译)[^，。；\n]{0,6}(?:新|PA7)/.test(text) ||
      /(?:新(?:版(?:本)?|的)?(?:固件|程序|头文件|版本)|PA7)[^，。；\n]{0,8}(?:还没|还没有|没有|没|未|不打算|先不)[^，。；\n]{0,6}(?:烧录|烧入|编译|换成|改用|生效|用)/.test(text);
    var exportFollow = RE.exportFollow.test(text);
    var oldHit =
      /旧(?:版(?:本)?|的)?(?:固件|程序|头文件|版本)|原来的?(?:固件|程序|头文件)|原版(?:固件|程序)|还是旧|仍是旧|没改固件|未改固件|继续用旧|读\s*(?:的)?\s*PB1|PB1\s*(?:的)?(?:固件|版本)|PB1\s*采样|固件.{0,4}(?:没|未|没有)(?:改|换|动)/.test(text);
    var newHit =
      !negNew &&
      /新(?:版(?:本)?|的)?(?:固件|程序|头文件|版本)|改用新|换成新|改用了新|用.{0,4}新.{0,4}(?:固件|程序|头文件)|读\s*(?:的)?\s*PA7|PA7\s*(?:的)?(?:固件|版本)|PA7\s*采样|已(?:经)?(?:改用|换成|改成|烧录|烧入|重新编译).{0,16}(?:新|PA7|头文件)/.test(text);

    if (exportFollow) {
      if (state.lastExport && state.lastExport.indexOf("1-2|") === 0) result.firmware = "old";
      else result.firmware = "new";
    } else if (newHit && oldHit) {
      if (/换成新|改用新|改成新|改用了新|升级.{0,4}新|烧录.{0,4}新|烧入.{0,4}新|已(?:经)?改用|已(?:经)?换成|已(?:经)?改成|已(?:经)?烧/.test(text)) {
        result.firmware = "new";
      } else if (/换回旧|改回旧|用回旧|退回旧|还是旧|仍是旧|继续用旧/.test(text)) {
        result.firmware = "old";
      }
    } else if (newHit) {
      result.firmware = "new";
    } else if (oldHit) {
      result.firmware = "old";
    }

    /* ---------------- JP1 ---------------- */
    var compareOnly = RE.jp1Compare.test(text);
    var peripheralTalk = RE.i2c.test(text);
    var skipForPeripheral = peripheralTalk && !/jp1|跳帽|1-2|2-3/i.test(text);
    if (skipForPeripheral) return result;

    if (/(?<!\d)1\s*(?:-|到|至|~)\s*3(?!\d)/.test(text) ||
        (/(?<!\d)1\s*(?:-|到|至|~)\s*2(?!\d)/.test(text) &&
         /(?<!\d)2\s*(?:-|到|至|~)\s*3(?!\d)/.test(text) &&
         /都|同时|两个|全部|全接|一起|区别|哪个|还是/.test(text)) ||
        /(?:两个|两组|全部|三个).{0,4}(?:都)?(?:短接|接上|连上)/.test(text)) {
      result.invalid = "JP1 一次只能短接一对：**1-2**（接 PB1）、**2-3**（接 PA7），或者拔掉跳帽（open）。";
      return result;
    }
    if (compareOnly) return result;

    var tokens = [];
    var probe = text;
    if (/jp[23]/i.test(text) && !/jp1/i.test(text)) {
      probe = text.replace(/jp[23][^，。；\n]*/gi, " ");
    }
    // Negations such as "不要拔掉" must not become an open declaration.
    probe = probe.replace(/(?:不要|别|不能|不可以|先不|不用|不是)\s*(?:把[^，。；\n]{0,8})?(?:断开|拔掉|拔下|拔了|拔开|开路|断路|悬空|open)/gi, " ");

    var re12 = /(?<!\d)1\s*(?:-|到|至|~)\s*2(?!\d)/g;
    var re23 = /(?<!\d)2\s*(?:-|到|至|~)\s*3(?!\d)/g;
    var reOpen = /open|断开|开路|断路|拔(?:掉|下|了|去|开|出)|取下|拆(?:掉|下)|悬空|没接|不接|空着/gi;
    var m;
    while ((m = re12.exec(probe)) !== null) tokens.push({ pos: "1-2", index: m.index });
    while ((m = re23.exec(probe)) !== null) tokens.push({ pos: "2-3", index: m.index });
    while ((m = reOpen.exec(probe)) !== null) {
      var before = probe.slice(Math.max(0, m.index - 4), m.index);
      if (!/(?:jp2|jp3|i2c|传感器|oled)/i.test(before)) tokens.push({ pos: "open", index: m.index });
    }
    tokens.sort(function (a, b) { return a.index - b.index; });

    if (tokens.length) {
      result.jp1 = tokens[tokens.length - 1].pos;
      return result;
    }

    /* Pin-only declarations: "接 PB1", "PA7", "固件读 PB1，JP1 接 PA7". */
    var asksAboutPins = /[?？]|吗|什么|哪|怎么|为什么|是否/.test(probe);
    var jp1Word = /jp1|跳帽|短接|接回|接在|接到|改到|改回|换到|换回|插到|设为|改成|换成/i.test(probe);
    if (asksAboutPins && !jp1Word) return result;

    var pinTokens = [];
    var rePin = /\b(PA7|PB1)\b/gi;
    while ((m = rePin.exec(probe)) !== null) {
      var p = m[0].toUpperCase();
      var pre = probe.slice(0, m.index);
      var post = probe.slice(m.index + m[0].length);
      var nearBefore = pre.slice(-16);
      var nearAfter = post.slice(0, 16);
      var jp1CueBefore = /(?:jp1|跳帽|短接|接回|接在|接到|改到|改回|换到|换回|插到|设为|改成|换成|接|是|为)\s*(?:到|在|为|回)?\s*$/i.test(pre.slice(-16));
      var fwCue = /读|固件|程序|头文件|采样|版本|烧录|烧入|编译/.test(nearBefore + " " + nearAfter);
      if (jp1CueBefore || !fwCue) {
        pinTokens.push({ pin: p, index: m.index });
      }
    }
    if (pinTokens.length) {
      var lastPin = pinTokens[pinTokens.length - 1].pin;
      result.jp1 = lastPin === "PA7" ? "2-3" : "1-2";
    }
    return result;
  }

  function parseScenario(text) {
    var t = normalize(text);
    if (RE.demo.test(t)) return "demo";
    if (RE.flash.test(t)) return "flash";
    if (RE.i2c.test(t)) return "i2c";
    if (RE.reserved.test(t)) return "reserved";
    if (RE.pins.test(t)) return "pins";
    if (RE.next.test(t)) return "next";
    if (RE.verify.test(t)) return "verify";
    if (RE.why.test(t)) return "why";
    if (RE.export.test(t)) return "export";
    if (RE.check.test(t)) return "check";
    if (RE.help.test(t)) return "help";
    if (RE.greet.test(t)) return "greet";
    if (RE.thanks.test(t)) return "thanks";
    if (RE.ack.test(t)) return "ack";
    return "fallback";
  }

  function createEngine(data) {
    if (!data || !data.analysis || !data.firmware) throw new Error("chat data missing");
    var D = data;

    function freshState() {
      return {
        jp1: null,
        firmware: "old",
        pending: null,
        exported: [],
        lastExport: null,
      };
    }

    var state = freshState();

    function currentKey() {
      return state.jp1 ? state.jp1 + "|" + state.firmware : null;
    }

    function currentAnalysis() {
      var key = currentKey();
      return key ? D.analysis[key] : null;
    }

    function fwInfo(id) {
      return D.firmware[id] || { label: "当前固件", button: "当前固件", active: "", source: "", note: "" };
    }

    function fwLabelFor(analysis) {
      if (analysis && analysis.firmware) return fwInfo(analysis.firmware).label;
      return "当前固件";
    }

    function getView() {
      var key = currentKey();
      var a = key ? D.analysis[key] : null;
      return {
        jp1: state.jp1,
        firmware: state.firmware,
        key: key,
        analysis: a,
        state: a ? a.state : "IDLE",
        stateLabel: STATE_LABELS[a ? a.state : "IDLE"] || "待声明",
        result: a ? a.prediction.result : null,
        checks: a ? a.prediction.checks : 0,
        connected: state.jp1 ? D.board.routes[state.jp1] : null,
        reads: fwInfo(state.firmware).active,
        firmwareLabel: fwInfo(state.firmware).label,
        exported: !!(key && state.exported.indexOf(key) !== -1),
        pending: !!(key && state.pending === key),
        lastExport: state.lastExport,
        lastExportPosition: state.lastExport ? state.lastExport.split("|")[0] : null,
      };
    }

    /* ---------------- result / explanation copy ---------------- */

    function shortResult(analysis) {
      var p = analysis.prediction;
      if (p.result === "CP_PASS") return "10 次采样全部通过（`CP_PASS`）";
      if (p.result === "CP_HIGH_MISMATCH") return "第 " + p.checks + " 次输出拉高时会读成低（`CP_HIGH_MISMATCH`）";
      if (p.result === "CP_LOW_MISMATCH") return "第 " + p.checks + " 次输出拉低时会读成高（`CP_LOW_MISMATCH`）";
      if (p.result === "UNKNOWN") return "初始化映射已经变化，无法用旧配置推演（`UNKNOWN`）";
      return p.result;
    }

    function outcomeText(a) {
      if (a.state === "MATCH") {
        return "固件读取脚与 JP1 路由一致：PB0 经 R3 送到 **" + a.connected + "**，固件也读 **" + a.reads + "**，理想下拉模型下 10 次采样全部通过。";
      }
      if (a.state === "CHANGE") {
        if (a.position === "2-3" && a.reads === "PB1") {
          return "JP1 2-3 已经把 PB0 经 R3 接到 PA7，但固件仍读 PB1；" + shortResult(a) + "。";
        }
        if (a.position === "1-2" && a.reads === "PA7") {
          return "固件读 PA7，可 JP1 1-2 把 PB0 经 R3 送到了 PB1；" + shortResult(a) + "。";
        }
        return a.advice;
      }
      if (a.state === "OPEN") {
        return "JP1 断开时，PB0 的 1 kΩ 信号到不了 PB1 或 PA7，两个输入都被下拉拉低；" + shortResult(a) + "。软件改脚接不通断路。";
      }
      return a.advice;
    }

    function explainCase(a) {
      if (a.state === "CHANGE") {
        if (a.position === "2-3" && a.reads === "PB1") {
          return "因为固件还把采样脚设在 PB1，而 JP1 2-3 把 PB0 经 R3 接到了 PA7。PB1 被下拉拉低：第一次输出低时读到低，第二次输出拉高时 PB1 仍读低，所以第 2 次采样就报 `CP_HIGH_MISMATCH`。";
        }
        if (a.position === "1-2" && a.reads === "PA7") {
          return "因为固件把采样脚设在 PA7，可 JP1 1-2 把 PB0 经 R3 送到了 PB1。PA7 被下拉拉低：第二次输出拉高时它仍读低，所以第 2 次采样就报 `CP_HIGH_MISMATCH`。";
        }
        return a.advice;
      }
      if (a.state === "OPEN") {
        return "因为 JP1 断开时，PB0 发出的电平到不了 PB1 或 PA7，两个输入都被下拉拉低。第一次输出低时读到低，第二次输出拉高时仍读低，所以第 2 次采样报 `CP_HIGH_MISMATCH`。软件改脚接不通断路。";
      }
      if (a.state === "MATCH") {
        return "按当前声明，固件的读取脚和 JP1 路由一致；理想下拉模型下 10 次采样全部通过，所以没有失配。";
      }
      return a.advice;
    }

    /* ---------------- cards & message builders ---------------- */

    function compareReply() {
      return {
        text: "一次只按一种接法推演：`1-2` 把 PB0 经 R3 接到 PB1，`2-3` 接到 PA7；拔掉跳帽就是 `open`。你现在实际接的是哪一种？告诉我，我就按它检查。",
        cards: [],
        suggestions: jp1Chips(),
      };
    }

    function invalidJp1Reply() {
      return {
        text: "JP1 一次只能短接一对：**1-2**（接 PB1）、**2-3**（接 PA7），或者拔掉跳帽（open）。请只选一种，我再继续推演。",
        cards: [],
        suggestions: jp1Chips(),
      };
    }

    function askJp1(text) {
      return {
        text: text || "还差一个关键信息：**JP1 现在接在哪一组**？我只按你声明的接法推演，不猜跳帽位置。",
        cards: [],
        suggestions: jp1Chips(),
      };
    }

    function welcomeMessage() {
      return {
        text: "你好，我是芯航。要检查固件是否读对了引脚，请先选择 **JP1 的接法**。\n\n可以先试 **1-2 + 旧固件**，再切到 **2-3** 看结果怎么变。",
        cards: [{ kind: "welcome" }],
        suggestions: [
          chip("JP1 接在 1-2", "JP1 接在 1-2"),
          chip("JP1 改到 2-3 了", "JP1 改到 2-3 了"),
          chip("先看四步演示", "先看四步演示"),
          chip("I²C 和传感器呢？", "I²C 和传感器呢？"),
        ],
      };
    }

    function diffCard(analysis) {
      return {
        kind: "diff",
        key: analysis.key,
        case: analysis,
        actions: [
          { label: "确认并导出 cp_map.h", send: "确认并导出 cp_map.h", primary: true },
          { label: "先不导出", send: "先不导出", primary: false },
        ],
      };
    }

    function analysisMessage(a, ack) {
      var text = ack ? ack + "\n\n" : "";
      text += outcomeText(a);
      var cards = [{ kind: "analysis", case: a }];
      if (a.state === "CHANGE" && a.patch) {
        text += "\n\n我把最小差异放在下面了：只动 `CP_IN_PORT` / `CP_IN_PIN` 两行。**你确认后**我再生成新头文件，原文件不会动。";
        cards.push(diffCard(a));
      } else if (a.state === "OPEN") {
        text += "\n\n先断电检查跳帽和 R3；接好之后告诉我你把 JP1 接到哪一组。";
      } else if (a.state === "REMAP" || a.state === "UNKNOWN") {
        text += "\n\n初始化映射也发生了变化，旧程序行为无法可靠预测；先人工核对差异，不要直接导出。";
      }
      return { text: text, cards: cards, suggestions: suggestionsFor(a) };
    }

    function suggestionsFor(a) {
      if (!a) return jp1Chips();
      if (a.state === "OPEN") {
        return [
          chip("我接回 1-2 了", "JP1 接回 1-2 了"),
          chip("我改到 2-3 了", "JP1 改到 2-3 了"),
          chip("下一步怎么接？", "下一步怎么接？"),
        ];
      }
      if (a.state === "CHANGE") {
        if (a.position === "1-2") {
          return [
            chip("把 JP1 改到 2-3", "JP1 改到 2-3 了"),
            chip("为什么读不到？", "为什么读不到？"),
            chip("先看四步演示", "先看四步演示"),
          ];
        }
        return [chip("为什么读不到？", "为什么读不到？"), chip("先看四步演示", "先看四步演示")];
      }
      if (a.state === "MATCH") {
        if (a.position === "1-2") {
          return [
            chip("拔掉跳帽会怎样？", "拔掉跳帽会怎样？"),
            chip("改到 2-3 试试", "JP1 改到 2-3 了"),
            chip("接着怎么实测？", "下一步怎么实测？"),
          ];
        }
        return [
          chip("下一步怎么实测？", "下一步怎么实测？"),
          chip("先看四步演示", "先看四步演示"),
          chip("拔掉跳帽会怎样？", "拔掉跳帽会怎样？"),
        ];
      }
      return [chip("先看四步演示", "先看四步演示")];
    }

    function firmwareOnlyReply(fwId) {
      var info = fwInfo(fwId);
      return {
        text: "好，固件按 **『" + info.label + " · 读 " + info.active + "』** 记录。还差 JP1 的位置：它现在接在 1-2、2-3，还是拔掉了？",
        cards: [],
        suggestions: jp1Chips(),
      };
    }

    function stateAck(decl, jp1Changed, fwChanged) {
      var posText = POS_TEXT[state.jp1] || state.jp1;
      var info = fwInfo(state.firmware);
      var fwPart = "**『" + info.label + " · 读 " + info.active + "』**";
      if (jp1Changed && fwChanged) return "记下了：**JP1 " + posText + "**，固件按 " + fwPart + " 推演。";
      if (jp1Changed) return "记下了：**JP1 " + posText + "**。";
      if (fwChanged) return "收到，固件按 " + fwPart + " 推演。";
      return "按当前声明再核对一遍：**JP1 " + posText + "**，固件 " + fwPart + "。";
    }

    function demoMessage() {
      return {
        text: "这是 v0.1 就跑通的**四步回环**，也是芯航判断的基准。点每一步可以看接法、固件和推演波形——第 3 步就是「改脚后还能编译，却读不到信号」的现场。",
        cards: [{ kind: "demo", steps: D.demo.steps, note: D.demo.note }],
        suggestions: [
          chip("下一步怎么实测？", "下一步怎么实测？"),
          chip("I²C 和传感器呢？", "I²C 和传感器呢？"),
        ],
      };
    }

    function i2cMessage() {
      return {
        text: "当前页面**还没有实测 I²C 外设**。历史台架记录里，独立自检固件读到了 OLED 的 0x3C 应答。R1 的 AHT20 等外设仍需单独验证。",
        cards: [{ kind: "i2c" }],
        suggestions: [
          chip("下一步怎么实测？", "下一步怎么实测？"),
          chip("哪些引脚不能用？", "哪些引脚不能用？"),
        ],
      };
    }

    function checklistMessage() {
      return {
        text: "最稳妥的顺序是这样，**接线和拔插跳帽都先断电**。U1 的封装脚号不是排针位置，接线以开发板丝印为准。",
        cards: [{ kind: "checklist" }],
        suggestions: [
          chip("JP1 接在 1-2", "JP1 接在 1-2"),
          chip("我改到 2-3 了", "JP1 改到 2-3 了"),
          chip("先看四步演示", "先看四步演示"),
        ],
      };
    }

    function verifyMessage() {
      return {
        text: "2026-12-22 的 F103 台架实测通过了 PB0 → 1 kΩ → PB1 的等效回环（**CP_PASS，10 次采样**）。完整 R1 PCB、真实 JP1 及 PA7 路径还没有实测。\n\n这段历史记录无法判断当前设备是否在线。输入「上次实测」可以查看本页已有的记录。",
        cards: [],
        suggestions: [
          chip("下一步怎么实测？", "下一步怎么实测？"),
          chip("先看四步演示", "先看四步演示"),
        ],
      };
    }

    function flashMessage() {
      return {
      text: "不行，v0.3 也不自动烧录：不会改你的 EDA 工程或原文件，也不会动 ST-Link。\n\n确认导出后，你拿到的是可下载的 `cp_map.h`；需要你人工核对、放到新目录、重新编译，再手动烧录。",
        cards: [],
        suggestions: [
          chip("下一步怎么实测？", "下一步怎么实测？"),
          chip("先看四步演示", "先看四步演示"),
        ],
      };
    }

    function unsupportedReason(text) {
      var allowed = ["PB0", "PB1", "PA7", "PB6", "PB7"].concat(D.board.reserved || []);
      var pins = [];
      var re = /\bP([AB])(\d{1,2})\b/gi;
      var m;
      while ((m = re.exec(text)) !== null) {
        var p = ("P" + m[1] + m[2]).toUpperCase();
        if (allowed.indexOf(p) === -1 && pins.indexOf(p) === -1) pins.push(p);
      }
      if (pins.length) {
        return "当前 R1 只核对 `PB0`、`PB1`、`PA7`（以及 I²C 的 `PB6` / `PB7`）；`" + pins.join("`、`") + "` 不在本版支持范围。我不会据此生成或修改代码。";
      }
      if (/0\s*(?:Ω|欧)|零欧|去掉\s*R3|短接\s*R3|R3.{0,6}(?:改|换|短)|G030|换(?:个|一颗|成)?.{0,4}(?:芯片|MCU)|重映射|remap/i.test(text)) {
        return "这超出了当前 R1 约束：R3 必须是 1 kΩ，I²C 固定 PB6/PB7，芯片只支持 STM32F103C8T6。改这些要先更新硬件/引脚数据并重新审查，不能直接生成代码。";
      }
      return null;
    }

    function reservedMessage() {
      var reserved = (D.board.reserved || []).join("`、`");
      var busy = D.board.busy && D.board.busy.length ? D.board.busy.join("`、`") : "";
      return {
      text: "当前 v0.3 只支持 **STM32F103C8T6 + R1 拓扑 + 本版 `cp_map.h`**：\n\n- JP1 只认 `1-2`、`2-3`、`open`；\n- I²C 固定 `PB6` / `PB7`；\n- 保留脚：`" + reserved + "`；\n- R3 必须保持 1 kΩ。\n\n" +
          (busy ? "当前 `config/board.json` 声明的占用脚：" + busy + "。"
                : "当前 `config/board.json` 的 `busy_gpio` 为空——这只表示还没声明占用，不等于实物一定空闲。") +
          "\n\n换芯片、改 R3、重映射 I²C 或改拓扑，都要先更新硬件/引脚数据并重新审查，我不会直接生成代码。",
        cards: [],
        suggestions: [
          chip("I²C 和传感器呢？", "I²C 和传感器呢？"),
          chip("JP1 接在 1-2", "JP1 接在 1-2"),
        ],
      };
    }

    function pinsMessage() {
      return {
        text: "排针速查放在下面了。**U1 的封装脚号不是开发板排针位置**，接线时以板上丝印为准。",
        cards: [{ kind: "pins" }],
        suggestions: [
          chip("JP1 接在 1-2", "JP1 接在 1-2"),
          chip("I²C 和传感器呢？", "I²C 和传感器呢？"),
        ],
      };
    }

    function helpMessage() {
      return {
        text: "我会把 **接线声明 → 回环推演 → HAL 差异** 串成一段对话：\n\n- 你说「JP1 接在 1-2」或「改到 2-3 了」，我按当前固件推演采样；\n- 有差异时先给你看两行的最小 diff，**你确认后**才生成新 `cp_map.h`；\n- 随时可以问「为什么读不到？」「下一步怎么实测？」「I²C 呢？」。\n\n所有规则结论都来自离线规则引擎；默认不调用模型。启用可选 AI 解释后，只有自由问题或「问 AI：…」会调用你配置的 AI 服务；AI 不改变实验状态、不导出、不烧录。",
        cards: [],
        suggestions: [
          chip("JP1 改到 2-3 了", "JP1 改到 2-3 了"),
          chip("先看四步演示", "先看四步演示"),
          chip("I²C 和传感器呢？", "I²C 和传感器呢？"),
        ],
      };
    }

    function greetMessage() {
      var a = currentAnalysis();
      if (!a) {
        return {
          text: "你好，我是芯航。先告诉我 **JP1 现在接在哪一组**，我们就能开始核对。",
          cards: [],
          suggestions: [
            chip("JP1 接在 1-2", "JP1 接在 1-2"),
            chip("JP1 改到 2-3 了", "JP1 改到 2-3 了"),
            chip("先看四步演示", "先看四步演示"),
          ],
        };
      }
      return {
        text: "我在。现在按 **JP1 " + (POS_TEXT[state.jp1] || state.jp1) + "**、固件 **『" + fwInfo(state.firmware).label + " · 读 " + fwInfo(state.firmware).active + "』** 记录着。要重新核对就说「检查一下」。",
        cards: [],
        suggestions: [
          chip("检查一下", "检查一下"),
          chip("先看四步演示", "先看四步演示"),
          chip("下一步怎么实测？", "下一步怎么实测？"),
        ],
      };
    }

    function thanksMessage() {
      return {
        text: "不客气。想验证别的接法，直接把 JP1 的位置告诉我就行。",
        cards: [],
        suggestions: suggestionsFor(currentAnalysis()),
      };
    }

    function ackMessage() {
      return {
        text: "嗯，我在。想检查接法就告诉我 JP1 的位置，或者直接说「看四步演示」。",
        cards: [],
        suggestions: [
          chip("看四步演示", "看四步演示"),
          chip("JP1 接在 1-2", "JP1 接在 1-2"),
          chip("下一步怎么实测？", "下一步怎么实测？"),
        ],
      };
    }

    function fallbackMessage() {
      var a = currentAnalysis();
      return {
        text: "这句我还没听懂。可以告诉我 **JP1 的位置**，或者试试：「检查一下」「为什么读不到？」「看四步演示」「I²C 呢？」。",
        cards: [],
        aiCandidate: true,
        suggestions: a ? suggestionsFor(a) : [
          chip("JP1 接在 1-2", "JP1 接在 1-2"),
          chip("JP1 改到 2-3 了", "JP1 改到 2-3 了"),
          chip("先看四步演示", "先看四步演示"),
          chip("I²C 和传感器呢？", "I²C 和传感器呢？"),
        ],
      };
    }

    function whyMessage() {
      var a = currentAnalysis();
      if (!a) {
        return askJp1("要解释为什么读不到，得先知道 **JP1 现在接在哪一组**。它在 1-2、2-3，还是拔掉了？");
      }
      var text = explainCase(a) + "\n\n补充一句：失配本身分不出断路、虚焊、接错还是改脚；芯航是靠你明确声明的 JP1 来区分这些情况的。";
      if (a.state === "MATCH") {
        text += " 如果实物仍然失败，先查接线、供电、上下拉，并确认烧录的固件与这里声明的一致；不要只凭一次失配自动改脚。";
      }
      var chips = suggestionsFor(a).filter(function (c) { return c.text !== "为什么读不到？"; });
      if (a.state === "CHANGE" && chips.length < 2) chips.push(chip("下一步怎么实测？", "下一步怎么实测？"));
      return { text: text, cards: [], suggestions: chips };
    }

    function exportPreviewMessage() {
      var a = currentAnalysis();
      if (!a) return askJp1("先告诉我 **JP1 现在接在哪一组**，我才能判断要不要改、该怎么改。");
      if (a.state === "OPEN") {
        return {
          text: "JP1 断开时不能导出，软件改脚接不通断路。先断电把跳帽接回 1-2 或 2-3，接好后再告诉我接法，我继续检查。",
          cards: [],
          suggestions: [
            chip("我接回 1-2 了", "JP1 接回 1-2 了"),
            chip("我改到 2-3 了", "JP1 改到 2-3 了"),
            chip("下一步怎么接？", "下一步怎么接？"),
          ],
        };
      }
      if (a.state === "MATCH") {
        return {
          text: "现在**没有需要改的地方**：固件读取脚和 JP1 路由一致，没有 diff 可以导出。想验证改脚流程的话，先把 JP1 改到 2-3（旧固件保持读 PB1），我就能给你看那两行差异。",
          cards: [],
          suggestions: [
            chip("改到 2-3 试试", "JP1 改到 2-3 了"),
            chip("下一步怎么实测？", "下一步怎么实测？"),
            chip("先看四步演示", "先看四步演示"),
          ],
        };
      }
      if (a.state === "CHANGE" && a.patch) {
        state.pending = currentKey();
        return {
          text: "有差异。我把最小改动整理出来了——只动 `CP_IN_PORT` 和 `CP_IN_PIN` 两行，原文件不会动。**确认后**我再生成新头文件。",
          cards: [diffCard(a)],
          suggestions: [chip("先看四步演示", "先看四步演示")],
        };
      }
      return {
        text: a.advice,
        cards: [{ kind: "analysis", case: a }],
        suggestions: suggestionsFor(a),
      };
    }

    function exportSuccessMessage() {
      var a = currentAnalysis();
      if (!a) return askJp1();
      var key = currentKey();
      var bundle = D.exports[key];
      if (!bundle) {
        return {
          text: "这份状态没有可用的导出建议（只有 `CHANGE` 状态会生成新头文件）。",
          cards: [],
          suggestions: suggestionsFor(a),
        };
      }
      state.pending = null;
      if (state.exported.indexOf(key) === -1) state.exported.push(key);
      state.lastExport = key;
      var pos = key.split("|")[0];
      var text;
      var suggestions;
      if (pos === "2-3") {
        text = "导出建议已生成，原文件没有动。先下载 `cp_map.h` 放到新目录，再重新编译并人工烧录；烧好以后回来告诉我「我已改用新固件」。\n\n这里只是浏览器下载：文件不会自动写进你的工程目录。";
        suggestions = [
          chip("我已改用新固件", "我已改用新固件"),
          chip("下一步怎么实测？", "下一步怎么实测？"),
          chip("先看四步演示", "先看四步演示"),
        ];
      } else {
        text = "已生成 JP1 1-2 对应的头文件（采样脚会改回 PB1），原文件没有动。下载、重新编译并人工烧录后，回来告诉我「我已按导出的头文件重新编译」。\n\n这里只是浏览器下载：文件不会自动写进你的工程目录。";
        suggestions = [
          chip("我已按导出的头文件重新编译", "我已按导出的头文件重新编译"),
          chip("下一步怎么实测？", "下一步怎么实测？"),
          chip("先看四步演示", "先看四步演示"),
        ];
      }
      return {
        text: text,
        cards: [{ kind: "export", key: key, target: bundle.target, files: bundle.files }],
        suggestions: suggestions,
      };
    }

    function confirmExport() {
      var a = currentAnalysis();
      if (!a) return askJp1("先告诉我 **JP1 现在接在哪一组**；确认导出前，我需要先知道实际接法。");
      var key = currentKey();
      if (a.state === "OPEN") {
        return exportPreviewMessage();
      }
      if (a.state === "MATCH") {
        return {
          text: "现在没有差异可导出：固件读取脚和 JP1 路由一致，`cp_map.h` 不需要改。",
          cards: [],
          suggestions: suggestionsFor(a),
        };
      }
      if (a.state !== "CHANGE" || !a.patch) return exportSuccessMessage();
      var alreadyReviewed = state.pending === key || state.exported.indexOf(key) !== -1;
      if (!alreadyReviewed) {
        // A confirmation without a review: show the diff first, never export blind.
        state.pending = key;
        return {
          text: "先别急着导出——请先看一遍这两行差异，确认无误后再告诉我「确认并导出」。",
          cards: [diffCard(a)],
          suggestions: [chip("先看四步演示", "先看四步演示")],
        };
      }
      return exportSuccessMessage();
    }

    function cancelMessage() {
      var hadPending = !!state.pending;
      state.pending = null;
      var a = currentAnalysis();
      return {
        text: hadPending
          ? "好，先不导出。差异只留在对话里，原文件没有动。"
          : "好，那先不动。想继续核对时，告诉我 JP1 的位置或说「检查一下」。",
        cards: [],
        suggestions: a ? suggestionsFor(a) : jp1Chips(),
      };
    }

    function checkMessage() {
      var a = currentAnalysis();
      if (!a) return askJp1("还没法检查：先告诉我 **JP1 现在接在哪一组**。");
      state.pending = a.state === "CHANGE" ? currentKey() : null;
      var ack = "按当前声明再核对一遍：**JP1 " + (POS_TEXT[state.jp1] || state.jp1) + "**，固件 **『" + fwInfo(state.firmware).label + " · 读 " + fwInfo(state.firmware).active + "』**。";
      return analysisMessage(a, ack);
    }

    function submit(raw) {
      var text = normalize(raw);
      if (!text) return { replies: [] };

      if (RE.reset.test(text)) {
        state = freshState();
        return { reset: true, replies: [welcomeMessage()] };
      }

      var decl = parseDeclarations(text, state, D);
      if (decl.invalid) {
        return { replies: [invalidJp1Reply()] };
      }
      if (decl.jp1 !== null || decl.firmware !== null) {
        var beforeKey = currentKey();
        var jp1Changed = decl.jp1 !== null && decl.jp1 !== state.jp1;
        var fwChanged = decl.firmware !== null && decl.firmware !== state.firmware;
        if (decl.jp1 !== null) state.jp1 = decl.jp1;
        if (decl.firmware !== null) state.firmware = decl.firmware;
        var afterKey = currentKey();
        if (beforeKey !== afterKey) state.pending = null;
        if (!afterKey) return { replies: [firmwareOnlyReply(state.firmware)] };
        var a = currentAnalysis();
        state.pending = a.state === "CHANGE" ? afterKey : null;
        return { replies: [analysisMessage(a, stateAck(decl, jp1Changed, fwChanged))] };
      }

      if (RE.cancel.test(text)) return { replies: [cancelMessage()] };

      var strongConfirm = RE.strongConfirm.test(text);
      var shortConfirm = RE.shortAffirm.test(text);
      if (strongConfirm || (shortConfirm && state.pending)) {
        return { replies: [confirmExport()] };
      }

      if (RE.jp1Compare.test(text)) return { replies: [compareReply()] };

      var scenario = parseScenario(text);
      if (scenario === "demo") return { replies: [demoMessage()] };
      if (scenario === "flash") return { replies: [flashMessage()] };

      var unsupported = unsupportedReason(text);
      if (unsupported) {
        return {
          replies: [{
            text: unsupported,
            cards: [],
            suggestions: [
              chip("哪些引脚不能用？", "哪些引脚不能用？"),
              chip("JP1 改到 2-3 了", "JP1 改到 2-3 了"),
            ],
          }],
        };
      }

      if (scenario === "i2c") return { replies: [i2cMessage()] };
      if (scenario === "reserved") return { replies: [reservedMessage()] };
      if (scenario === "pins") return { replies: [pinsMessage()] };
      if (scenario === "next") return { replies: [checklistMessage()] };
      if (scenario === "verify") return { replies: [verifyMessage()] };
      if (scenario === "why") return { replies: [whyMessage()] };
      if (scenario === "export") return { replies: [exportPreviewMessage()] };
      if (scenario === "check") return { replies: [checkMessage()] };
      if (scenario === "help") return { replies: [helpMessage()] };
      if (scenario === "greet") return { replies: [greetMessage()] };
      if (scenario === "thanks") return { replies: [thanksMessage()] };
      if (scenario === "ack") return { replies: [ackMessage()] };
      return { replies: [fallbackMessage()] };
    }

    return {
      submit: submit,
      getView: getView,
      reset: function () { state = freshState(); },
      greeting: welcomeMessage,
      specs: { version: (D.meta && D.meta.version) || "v0.6" },
    };
  }

  return {
    createEngine: createEngine,
    hardwareIntent: hardwareIntent,
    normalize: normalize,
    STATE_LABELS: STATE_LABELS,
  };
});
