/* 青梧云枢 · 谜题 / 结局 / 引导 / 恐怖 解释器（第三阶段）
 *
 * 这一层只有解释器：条件（when）、答案（input.answers）、选项效果（options[].setFlags /
 * clearFlags / navigate）、结局（endingRules）、引导（guidance）、恐怖规则（horrorRules）
 * 全部来自 data/rules.json。
 *
 * 对外：
 *   PuzzleEngine.check(ctx)               每次渲染：同步 flagRules，返回可执行动作
 *   PuzzleEngine.act(kind, id, values)    表单提交 / 线索合并 / 选择
 *   PuzzleEngine.available()              可组合规则（仅数据层使用）
 *   PuzzleEngine.rule(id)                 渲染层：字段与选项定义
 *   PuzzleEngine.horrorSearch(q)          搜索命中唯一一条恐怖规则时返回它
 *   PuzzleEngine.horrorPrompt(rule)       展示模拟弹窗前写 onPrompt 旗标
 *   PuzzleEngine.resolveHorror(rule, d)   允许 / 拒绝分支
 *   EndingResolver.resolve(ctx)           按序求值五条结局（结局五在坐标选择前短路）
 *   GuidanceHint.suggest(ctx)             线索串联建议（v0.5 已无 UI 入口）
 *   HorrorTrigger.fire(ctx)               有规则才触发；无规则时 fired:false
 */
