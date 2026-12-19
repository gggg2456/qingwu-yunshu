/* 青梧云枢 · 启动与交互（v0.5：无侧栏、无提示、异常寄生） */
(function (global) {
  'use strict';

  var QW = global.QW = global.QW || {};
  var FILES = ['sites', 'pages', 'clues', 'rules', 'intro', 'portraits'];
  var BASE = 'data/';
  var wired = false;
  var toastTimer = null;

  /* ---------------- 数据 ---------------- */

  function fetchJSON(name) {
    return global.fetch(BASE + name + '.json', { cache: 'no-store' }).then(function (res) {
      if (!res.ok) throw new Error(name + '.json HTTP ' + res.status);
      return res.json();
    });
  }

  function loadBundle() {
    return new Promise(function (resolve, reject) {
      if (global.__QW_BUNDLE__) { resolve(global.__QW_BUNDLE__); return; }
      var script = document.createElement('script');
      script.src = BASE + 'bundle.js';
      script.onload = function () {
        if (global.__QW_BUNDLE__) resolve(global.__QW_BUNDLE__);
        else reject(new Error('data/bundle.js 已加载，但没有找到数据对象'));
      };
      script.onerror = function () { reject(new Error('无法加载 data/bundle.js')); };
      document.head.appendChild(script);
    });
  }

  function load() {
    if (global.__QW_DATA__) {
      try {
        install(global.__QW_DATA__, 'inline');
        return Promise.resolve('inline');
      } catch (err) {
        return Promise.reject(err);
      }
    }
    var source = 'json';
    var job = Promise.all(FILES.map(fetchJSON)).then(function (list) {
      var payload = {};
      FILES.forEach(function (name, i) { payload[name] = list[i]; });
      return { payload: payload, source: 'json' };
    }).catch(function () {
      source = 'bundle';
      return loadBundle().then(function (payload) { return { payload: payload, source: 'bundle' }; });
    });
    return job.then(function (result) {
      install(result.payload, result.source);
      return result.source;
    });
  }

  function install(payload, source) {
    var sites = payload && payload.sites && payload.sites.sites;
    var pages = payload && payload.pages && payload.pages.pages;
    var clues = payload && payload.clues && payload.clues.clues;
    var rules = payload && payload.rules;
    var intro = payload && payload.intro;
    var portraits = payload && payload.portraits && payload.portraits.portraits;

    var problems = [];
    if (Object.prototype.toString.call(sites) !== '[object Array]' || !sites.length) problems.push('sites.json 为空');
    if (Object.prototype.toString.call(pages) !== '[object Array]' || !pages.length) problems.push('pages.json 为空');
    if (Object.prototype.toString.call(clues) !== '[object Array]') problems.push('clues.json 结构不认识');
    if (!rules || typeof rules !== 'object') problems.push('rules.json 结构不认识');
    if (!intro || !intro.screens || !intro.screens.length) problems.push('intro.json 结构不认识');
    if (problems.length) throw new Error(problems.join('；'));

    var siteMap = {};
    var pageMap = {};
    var clueMap = {};
    sites.forEach(function (site) { if (site && site.id) siteMap[site.id] = site; });
    pages.forEach(function (page) {
      if (!page || !page.id) return;
      pageMap[page.id] = page;
      if (!siteMap[page.siteId]) problems.push('页面 ' + page.id + ' 指向不存在的站点 ' + page.siteId);
    });
    clues.forEach(function (clue) { if (clue && clue.id) clueMap[clue.id] = clue; });
    if (problems.length) throw new Error(problems.slice(0, 4).join('；'));

    QW.Data = {
      source: source, sites: sites, pages: pages, clues: clues, rules: rules, intro: intro,
      portraits: portraits || {},
      siteById: function (id) { return siteMap[id] || null; },
      pageById: function (id) { return pageMap[id] || null; },
      clueById: function (id) { return clueMap[id] || null; }
    };
    if (QW.debug) QW.debug.dataSource = source;
  }

  /* ---------------- 提示与故障 ---------------- */

  function toast(message, ms) {
    var node = document.getElementById('qw-toast');
    if (!node) return;
    node.textContent = message;
    node.hidden = false;
    global.requestAnimationFrame(function () { node.classList.add('is-on'); });
    global.clearTimeout(toastTimer);
    toastTimer = global.setTimeout(function () {
      node.classList.remove('is-on');
      global.setTimeout(function () { node.hidden = true; }, 220);
    }, ms || 2600);
  }

  function showFatal(err) {
    var panel = document.getElementById('qw-fatal');
    if (!panel) return;
    var msg = document.getElementById('qw-fatal-msg');
    if (msg) msg.textContent = '原因：' + (err && err.message ? err.message : String(err));
    panel.hidden = false;
    document.documentElement.dataset.boot = 'failed';
  }

  function prefersReducedMotion() {
    return !!(global.matchMedia && global.matchMedia('(prefers-reduced-motion: reduce)').matches);
  }

  function setFlag(name, value) {
    var patch = {};
    patch[name] = value === undefined ? true : value;
    QW.State.setFlags(patch);
  }

  function flagOnce(name) {
    var state = QW.State.getState();
    if (!state.flags[name]) setFlag(name, true);
  }

  /* ---------------- 收藏夹 ---------------- */

  function favoritesNode() { return document.getElementById('qw-favorites'); }
  function favoritesOpen() {
    var node = favoritesNode();
    return !!(node && node.classList.contains('is-open'));
  }

  function renderFavorites() {
    var node = favoritesNode();
    if (!node) return;
    node.textContent = '';
    node.appendChild(QW.Renderer.renderFavorites(QW.State.getState()));
  }

  function openFavorites() {
    renderFavorites();
    var node = favoritesNode();
    if (!node) return;
    node.classList.add('is-open');
    node.setAttribute('aria-hidden', 'false');
    var btn = document.getElementById('qw-fav-btn');
    if (btn) btn.setAttribute('aria-expanded', 'true');
    var close = document.getElementById('qw-fav-close');
    if (close) close.focus();
  }

  function closeFavorites() {
    var node = favoritesNode();
    if (!node) return;
    node.classList.remove('is-open');
    node.setAttribute('aria-hidden', 'true');
    var btn = document.getElementById('qw-fav-btn');
    if (btn) {
      btn.setAttribute('aria-expanded', 'false');
      btn.focus();
    }
  }

  function toggleFavorite(pageId, hash, title, button) {
    var state = QW.State.getState();
    if (QW.State.hasFavorite(hash)) {
      QW.State.removeFavorite(hash);
      if (button) button.setAttribute('aria-pressed', 'false');
      toast('已取消收藏', 1800);
    } else {
      QW.State.addFavorite({ title: title, hash: hash });
      if (button) button.setAttribute('aria-pressed', 'true');
      toast('已收藏', 1800);
    }
    renderFavorites();
  }

  function autoFavoriteHidden() {
    var state = QW.State.getState();
    if (!state.flags.hidden_unlocked) return;
    var hash = '#/hidden';
    if (QW.State.hasFavorite(hash)) return;
    var text = QW.Renderer.anomaly('favorite') || '松伯的访客';
    QW.State.addFavorite({ title: text, hash: hash });
    flagOnce('anomaly_favorites');
    renderFavorites();
  }

  /* ---------------- 模拟摄像头弹窗 ---------------- */

  var dialogState = null;
  var dialogTrigger = null;

  function dialogNode() { return document.querySelector('[data-camera-dialog]'); }
  function dialogOpen() { return !!dialogNode(); }
  function dialogFocusables() {
    var node = dialogNode();
    if (!node) return [];
    return Array.prototype.filter.call(
      node.querySelectorAll('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])'),
      function (el) { return !el.disabled && el.offsetParent !== null; });
  }

  function anomalyText(key) { return QW.Renderer.anomaly(key); }

  function openCameraDialog(rule, trigger) {
    var fired = QW.HorrorTrigger.fire({ rule: rule });
    var box = document.getElementById('qw-dialog');
    if (!box) return;
    dialogState = { rule: rule };
    dialogTrigger = trigger || document.activeElement;
    box.textContent = '';
    box.hidden = false;
    box.appendChild(QW.Renderer.el('div', {
      class: 'camera-card', role: 'dialog', 'aria-modal': 'true',
      'aria-label': '模拟权限请求', 'data-camera-dialog': '1'
    }, [
      QW.Renderer.el('p', { class: 'camera-kicker', text: '模拟权限请求' }),
      QW.Renderer.el('p', { class: 'camera-title', text: (fired.prompt && fired.prompt.title) || '该站点请求访问摄像头（模拟）' }),
      QW.Renderer.el('p', { class: 'camera-body', text: (fired.prompt && fired.prompt.body) || '纯前端模拟，不会调用任何真实设备。' }),
      QW.Renderer.el('div', { class: 'camera-actions' }, [
        QW.Renderer.el('button', { class: 'btn solid', type: 'button', 'data-camera': 'allow', text: (fired.prompt && fired.prompt.allow) || '允许' }),
        QW.Renderer.el('button', { class: 'btn', type: 'button', 'data-camera': 'deny', text: (fired.prompt && fired.prompt.deny) || '拒绝' })
      ])
    ]));
    var focusables = dialogFocusables();
    if (focusables.length) focusables[0].focus();
  }

  function closeCameraDialog() {
    var box = document.getElementById('qw-dialog');
    if (box) {
      box.hidden = true;
      box.textContent = '';
    }
    dialogState = null;
    var back = dialogTrigger;
    dialogTrigger = null;
    if (back && document.contains(back) && typeof back.focus === 'function') back.focus();
  }

  function trapDialogFocus(event) {
    var focusables = dialogFocusables();
    if (!focusables.length) return;
    var first = focusables[0];
    var last = focusables[focusables.length - 1];
    var active = document.activeElement;
    if (!active || !dialogNode().contains(active)) {
      event.preventDefault(); first.focus(); return;
    }
    if (event.shiftKey && active === first) { event.preventDefault(); last.focus(); return; }
    if (!event.shiftKey && active === last) { event.preventDefault(); first.focus(); }
  }

  function decideCamera(decision) {
    if (!dialogState) return;
    var result = QW.PuzzleEngine.resolveHorror(dialogState.rule, decision);
    closeCameraDialog();
    var input = document.getElementById('qw-search-input');
    if (input) input.setAttribute('placeholder', anomalyText('placeholder') || '它记得你搜过什么');
    flagOnce('anomaly_placeholder');
    if (decision === 'allow') {
      flagOnce('anomaly_cursor');
      autoFavoriteHidden();
    }
    if (result.message) toast(result.message, 3800);
    else if (result.toast) toast(result.toast, 3000);
  }

  /* ---------------- 遗像 ---------------- */

  function onPointerMove() { /* 遗像保持静态，不做瞳孔/遮罩叠加 */ }


  /* ---------------- 第四面墙 / 平台在看你 ---------------- */

  var FW = { terminal: 'QWV-0000', name: '访客', env: {}, visits: 0, session: { away: 0, capture: 0 } };
  var fwPending = [];
  var fwHiddenAt = 0;

  function fwConfig() {
    return (QW.Data && QW.Data.rules && QW.Data.rules.fourthWall) || null;
  }

  function fwHash(text) {
    var h = 2166136261;
    for (var i = 0; i < text.length; i += 1) {
      h ^= text.charCodeAt(i);
      h = (h * 16777619) >>> 0;
    }
    return ('00000000' + h.toString(16).toUpperCase()).slice(-8);
  }

  function fwDetectEnv() {
    var ua = String(navigator.userAgent || '');
    var os = '未知系统';
    if (/Windows NT 10/.test(ua)) os = 'Windows 10/11';
    else if (/Windows/.test(ua)) os = 'Windows';
    else if (/Android/.test(ua)) os = 'Android';
    else if (/iPhone|iPad/.test(ua)) os = 'iOS';
    else if (/Mac OS X/.test(ua)) os = 'macOS';
    else if (/Linux/.test(ua)) os = 'Linux';
    var browser = '未知浏览器';
    if (/Edg\//.test(ua)) browser = 'Edge';
    else if (/Chrome\//.test(ua)) browser = 'Chrome';
    else if (/Firefox\//.test(ua)) browser = 'Firefox';
    else if (/Safari\//.test(ua)) browser = 'Safari';
    var tz = '未知时区';
    try { tz = Intl.DateTimeFormat().resolvedOptions().timeZone || tz; } catch (err) { /* noop */ }
    var env = {
      os: os, browser: browser, language: navigator.language || '未知',
      timezone: tz, screen: (screen.width || 0) + 'x' + (screen.height || 0),
      dpr: Number(global.devicePixelRatio || 1)
    };
    if (typeof navigator.hardwareConcurrency === 'number') env.cores = navigator.hardwareConcurrency;
    return env;
  }

  function fwTerminal(env) {
    var cfg = fwConfig() || { terminal: { prefix: 'QWV-', digits: 4 } };
    var prefix = (cfg.terminal && cfg.terminal.prefix) || 'QWV-';
    var digits = (cfg.terminal && cfg.terminal.digits) || 4;
    var stored = null;
    try { stored = global.localStorage.getItem('qw_terminal_id'); } catch (err) { stored = null; }
    if (stored && stored.indexOf(prefix) === 0) return stored;
    var seed = [env.os, env.browser, env.language, env.timezone, env.screen, env.dpr, env.cores || ''].join('|');
    var id = prefix + fwHash(seed).slice(0, digits);
    try { global.localStorage.setItem('qw_terminal_id', id); } catch (err) { /* noop */ }
    return id;
  }

  function fwValidName(value) {
    var cfg = fwConfig() || {};
    var rules = cfg.visitor || {};
    var name = String(value || '').trim();
    var min = rules.min || 2, max = rules.max || 12;
    if (name.length < min || name.length > max) return null;
    var blocked = rules.blocked || [];
    for (var i = 0; i < blocked.length; i += 1) {
      if (name.toLowerCase() === String(blocked[i]).toLowerCase()) return null;
    }
    return name;
  }

  function fwReadName() {
    var cfg = fwConfig() || {};
    var fallback = (cfg.visitor && cfg.visitor.default) || '访客';
    var injection = global.__QW_USER__;
    if (injection) {
      var validInjected = fwValidName(injection);
      if (validInjected) return validInjected;
    }
    try {
      var param = new URLSearchParams(global.location.search).get('u');
      var validParam = fwValidName(param);
      if (validParam) return validParam;
    } catch (err) { /* noop */ }
    try {
      var stored = fwValidName(global.localStorage.getItem('qw_visitor_name'));
      if (stored) return stored;
    } catch (err) { /* noop */ }
    return fallback;
  }

  function fwText(key, vars) {
    var cfg = fwConfig();
    var text = (cfg && cfg.texts && cfg.texts[key]) || '';
    if (!text) return '';
    var tokens = fwTokens();
    text = text.replace(/\{terminal\}/g, tokens.terminal).replace(/\{name\}|\{称呼\}/g, tokens.name);
    Object.keys(vars || {}).forEach(function (k) {
      text = text.split('{' + k + '}').join(String(vars[k]));
    });
    return text;
  }

  function fwTokens() { return { terminal: FW.terminal, name: FW.name }; }

  function fwMessageOpen() {
    var bar = messageBar();
    return !!(bar && !bar.hidden);
  }

  function fwNotify(text) {
    if (!text) return;
    if (fwMessageOpen()) { fwPending.push(text); return; }
    showMessage('系统记录', text);
    setFlag('fw_notice', Date.now());
  }

  function fwDrain() {
    if (!fwPending.length) return;
    var next = fwPending.shift();
    showMessage('系统记录', next);
  }

  function fwVisitCount() {
    var count = 0;
    try {
      count = parseInt(global.localStorage.getItem('qw_visit_count') || '0', 10) || 0;
      count += 1;
      var now = String(Date.now());
      global.localStorage.setItem('qw_visit_count', String(count));
      if (!global.localStorage.getItem('qw_first_visit')) global.localStorage.setItem('qw_first_visit', now);
      global.localStorage.setItem('qw_last_visit', now);
    } catch (err) { /* noop */ }
    return count;
  }

  function fwStatus() {
    var bar = document.getElementById('qw-sitebar');
    if (!bar) return;
    var old = document.getElementById('qw-terminal');
    if (old) old.remove();
    bar.appendChild(QW.Renderer.el('span', { class: 'tag', id: 'qw-terminal',
      text: '终端：' + FW.terminal + ' · 未列入户籍' }));
  }

  function fwSearchEcho() {
    var state = QW.State.getState();
    var last = state.searchHistory && state.searchHistory.length
      ? state.searchHistory[state.searchHistory.length - 1] : null;
    if (!last || state.flags.fw_search_echo) return;
    var term = typeof last === 'string' ? last : last.q;
    if (!term) return;
    setFlag('fw_search_echo', true);
    fwNotify(fwText('searchEcho', { term: term }));
  }

  function fwSessionAdd(key, limit) {
    if (FW.session[key] >= limit) return false;
    FW.session[key] += 1;
    return true;
  }

  function fwListen() {
    var cfg = fwConfig() || {};
    var limitAway = (cfg.limits && cfg.limits.awayPerSession) || 2;
    var limitCapture = (cfg.limits && cfg.limits.capturePerSession) || 1;

    document.addEventListener('visibilitychange', function () {
      if (document.hidden) { fwHiddenAt = Date.now(); return; }
      if (!fwHiddenAt) return;
      var seconds = Math.round((Date.now() - fwHiddenAt) / 1000);
      fwHiddenAt = 0;
      if (seconds >= 1 && fwSessionAdd('away', limitAway)) {
        setFlag('fw_away', true);
        fwNotify(fwText('away', { seconds: seconds }));
      }
    });

    document.addEventListener('copy', function () {
      var text = '';
      try { text = String(global.getSelection() ? global.getSelection().toString() : ''); } catch (err) { /* noop */ }
      setFlag('fw_copy', true);
      fwNotify(fwText('copy', { chars: text.length }));
    });

    var capture = function () {
      if (!fwSessionAdd('capture', limitCapture)) return;
      setFlag('fw_capture', true);
      fwNotify(fwText('capture'));
    };
    document.addEventListener('contextmenu', capture);
    document.addEventListener('keydown', function (event) {
      if (event.key === 'PrintScreen' || event.code === 'PrintScreen') capture();
    });

    var resizeTimer = null;
    global.addEventListener('resize', function () {
      if (resizeTimer) global.clearTimeout(resizeTimer);
      resizeTimer = global.setTimeout(function () {
        if (!QW.State.getState().flags.fw_resize) {
          setFlag('fw_resize', true);
          fwNotify(fwText('resize'));
        }
      }, 400);
    });

    global.addEventListener('pagehide', function () {
      try {
        var level = QW.State.getState().flags.stall_level || 0;
        var max = parseInt(global.localStorage.getItem('qw_max_stall') || '0', 10) || 0;
        if (level > max) global.localStorage.setItem('qw_max_stall', String(level));
      } catch (err) { /* noop */ }
    });
  }

  function fwBoot() {
    var env = fwDetectEnv();
    FW.env = env;
    FW.terminal = fwTerminal(env);
    FW.name = fwReadName();
    FW.visits = fwVisitCount();
    setFlag('fw_terminal', FW.terminal);
    fwListen();

    if (FW.visits >= 2) {
      setFlag('fw_visit', true);
      fwNotify(fwText('visitSecond', { count: FW.visits }));
    }
    fwNotify(fwText('terminalNew'));
    fwNotify(fwText('xiaowuGreet'));

    var hour = new Date().getHours();
    if (hour >= 23 || hour < 5) {
      setFlag('fw_late', true);
      fwNotify(fwText('lateNight'));
      fwNotify(fwText('editorTime'));
    }
  }

  function fwAfterRender() {
    fwStatus();
    fwSearchEcho();
    if (QW.State.getState().flags.hidden_unlocked && !QW.State.getState().flags.fw_tingsong) {
      setFlag('fw_tingsong', true);
      fwNotify(fwText('tingsongList'));
    }
  }

  function fwSaveVisitor(value) {
    var name = fwValidName(value);
    if (!name) return false;
    FW.name = name;
    try { global.localStorage.setItem('qw_visitor_name', name); } catch (err) { /* noop */ }
    setFlag('fw_name', true);
    return true;
  }

  QW.FourthWall = { tokens: fwTokens, saveVisitor: fwSaveVisitor, notify: fwNotify };

  /* ---------------- 开场五画面 ---------------- */

  var introIndex = 0;
  var introTimer = null;

  function introScreens() {
    var intro = QW.Data && QW.Data.intro;
    return (intro && intro.screens) || [];
  }

  function showIntroScreen() {
    var screens = introScreens();
    if (!screens.length) { finishIntro(false); return; }
    var screen = screens[introIndex];
    var overlay = document.getElementById('qw-intro');
    var stage = document.getElementById('qw-intro-stage');
    if (!overlay || !stage) return;
    overlay.hidden = false;
    stage.textContent = '';
    stage.appendChild(QW.Renderer.renderIntro(screen, introIndex, screens.length));
    if (screen.screenId === 'loading') {
      if (prefersReducedMotion()) {
        global.setTimeout(function () { finishIntro(false); }, 30);
      } else {
        runLoading(screen);
      }
    }
  }

  function runLoading(screen) {
    var fill = document.querySelector('[data-intro-progress]');
    var percent = document.querySelector('[data-intro-percent]');
    var target = Number(screen.progress || 87);
    var started = 0;
    var tick = function (now) {
      if (!started) started = now;
      var ratio = Math.min(1, (now - started) / 900);
      var value = Math.round(target * ratio);
      if (fill) fill.style.width = value + '%';
      if (percent) percent.textContent = value + '%';
      if (ratio < 1) global.requestAnimationFrame(tick);
      else {
        if (fill) fill.style.width = target + '%';
        if (percent) percent.textContent = target + '%';
        introTimer = global.setTimeout(function () { finishIntro(false); }, Number(screen.holdMs || 2000));
      }
    };
    global.requestAnimationFrame(tick);
  }

  function advanceIntro() {
    var screens = introScreens();
    var screen = screens[introIndex];
    if (!screen) { finishIntro(false); return; }
    if (screen.screenId === 'loading' && !prefersReducedMotion()) return;
    introIndex += 1;
    if (introIndex >= screens.length) { finishIntro(false); return; }
    showIntroScreen();
  }

  function finishIntro(skipped) {
    if (introTimer) { global.clearTimeout(introTimer); introTimer = null; }
    var overlay = document.getElementById('qw-intro');
    if (overlay) overlay.hidden = true;
    setFlag(skipped ? 'intro_skipped' : 'intro_done', true);
    setFlag('intro_done', true);
    flowHomeExtras(true);
  }

  /* ---------------- 首页附加行为 ---------------- */

  function flowHomeExtras(afterIntro) {
    var main = document.getElementById('qw-main');
    if (!main) return;
    var pageId = main.querySelector('[data-page-id]');
    var isHome = pageId && pageId.getAttribute('data-page-id') === 'home-index';
    if (!isHome) return;

    var goal = document.getElementById('qw-goal');
    if (goal) goal.hidden = false;

    var input = document.getElementById('qw-search-input');
    if (input && !input.value) input.value = '周予安';

    var meta = main.querySelector('.page-meta span');
    if (meta) {
      var original = meta.textContent;
      flagOnce('anomaly_date');
      if (prefersReducedMotion()) {
        meta.textContent = '更新于 2019-05-12';
      } else {
        meta.textContent = '更新于 2019-05-12';
        global.setTimeout(function () {
          if (meta && meta.isConnected) meta.textContent = original;
        }, 2000);
      }
    }
  }

  /* ---------------- 异常钩子 ---------------- */

  function applyAnomalyHooks(page) {
    var body = document.body;
    body.classList.remove('anom-cursor');
    if (!page) return;

    if (page.id === 'tourism-ting-song' && !prefersReducedMotion()) {
      flagOnce('anomaly_title');
      var title = document.title;
      document.title = anomalyText('title') || '别回头';
      global.setTimeout(function () { document.title = title; }, 2000);
    }

    if (page.id === 'clinic-queue') {
      flagOnce('anomaly_invert');
      if (!prefersReducedMotion()) {
        body.classList.add('anom-invert');
        body.setAttribute('data-anom-invert', '1');
        global.setTimeout(function () { body.classList.remove('anom-invert'); }, 100);
      }
      body.classList.add('anom-cursor');
    }

    if (page.id === 'noodle-admin-log') {
      body.classList.add('anom-cursor');
      var appendTail = function () {
        var existing = document.querySelector('[data-log-tail]');
        if (existing) return;
        var host = document.querySelector('main .page-body');
        if (!host) return;
        host.appendChild(QW.Renderer.el('p', {
          class: 'blk log-tail', 'data-log-tail': '1',
          text: anomalyText('log') || '你身后没人'
        }));
        flagOnce('anomaly_log_tail');
      };
      if (prefersReducedMotion()) {
        appendTail();
      } else {
        var onScroll = function () {
          var doc = document.documentElement;
          if (global.scrollY + global.innerHeight >= doc.scrollHeight - 40) {
            appendTail();
            global.removeEventListener('scroll', onScroll);
          }
        };
        global.addEventListener('scroll', onScroll);
        global.setTimeout(onScroll, 60);
      }
    }

    if (page.id === 'wechat-obituary') {
      var visits = Number(global.sessionStorage.getItem('qw-obituary-visits') || 0);
      global.sessionStorage.setItem('qw-obituary-visits', String(visits + 1));
      if (visits >= 1) {
        flagOnce('anomaly_eyes_reset');
      }
    }
  }

  function bindNoodleAutofill(page) {
    if (!page || page.id !== 'noodle-admin') return;
    if (prefersReducedMotion()) return;
    global.setTimeout(function () {
      var form = document.querySelector('form[data-rule="noodle_admin_login"]');
      if (!form) return;
      var account = form.querySelector('input[name="account"]');
      var password = form.querySelector('input[name="password"]');
      if (account && !account.value) {
        account.value = anomalyText('autofill') || 'qingwu0512';
        if (password) password.value = '';
        flagOnce('anomaly_autofill');
      }
    }, 10000);
  }

  /* ---------------- 谜题交互 ---------------- */

  function handleActResult(result, messageNode) {
    if (!result) return false;
    if (result.ok) {
      var line = result.toast || result.message;
      if (line) toast(line, 3200);
      if (result.ended && result.ending) {
        QW.Router.go('#/ending/' + result.ending);
        return true;
      }
      if (result.hash) { QW.Router.go(result.hash); return true; }
      if (result.navigate) {
        var target = QW.Renderer.linkTarget(result.navigate);
        if (target) { QW.Router.go(target.href); return true; }
      }
      QW.Router.refresh();
      return true;
    }
    if (messageNode) messageNode.textContent = result.message || '没有通过。';
    else if (result.message) toast(result.message, 3800);
    return false;
  }

  function submitPuzzle(form) {
    var ruleId = form.getAttribute('data-rule');
    var rule = QW.PuzzleEngine && QW.PuzzleEngine.rule ? QW.PuzzleEngine.rule(ruleId) : null;
    var kind = form.getAttribute('data-kind') || (rule && rule.kind) || 'form';
    var values = {};
    Array.prototype.forEach.call(form.querySelectorAll('[data-field]'), function (input) {
      values[input.getAttribute('data-field')] = input.value;
    });
    var result = QW.PuzzleEngine.act(kind, ruleId, values);
    var message = form.querySelector('.pf-message');
    handleActResult(result, message);
    if (message && !result.ok) message.textContent = result.message || '没有通过。';
    return result;
  }

  /* ---------------- 事件 ---------------- */

  function onSubmit(event) {
    resetStall();
    var form = event.target;
    if (!form || form.tagName !== 'FORM') return;
    if (form.dataset && form.dataset.rule) {
      event.preventDefault();
      submitPuzzle(form);
      return;
    }
    if (form.id === 'qw-visitor-form') {
      event.preventDefault();
      var input = form.querySelector('input[name="visitor"]');
      var msg = form.querySelector('.pf-message');
      if (fwSaveVisitor(input ? input.value : '')) {
        if (msg) msg.textContent = '已登记。';
        fwNotify(fwText('xiaowuGreet'));
      } else if (msg) {
        msg.textContent = '没有结果';
      }
      return;
    }

    var isSearch = form.id === 'qw-search-form' || form.dataset.pageSearch;
    if (!isSearch) return;
    event.preventDefault();
    var input = form.querySelector('input[name="q"]');
    var q = input ? String(input.value || '').trim() : '';
    if (!q) { if (input) input.focus(); return; }
    if (input) input.value = '';
    if (q === '归巢礼') {
      QW.State.addSearch(anomalyText('history') || '替身名单', 0);
      flagOnce('anomaly_history');
    }
    var horror = QW.PuzzleEngine.horrorSearch(q);
    var trigger = document.activeElement;
    QW.Router.go('#/search/' + encodeURIComponent(q));
    if (horror) {
      global.setTimeout(function () { openCameraDialog(horror, trigger); }, 30);
    }
  }

  function onClick(event) {
    resetStall();
    var target = event.target;
    if (!target || target.nodeType !== 1) return;
    var btn = target.closest('button, a, [data-suggest]');
    if (!btn) return;
    var id = btn.id;

    if (btn.hasAttribute && btn.hasAttribute('data-msg-close')) {
      event.preventDefault();
      var cb = messageClose;
      hideMessage();
      if (cb) cb(); else fwDrain();
      return;
    }

    var camera = btn.getAttribute ? btn.getAttribute('data-camera') : null;
    if (camera) { event.preventDefault(); decideCamera(camera); return; }

    var favHash = btn.getAttribute ? btn.getAttribute('data-fav-hash') : null;
    if (btn.hasAttribute && btn.hasAttribute('data-fav-page')) {
      event.preventDefault();
      var hash = btn.getAttribute('data-fav-hash');
      var titleEl = document.querySelector('main h1');
      toggleFavorite(btn.getAttribute('data-fav-page'), hash, titleEl ? titleEl.textContent : '页面', btn);
      return;
    }
    if (favHash && btn.classList.contains('fav-link')) {
      closeFavorites();
      return;
    }

    var introNext = btn.getAttribute ? btn.getAttribute('data-intro-next') : null;
    if (introNext) { event.preventDefault(); advanceIntro(); return; }
    var introSkip = btn.getAttribute ? btn.getAttribute('data-intro-skip') : null;
    if (introSkip) { event.preventDefault(); finishIntro(true); return; }

    if (id === 'qw-fav-btn') { favoritesOpen() ? closeFavorites() : openFavorites(); return; }
    if (id === 'qw-fav-close') { closeFavorites(); return; }
    if (id === 'qw-back') { event.preventDefault(); QW.Router.back(); return; }

    var choiceId = btn.getAttribute ? btn.getAttribute('data-choice') : null;
    if (choiceId) {
      event.preventDefault();
      var choiceRule = btn.getAttribute('data-rule');
      var box = btn.closest('.choicebox');
      handleActResult(QW.PuzzleEngine.act('choice', choiceRule, { choice: choiceId }),
                      box ? box.querySelector('.pf-message') : null);
      return;
    }

    var endingAction = btn.getAttribute ? btn.getAttribute('data-ending-action') : null;
    if (endingAction === 'newgame') {
      event.preventDefault();
      var result = QW.State.nextCycle();
      if (!result.ok) { toast('最多两周目：三周目未开放。', 3400); return; }
      flagOnce('anomaly_ending');
      toast('进入第 ' + result.cycle + ' 轮', 2400);
      QW.Router.go('#/home/cycle2-father');
      return;
    }
    if (endingAction === 'retry') {
      event.preventDefault();
      QW.State.resetRunChoices();
      flagOnce('anomaly_ending');
      toast('本轮选择已清空。', 2400);
      QW.Router.go('#/home/cycle2-father');
      return;
    }
  }

  function onKeyDown(event) {
    if (dialogOpen()) {
      if (event.key === 'Escape') { event.preventDefault(); closeCameraDialog(); return; }
      if (event.key === 'Tab') { trapDialogFocus(event); return; }
    }
    if (event.key === 'Escape' && favoritesOpen()) { closeFavorites(); return; }
    if (event.key === '/' && !event.metaKey && !event.ctrlKey && !event.altKey) {
      var tag = (document.activeElement && document.activeElement.tagName) || '';
      if (tag === 'INPUT' || tag === 'TEXTAREA') return;
      var input = document.getElementById('qw-search-input');
      if (input) { event.preventDefault(); input.focus(); input.select(); }
    }
  }

  /* ---------------- 渲染后钩子 ---------------- */

  var idleTimer = null;
  var lockTimer = null;

  function clearTimers() {
    if (idleTimer) { global.clearTimeout(idleTimer); idleTimer = null; }
    if (lockTimer) { global.clearTimeout(lockTimer); lockTimer = null; }
  }

  function onRendered(page, locked) {
    clearTimers();
    fwAfterRender();
    resetStall();
    checkMessages();
    applyAnomalyHooks(page);
    autoFavoriteHidden();
    if (locked) {
      lockTimer = global.setTimeout(function () {
        var foot = document.getElementById('qw-lock-foot');
        if (!foot) return;
        foot.textContent = anomalyText('lock') || '这里没有你要找的东西。';
        foot.hidden = false;
        flagOnce('anomaly_lock_hint');
      }, 30000);
      return;
    }
    if (!page) return;
    bindNoodleAutofill(page);
    if (page.id === 'home-index') flowHomeExtras(false);
    if (page.id === 'ending-2' || page.id === 'ending-3' || page.id === 'ending-4' || page.id === 'ending-5') {
      flagOnce('anomaly_ending');
    }
    var rule = null;
    (page.blocks || []).forEach(function (block) {
      if (block && block.type === 'choice' && block.rule) {
        var candidate = QW.PuzzleEngine.rule(block.rule);
        if (candidate && candidate.idleSeconds) rule = candidate;
      }
    });
    if (rule) {
      idleTimer = global.setTimeout(function () {
        idleTimer = null;
        handleActResult(QW.PuzzleEngine.act('choice', rule.id, { choice: rule.defaultOption }), null);
      }, Math.max(1, Number(rule.idleSeconds)) * 1000);
    }
  }


  /* ---------------- 站内消息 / 停滞提示 ---------------- */

  var stallTimer = null;
  var stallLevel = 0;
  var stallRepeats = 0;
  var messageClose = null;

  function messageBar() { return document.getElementById('qw-messages'); }

  function hideMessage() {
    var bar = messageBar();
    if (!bar) return;
    bar.hidden = true;
    bar.textContent = '';
    messageClose = null;
  }

  function showMessage(title, text, onClose) {
    var bar = messageBar();
    if (!bar) return;
    bar.textContent = '';
    bar.hidden = false;
    messageClose = onClose || null;
    bar.appendChild(QW.Renderer.el('div', { class: 'msg-head' }, [
      QW.Renderer.el('span', { class: 'msg-title', text: title }),
      QW.Renderer.el('button', {
        class: 'msg-close', type: 'button', 'data-msg-close': '1', 'aria-label': '关闭消息', text: '×'
      })
    ]));
    bar.appendChild(QW.Renderer.el('p', { class: 'msg-text', text: text }));
  }

  function resetStall() {
    var cfg = (QW.Data && QW.Data.rules && QW.Data.rules.stall) || null;
    if (!cfg) return;
    if (stallTimer) { global.clearTimeout(stallTimer); stallTimer = null; }
    stallLevel = 0;
    stallRepeats = 0;
    var thresholds = cfg.thresholds || [30, 60, 90];
    stallTimer = global.setTimeout(function () { fireStall(cfg, 1); }, (thresholds[0] || 30) * 1000);
  }

  function fireStall(cfg, level) {
    var thresholds = cfg.thresholds || [30, 60, 90];
    var texts = cfg.texts || [];
    stallLevel = level;
    setFlag('stall_level', level);
    showMessage('停一下', texts[Math.min(level - 1, texts.length - 1)] || '', function () {
      if (level < thresholds.length) {
        var delta = thresholds[level] - thresholds[level - 1];
        stallTimer = global.setTimeout(function () { fireStall(cfg, level + 1); }, Math.max(5, delta) * 1000);
      } else if (stallRepeats < (cfg.maxRepeats || 3)) {
        stallRepeats += 1;
        stallTimer = global.setTimeout(function () { fireStall(cfg, level); }, Math.max(5, cfg.repeatEvery || 60) * 1000);
      }
    });
  }

  function checkMessages() {
    var rules = (QW.Data && QW.Data.rules) || {};
    var cfg = rules.messages || {};
    var chars = cfg.characters || [];
    var state = QW.State.getState();
    var seen = String(state.flags.messages_seen || '');
    var seenIds = seen ? seen.split(',') : [];
    var introDone = state.flags.intro_done || state.flags.intro_skipped;
    if (!introDone) return;
    for (var i = 0; i < chars.length; i += 1) {
      var item = chars[i];
      if (!item || !item.id || seenIds.indexOf(item.id) >= 0) continue;
      if (!QW.PuzzleEngine.whenMatches(item.when, state)) continue;
      seenIds.push(item.id);
      setFlag('messages_seen', seenIds.join(','));
      showMessage(item.name || '消息', item.text || '');
      return;
    }
  }

  function wireEvents() {
    if (wired) return;
    wired = true;
    document.addEventListener('submit', onSubmit);
    document.addEventListener('click', onClick);
    document.addEventListener('keydown', onKeyDown);
    QW.State.subscribe(function (state, kind) {
      if (kind === 'flags' || kind === 'clue') {
        autoFavoriteHidden();
          }
    });
    global.addEventListener('error', function (event) {
      if (!QW.debug.ready) return;
      var strip = document.getElementById('qw-err');
      if (strip) { strip.textContent = '运行异常：' + (event.message || '未知错误'); strip.hidden = false; }
    });
  }

  /* ---------------- 启动 ---------------- */

  function boot() {
    QW.State.load();
    load().then(function () {
      QW.Search.rebuild();
      QW.Renderer.mountChrome();
      wireEvents();
      fwBoot();
      QW.Router.start();
      QW.debug.ready = true;
      document.documentElement.dataset.boot = 'ok';
      if (!QW.State.storageAvailable()) {
        var bar = document.getElementById('qw-offline');
        if (bar) bar.hidden = false;
        document.documentElement.dataset.storage = 'memory';
      }
      resetStall();
      checkMessages();
      var state = QW.State.getState();
      if (!state.flags.intro_done && !state.flags.intro_skipped) {
        showIntroScreen();
      } else {
        flowHomeExtras(true);
      }
    }).catch(function (err) {
      QW.debug.bootError = String((err && err.message) || err);
      showFatal(err);
    });
  }

  QW.App = {
    toast: toast,
    boot: boot,
    fourthWall: { tokens: fwTokens, saveVisitor: fwSaveVisitor, notify: fwNotify },
    onRendered: onRendered,
    openFavorites: openFavorites,
    closeFavorites: closeFavorites
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})(window);
