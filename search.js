/* 青梧云枢 · 全局搜索
 * 索引来自 pages.json 中 searchable !== false 的页面；权重与别名取自 rules.json。
 */
(function (global) {
  'use strict';

  var QW = global.QW = global.QW || {};
  var index = [];

  function searchCfg() {
    var rules = QW.Data && QW.Data.rules;
    return (rules && rules.search) || {};
  }

  function weights() {
    var w = searchCfg().weights || {};
    return {
      title: Number(w.title) || 5,
      keywords: Number(w.keywords) || 3,
      body: Number(w.body) || 1,
      site: Number(w.site) || 1
    };
  }

  function normalize(text) {
    return String(text === null || text === undefined ? '' : text)
      .toLowerCase()
      .replace(/\s+/g, ' ')
      .trim();
  }

  function rebuild() {
    var Data = QW.Data || { pages: [], siteById: function () { return null; } };
    index = (Data.pages || [])
      .filter(function (page) { return page && page.searchable !== false; })
      .map(function (page) {
        var site = Data.siteById(page.siteId);
        var text = QW.Renderer.pageText(page);
        return {
          page: page,
          title: normalize(page.title),
          keywords: normalize((page.keywords || []).join(' ')),
          body: normalize(text),
          site: normalize(site ? site.name : ''),
          text: text
        };
      });
    return index.length;
  }

  function splitTokens(q) {
    return q.split(' ').filter(function (t) { return t; });
  }

  function expand(tokens) {
    var aliases = searchCfg().aliases || {};
    var note = '';
    var mapped = tokens.map(function (tok) {
      var target = aliases[tok];
      if (typeof target === 'string' && target && target !== tok) {
        note = '已按别名「' + tok + ' → ' + target + '」扩展';
        return normalize(target);
      }
      return tok;
    });
    return { tokens: mapped, note: note };
  }

  function snippet(text, tokens) {
    var source = String(text || '');
    var lower = source.toLowerCase();
    var pos = -1;
    tokens.forEach(function (tok) {
      var at = lower.indexOf(tok);
      if (at >= 0 && (pos === -1 || at < pos)) pos = at;
    });
    if (pos < 0) {
      return source.length > 90 ? source.slice(0, 90) + '…' : source;
    }
    var start = Math.max(0, pos - 30);
    var end = Math.min(source.length, start + 108);
    return (start > 0 ? '…' : '') + source.slice(start, end).trim() + (end < source.length ? '…' : '');
  }

  function query(raw) {
    var q = normalize(raw);
    if (!q) {
      return { query: String(raw || ''), tokens: [], results: [], aliasNote: '', empty: true };
    }
    var expanded = expand(splitTokens(q));
    var tokens = expanded.tokens;
    var W = weights();
    var max = Number(searchCfg().maxResults) || 20;
    var hits = [];

    index.forEach(function (item) {
      var score = 0;
      for (var i = 0; i < tokens.length; i += 1) {
        var tok = tokens[i];
        var local = 0;
        if (item.title.indexOf(tok) >= 0) local += W.title;
        if (item.keywords.indexOf(tok) >= 0) local += W.keywords;
        if (item.body.indexOf(tok) >= 0) local += W.body;
        if (item.site.indexOf(tok) >= 0) local += W.site;
        if (!local) return;      // 有一个词没命中就整页不算命中（AND）
        score += local;
      }
      hits.push({ page: item.page, score: score, snippet: snippet(item.text, tokens) });
    });

    hits.sort(function (a, b) {
      if (b.score !== a.score) return b.score - a.score;
      return String(a.page.title).localeCompare(String(b.page.title), 'zh-Hans-CN');
    });

    return {
      query: String(raw || ''),
      tokens: tokens,
      aliasNote: expanded.note,
      results: hits.slice(0, max),
      total: hits.length,
      empty: false
    };
  }

  QW.Search = {
    rebuild: rebuild,
    query: query,
    size: function () { return index.length; }
  };
})(window);
