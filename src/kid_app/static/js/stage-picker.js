/**
 * Stage Picker for /report/stage-print
 * - Stepper (prev/next) + trigger button
 * - Desktop Popover / Mobile Bottom Sheet
 * - Search + month quick filter + grouped list + legacy archive
 * Data source: GET /api/practices/stages (Phase 1 enriched fields)
 */
(function (global) {
  'use strict';

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  function shortDate(iso) {
    if (!iso || iso.length < 10) return iso || '';
    var p = String(iso).slice(0, 10).split('-');
    return p[1] + '/' + p[2];
  }

  function fmtDur(sec) {
    sec = Number(sec || 0);
    if (!sec || sec <= 0) return '0分';
    var h = Math.floor(sec / 3600);
    var m = Math.floor((sec % 3600) / 60);
    var s = sec % 60;
    if (h > 0) return h + '小时' + (m > 0 ? m + '分' : '');
    if (m > 0 && s > 0) return m + '分' + s + '秒';
    if (m > 0) return m + '分';
    return s + '秒';
  }

  function stageLabel(s) {
    var o = s.stage_order;
    if (s.is_legacy) {
      var n = Math.abs(Number(o || 0));
      return '早期大课 #' + n;
    }
    return 'Stage ' + o;
  }

  function dateRangeText(s) {
    if (s.is_legacy) {
      var ld = s.lesson_date ? String(s.lesson_date).slice(5).replace('-', '/') : '';
      return ld ? ('课 ' + ld) : '早期大课';
    }
    var a = shortDate(s.stage_start);
    var b = shortDate(s.stage_end);
    if (a && b) return a + '–' + b;
    return a || b || '';
  }

  function monthKeyOf(s) {
    // Positive stages group by stage_start month; legacy by lesson_date month.
    var base = s.is_legacy ? (s.lesson_date || '') : (s.stage_start || s.lesson_date || '');
    return String(base).slice(0, 7);
  }

  function monthLabel(mk) {
    if (!mk || mk.length < 7) return mk || '';
    var p = mk.split('-');
    return parseInt(p[1], 10) + '月';
  }

  function monthGroupTitle(mk) {
    if (!mk || mk.length < 7) return mk || '';
    var p = mk.split('-');
    return p[0] + '年' + parseInt(p[1], 10) + '月';
  }

  function normalizeStage(raw) {
    var s = Object.assign({}, raw || {});
    s.stage_order = s.stage_order;
    s.is_legacy = !!s.is_legacy;
    s.is_current = !!s.is_current;
    s.practice_days = Number(s.practice_days || 0);
    s.total_seconds = Number(s.total_seconds || 0);
    s.total_minutes = Number(s.total_minutes || 0);
    s.session_count = Number(s.session_count || 0);
    s.item_count = Number(s.item_count || 0);
    s.assigned_items = Array.isArray(s.assigned_items) ? s.assigned_items : [];
    s.top_items = Array.isArray(s.top_items) ? s.top_items : [];
    s._label = stageLabel(s);
    s._dateText = dateRangeText(s);
    s._monthKey = monthKeyOf(s);
    return s;
  }

  function create(opts) {
    var trigger = opts.trigger;
    var backdrop = opts.backdrop;
    var panel = opts.panel;
    var prevBtn = opts.prevBtn;
    var nextBtn = opts.nextBtn;
    var hiddenSelect = opts.hiddenSelect; // optional
    var onSelect = typeof opts.onSelect === 'function' ? opts.onSelect : function () {};

    var stages = [];
    var positive = [];
    var legacy = [];
    var selectedOrder = null;
    var open = false;
    var activeMonth = 'all';
    var searchQuery = '';
    var legacyOpen = false;
    var maxSeconds = 1;
    var focusedIndex = -1;

    // DOM refs inside panel
    var searchInput = panel.querySelector('[data-role="picker-search"]');
    var searchClear = panel.querySelector('[data-role="picker-search-clear"]');
    var monthTabs = panel.querySelector('[data-role="month-tabs"]');
    var quickJumps = panel.querySelector('[data-role="quick-jumps"]');
    var listBody = panel.querySelector('[data-role="picker-body"]');
    var closeBtn = panel.querySelector('[data-role="picker-close"]');

    function getByOrder(order) {
      for (var i = 0; i < stages.length; i++) {
        if (String(stages[i].stage_order) === String(order)) return stages[i];
      }
      return null;
    }

    function syncHiddenSelect() {
      if (!hiddenSelect) return;
      hiddenSelect.innerHTML = '';
      stages.forEach(function (s) {
        var opt = document.createElement('option');
        opt.value = String(s.stage_order);
        opt.textContent = s._label + ' · ' + (s.stage_start || '') + ' ~ ' + (s.stage_end || '…');
        hiddenSelect.appendChild(opt);
      });
      if (selectedOrder != null) hiddenSelect.value = String(selectedOrder);
    }

    function updateTrigger() {
      var s = getByOrder(selectedOrder);
      var labelEl = trigger.querySelector('[data-role="trigger-stage"]');
      var dateEl = trigger.querySelector('[data-role="trigger-dates"]');
      if (labelEl) labelEl.textContent = s ? s._label : '选择阶段';
      if (dateEl) dateEl.textContent = s ? s._dateText : '';
      var idx = stages.findIndex(function (x) { return String(x.stage_order) === String(selectedOrder); });
      // stages are newest-first (positive then legacy desc by lesson_date) as provided by API.
      if (prevBtn) prevBtn.disabled = idx < 0 || idx >= stages.length - 1;
      if (nextBtn) nextBtn.disabled = idx <= 0;
    }

    function positionPanel() {
      if (window.innerWidth < 768) {
        panel.style.left = '';
        panel.style.top = '';
        return;
      }
      var rect = trigger.getBoundingClientRect();
      var w = Math.min(420, window.innerWidth - 24);
      var left = rect.left + (rect.width / 2) - (w / 2);
      left = Math.max(12, Math.min(left, window.innerWidth - w - 12));
      panel.style.left = Math.round(left) + 'px';
      panel.style.top = Math.round(rect.bottom + 8) + 'px';
      panel.style.width = w + 'px';
    }

    function openPicker() {
      open = true;
      positionPanel();
      trigger.setAttribute('aria-expanded', 'true');
      backdrop.classList.add('open');
      panel.classList.add('open');
      document.body.style.overflow = 'hidden';
      renderList();
      requestAnimationFrame(function () {
        var activeRow = listBody.querySelector('.sp-row.selected');
        if (activeRow) activeRow.scrollIntoView({ block: 'nearest' });
        if (window.innerWidth >= 768 && searchInput) searchInput.focus({ preventScroll: true });
      });
    }

    function closePicker() {
      open = false;
      trigger.setAttribute('aria-expanded', 'false');
      backdrop.classList.remove('open');
      panel.classList.remove('open');
      document.body.style.overflow = '';
      focusedIndex = -1;
    }

    function renderQuickJumps() {
      if (!quickJumps) return;
      var s0 = positive[0];
      var s1 = positive[1];
      if (!s0) { quickJumps.innerHTML = ''; return; }
      var html = '' +
        '<button type="button" class="sp-quick-btn" data-jump="' + esc(String(s0.stage_order)) + '">' +
          '<span class="sp-quick-label">最新阶段</span>' +
          '<span class="sp-quick-meta num">' + esc(s0._label) + '</span>' +
        '</button>';
      if (s1) {
        html += '<button type="button" class="sp-quick-btn" data-jump="' + esc(String(s1.stage_order)) + '">' +
          '<span class="sp-quick-label">上一阶段</span>' +
          '<span class="sp-quick-meta num">' + esc(s1._label) + '</span>' +
        '</button>';
      } else {
        html += '<div class="sp-quick-btn" aria-hidden="true" style="visibility:hidden"></div>';
      }
      quickJumps.innerHTML = html;
    }

    function renderMonthTabs() {
      if (!monthTabs) return;
      var seen = {};
      var months = [];
      positive.forEach(function (s) {
        var mk = s._monthKey;
        if (mk && !seen[mk]) { seen[mk] = true; months.push(mk); }
      });
      // months already in API order (newest first)
      var html = '<button type="button" role="tab" class="sp-month-tab' + (activeMonth === 'all' ? ' active' : '') + '" data-month="all">全部</button>';
      months.forEach(function (mk) {
        html += '<button type="button" role="tab" class="sp-month-tab' + (activeMonth === mk ? ' active' : '') + '" data-month="' + esc(mk) + '">' + esc(monthLabel(mk)) + '</button>';
      });
      monthTabs.innerHTML = html;
    }

    function matchesSearch(s, q) {
      if (!q) return true;
      var hay = [
        s._label,
        s.stage_start || '',
        s.stage_end || '',
        s.lesson_date || '',
        (s.top_items || []).join(' '),
        (s.assigned_items || []).join(' '),
        String(s.stage_order)
      ].join(' ').toLowerCase();
      return hay.indexOf(q) >= 0;
    }

    function renderRow(s) {
      var isSel = String(s.stage_order) === String(selectedOrder);
      var isEmpty = !s.practice_days || s.practice_days <= 0;
      var topItems = (s.top_items && s.top_items.length ? s.top_items : (s.assigned_items || [])).slice(0, 3);
      var itemsText = isEmpty && !topItems.length ? '本周未记录练习' : topItems.join(' · ');
      if (isEmpty && topItems.length) itemsText = topItems.join(' · ');
      var pct = isEmpty ? 0 : Math.max(10, Math.round((s.total_seconds / maxSeconds) * 100));
      var metricHtml = isEmpty
        ? '<div class="sp-metric"><span class="sp-metric-empty">暂无练习</span></div>'
        : '<div class="sp-metric">' +
            '<span class="sp-metric-text num">' + s.practice_days + '天 · ' + esc(fmtDur(s.total_seconds)) + '</span>' +
            '<div class="sp-bar-track" aria-hidden="true"><div class="sp-bar-fill" style="width:' + pct + '%"></div></div>' +
          '</div>';
      return '' +
        '<button type="button" class="sp-row' + (isSel ? ' selected' : '') + (isEmpty ? ' is-empty' : '') + '" data-order="' + esc(String(s.stage_order)) + '" role="option" aria-selected="' + (isSel ? 'true' : 'false') + '">' +
          '<div class="sp-row-main">' +
            '<div class="sp-row-top">' +
              '<span class="sp-row-title num">' + esc(s._label) + '</span>' +
              (s.is_current ? '<span class="sp-current">本周</span>' : '') +
              '<span class="sp-row-date num">' + esc(s._dateText) + '</span>' +
            '</div>' +
            '<div class="sp-row-items">' + esc(itemsText) + '</div>' +
          '</div>' +
          metricHtml +
        '</button>';
    }

    function renderList() {
      if (!listBody) return;
      var q = searchQuery.trim().toLowerCase();
      var filteredPos = positive.filter(function (s) {
        if (activeMonth !== 'all' && s._monthKey !== activeMonth) return false;
        return matchesSearch(s, q);
      });
      var filteredLegacy = legacy.filter(function (s) {
        if (activeMonth !== 'all') return false; // legacy hidden when month filter active
        return matchesSearch(s, q);
      });

      var html = '';
      if (filteredPos.length) {
        var groups = {};
        var groupOrder = [];
        filteredPos.forEach(function (s) {
          var mk = s._monthKey || 'unknown';
          if (!groups[mk]) { groups[mk] = []; groupOrder.push(mk); }
          groups[mk].push(s);
        });
        groupOrder.forEach(function (mk) {
          var list = groups[mk];
          html += '<div class="sp-group-head"><span>' + esc(monthGroupTitle(mk)) + '</span><span class="num">' + list.length + ' 期</span></div>';
          list.forEach(function (s) { html += renderRow(s); });
        });
      }

      if (filteredLegacy.length) {
        var autoExpand = legacyOpen || (q.length > 0 && filteredPos.length === 0) || !!(getByOrder(selectedOrder) && getByOrder(selectedOrder).is_legacy);
        html += '<div class="sp-legacy">' +
          '<button type="button" class="sp-legacy-toggle" data-role="legacy-toggle" aria-expanded="' + (autoExpand ? 'true' : 'false') + '">' +
            '<span>早期大课档案（2025/11–2026/03 · ' + filteredLegacy.length + ' 期）</span>' +
            '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M9 18l6-6-6-6"/></svg>' +
          '</button>' +
          '<div class="sp-legacy-list' + (autoExpand ? ' open' : '') + '" data-role="legacy-list">' +
            '<div class="sp-legacy-note">按上课时间倒序排列（已隐去重叠截止日）</div>';
        filteredLegacy.forEach(function (s) { html += renderRow(s); });
        html += '</div></div>';
      }

      if (!filteredPos.length && !filteredLegacy.length) {
        html = '<div class="sp-empty">未找到匹配的阶段，试试阶段号 / 月份 / 曲目名</div>';
      }

      listBody.innerHTML = html;
      focusedIndex = -1;
    }

    function setStages(list, initialOrder) {
      stages = (list || []).map(normalizeStage);
      positive = stages.filter(function (s) { return !s.is_legacy; });
      legacy = stages.filter(function (s) { return s.is_legacy; });
      maxSeconds = Math.max.apply(null, positive.map(function (s) { return s.total_seconds || 0; }).concat([1]));

      // default selection
      var initial = initialOrder != null ? String(initialOrder) : null;
      if (initial && getByOrder(initial)) {
        selectedOrder = initial;
      } else {
        var current = stages.find(function (s) { return s.is_current && !s.is_legacy; });
        selectedOrder = current ? current.stage_order : (stages[0] ? stages[0].stage_order : null);
      }

      syncHiddenSelect();
      updateTrigger();
      renderQuickJumps();
      renderMonthTabs();
      renderList();
      return selectedOrder;
    }

    function select(order, opts2) {
      var silent = opts2 && opts2.silent;
      var closeAfter = opts2 && opts2.close;
      var s = getByOrder(order);
      if (!s) return;
      selectedOrder = s.stage_order;
      if (hiddenSelect) hiddenSelect.value = String(selectedOrder);
      updateTrigger();
      renderList();
      if (closeAfter) closePicker();
      if (!silent) onSelect(s, { source: (opts2 && opts2.source) || 'picker' });
    }

    function move(delta) {
      var idx = stages.findIndex(function (s) { return String(s.stage_order) === String(selectedOrder); });
      if (idx < 0) return;
      var next = stages[idx + delta];
      if (next) select(next.stage_order, { source: 'stepper', close: false });
    }

    // Events
    trigger.addEventListener('click', function () {
      if (open) closePicker(); else openPicker();
    });

    if (closeBtn) closeBtn.addEventListener('click', closePicker);
    backdrop.addEventListener('click', closePicker);

    if (prevBtn) prevBtn.addEventListener('click', function () { move(1); }); // older (next index)
    if (nextBtn) nextBtn.addEventListener('click', function () { move(-1); }); // newer (prev index)

    if (quickJumps) quickJumps.addEventListener('click', function (e) {
      var btn = e.target.closest('[data-jump]');
      if (!btn) return;
      select(btn.getAttribute('data-jump'), { source: 'quick', close: true });
    });

    if (monthTabs) monthTabs.addEventListener('click', function (e) {
      var btn = e.target.closest('[data-month]');
      if (!btn) return;
      activeMonth = btn.getAttribute('data-month') || 'all';
      renderMonthTabs();
      renderList();
    });

    if (searchInput) {
      searchInput.addEventListener('input', function () {
        searchQuery = searchInput.value || '';
        if (searchClear) searchClear.classList.toggle('visible', searchQuery.length > 0);
        renderList();
      });
    }
    if (searchClear) {
      searchClear.addEventListener('click', function () {
        if (searchInput) searchInput.value = '';
        searchQuery = '';
        searchClear.classList.remove('visible');
        renderList();
        if (searchInput) searchInput.focus();
      });
    }

    if (listBody) {
      listBody.addEventListener('click', function (e) {
        var legacyToggle = e.target.closest('[data-role="legacy-toggle"]');
        if (legacyToggle) {
          legacyOpen = !legacyOpen;
          legacyToggle.setAttribute('aria-expanded', legacyOpen ? 'true' : 'false');
          var list = listBody.querySelector('[data-role="legacy-list"]');
          if (list) list.classList.toggle('open', legacyOpen);
          return;
        }
        var row = e.target.closest('.sp-row[data-order]');
        if (!row) return;
        select(row.getAttribute('data-order'), { source: 'list', close: true });
      });
    }

    document.addEventListener('keydown', function (e) {
      if (!open) return;
      if (e.key === 'Escape') {
        e.preventDefault();
        closePicker();
        trigger.focus();
        return;
      }
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        var rows = Array.prototype.slice.call(listBody.querySelectorAll('.sp-row[data-order]'));
        if (!rows.length) return;
        e.preventDefault();
        if (focusedIndex < 0) {
          // start at selected
          var selIdx = rows.findIndex(function (r) { return r.classList.contains('selected'); });
          focusedIndex = selIdx >= 0 ? selIdx : 0;
        } else {
          focusedIndex += (e.key === 'ArrowDown' ? 1 : -1);
          if (focusedIndex < 0) focusedIndex = 0;
          if (focusedIndex >= rows.length) focusedIndex = rows.length - 1;
        }
        rows.forEach(function (r) { r.classList.remove('focused'); });
        rows[focusedIndex].classList.add('focused');
        rows[focusedIndex].scrollIntoView({ block: 'nearest' });
        return;
      }
      if (e.key === 'Enter' && focusedIndex >= 0) {
        var rows2 = listBody.querySelectorAll('.sp-row[data-order]');
        var row2 = rows2[focusedIndex];
        if (row2) {
          e.preventDefault();
          select(row2.getAttribute('data-order'), { source: 'keyboard', close: true });
        }
      }
    });

    window.addEventListener('resize', function () {
      if (open) positionPanel();
    });

    return {
      setStages: setStages,
      select: select,
      getSelectedOrder: function () { return selectedOrder; },
      getStage: function () { return getByOrder(selectedOrder); },
      getAll: function () { return stages.slice(); },
      open: openPicker,
      close: closePicker,
      isOpen: function () { return open; }
    };
  }

  global.StagePicker = { create: create };
})(window);
