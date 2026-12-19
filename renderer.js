/* 青梧云枢 · 渲染层（v0.5：无侧栏 / 无提示 / 异常寄生）
 * 统一页面模板；所有文本走 textContent；**加粗** 由 richText 解析。
 */
(function (global) {
  'use strict';

  var QW = global.QW = global.QW || {};

  function el(tag, attrs, children) {
    var node = document.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (key) {
        var val = attrs[key];
        if (val === null || val === undefined || val === false) return;
        if (key === 'class') node.className = val;
        else if (key === 'text') node.textContent = String(val);
        else if (key === 'dataset') {
          Object.keys(val).forEach(function (k) { node.dataset[k] = val[k]; });
        } else if (key === 'html') {
          return;
        } else {
          node.setAttribute(key, val === true ? '' : String(val));
        }
      });
    }
    append(node, children);
    return node;
  }

  function append(node, children) {
    if (children === null || children === undefined) return;
    var list = Object.prototype.toString.call(children) === '[object Array]' ? children : [children];
    list.forEach(function (child) {
      if (child === null || child === undefined || child === false) return;
      node.appendChild(typeof child === 'string' ? document.createTextNode(child) : child);
    });
  }

  function fillTokens(text) {
    var src = String(text === null || text === undefined ? '' : text);
    var fw = QW.FourthWall;
    if (!fw || !fw.tokens) return src;
    var tok = fw.tokens();
    return src
      .replace(/\{称呼\}|\{name\}/g, tok.name)
      .replace(/\{terminal\}/g, tok.terminal);
  }

  function richText(text) {
    var frag = document.createDocumentFragment();
    var source = fillTokens(text);
    var parts = source.split('**');
    parts.forEach(function (part, index) {
      if (part === '') return;
      if (index % 2 === 1) frag.appendChild(el('strong', { text: part }));
      else frag.appendChild(document.createTextNode(part));
    });
    return frag;
  }

  function data() {
    return QW.Data || {
      sites: [], pages: [], rules: {},
      siteById: function () { return null; },
      pageById: function () { return null; }
    };
  }

  function linkTarget(to) {
    var D = data();
    if (!to) return null;
    if (to.indexOf('site:') === 0) {
      var site = D.siteById(to.slice(5));
      if (!site) return null;
      return { href: '#/' + site.id, label: site.name, site: site, page: null };
    }
    var page = D.pageById(to);
    if (!page) return null;
    return { href: '#/' + page.siteId + '/' + page.id, label: page.title, page: page, site: D.siteById(page.siteId) };
  }

  function pageHash(pageId) {
    var page = data().pageById(pageId);
    return page ? '#/' + page.siteId + '/' + page.id : '#/';
  }

  function portraitSrc(id) {
    if (!id) return null;
    var inline = global.__QW_PORTRAITS__;
    if (inline && inline[id]) return inline[id];
    var map = (data().portraits || {})[id];
    return map && map.file ? map.file : null;
  }

  function portraitMeta(id) {
    var map = (data().portraits || {})[id] || {};
    return map;
  }

  function anomaly(key) {
    var rules = data().rules || {};
    var items = (rules.anomalyText && rules.anomalyText.items) || {};
    return items[key] || '';
  }

  /* ---------------- 顶栏 ---------------- */

  function mountChrome() {
    var topbar = document.getElementById('qw-top');
    if (!topbar) return;
    topbar.textContent = '';

    var brand = el('a', { class: 'brand', href: '#/', 'aria-label': '青梧云枢 · 回到门户首页' }, [
      el('span', { class: 'brand-mark', 'aria-hidden': 'true', text: '青' }),
      el('span', { class: 'brand-text' }, [
        el('strong', { text: '青梧云枢' }),
        el('em', { text: 'QINGWU CLOUD HUB' })
      ])
    ]);

    var form = el('form', { class: 'qsearch', id: 'qw-search-form', role: 'search' }, [
      el('label', { class: 'sr-only', for: 'qw-search-input', text: '全站搜索' }),
      el('input', {
        id: 'qw-search-input', name: 'q', type: 'search', autocomplete: 'off',
        placeholder: '搜索青梧云枢', 'aria-label': '全站搜索'
      }),
      el('button', { type: 'submit', text: '搜索' })
    ]);

    var actions = el('div', { class: 'top-actions' }, [
      el('button', { class: 'btn', id: 'qw-back', type: 'button', title: '返回上一页' }, '← 返回'),
      el('button', {
        class: 'btn', id: 'qw-fav-btn', type: 'button',
        'aria-controls': 'qw-favorites', 'aria-expanded': 'false', text: '收藏'
      })
    ]);

    var inner = el('div', { class: 'topbar-inner' }, [brand, form, actions]);

    var nav = el('nav', { class: 'sitenav', id: 'qw-sitenav', 'aria-label': '站点导航' });
    data().sites
      .slice()
      .filter(function (site) { return !site.hidden; })
      .sort(function (a, b) { return (a.navOrder || 0) - (b.navOrder || 0); })
      .forEach(function (site) {
        nav.appendChild(el('a', {
          href: '#/' + site.id, title: site.name,
          'data-site-nav': site.id, text: site.shortName || site.name
        }));
      });

    var sitebar = el('div', { class: 'sitebar', id: 'qw-sitebar' });

    append(topbar, [inner, nav, sitebar]);
  }

  function updateChrome(activeSite) {
    var nav = document.getElementById('qw-sitenav');
    if (nav) {
      Array.prototype.forEach.call(nav.querySelectorAll('a[data-site-nav]'), function (a) {
        if (activeSite && a.dataset.siteNav === activeSite.id) a.setAttribute('aria-current', 'page');
        else a.removeAttribute('aria-current');
      });
    }
    var bar = document.getElementById('qw-sitebar');
    if (bar) {
      bar.textContent = '';
      if (activeSite) {
        append(bar, [
          el('span', { class: 'dot', 'aria-hidden': 'true' }),
          el('span', { text: activeSite.name }),
          el('span', { text: activeSite.urlLabel })
        ]);
        document.body.dataset.site = activeSite.id;
      } else {
        append(bar, [
          el('span', { class: 'dot', 'aria-hidden': 'true' }),
          el('span', { text: '全站检索' })
        ]);
      }
    }
  }

  /* ---------------- 页面模板 ---------------- */

  function renderPage(page, site) {
    var article = el('article', { class: 'page', 'data-page-id': page.id, 'data-page-site': page.siteId });

    var crumbs = el('nav', { class: 'crumbs', 'aria-label': '面包屑' });
    var path = (page.path && page.path.length) ? page.path : [site.name, page.title];
    path.forEach(function (segment, i) {
      if (i) crumbs.appendChild(el('span', { class: 'sep', text: '／' }));
      crumbs.appendChild(el('span', { text: segment }));
    });
    append(article, crumbs);

    append(article, el('header', { class: 'page-head' }, [
      el('p', { class: 'page-kicker', text: site.name }),
      el('h1', { tabindex: '-1', text: page.title }),
      page.subtitle ? el('p', { class: 'page-sub', text: page.subtitle }) : null,
      el('p', { class: 'page-meta' }, [
        el('span', { text: '更新于 ' + (page.updatedAt || '—') }),
        el('span', { text: '来源 ' + site.name }),
      ])
    ]));

    var body = el('div', { class: 'page-body' });
    (page.blocks || []).forEach(function (block) {
      var node = renderBlock(block);
      if (node) body.appendChild(node);
    });
    append(article, body);

    var favButton = el('button', {
      class: 'btn', type: 'button', 'data-fav-page': page.id, 'data-fav-hash': pageHash(page.id),
      'aria-pressed': 'false', text: '收藏本页'
    });
    append(article, el('div', { class: 'page-foot' }, [
      el('a', { href: '#/' + site.id, text: '← 回到' + site.name }),
      el('a', { href: '#/', text: '门户首页' }),
      favButton,
    ]));

    return article;
  }

  function renderBlock(block) {
    if (!block || typeof block !== 'object') return null;
    var type = block.type;
    if (type === 'lead') {
      var lead = el('p', { class: 'blk lead' });
      lead.appendChild(richText(block.text));
      return lead;
    }
    if (type === 'para') {
      var para = el('p', { class: 'blk para' });
      para.appendChild(richText(block.text));
      return para;
    }
    if (type === 'notice') {
      var tone = block.tone === 'warn' ? 'warn' : (block.tone === 'quiet' ? 'quiet' : 'info');
      var tag = block.tag || (tone === 'warn' ? '提醒' : (tone === 'quiet' ? '说明' : '公告'));
      var notice = el('div', { class: 'blk notice', dataset: { tone: tone } }, [
        el('span', { class: 'notice-tag', text: tag })
      ]);
      var noticeText = el('span');
      noticeText.appendChild(richText(block.text));
      notice.appendChild(noticeText);
      return notice;
    }
    if (type === 'quote') {
      var quote = el('blockquote', { class: 'blk quote' });
      var qp = el('p');
      qp.appendChild(richText(block.text));
      quote.appendChild(qp);
      if (block.cite) quote.appendChild(el('cite', { text: '—— ' + block.cite }));
      return quote;
    }
    if (type === 'list') {
      var list = el(block.ordered ? 'ol' : 'ul', { class: 'blk' });
      (block.items || []).forEach(function (item) {
        list.appendChild(el('li', { text: typeof item === 'string' ? item : (item.label || '') }));
      });
      return list;
    }
    if (type === 'table') {
      var table = el('table', { class: 'blk table' });
      if (block.head && block.head.length) {
        var thead = el('thead');
        var trh = el('tr');
        block.head.forEach(function (h) { trh.appendChild(el('th', { text: h })); });
        thead.appendChild(trh);
        table.appendChild(thead);
      }
      var tbody = el('tbody');
      (block.rows || []).forEach(function (row) {
        var tr = el('tr');
        (row || []).forEach(function (cell) { tr.appendChild(el('td', { text: cell })); });
        tbody.appendChild(tr);
      });
      table.appendChild(tbody);
      return table;
    }
    if (type === 'links') {
      var grid = el('div', { class: 'linkgrid' });
      (block.items || []).forEach(function (item) {
        var target = linkTarget(item.to);
        var attrs = { class: 'linkcard', href: target ? target.href : '#/' };
        grid.appendChild(el('a', attrs, [
          el('b', { text: item.label || (target ? target.label : item.to) }),
          el('span', { text: item.hint || (target && target.site ? target.site.name : '') })
        ]));
      });
      return grid;
    }
    if (type === 'divider') return el('hr', { class: 'blk divider' });
    if (type === 'meta') {
      var dl = el('dl', { class: 'blk kv' });
      (block.items || []).forEach(function (item) {
        var value = item.v;
        if (item.k === '来源') {
          var source = data().siteById(value);
          if (source) value = source.name;
        }
        dl.appendChild(el('dt', { text: item.k }));
        dl.appendChild(el('dd', { text: value }));
      });
      return dl;
    }
    if (type === 'screen') {
      return el('div', { class: 'blk screenbox', 'data-screen': '1' }, [
        el('p', { class: 'screen-label', text: block.label || '屏幕' }),
        el('p', { class: 'screen-line', text: block.line || '' }),
        block.foot ? el('p', { class: 'screen-foot', text: block.foot }) : null
      ]);
    }
    if (type === 'portrait') {
      var src = portraitSrc(block.portrait);
      var meta = portraitMeta(block.portrait);
      var figure = el('figure', {
        class: 'blk portrait', 'data-portrait': block.portrait || '1',
        'data-portrait-id': block.portrait || ''
      });
      if (src) {
        figure.appendChild(el('div', { class: 'portrait-photo' }, [
          el('img', { src: src, alt: block.caption || '', loading: 'lazy' })
        ]));
      }
      figure.appendChild(el('figcaption', null, [
        el('b', { text: block.caption || '存档照片' }),
        block.note ? el('span', { text: block.note }) : null
      ]));
      return figure;
    }
    if (type === 'comments') {
      var list = el('div', { class: 'blk comments' });
      list.appendChild(el('p', { class: 'comments-title', text: '评论' }));
      (block.items || []).forEach(function (item) {
        var avatarSrc = portraitSrc(item.avatar);
        var black = item.tone === 'black';
        var cls = 'comment' + (item.pinned ? ' pinned' : '');
        var meta = (item.author || '匿名') + ' · ' + (item.time || '');
        if (item.ip) meta += ' · IP ' + item.ip;
        list.appendChild(el('div', { class: cls, 'data-comment-flag': item.flag || '' }, [
          avatarSrc ? el('img', {
            class: 'avatar' + (black ? ' avatar-black' : ''), src: avatarSrc, alt: '', loading: 'lazy'
          }) : null,
          el('div', { class: 'comment-body' }, [
            el('p', { class: 'comment-meta' }, [
              el('span', { text: meta }),
              item.pinned ? el('span', { class: 'pin', text: '置顶' }) : null
            ]),
            el('p', { class: 'comment-text', text: item.text || '' })
          ])
        ]));
      });
      return list;
    }
    if (type === 'attachments') {
      var box = el('div', { class: 'blk attachments' }, [el('p', { class: 'attachments-title', text: '附件' })]);
      (block.items || []).forEach(function (item) {
        box.appendChild(el('div', { class: 'attachment' }, [
          el('span', { class: 'attachment-label', text: item.label || '附件' }),
          el('span', { class: 'attachment-meta', text: item.meta || '' })
        ]));
      });
      return box;
    }
    if (type === 'figure') {
      var tone = block.tone === 'glitch' ? ' glitch' : '';
      return el('figure', { class: 'blk figure' + tone, 'data-figure': block.tone || 'plain' }, [
        el('div', { class: 'figure-plate', 'aria-hidden': 'true' }),
        el('figcaption', null, [
          el('b', { text: block.caption || '插图' }),
          block.note ? el('span', { text: block.note }) : null
        ])
      ]);
    }
    if (type === 'form') {
      if (block.rule && QW.PuzzleEngine) return renderPuzzleForm(block);
      return el('div', { class: 'blk formph' }, [
        el('p', { class: 'fp-title', text: block.title || '表单占位' }),
        el('p', { class: 'fp-note', text: block.note || '本页表单只做展示，不提交任何数据。' })
      ]);
    }
    if (type === 'visitor') {
      var vform = el('form', { class: 'blk visitor-form', id: 'qw-visitor-form' }, [
        el('p', { class: 'pf-title', text: '称呼（选填）' }),
        el('label', { class: 'pf-row', for: 'qw-visitor-input' }, [
          el('span', { class: 'pf-label', text: '称呼' }),
          el('input', { id: 'qw-visitor-input', name: 'visitor', type: 'text',
                        maxlength: '12', autocomplete: 'off', placeholder: '两个字到十二个字' })
        ]),
        el('div', { class: 'pf-actions' }, [
          el('button', { class: 'btn solid', type: 'submit', text: '保存' })
        ]),
        el('p', { class: 'pf-message', role: 'status', 'aria-live': 'polite' })
      ]);
      return vform;
    }
    if (type === 'choice') return renderChoiceBlock(block);

    return el('p', { class: 'blk para', dataset: { unknownBlock: type || 'undefined' }, text: block.text || '' });
  }

  function puzzleRule(ruleId) {
    return (QW.PuzzleEngine && QW.PuzzleEngine.rule) ? QW.PuzzleEngine.rule(ruleId) : null;
  }

  function renderPuzzleForm(block) {
    var rule = puzzleRule(block.rule);
    var fields = (rule && rule.input && rule.input.fields) || [];
    var form = el('form', {
      class: 'blk puzzle-form', 'data-rule': block.rule,
      'data-kind': rule ? rule.kind : 'form', novalidate: 'novalidate'
    }, [
      el('p', { class: 'pf-title', text: block.title || (rule && rule.label) || '表单' }),
      block.note ? el('p', { class: 'pf-note', text: block.note }) : null
    ]);
    var rows = el('div', { class: 'pf-rows' });
    fields.forEach(function (field) {
      var inputId = 'pf-' + block.rule + '-' + field.name;
      rows.appendChild(el('label', { class: 'pf-row', for: inputId }, [
        el('span', { class: 'pf-label', text: field.label || field.name }),
        el('input', {
          id: inputId, name: field.name, type: field.type || 'text',
          placeholder: field.placeholder || '', autocomplete: 'off', 'data-field': field.name
        })
      ]));
    });
    form.appendChild(rows);
    form.appendChild(el('div', { class: 'pf-actions' }, [
      el('button', { class: 'btn solid', type: 'submit', text: (rule && rule.input && rule.input.submit) || '提交' })
    ]));
    form.appendChild(el('p', { class: 'pf-message', role: 'status', 'aria-live': 'polite' }));
    return form;
  }

  function renderChoiceBlock(block) {
    var rule = puzzleRule(block.rule);
    var options = (rule && rule.options) || [];
    var box = el('div', { class: 'blk choicebox', 'data-rule': block.rule }, [
      el('p', { class: 'pf-title', text: block.title || (rule && rule.label) || '选择' }),
      block.note ? el('p', { class: 'pf-note', text: block.note }) : null
    ]);
    var list = el('div', { class: 'choice-list' });
    options.forEach(function (option) {
      list.appendChild(el('button', {
        class: 'choice-btn' + (option.tone === 'danger' ? ' danger' : ''),
        type: 'button', 'data-choice': option.id, 'data-rule': block.rule, text: option.label
      }));
    });
    box.appendChild(list);
    box.appendChild(el('p', { class: 'pf-message', role: 'status', 'aria-live': 'polite' }));
    return box;
  }

  /* ---------------- 搜索结果 ---------------- */

  function markText(text, tokens) {
    var frag = document.createDocumentFragment();
    var source = String(text || '');
    if (!tokens || !tokens.length) {
      frag.appendChild(document.createTextNode(source));
      return frag;
    }
    var pattern = new RegExp('(' + tokens.map(function (t) {
      return String(t).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    }).join('|') + ')', 'gi');
    var last = 0;
    var match;
    while ((match = pattern.exec(source)) !== null) {
      if (match.index > last) frag.appendChild(document.createTextNode(source.slice(last, match.index)));
      frag.appendChild(el('mark', { text: match[0] }));
      last = match.index + match[0].length;
      if (pattern.lastIndex === match.index) pattern.lastIndex += 1;
    }
    if (last < source.length) frag.appendChild(document.createTextNode(source.slice(last)));
    return frag;
  }

  function renderSearchResults(query, result) {
    var article = el('article', { class: 'page searchpage' });
    var list = result.results || [];

    append(article, el('header', { class: 'page-head' }, [
      el('p', { class: 'page-kicker', text: '全站检索' }),
      el('h1', { tabindex: '-1', text: '搜索「' + query + '」' }),
      el('p', { class: 'page-sub', text: '只检索公开页面。' })
    ]));

    if (!list.length) {
      append(article, el('div', { class: 'empty' }, [
        el('p', { text: '没有找到相关内容。' })
      ]));
      return article;
    }

    append(article, el('p', { class: 'search-summary' }, [
      el('b', { text: String(list.length) }), document.createTextNode(' 条结果')
    ]));

    var ol = el('ol', { class: 'resultlist' });
    list.forEach(function (hit) {
      var page = hit.page;
      var site = data().siteById(page.siteId);
      ol.appendChild(el('li', null, [
        el('span', { class: 'result-site', text: (site ? site.shortName : page.siteId) + ' · ' + (site ? site.urlLabel : '') }),
        el('a', {
          class: 'result-title', href: '#/' + page.siteId + '/' + page.id,
          'data-result-page': page.id, text: page.title
        }),
        el('p', { class: 'result-snip' }, markText(hit.snippet || pageText(page).slice(0, 90), result.tokens || []))
      ]));
    });
    append(article, ol);
    return article;
  }

  function renderNotFound(route) {
    var text = anomaly('404') || '你走错了。回去。';
    var article = el('article', { class: 'page notfound', 'data-notfound': '1' });
    append(article, el('header', { class: 'page-head' }, [
      el('p', { class: 'page-kicker', text: '404' }),
      el('h1', { tabindex: '-1', text: '404' }),
      el('p', { class: 'page-sub', text: text })
    ]));
    append(article, el('div', { class: 'notfound-body' }, [
      el('p', { class: 'blk para', text: '地址不存在，也不会有别的页面替它回答。' }),
      el('a', { class: 'btn', href: '#/', text: '回门户首页' })
    ]));
    return article;
  }

  /* ---------------- 锁页与结局 ---------------- */

  function renderLocked(page, site, requires) {
    var article = el('article', { class: 'page lockpage', 'data-page-id': page.id, 'data-page-locked': '1' });
    article.appendChild(el('header', { class: 'page-head' }, [
      el('p', { class: 'page-kicker', text: site ? site.name : '青梧云枢' }),
      el('h1', { tabindex: '-1', text: '访问受限' }),
      el('p', { class: 'page-sub', text: page.title })
    ]));
    article.appendChild(el('div', { class: 'lockbox', role: 'alert', 'data-lock-page': page.id }, [
      el('p', { class: 'lock-icon', 'aria-hidden': 'true', text: '🔒' }),
      el('p', { class: 'lock-msg', text: (requires && requires.message) || '这个页面需要先完成前面的步骤。' }),
      el('p', { class: 'lock-foot', id: 'qw-lock-foot', hidden: 'hidden' })
    ]));
    return article;
  }

  function renderEnding(page, site) {
    var article = el('article', {
      class: 'page ending', 'data-page-id': page.id, 'data-ending-id': page.id, 'aria-live': 'polite'
    });
    article.appendChild(el('header', { class: 'page-head ending-head' }, [
      el('p', { class: 'page-kicker', text: '结局 · ' + (site ? site.name : '青梧云枢') }),
      el('h1', { tabindex: '-1', text: page.title }),
      page.subtitle ? el('p', { class: 'page-sub', text: page.subtitle }) : null
    ]));

    var body = el('div', { class: 'page-body' });
    (page.blocks || []).forEach(function (block) {
      var node = renderBlock(block);
      if (node) body.appendChild(node);
    });
    article.appendChild(body);

    var isFirst = page.id === 'ending-1';
    var actions = el('div', { class: 'ending-actions' });
    if (isFirst) {
      actions.appendChild(el('button', {
        class: 'btn solid', type: 'button', 'data-ending-action': 'newgame', text: '进入二周目'
      }));
    } else {
      actions.appendChild(el('button', {
        class: 'btn solid', type: 'button', 'data-ending-action': 'retry', text: '再走一遍本轮'
      }));
    }
    actions.appendChild(el('p', { class: 'pf-message', id: 'ending-message', role: 'status' }));
    article.appendChild(actions);

    if (page.id === 'ending-5') {
      article.appendChild(el('p', { class: 'ending-extra', 'data-ending-extra': '1', text: '父亲没有回头。' }));
    }
    return article;
  }

  /* ---------------- 收藏夹 / 开场 ---------------- */

  function renderFavorites(state) {
    var box = document.createDocumentFragment();
    append(box, el('div', { class: 'fav-head' }, [
      el('h2', { text: '收藏' }),
      el('button', { class: 'btn fav-close', id: 'qw-fav-close', type: 'button', 'aria-label': '关闭收藏', text: '×' })
    ]));
    var list = state.favorites || [];
    if (!list.length) {
      append(box, el('p', { class: 'fav-empty', text: '还没有收藏。' }));
    } else {
      var ul = el('ul', { class: 'fav-list' });
      list.forEach(function (item) {
        ul.appendChild(el('li', null, [
          el('a', { class: 'fav-link', href: item.hash, 'data-fav-hash': item.hash, text: item.title })
        ]));
      });
      append(box, ul);
    }
    return box;
  }

  function renderIntro(screen, index, total) {
    var card = el('div', { class: 'intro-card', 'data-intro-screen': screen.screenId }, [
      el('p', { class: 'intro-step', text: (index + 1) + ' / ' + total }),
      el('p', { class: 'intro-headline', text: screen.headline || '' })
    ]);

    if (screen.screenId === 'lock') {
      card.appendChild(el('p', { class: 'intro-time', text: (screen.text || [])[0] || '' }));
      card.appendChild(el('p', { class: 'intro-message', text: (screen.text || [])[1] || '' }));
    } else if (screen.screenId === 'chat') {
      (screen.text || []).forEach(function (line) {
        card.appendChild(el('p', { class: 'intro-bubble', text: line }));
      });
      if (screen.link) card.appendChild(el('p', { class: 'intro-link', text: '🔗 ' + screen.link.label }));
      if (screen.footnote) card.appendChild(el('p', { class: 'intro-foot', text: screen.footnote }));
    } else if (screen.screenId === 'preview') {
      card.appendChild(el('div', { class: 'intro-thumb', 'aria-hidden': 'true' }, [
        el('span', { text: '青梧云枢' })
      ]));
      (screen.bullets || []).forEach(function (line) {
        card.appendChild(el('p', { class: 'intro-bullet', text: line }));
      });
      if (screen.footnote) card.appendChild(el('p', { class: 'intro-foot', text: screen.footnote }));
    } else if (screen.screenId === 'loading') {
      card.appendChild(el('div', { class: 'intro-logo', text: '青梧云枢' }));
      var bar = el('div', { class: 'intro-bar' }, [
        el('div', { class: 'intro-bar-fill', 'data-intro-progress': '1' })
      ]);
      card.appendChild(bar);
      card.appendChild(el('p', { class: 'intro-percent', 'data-intro-percent': '1', text: '0%' }));
    } else {
      (screen.text || []).forEach(function (line) {
        card.appendChild(el('p', { class: 'intro-goal', text: line }));
      });
    }

    card.appendChild(el('div', { class: 'intro-actions' }, [
      el('button', { class: 'btn solid', type: 'button', 'data-intro-next': '1', text: screen.buttonText || '继续' }),
      el('button', { class: 'btn', type: 'button', 'data-intro-skip': '1', text: '跳过' })
    ]));
    return card;
  }

  /* ---------------- 文本工具 ---------------- */

  function pageText(page) {
    var parts = [];
    if (!page) return '';
    (page.blocks || []).forEach(function (block) {
      if (!block) return;
      ['text', 'title', 'note', 'cite', 'label', 'line', 'foot'].forEach(function (key) {
        if (typeof block[key] === 'string') parts.push(block[key]);
      });
      if (block.head) parts.push(block.head.join(' '));
      if (block.rows) block.rows.forEach(function (row) { parts.push((row || []).join(' ')); });
      if (block.items) {
        block.items.forEach(function (item) {
          if (typeof item === 'string') parts.push(item);
          else if (item && typeof item === 'object') {
            Object.keys(item).forEach(function (key) { if (typeof item[key] === 'string') parts.push(item[key]); });
          }
        });
      }
    });
    return parts.join(' ').replace(/\*\*/g, '');
  }

  QW.Renderer = {
    el: el,
    append: append,
    richText: richText,
    mountChrome: mountChrome,
    updateChrome: updateChrome,
    renderPage: renderPage,
    renderSearchResults: renderSearchResults,
    renderNotFound: renderNotFound,
    renderLocked: renderLocked,
    renderEnding: renderEnding,
    renderFavorites: renderFavorites,
    renderIntro: renderIntro,
    pageText: pageText,
    pageHash: pageHash,
    portraitSrc: portraitSrc,
    linkTarget: linkTarget,
    anomaly: anomaly
  };
})(window);
