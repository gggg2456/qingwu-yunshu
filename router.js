/* 青梧云枢 · 哈希路由
 * 地址：#/ 门户 · #/<siteId> 站点首页 · #/<siteId>/<pageId> 页面 · #/search/<关键词>
 * 每次渲染后记录访问、拾取线索，并调用四个预留接口（空实现）。
 */
(function (global) {
  'use strict';

  var QW = global.QW = global.QW || {};
  var TRAIL_KEY = 'qw.yunchu.trail';
  var MAX_TRAIL = 60;

  var trail = [];
  var currentRoute = null;
  var firstRender = true;

  /* ---------- 位置与栈 ---------- */

  function decodeSafe(value) {
    try { return decodeURIComponent(value); } catch (err) { return value; }
  }

  function normalizeHash(hash) {
    var raw = String(hash === null || hash === undefined ? '' : hash).trim();
    if (!raw) return '#/';
    if (raw.charAt(0) !== '#') raw = '#' + raw;
    var body = raw.slice(1);
    if (!body) return '#/';
    if (body.charAt(0) !== '/') body = '/' + body;
    return '#' + body;
  }

  function parse(hash) {
    var raw = hash === null || hash === undefined ? (global.location.hash || '') : hash;
    var body = String(raw).replace(/^#/, '').replace(/^\/+/, '').replace(/\/+$/, '');
    if (!body) return { name: 'root', raw: raw };
    var parts = body.split('/');
    if (parts[0] === 'search') {
      return { name: 'search', query: decodeSafe(parts.slice(1).join('/')), raw: raw };
    }
    if (parts[0] === 'ending') {
      return { name: 'ending', pageId: decodeSafe(parts[1] || ''), raw: raw };
    }
    if (parts[0] === 'buddha') {
      return { name: 'buddha', raw: raw };
    }
    var siteId = decodeSafe(parts[0]);
    if (parts.length === 1) return { name: 'site', siteId: siteId, raw: raw };
    return { name: 'page', siteId: siteId, pageId: decodeSafe(parts[1]), raw: raw };
  }

  function readTrail() {
    try {
      var text = global.sessionStorage.getItem(TRAIL_KEY);
      var parsed = text ? JSON.parse(text) : null;
      if (Object.prototype.toString.call(parsed) === '[object Array]') {
        return parsed.filter(function (item) { return typeof item === 'string'; });
      }
    } catch (err) { /* 隐私模式：用内存 */ }
    return trail.slice();
  }

  function writeTrail(list) {
    trail = list.slice(-MAX_TRAIL);
    try { global.sessionStorage.setItem(TRAIL_KEY, JSON.stringify(trail)); } catch (err) { /* 忽略 */ }
  }

  function pushTrail(hash) {
    var list = readTrail();
    if (list[list.length - 1] !== hash) list.push(hash);
    writeTrail(list);
  }

  /* ---------- 解析路由到视图 ---------- */

  function missingRequirement(page, state) {
    var req = page && page.requires;
    if (!req) return null;
    var st = state || {};
    var flags = st.flags || {};
    var cycle = typeof st.cycle === 'number' ? st.cycle : 1;
    var missing = (req.flagsAll || []).filter(function (key) { return !flags[key]; });

    if (typeof req.cycleMin === 'number' && cycle < req.cycleMin) {
      missing.push('cycle>=' + req.cycleMin);
    }
    Object.keys(req.flagValues || {}).forEach(function (key) {
      if (flags[key] !== req.flagValues[key]) missing.push(key + '=' + req.flagValues[key]);
    });

    if (!missing.length) return null;
    return {
      missing: missing,
      message: req.message,
      hintPage: req.hintPage,
      hintLabel: req.hintLabel
    };
  }

  function resolve(route) {
    var Data = QW.Data;
    if (!Data) return { kind: 'notfound' };

    if (route.name === 'search') {
      var result = QW.Search.query(route.query);
      return { kind: route.query ? 'search' : 'notfound', query: route.query, result: result, site: null, page: null };
    }

    var site = null;
    var page = null;
    if (route.name === 'root') {
      site = Data.siteById('home') || Data.sites[0] || null;
      page = site ? Data.pageById(site.homePage) : null;
    } else if (route.name === 'site') {
      site = Data.siteById(route.siteId);
      page = site ? Data.pageById(site.homePage) : null;
    } else if (route.name === 'page') {
      page = Data.pageById(route.pageId);
      site = page ? Data.siteById(page.siteId) : Data.siteById(route.siteId);
    } else if (route.name === 'ending') {
      page = Data.pageById(route.pageId);
      site = page ? Data.siteById(page.siteId) : null;
    } else if (route.name === 'buddha') {
      page = Data.pageById('buddha');
      site = page ? Data.siteById(page.siteId) : null;
    }

    if (!page || !site) return { kind: 'notfound', site: site, page: null };

    var requirement = missingRequirement(page, QW.State.getState());
    if (requirement) return { kind: 'locked', page: page, site: site, requirement: requirement };

    return { kind: 'page', page: page, site: site };
  }

  /* ---------- 渲染 ---------- */

  function runEngines(route, resolved) {
    var ctx = {
      route: route,
      page: resolved.page || null,
      site: resolved.site || null,
      state: QW.State.getState()
    };
    // 第一阶段四个接口都是空实现，异常也不允许影响页面
    try { QW.PuzzleEngine.check(ctx); } catch (err) { /* noop */ }
    try { QW.HorrorTrigger.fire(ctx); } catch (err) { /* noop */ }
    try { QW.GuidanceHint.suggest(ctx); } catch (err) { /* noop */ }
    try { QW.EndingResolver.resolve(ctx); } catch (err) { /* noop */ }
  }

  function afterRender(route, resolved) {
    if (resolved.kind === 'page') {
      QW.State.addVisited(resolved.page.id);
      var pageClues = [].concat(resolved.page.clue || [], resolved.page.clues || []);
      pageClues.forEach(function (clueId) {
        if (clueId) QW.State.addClue(clueId);
      });
    } else if (resolved.kind === 'search' && resolved.result && resolved.query) {
      QW.State.addSearch(resolved.query, resolved.result.results.length);
    } else if (resolved.kind === 'notfound') {
      if (!QW.State.getState().flags.anomaly_404) QW.State.setFlags({ anomaly_404: true });
    }
    if (resolved.kind === 'page' && resolved.page.onVisit && resolved.page.onVisit.setFlags) {
      QW.State.setFlags(resolved.page.onVisit.setFlags);
    }
    if (resolved.kind === 'page') {
      (resolved.page.blocks || []).forEach(function (block) {
        if (block && block.type === 'comments') {
          (block.items || []).forEach(function (item) {
            if (item && item.flag) {
              var patch = {};
              patch[item.flag] = true;
              QW.State.setFlags(patch);
            }
          });
        }
      });
    }
    runEngines(route, resolved);
  }

  function render(route) {
    var main = document.getElementById('qw-main');
    if (!main) return;
    var resolved = resolve(route);

    QW.Renderer.updateChrome(resolved.site || null);
    main.textContent = '';

    if (resolved.kind === 'page') {
      if (resolved.page.ending) {
        main.appendChild(QW.Renderer.renderEnding(resolved.page, resolved.site));
        document.title = resolved.page.title + ' · 结局 · 青梧云枢';
      } else {
        main.appendChild(QW.Renderer.renderPage(resolved.page, resolved.site));
        document.title = resolved.page.title + ' · ' + resolved.site.name;
      }
    } else if (resolved.kind === 'locked') {
      main.appendChild(QW.Renderer.renderLocked(resolved.page, resolved.site, resolved.requirement));
      document.title = '访问受限 · ' + resolved.site.name;
    } else if (resolved.kind === 'search') {
      main.appendChild(QW.Renderer.renderSearchResults(resolved.query, resolved.result));
      document.title = '搜索「' + resolved.query + '」 · 青梧云枢';
    } else {
      main.appendChild(QW.Renderer.renderNotFound(route));
      document.title = '青梧云枢';
    }

    try { global.scrollTo(0, 0); } catch (err) { /* noop */ }
    if (!firstRender) {
      // 只在站内切换时把焦点移到正文；首次加载保留在文档起点，Tab 才能先到顶栏搜索
      try { main.focus({ preventScroll: true }); } catch (err) { try { main.focus(); } catch (e2) { /* noop */ } }
    }
    firstRender = false;

    afterRender(route, resolved);
    if (QW.App && QW.App.onRendered) {
      QW.App.onRendered(resolved.page || null, resolved.kind === 'locked', resolved.requirement || null);
    }
    currentRoute = route;
    if (QW.debug) QW.debug.route = route;
  }

  /* ---------- 导航 ---------- */

  function handleHashChange() {
    var hash = normalizeHash(global.location.hash);
    pushTrail(hash);
    render(parse(hash));
  }

  function go(hash, options) {
    var target = normalizeHash(hash);
    var replace = !!(options && options.replace);
    if (replace) {
      try { global.history.replaceState(null, '', target); } catch (err) { global.location.replace(target); }
      handleHashChange();
      return target;
    }
    if (normalizeHash(global.location.hash) === target) {
      handleHashChange();
      return target;
    }
    global.location.hash = target;
    return target;
  }

  function parentHash(route) {
    if (route && route.name === 'page') return '#/' + route.siteId;
    return '#/';
  }

  function back() {
    var list = readTrail();
    if (list.length > 1) {
      list.pop();
      var target = list[list.length - 1];
      writeTrail(list);
      return go(target);
    }
    return go(parentHash(parse(global.location.hash)), { replace: true });
  }

  function start() {
    global.addEventListener('hashchange', handleHashChange);

    var hash = normalizeHash(global.location.hash);
    if (hash === '#/') {
      hash = '#/home';
      try { global.history.replaceState(null, '', hash); } catch (err) { /* 忽略 */ }
    }

    var stored = readTrail();
    if (!stored.length || stored[stored.length - 1] !== hash) stored.push(hash);
    writeTrail(stored);

    render(parse(hash));
  }

  QW.Router = {
    start: start,
    go: go,
    back: back,
    refresh: function () { handleHashChange(); },
    parse: parse,
    normalizeHash: normalizeHash,
    current: function () { return currentRoute; },
    trail: function () { return readTrail(); }
  };
})(window);
