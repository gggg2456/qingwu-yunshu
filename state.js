/* 青梧云枢 · 本地状态层
 * 存储键：qw.yunchu.state.v1
 * 结构：{ version, cycle, visitedPages[], searchHistory[{q,at,count}], clues[{id,at,cycle}], flags{} }
 * 对外：window.QW.State === window.QWState
 */
(function (global) {
  'use strict';

  var QW = global.QW = global.QW || {};

  var KEY = 'qw.yunchu.state.v1';
  var VERSION = 1;
  var MAX_VISITED = 200;
  var MAX_HISTORY_SOFT = 50;

  var subscribers = [];
  var memory = null;        // localStorage 不可用时的内存副本
  var storageOk = true;

  function isArray(v) {
    return Object.prototype.toString.call(v) === '[object Array]';
  }

  function clone(value) {
    return JSON.parse(JSON.stringify(value));
  }

  function defaults() {
    return {
      version: VERSION,
      cycle: 1,
      visitedPages: [],
      searchHistory: [],
      clues: [],
      flags: {},
      guidanceSeen: [],
      favorites: []
    };
  }

  /* 运行时读取 rules.json 的上限；未加载时给保守默认值 */
  function limits() {
    var rules = QW.Data && QW.Data.rules;
    var cfg = (rules && rules.state) || {};
    var history = Number(cfg.searchHistoryLimit);
    var visited = Number(cfg.visitedLimit);
    return {
      history: isFinite(history) ? Math.max(1, Math.min(MAX_HISTORY_SOFT, history)) : 12,
      visited: isFinite(visited) ? Math.max(1, Math.min(2000, visited)) : MAX_VISITED
    };
  }

  /* 任何来源的数据都先过一遍，坏字段不会让整个平台崩掉 */
  function sanitize(raw) {
    var base = defaults();
    if (!raw || typeof raw !== 'object' || isArray(raw)) return base;

    if (typeof raw.cycle === 'number' && isFinite(raw.cycle) && raw.cycle >= 1) {
      base.cycle = Math.floor(raw.cycle);
    }

    if (isArray(raw.visitedPages)) {
      base.visitedPages = raw.visitedPages
        .filter(function (id) { return typeof id === 'string' && id; })
        .filter(function (id, i, arr) { return arr.indexOf(id) === i; })
        .slice(-MAX_VISITED);
    }

    if (isArray(raw.searchHistory)) {
      base.searchHistory = raw.searchHistory
        .filter(function (row) { return row && typeof row.q === 'string' && row.q; })
        .map(function (row) {
          return {
            q: String(row.q).slice(0, 120),
            at: typeof row.at === 'number' ? row.at : 0,
            count: typeof row.count === 'number' ? row.count : 0,
            times: typeof row.times === 'number' && row.times > 0 ? Math.floor(row.times) : 1
          };
        })
        .slice(0, MAX_HISTORY_SOFT);
    }

    if (isArray(raw.guidanceSeen)) {
      base.guidanceSeen = raw.guidanceSeen
        .filter(function (id) { return typeof id === 'string' && id; })
        .filter(function (id, i, arr) { return arr.indexOf(id) === i; })
        .slice(-200);
    }

    if (isArray(raw.favorites)) {
      base.favorites = raw.favorites
        .filter(function (item) {
          return item && typeof item.title === 'string' && item.title
            && typeof item.hash === 'string' && item.hash.indexOf('#/') === 0;
        })
        .map(function (item) { return { title: item.title.slice(0, 120), hash: item.hash.slice(0, 300) }; })
        .slice(0, 200);
    }

    if (isArray(raw.clues)) {
      base.clues = raw.clues
        .filter(function (c) { return c && typeof c.id === 'string' && c.id; })
        .filter(function (c, i, arr) {
          return arr.map(function (x) { return x.id; }).indexOf(c.id) === i;
        })
        .map(function (c) {
          return {
            id: c.id,
            at: typeof c.at === 'number' ? c.at : 0,
            cycle: typeof c.cycle === 'number' ? c.cycle : base.cycle
          };
        });
    }

    if (raw.flags && typeof raw.flags === 'object' && !isArray(raw.flags)) {
      base.flags = clone(raw.flags);
    }

    return base;
  }

  function readRaw() {
    if (!storageOk) return memory;
    try {
      var text = global.localStorage.getItem(KEY);
      if (!text) return memory;
      return JSON.parse(text);
    } catch (err) {
      storageOk = false;
      return memory;
    }
  }

  function writeRaw(state) {
    memory = state;
    if (!storageOk) return state;
    try {
      global.localStorage.setItem(KEY, JSON.stringify(state));
    } catch (err) {
      storageOk = false;
    }
    return state;
  }

  function notify(kind, payload) {
    var snapshot = getState();
    subscribers.forEach(function (fn) {
      try { fn(snapshot, kind, payload || null); } catch (err) { /* 订阅者异常不阻塞状态层 */ }
    });
  }

  function getState() {
    return clone(sanitize(readRaw()));
  }

  function save(state) {
    var next = sanitize(state);
    writeRaw(next);
    notify('save', null);
    return clone(next);
  }

  function setState(patch) {
    var next = getState();
    if (patch && typeof patch === 'object' && !isArray(patch)) {
      Object.keys(patch).forEach(function (key) {
        if (key === 'version') return;
        next[key] = clone(patch[key]);
      });
    }
    return save(next);
  }

  /* 合并式写入旗标：布尔与字符串都按原值存；undefined 视为不修改 */
  function setFlags(patch) {
    if (!patch || typeof patch !== 'object' || isArray(patch)) return getState();
    var state = getState();
    var flags = clone(state.flags || {});
    var changed = false;
    Object.keys(patch).forEach(function (key) {
      var value = patch[key];
      if (value === undefined) return;
      if (typeof value !== 'boolean' && typeof value !== 'string' && typeof value !== 'number' && value !== null) return;
      if (flags[key] !== value) {
        flags[key] = value;
        changed = true;
      }
    });
    if (!changed) return clone(state);
    state.flags = flags;
    writeRaw(sanitize(state));
    notify('flags', { flags: clone(flags) });
    return getState();
  }

  function clearFlags(keys) {
    if (!isArray(keys) || !keys.length) return getState();
    var state = getState();
    var flags = clone(state.flags || {});
    var changed = false;
    keys.forEach(function (key) {
      if (Object.prototype.hasOwnProperty.call(flags, key)) {
        delete flags[key];
        changed = true;
      }
    });
    if (!changed) return clone(state);
    state.flags = flags;
    writeRaw(sanitize(state));
    notify('flags', { flags: clone(flags) });
    return getState();
  }

  /* 二周目：轮次 +1，清掉本轮选择，保留已达成结局与恐怖层旗标；最多两周目 */
  function nextCycle() {
    var state = getState();
    if (state.cycle >= 2) {
      return { ok: false, reason: 'max-cycle', cycle: state.cycle, state: getState() };
    }
    state.cycle = state.cycle + 1;
    var flags = clone(state.flags || {});
    ['told_father', 'destination', 'coordinate_choice'].forEach(function (key) { delete flags[key]; });
    state.flags = flags;
    writeRaw(sanitize(state));
    notify('cycle', { cycle: state.cycle });
    return { ok: true, cycle: state.cycle, state: getState() };
  }

  /* 结局 2–5 的「再走一遍本轮」：不动 cycle，只清本轮选择 */
  function resetRunChoices() {
    return clearFlags(['told_father', 'destination', 'coordinate_choice']);
  }

  function addVisited(pageId) {
    if (!pageId || typeof pageId !== 'string') return false;
    var state = getState();
    if (state.visitedPages.indexOf(pageId) !== -1) return false;
    state.visitedPages.push(pageId);
    var cap = limits().visited;
    if (state.visitedPages.length > cap) {
      state.visitedPages = state.visitedPages.slice(-cap);
    }
    writeRaw(sanitize(state));
    notify('visited', { pageId: pageId });
    return true;
  }

  function addClue(clueId) {
    if (!clueId || typeof clueId !== 'string') return false;
    var state = getState();
    var exists = state.clues.some(function (c) { return c.id === clueId; });
    if (exists) return false;
    state.clues.push({ id: clueId, at: Date.now(), cycle: state.cycle });
    writeRaw(sanitize(state));
    notify('clue', { clueId: clueId });
    return true;
  }

  function addSearch(query, resultCount) {
    var q = String(query || '').trim();
    if (!q) return false;
    var state = getState();
    var existing = null;
    state.searchHistory.forEach(function (row) { if (row.q === q) existing = row; });
    state.searchHistory = state.searchHistory.filter(function (row) { return row.q !== q; });
    state.searchHistory.unshift({
      q: q.slice(0, 120),
      at: Date.now(),
      count: typeof resultCount === 'number' ? resultCount : 0,
      times: existing ? (existing.times || 1) + 1 : 1
    });
    state.searchHistory = state.searchHistory.slice(0, limits().history);
    writeRaw(sanitize(state));
    notify('search', { q: q });
    return true;
  }

  function addFavorite(item) {
    if (!item || typeof item.title !== 'string' || !item.title) return getState();
    if (typeof item.hash !== 'string' || item.hash.indexOf('#/') !== 0) return getState();
    var state = getState();
    if (state.favorites.some(function (row) { return row.hash === item.hash; })) return state;
    state.favorites.push({ title: item.title.slice(0, 120), hash: item.hash.slice(0, 300) });
    if (state.favorites.length > 200) state.favorites = state.favorites.slice(-200);
    writeRaw(sanitize(state));
    notify('favorites', null);
    return getState();
  }

  function removeFavorite(hash) {
    var state = getState();
    var before = state.favorites.length;
    state.favorites = state.favorites.filter(function (row) { return row.hash !== hash; });
    if (state.favorites.length === before) return state;
    writeRaw(sanitize(state));
    notify('favorites', null);
    return getState();
  }

  function hasFavorite(hash) {
    return getState().favorites.some(function (row) { return row.hash === hash; });
  }

  function markGuidanceSeen(id) {
    if (!id || typeof id !== 'string') return getState();
    var state = getState();
    if (state.guidanceSeen.indexOf(id) >= 0) return state;
    state.guidanceSeen.push(id);
    if (state.guidanceSeen.length > 200) state.guidanceSeen = state.guidanceSeen.slice(-200);
    writeRaw(sanitize(state));
    return getState();
  }

  function resetProgress() {
    var state = getState();
    var next = defaults();
    next.cycle = state.cycle + 1;
    next.version = VERSION;
    writeRaw(next);
    notify('reset', { cycle: next.cycle });
    return clone(next);
  }

  function load() {
    var state = getState();
    // 归一化后落盘一次，完成结构升级；失败也不影响本次会话
    writeRaw(state);
    return clone(state);
  }

  function subscribe(fn) {
    if (typeof fn !== 'function') return function () {};
    subscribers.push(fn);
    return function () {
      subscribers = subscribers.filter(function (item) { return item !== fn; });
    };
  }

  var State = {
    KEY: KEY,
    VERSION: VERSION,
    load: load,
    getState: getState,
    setState: setState,
    setFlags: setFlags,
    clearFlags: clearFlags,
    nextCycle: nextCycle,
    resetRunChoices: resetRunChoices,
    addVisited: addVisited,
    addClue: addClue,
    addSearch: addSearch,
    addFavorite: addFavorite,
    removeFavorite: removeFavorite,
    hasFavorite: hasFavorite,
    markGuidanceSeen: markGuidanceSeen,
    resetProgress: resetProgress,
    subscribe: subscribe,
    storageAvailable: function () { return storageOk; }
  };

  QW.State = State;
  global.QWState = State;   // 便于控制台/验收脚本直接调用
})(window);