(function (global) {
  'use strict';

  var QW = global.QW = global.QW || {};
  var PHASE = 3;

  function bump(name) {
    var engines = QW.debug && QW.debug.engines;
    if (engines && typeof engines[name] === 'number') engines[name] += 1;
  }

  function rules() {
    return (QW.Data && QW.Data.rules) || {};
  }

  function state() {
    return QW.State.getState();
  }

  function clueIds(st) {
    return (st.clues || []).map(function (clue) { return clue.id; });
  }

  /* ---------------- 条件 ---------------- */

  function whenMatches(when, st) {
    if (!when) return true;
    var clues = clueIds(st);
    var flags = st.flags || {};

    if (typeof when.cycle === 'number' && st.cycle !== when.cycle) return false;
    if (typeof when.cycleMin === 'number' && (st.cycle || 1) < when.cycleMin) return false;
    if (when.cluesAll && !when.cluesAll.every(function (id) { return clues.indexOf(id) >= 0; })) return false;
    if (when.cluesAny && when.cluesAny.length && !when.cluesAny.some(function (id) { return clues.indexOf(id) >= 0; })) return false;
    if (when.flagsAll && !when.flagsAll.every(function (key) { return !!flags[key]; })) return false;
    if (when.flagsNot && when.flagsNot.some(function (key) { return !!flags[key]; })) return false;

    if (when.flagValues) {
      var keys = Object.keys(when.flagValues);
      for (var i = 0; i < keys.length; i += 1) {
        if (flags[keys[i]] !== when.flagValues[keys[i]]) return false;
      }
    }
    if (when.flagValuesNot) {
      var notKeys = Object.keys(when.flagValuesNot);
      for (var j = 0; j < notKeys.length; j += 1) {
        if (flags[notKeys[j]] === when.flagValuesNot[notKeys[j]]) return false;
      }
    }
    if (typeof when.searchMisses === 'number') {
      var rows = st.searchHistory || [];
      var repeatedMiss = rows.some(function (row) {
        return row && row.count === 0 && (row.times || 1) >= when.searchMisses;
      });
      if (!repeatedMiss) return false;
    }
    return true;
  }

  /* ---------------- 输入归一化与比对 ---------------- */

  function normalizeValue(value, mode) {
    var text = String(value === null || value === undefined ? '' : value).trim();
    if (mode === 'digits') return text.replace(/[^0-9]/g, '');
    if (mode === 'alnum') return text.replace(/[^0-9a-zA-Z]/g, '').toLowerCase();
    return text.toLowerCase().replace(/\s+/g, ' ');
  }

  function matchField(rule, field, actual) {
    var input = rule.input || {};
    var mode = (input.normalize || {})[field] || 'text';
    var expected = (input.answers || {})[field];
    var modeMatch = 'equals';
    if (typeof input.match === 'string') modeMatch = input.match;
    else if (input.match && typeof input.match === 'object') modeMatch = input.match[field] || 'equals';

    var got = normalizeValue(actual, mode);
    var want = normalizeValue(expected, mode);
    if (!want) return false;
    return modeMatch === 'contains' ? got.indexOf(want) >= 0 : got === want;
  }

  function checkInput(rule, values) {
    var fields = (rule.input && rule.input.fields) || [];
    var missing = [];
    var wrong = [];

    fields.forEach(function (field) {
      var raw = values ? values[field.name] : '';
      if (raw === undefined || raw === null || String(raw).trim() === '') {
        missing.push(field.label || field.name);
        return;
      }
      if (!matchField(rule, field.name, raw)) wrong.push(field.label || field.name);
    });

    if (missing.length) return { ok: false, message: '还差：' + missing.join('、') };
    if (wrong.length) return { ok: false, message: '不对：' + wrong.join('、') };
    return { ok: true };
  }

  /* ---------------- 效果 ---------------- */

  function applyEffects(effects) {
    if (!effects) return;
    if (effects.addClue) QW.State.addClue(effects.addClue);
    if (effects.clearFlags) QW.State.clearFlags(effects.clearFlags);
    if (effects.setFlags) QW.State.setFlags(effects.setFlags);
  }

  function syncFlags() {
    var st = state();
    var merged = {};
    (rules().flagRules || []).forEach(function (rule) {
      if (!whenMatches(rule.when, st) || !rule.setFlags) return;
      Object.keys(rule.setFlags).forEach(function (key) { merged[key] = rule.setFlags[key]; });
    });
    var changed = Object.keys(merged).some(function (key) {
      return merged[key] !== undefined && st.flags[key] !== merged[key];
    });
    if (changed) QW.State.setFlags(merged);
  }

  /* ---------------- 可执行动作 ---------------- */

  function available(st) {
    var snapshot = st || state();
    var clues = clueIds(snapshot);
    return (rules().puzzleRules || [])
      .filter(function (rule) {
        if (!rule || rule.kind !== 'merge') return false;
        if (!whenMatches(rule.when, snapshot)) return false;
        var produced = rule.success && rule.success.addClue;
        return !produced || clues.indexOf(produced) < 0;
      })
      .map(function (rule) {
        return {
          ruleId: rule.id,
          kind: rule.kind,
          label: rule.label || rule.id,
          consumes: (rule.when && rule.when.cluesAll) || [],
          produces: (rule.success && rule.success.addClue) || null
        };
      });
  }

  /* ---------------- 结局 ---------------- */

  var EndingResolver = {
    resolve: function (ctx) {
      bump('resolve');
      var snapshot = (ctx && ctx.state) || state();
      var choice = ctx && ctx.choice;
      if (!choice) return { ok: false, phase: PHASE, ending: null, reason: 'no-choice' };

      var list = rules().endingRules || [];
      for (var i = 0; i < list.length; i += 1) {
        var rule = list[i];
        if (rule.when && rule.when.choice && rule.when.choice !== choice) continue;
        var when = {};
        Object.keys(rule.when || {}).forEach(function (key) {
          if (key !== 'choice') when[key] = rule.when[key];
        });
        if (!whenMatches(when, snapshot)) continue;
        if (rule.setFlags) QW.State.setFlags(rule.setFlags);
        return {
          ok: true,
          phase: PHASE,
          ending: rule.ending,
          title: rule.title || null,
          toast: rule.toast || '',
          ruleId: rule.id
        };
      }
      return { ok: false, phase: PHASE, ending: null, reason: 'no-match' };
    }
  };

  /* ---------------- 谜题 ---------------- */

  function ruleById(id) {
    var list = rules().puzzleRules || [];
    for (var i = 0; i < list.length; i += 1) {
      if (list[i].id === id) return list[i];
    }
    return null;
  }

  function choose(rule, values) {
    var choiceId = values && values.choice;
    var option = null;
    (rule.options || []).forEach(function (item) { if (item.id === choiceId) option = item; });
    if (!option) return { ok: false, reason: 'bad-choice', message: '没有这个选项。' };

    applyEffects(option);

    var resolved = QW.EndingResolver.resolve({
      state: state(),
      choice: option.id,
      option: option,
      rule: rule
    });

    if (resolved.ok && resolved.ending) {
      return {
        ok: true,
        ended: true,
        ending: resolved.ending,
        endingTitle: resolved.title,
        message: option.message || '',
        toast: resolved.toast || ''
      };
    }
    if (option.navigate) {
      return {
        ok: true,
        navigate: option.navigate,
        message: option.message || '',
        toast: option.toast || ''
      };
    }
    return {
      ok: false,
      reason: 'no-ending',
      message: option.message || resolved.message || '这条路现在走不通。'
    };
  }

  var PuzzleEngine = {
    phase: PHASE,
    check: function (ctx) {
      bump('check');
      syncFlags();
      var st = state();
      return {
        ok: true,
        phase: PHASE,
        passed: true,
        engine: 'PuzzleEngine.check',
        actions: available(st),
        cycle: st.cycle,
        flags: st.flags,
        clues: clueIds(st)
      };
    },
    act: function (kind, ruleId, values) {
      var rule = ruleById(ruleId);
      if (!rule) return { ok: false, reason: 'unknown-rule', message: '规则不存在：' + ruleId };
      if (kind && rule.kind !== kind) return { ok: false, reason: 'kind-mismatch', message: '规则类型不匹配。' };

      var st = state();
      if (!whenMatches(rule.when, st)) {
        return {
          ok: false,
          reason: 'locked',
          message: (rule.failure && rule.failure.message) || '条件还不满足。'
        };
      }

      if (rule.kind === 'choice') return choose(rule, values);

      var verdict = checkInput(rule, values || {});
      if (!verdict.ok) {
        var base = (rule.failure && rule.failure.message) || '输入不对。';
        return { ok: false, reason: 'input', message: base + '（' + verdict.message + '）', detail: verdict };
      }

      applyEffects(rule.success);
      return {
        ok: true,
        phase: PHASE,
        ruleId: rule.id,
        kind: rule.kind,
        message: (rule.success && rule.success.message) || '',
        toast: (rule.success && rule.success.toast) || '',
        navigate: (rule.success && rule.success.navigate) || null,
        hash: (rule.success && rule.success.hash) || null,
        flags: state().flags
      };
    },
    available: function () { return available(); },
    rule: ruleById,
    whenMatches: whenMatches,
    horrorSearch: function (query) {
      var q = String(query || '').trim().toLowerCase();
      if (!q) return null;
      var list = rules().horrorRules || [];
      for (var i = 0; i < list.length; i += 1) {
        var rule = list[i];
        if (!rule || rule.kind !== 'search') continue;
        var hit = (rule.keywords || []).some(function (keyword) {
          var kw = String(keyword || '').toLowerCase().trim();
          if (!kw) return false;
          return q === kw || q.indexOf(kw) >= 0 || kw.indexOf(q) >= 0;
        });
        if (hit) return rule;
      }
      return null;
    },
    horrorPrompt: function (rule) {
      if (!rule) return null;
      if (rule.onPrompt) QW.State.setFlags(rule.onPrompt.setFlags || {});
      return {
        ruleId: rule.id,
        simulated: rule.simulated !== false,
        title: (rule.prompt && rule.prompt.title) || '该站点请求访问摄像头（模拟）',
        body: (rule.prompt && rule.prompt.body) || '纯前端模拟，不会调用任何真实设备。',
        allow: (rule.prompt && rule.prompt.allow) || '允许',
        deny: (rule.prompt && rule.prompt.deny) || '拒绝'
      };
    },
    resolveHorror: function (rule, decision) {
      if (!rule) return { ok: false, message: '没有匹配的恐怖规则。' };
      var branch = decision === 'allow' ? rule.success : rule.deny;
      if (!branch) return { ok: false, message: '没有这个分支。' };
      applyEffects(branch);
      return {
        ok: true,
        decision: decision,
        message: branch.message || '',
        toast: branch.toast || '',
        flags: state().flags
      };
    }
  };

  /* ---------------- 引导 ---------------- */

  var GuidanceHint = {
    suggest: function (ctx) {
      bump('suggest');
      var st = (ctx && ctx.state) || state();
      var seen = st.guidanceSeen || [];
      var list = rules().guidance || [];

      for (var i = 0; i < list.length; i += 1) {
        if (!whenMatches(list[i].when, st)) continue;
        var item = {
          ok: true,
          phase: PHASE,
          id: list[i].id || null,
          hint: list[i].hint,
          pageId: list[i].page || null,
          index: i
        };
        if (item.id && seen.indexOf(item.id) >= 0) continue;
        return item;
      }

      var actions = available(st);
      if (actions.length) {
        return { ok: true, phase: PHASE, id: 'merge_fallback', hint: actions[0].label + '。', pageId: null, action: 'merge' };
      }
      return {
        ok: true,
        phase: PHASE,
        id: null,
        hint: '把五个站点的公告、帖子、推文对照着看，关键词会自己浮出来。',
        pageId: null
      };
    },
    markSeen: function (id) {
      if (!id || !QW.State || !QW.State.markGuidanceSeen) return;
      QW.State.markGuidanceSeen(id);
    },
    seen: function () {
      return state().guidanceSeen || [];
    }
  };

  /* ---------------- 恐怖触发 ---------------- */

  var HorrorTrigger = {
    fire: function (ctx) {
      bump('fire');
      var rule = ctx && ctx.rule;
      if (!rule) {
        return {
          ok: false,
          phase: PHASE,
          fired: false,
          simulated: true,
          reason: 'no-trigger',
          engine: 'HorrorTrigger.fire'
        };
      }
      if (rule.onPrompt) QW.State.setFlags(rule.onPrompt.setFlags || {});
      return {
        ok: true,
        phase: PHASE,
        fired: true,
        simulated: rule.simulated !== false,
        ruleId: rule.id,
        kind: rule.kind,
        prompt: rule.prompt || null,
        engine: 'HorrorTrigger.fire'
      };
    }
  };

  QW.PuzzleEngine = PuzzleEngine;
  QW.EndingResolver = EndingResolver;
  QW.GuidanceHint = GuidanceHint;
  QW.HorrorTrigger = HorrorTrigger;

  global.PuzzleEngine = PuzzleEngine;
  global.EndingResolver = EndingResolver;
  global.GuidanceHint = GuidanceHint;
  global.HorrorTrigger = HorrorTrigger;
})(window);
