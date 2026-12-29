/* Item 级练习环节（session）备选库交互模块 (Sprint 26122902)
 * 职责：
 * - 加载 GET /config/api/practice/items/{itemId}/session-library
 * - 管理可见区 + 可折叠「已隐藏备选」区，勾选切换本次展示状态（隐藏 ≠ 删除）
 * - 一键复制已有条目：预填 `<原名称> 副本`（重名递增 `副本 2`...，≤50 字）并聚焦改名
 * - 保存 PUT /config/api/practice/items/{itemId}/session-library（失败保留表单不清空）
 * - 彻底删除 DELETE /config/api/practice/items/{itemId}/session-library/{entryId}（二次确认）
 * - 展示区排序：▲/▼ 调整本次展示的环节顺序（保存时按新顺序写 sort_order）
 */
(function (global) {
  'use strict';

  var MAX_NAME_LEN = 50;
  var ALLOWED_NOTES = ['♩', '♪', '♬'];
  var panelState = Object.create(null);

  function escHtml(v) {
    return String(v == null ? '' : v)
      .replace(/&/g, '&amp;')
      .replace(/"/g, '&quot;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;');
  }

  function cleanText(v) {
    return String(v == null ? '' : v).replace(/\s+/g, ' ').trim();
  }

  function toast(type, msg) {
    if (typeof global.showToast === 'function') {
      global.showToast(type, msg);
    }
  }

  function generateCopyName(baseName, existingNamesSet) {
    var base = cleanText(baseName) || '环节';
    var suffix = ' 副本';
    var maxBase = Math.max(1, MAX_NAME_LEN - suffix.length);
    var cand = base.slice(0, maxBase).trim() + suffix;
    if (!existingNamesSet.has(cand)) return cand;
    var n = 2;
    while (n < 500) {
      var suffixN = ' 副本 ' + n;
      var maxBaseN = Math.max(1, MAX_NAME_LEN - suffixN.length);
      cand = base.slice(0, maxBaseN).trim() + suffixN;
      if (!existingNamesSet.has(cand)) return cand;
      n += 1;
    }
    return cand;
  }

  function getPanel(itemId) {
    return document.getElementById('contentPanel-' + itemId);
  }

  function readRowsFromDom(itemId) {
    var panel = getPanel(itemId);
    if (!panel) return [];
    var rows = panel.querySelectorAll('[data-psl-row]');
    var list = [];
    for (var i = 0; i < rows.length; i += 1) {
      var row = rows[i];
      var idAttr = row.getAttribute('data-entry-id');
      var bpmRaw = row.querySelector('.psl-bpm').value.trim();
      var visChecked = Boolean(row.querySelector('.psl-vis').checked);
      list.push({
        id: idAttr ? parseInt(idAttr, 10) : null,
        _cid: row.getAttribute('data-cid') || ('c_' + i),
        name: row.querySelector('.psl-name').value,
        bpm: bpmRaw === '' ? null : bpmRaw,
        note: row.querySelector('.psl-note').value || '♩',
        requirement: row.querySelector('.psl-req').value,
        is_visible: visChecked ? 1 : 0,
        source: row.getAttribute('data-source') || 'config',
      });
    }
    return list;
  }

  function renderRowHtml(itemId, entry, cid, moveInfo) {
    var note = ALLOWED_NOTES.indexOf(entry.note) >= 0 ? entry.note : '♩';
    var noteOpts = ALLOWED_NOTES.map(function (n) {
      return '<option value="' + n + '"' + (n === note ? ' selected' : '') + '>' + n + '</option>';
    }).join('');
    var isVis = Boolean(entry.is_visible);
    var idAttr = entry.id ? String(entry.id) : '';
    var srcAttr = escHtml(entry.source || 'config');
    var secondBtn = isVis
      ? '<button type="button" class="psl-icon-btn" title="隐藏到备选库（不删除）" aria-label="隐藏到备选库" ' +
        'onclick="PracticeSessionLibrary.toggleVisible(' + itemId + ', \'' + escHtml(cid) + '\', false)">−</button>'
      : '<button type="button" class="psl-icon-btn psl-del-btn" title="从备选库彻底删除" aria-label="彻底删除" ' +
        'onclick="PracticeSessionLibrary.confirmHardDelete(' + itemId + ', \'' + escHtml(cid) + '\')">🗑️</button>';

    // 展示区排序：只有可见行给出 ▲/▼，不可移动的方向置灰。
    var moveBtns = '';
    if (moveInfo) {
      var canUp = Boolean(moveInfo.canUp);
      var canDown = Boolean(moveInfo.canDown);
      moveBtns =
        '<button type="button" class="psl-icon-btn psl-move-btn" title="' + (canUp ? '上移' : '已经是第一个') + '" ' +
        'aria-label="上移"' + (canUp ? '' : ' disabled') +
        ' onclick="PracticeSessionLibrary.moveRow(' + itemId + ', \'' + escHtml(cid) + '\', -1)">▲</button>' +
        '<button type="button" class="psl-icon-btn psl-move-btn" title="' + (canDown ? '下移' : '已经是最后一个') + '" ' +
        'aria-label="下移"' + (canDown ? '' : ' disabled') +
        ' onclick="PracticeSessionLibrary.moveRow(' + itemId + ', \'' + escHtml(cid) + '\', 1)">▼</button>';
    }

    return (
      '<div class="psl-row' + (isVis ? '' : ' is-hidden') + '" data-psl-row ' +
      'data-entry-id="' + escHtml(idAttr) + '" data-cid="' + escHtml(cid) + '" data-source="' + srcAttr + '">' +
        '<div class="psl-vis-cell">' +
          '<input type="checkbox" class="psl-vis" ' + (isVis ? 'checked ' : '') +
          'aria-label="本次展示" title="勾选则在练习页展示，取消勾选仅隐藏留库" ' +
          'onchange="PracticeSessionLibrary.toggleVisible(' + itemId + ', \'' + escHtml(cid) + '\', this.checked)">' +
        '</div>' +
        '<input type="text" class="psl-name" maxlength="50" placeholder="环节名称" value="' + escHtml(entry.name) + '">' +
        '<input type="number" class="psl-bpm" min="40" max="200" step="1" placeholder="BPM" value="' +
          (entry.bpm != null && entry.bpm !== '' ? escHtml(entry.bpm) : '') + '">' +
        '<select class="psl-note" aria-label="音符">' + noteOpts + '</select>' +
        '<input type="text" class="psl-req" maxlength="200" placeholder="该环节要求（可空）" value="' + escHtml(entry.requirement) + '">' +
        '<div class="psl-row-ops">' +
          moveBtns +
          '<button type="button" class="psl-icon-btn" title="基于此环节复制" aria-label="复制环节" ' +
          'onclick="PracticeSessionLibrary.copyRow(' + itemId + ', \'' + escHtml(cid) + '\')">⧉</button>' +
          secondBtn +
        '</div>' +
      '</div>'
    );
  }

  function renderPanel(itemId, options) {
    var st = panelState[itemId];
    var panel = getPanel(itemId);
    if (!st || !panel) return;

    var entries = st.entries || [];
    var visible = entries.filter(function (e) { return Boolean(e.is_visible); });
    var hidden = entries.filter(function (e) { return !e.is_visible; });
    var openHidden = (options && options.openHidden) || st.hiddenOpen || false;
    st.hiddenOpen = openHidden;

    var visibleHtml = visible.length
      ? visible.map(function (e, i) {
          return renderRowHtml(itemId, e, e._cid, {
            canUp: i > 0,
            canDown: i < visible.length - 1,
          });
        }).join('')
      : '<div class="psl-empty">暂无本次展示的环节（练习页将使用默认环节，可勾选下方备选或点「+ 新增环节」）</div>';

    var hiddenHtml = '';
    if (hidden.length > 0) {
      hiddenHtml =
        '<details class="psl-hidden-box" data-psl-hidden-box' + (openHidden ? ' open' : '') + '>' +
          '<summary>已隐藏备选（' + hidden.length + '）</summary>' +
          '<div class="psl-rows">' +
            hidden.map(function (e) { return renderRowHtml(itemId, e, e._cid); }).join('') +
          '</div>' +
        '</details>';
    }

    panel.innerHTML =
      '<div class="psl-panel">' +
        '<div class="psl-header">' +
          '<div class="psl-title-wrap">' +
            '<span class="psl-title">练习环节备选库</span>' +
            '<span class="psl-summary">本次展示 ' + visible.length + ' 个 · 备选库共 ' + entries.length + ' 个</span>' +
          '</div>' +
          '<details class="panel-help">' +
            '<summary aria-label="备选库说明">?</summary>' +
            '<div class="panel-help-text">' +
              '勾选「展示」的环节会出现在练习页（最多 20 个）；取消勾选只隐藏到备选库，不会丢失历史配置。' +
              '点击 ⧉ 可基于已有环节快速复制并微调；彻底删除需在隐藏区二次确认。' +
            '</div>' +
          '</details>' +
        '</div>' +
        '<div class="psl-head">' +
          '<span class="psl-col-vis">展示</span>' +
          '<span>环节名称</span>' +
          '<span>BPM</span>' +
          '<span>音符</span>' +
          '<span class="psl-col-req">环节要求</span>' +
          '<span>操作</span>' +
        '</div>' +
        '<div class="psl-rows">' + visibleHtml + '</div>' +
        hiddenHtml +
        '<div class="panel-actions">' +
          '<button type="button" class="panel-btn ghost" onclick="PracticeSessionLibrary.addRow(' + itemId + ')">+ 新增环节</button>' +
          '<button type="button" class="panel-btn cancel" onclick="toggleContentOptions(' + itemId + ', false)">取消</button>' +
          '<button type="button" class="panel-btn save" onclick="PracticeSessionLibrary.save(' + itemId + ')">保存</button>' +
        '</div>' +
      '</div>';

    var detailsEl = panel.querySelector('[data-psl-hidden-box]');
    if (detailsEl) {
      detailsEl.addEventListener('toggle', function () {
        if (panelState[itemId]) {
          panelState[itemId].hiddenOpen = detailsEl.open;
        }
      });
    }

    if (options && options.focusCid) {
      var targetRow = panel.querySelector('[data-cid="' + options.focusCid + '"]');
      if (targetRow) {
        var nameInput = targetRow.querySelector('.psl-name');
        if (nameInput) {
          setTimeout(function () {
            nameInput.focus();
            if (options.selectText && typeof nameInput.select === 'function') {
              nameInput.select();
            }
          }, 30);
        }
      }
    }
  }

  function syncFromDom(itemId) {
    var st = panelState[itemId];
    if (!st) return;
    var domRows = readRowsFromDom(itemId);
    if (domRows.length > 0 || (st.entries && st.entries.length === 0)) {
      st.entries = domRows;
    }
  }

  function nextCid(st) {
    st.seq = (st.seq || 0) + 1;
    return 'psl_' + st.seq;
  }

  function load(itemId) {
    var panel = getPanel(itemId);
    if (!panel) return Promise.resolve();
    panel.innerHTML = '<div class="psl-loading">正在加载备选库…</div>';

    return fetch('/config/api/practice/items/' + itemId + '/session-library')
      .then(function (res) { return res.json(); })
      .then(function (data) {
        if (!data || !data.ok) {
          panel.innerHTML = '<div class="psl-empty">加载失败：' + escHtml((data && data.error) || '请稍后重试') + '</div>';
          toast('error', (data && data.error) || '加载备选库失败');
          return;
        }
        var seq = 0;
        var entries = (data.entries || []).map(function (e) {
          seq += 1;
          return {
            id: e.id,
            _cid: 'psl_' + seq,
            name: e.name || '',
            bpm: e.bpm != null ? e.bpm : null,
            note: e.note || '♩',
            requirement: e.requirement || '',
            is_visible: e.is_visible ? 1 : 0,
            source: e.source || 'config',
          };
        });
        panelState[itemId] = { entries: entries, seq: seq, hiddenOpen: false };
        renderPanel(itemId);
      })
      .catch(function () {
        panel.innerHTML = '<div class="psl-empty">网络错误，无法加载备选库</div>';
        toast('error', '网络错误，无法加载备选库');
      });
  }

  function addRow(itemId) {
    var st = panelState[itemId];
    if (!st) return;
    syncFromDom(itemId);
    var cid = nextCid(st);
    st.entries.push({
      id: null,
      _cid: cid,
      name: '',
      bpm: null,
      note: '♩',
      requirement: '',
      is_visible: 1,
      source: 'config',
    });
    renderPanel(itemId, { focusCid: cid });
  }

  function copyRow(itemId, cid) {
    var st = panelState[itemId];
    if (!st) return;
    syncFromDom(itemId);
    var src = null;
    for (var i = 0; i < st.entries.length; i += 1) {
      if (st.entries[i]._cid === cid) {
        src = st.entries[i];
        break;
      }
    }
    if (!src) return;

    var names = new Set();
    for (var j = 0; j < st.entries.length; j += 1) {
      var n = cleanText(st.entries[j].name);
      if (n) names.add(n);
    }
    var copyName = generateCopyName(src.name, names);
    var newCid = nextCid(st);
    st.entries.push({
      id: null,
      _cid: newCid,
      name: copyName,
      bpm: src.bpm,
      note: src.note || '♩',
      requirement: src.requirement || '',
      is_visible: 1,
      source: 'copied',
    });
    renderPanel(itemId, { focusCid: newCid, selectText: true });
  }

  function toggleVisible(itemId, cid, checked) {
    var st = panelState[itemId];
    if (!st) return;
    syncFromDom(itemId);
    for (var i = 0; i < st.entries.length; i += 1) {
      if (st.entries[i]._cid === cid) {
        st.entries[i].is_visible = checked ? 1 : 0;
        break;
      }
    }
    renderPanel(itemId, { openHidden: !checked ? true : st.hiddenOpen });
  }

  function moveRow(itemId, cid, delta) {
    var st = panelState[itemId];
    if (!st) return;
    syncFromDom(itemId);
    // 只在「本次展示」的可见行之间换位；隐藏区不参与排序。
    var visIdx = [];
    for (var i = 0; i < st.entries.length; i += 1) {
      if (st.entries[i].is_visible) visIdx.push(i);
    }
    var pos = -1;
    for (var k = 0; k < visIdx.length; k += 1) {
      if (st.entries[visIdx[k]]._cid === cid) {
        pos = k;
        break;
      }
    }
    if (pos < 0) return;
    var target = pos + (delta < 0 ? -1 : 1);
    if (target < 0 || target >= visIdx.length) return;
    var a = visIdx[pos];
    var b = visIdx[target];
    var tmp = st.entries[a];
    st.entries[a] = st.entries[b];
    st.entries[b] = tmp;
    renderPanel(itemId, { focusCid: cid });
  }

  // 刷新外层科目列表后，把这个科目的内容面板重新展开并按现有状态重绘，
  // 不回到整页收起的初始视图（删除/保存后仍停在原来的操作场景）。
  function refreshListKeepingPanel(itemId) {
    var card = document.querySelector('.item-card[data-id="' + itemId + '"]');
    var wasOpen = card ? card.classList.contains('open') : true;
    var restore = function () {
      var newCard = document.querySelector('.item-card[data-id="' + itemId + '"]');
      if (newCard && wasOpen) newCard.classList.add('open');
      if (panelState[itemId]) renderPanel(itemId);
    };
    if (typeof global.fetchItems === 'function') {
      Promise.resolve(global.fetchItems()).then(restore, restore);
    } else {
      restore();
    }
  }

  function performHardDelete(itemId, cid) {
    var st = panelState[itemId];
    if (!st) return;
    syncFromDom(itemId);
    var target = null;
    for (var i = 0; i < st.entries.length; i += 1) {
      if (st.entries[i]._cid === cid) {
        target = st.entries[i];
        break;
      }
    }
    if (!target) return;

    if (!target.id) {
      st.entries = st.entries.filter(function (e) { return e._cid !== cid; });
      renderPanel(itemId);
      return;
    }

    fetch('/config/api/practice/items/' + itemId + '/session-library/' + target.id, {
      method: 'DELETE',
    })
      .then(function (res) { return res.json(); })
      .then(function (data) {
        if (!data || !data.ok) {
          toast('error', (data && data.error) || '删除失败');
          return;
        }
        st.entries = st.entries.filter(function (e) { return e._cid !== cid; });
        toast('success', '已从备选库彻底删除');
        renderPanel(itemId);
        refreshListKeepingPanel(itemId);
      })
      .catch(function () {
        toast('error', '网络错误，删除失败');
      });
  }

  function confirmHardDelete(itemId, cid) {
    var st = panelState[itemId];
    if (!st) return;
    syncFromDom(itemId);
    var target = null;
    for (var i = 0; i < st.entries.length; i += 1) {
      if (st.entries[i]._cid === cid) {
        target = st.entries[i];
        break;
      }
    }
    if (!target) return;
    var label = cleanText(target.name) || '未命名环节';
    if (typeof global.showModal === 'function') {
      global.showModal('confirm', {
        title: '彻底删除备选环节',
        desc: '确定要从备选库中彻底删除「' + escHtml(label) + '」吗？<br><br>此操作不可撤销（若只想暂不展示，取消勾选即可）。',
        onConfirm: function () { performHardDelete(itemId, cid); },
      });
    } else if (global.confirm('确定要从备选库中彻底删除「' + label + '」吗？')) {
      performHardDelete(itemId, cid);
    }
  }

  function save(itemId) {
    var st = panelState[itemId];
    if (!st) return Promise.resolve();
    syncFromDom(itemId);

    var payloadEntries = [];
    var order = 0;
    for (var i = 0; i < st.entries.length; i += 1) {
      var e = st.entries[i];
      var name = cleanText(e.name);
      if (!name) {
        if (e.id) {
          toast('error', '已有环节名称不能为空');
          return Promise.resolve();
        }
        continue;
      }
      var bpmVal = e.bpm !== null && String(e.bpm).trim() !== '' ? parseInt(e.bpm, 10) : null;
      payloadEntries.push({
        id: e.id || undefined,
        name: name,
        bpm: Number.isNaN(bpmVal) ? null : bpmVal,
        note: e.note || '♩',
        requirement: cleanText(e.requirement),
        is_visible: e.is_visible ? 1 : 0,
        sort_order: order,
      });
      order += 1;
    }

    return fetch('/config/api/practice/items/' + itemId + '/session-library', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ entries: payloadEntries }),
    })
      .then(function (res) { return res.json(); })
      .then(function (data) {
        if (!data || !data.ok) {
          toast('error', (data && data.error) || '保存失败');
          return;
        }
        toast(
          'success',
          '已保存：本次展示 ' + data.visible_count + ' 个 · 备选库共 ' + data.total_count + ' 个'
        );
        refreshListKeepingPanel(itemId);
      })
      .catch(function () {
        toast('error', '网络错误，保存失败');
      });
  }

  global.PracticeSessionLibrary = {
    load: load,
    addRow: addRow,
    copyRow: copyRow,
    toggleVisible: toggleVisible,
    moveRow: moveRow,
    confirmHardDelete: confirmHardDelete,
    save: save,
  };
})(window);
