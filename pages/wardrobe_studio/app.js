'use strict';
const $ = id => document.getElementById(id);
const bridge = window.AstrBotPluginPage;
const MAX_PIXELS = 1024 * 1024;
const COLORS = ['pink', 'blue', 'gold', 'sage', 'violet', 'coral'];
const DEFAULT_SIZES = [
  '1216x832', '1152x896', '1280x768', '1280x704', '1344x768', '1408x704',
  '1024x1024', '896x896', '768x768',
  '832x1216', '896x1152', '768x1280', '704x1280', '768x1344', '704x1408',
];
const BUILTIN_CHARACTERS = [
  {
    id: 'chihaya_anon',
    name: '千早爱音',
    shortName: '爱音',
    tagName: 'chihaya_anon',
    color: 'pink',
    identityTags: 'chihaya_anon, pink_hair, long_hair, ahoge, grey_eyes, subtle fang',
    outfits: [{ id: 'builtin_date_chihaya_anon', label: '约会装', tags: '', negative: '', builtinDate: true }],
  },
  {
    id: 'togawa_sakiko',
    name: '丰川祥子',
    shortName: '祥子',
    tagName: 'togawa_sakiko',
    color: 'blue',
    identityTags: 'togawa_sakiko, blue_hair, long_hair, yellow_eyes, sidelocks, two_side_up',
    outfits: [{ id: 'builtin_date_togawa_sakiko', label: '约会装', tags: '', negative: '', builtinDate: true }],
  },
];

const clamp = v => Math.round(Math.min(Math.max(v, 0), 100) * 10) / 10;
const findChar = id => characterCatalog.find(c => c.id === id) || null;
const shortChar = name => (name || '角').replace(/^(千早|丰川|长崎|高松|椎名|要乐|八幡|祐天|三角|若叶)/, '') || name;

let characterCatalog = BUILTIN_CHARACTERS.map(c => ({ ...c, outfits: [...c.outfits] }));
let outfitSets = [];
let maxPixels = MAX_PIXELS;
let nextUid = 1;
let actors = [
  makeActor('chihaya_anon', 33, 58, 'builtin_date_chihaya_anon'),
  makeActor('togawa_sakiko', 69, 45, 'builtin_date_togawa_sakiko'),
];
let busy = false, nextSlot = 0, slots = [null, null], album = [], number = 0, ready = false;
let collectDirPath = '', lastCollectTag = '', activeCollectItem = null;

const POS_WORDS = {
  '左上': [25, 30], '左下': [25, 72], '右上': [75, 30], '右下': [75, 72],
  '左': [30, 50], '右': [70, 50], '上': [50, 30], '下': [50, 72], '中': [50, 50],
};

function normName(v) {
  return String(v || '').trim().toLowerCase().replace(/[\s_-]+/g, '');
}

function findCharByToken(token) {
  const key = normName(token);
  if (!key) return null;
  for (const c of characterCatalog) {
    const names = [c.id, c.name, c.shortName, c.tagName].filter(Boolean);
    if (names.some(n => normName(n) === key)) return c;
  }
  return null;
}

function parseCommandToState(raw) {
  let text = String(raw || '').trim();
  if (!text) throw new Error('请先粘贴一条指令。');
  text = text.replace(/^\/anm(?=\s|$)/i, '').trim();

  // Parse controls only in the scene description. Character text can itself
  // contain switches, dimensions and paragraphs copied from a comic.
  const segments = text.split(/[|｜]/);
  text = segments.shift().trim();
  const tailStart = text.search(/(?:^|[\s,;])Text:/);
  const lettering = tailStart < 0 ? '' : text.slice(tailStart);
  if (tailStart >= 0) text = text.slice(0, tailStart);

  // Mode flags (-T/-t vs -r/-R)
  const hasDirect = /(?:^|\s)-[tT](?=$|[\s,，;；])/.test(text);
  const hasAuto = /(?:^|\s)-[rR](?=$|[\s,，;；])/.test(text);
  if (hasDirect && hasAuto) {
    throw new Error('-T/-t 与 -r/-R 不能同时使用，请只保留其中一种模式。');
  }
  const manual = hasAuto ? false : (hasDirect ? true : $('manual').checked);
  text = text.replace(/(?:^|\s)-[tTrR](?=$|[\s,，;；])/g, ' ').trim();

  // Size token anywhere (e.g. 1216x832 or 1216×832)
  let parsedSize = null;
  text = text.replace(/(?:^|\s)(\d{3,4})\s*[xX×]\s*(\d{3,4})(?=$|[\s,，;；])/, (_, w, h) => {
    parsedSize = { w: Number(w), h: Number(h) };
    return ' ';
  }).trim();

  // Artist switch (-sN or -sName)
  let artistVal = null;
  text = text.replace(/(?:^|\s)-[sS]([^\s,，;；]+)(?=$|[\s,，;；])/, (_, tok) => {
    artistVal = tok;
    return ' ';
  }).trim();

  // Split per-character detail segments: | 角色：动作
  const detailMap = new Map();
  let mainText = text.trim();
  for (const seg of segments) {
    const m = seg.trim().match(/^([^:：\r\n]+)\s*[:：]\s*([\s\S]*)$/);
    if (!m) {
      mainText = [mainText, seg.trim()].filter(Boolean).join(' ');
      continue;
    }
    const whoKey = normName(m[1]);
    detailMap.set(whoKey, m[2].trim());
  }

  // Wardrobe shortcuts: 约会装 / <角色>约会装
  let allDate = false;
  const dateWho = new Set();
  mainText = mainText.replace(/(?:^|\s)([^\s@＠,，;；]*?)约会装(?=$|[\s,，;；])/g, (_, prefix) => {
    const p = String(prefix || '').trim();
    if (!p) {
      allDate = true;
    } else {
      const c = findCharByToken(p);
      dateWho.add(c ? c.id : normName(p));
    }
    return ' ';
  }).trim();

  // Extract character pins and mentions
  const foundActors = [];
  const seenKeys = new Set();
  const addParsedActor = (token, x, y, hasCoords) => {
    const c = findCharByToken(token);
    const key = c ? c.id : normName(token);
    if (!key) return;
    if (seenKeys.has(key)) {
      const prev = foundActors.find(item => item.key === key);
      if (prev && hasCoords) { prev.x = x; prev.y = y; }
      return;
    }
    seenKeys.add(key);
    foundActors.push({ key, char: c, rawName: token.trim(), x, y });
  };

  // 1) Explicit @ coordinates: 角色@33,58 or 角色@左
  const pinRe = /(?:^|\s)([^\s@＠|｜,，;；]+)[@＠](?:(\d+(?:\.\d+)?)\s*[,，]\s*(\d+(?:\.\d+)?)|(左上|左下|右上|右下|左|右|上|下|中))(?=$|[\s,，;；])/g;
  mainText = mainText.replace(pinRe, (_, name, xs, ys, word) => {
    if (word) {
      const [wx, wy] = POS_WORDS[word];
      addParsedActor(name, wx, wy, true);
    } else {
      addParsedActor(name, clamp(Number(xs)), clamp(Number(ys)), true);
    }
    return ' ';
  }).trim();

  // 2) Catalog character name + direction word (e.g. 爱音左 祥子右) or standalone leading token
  const catalogNames = [];
  for (const c of characterCatalog) {
    for (const n of [c.name, c.shortName, c.tagName]) {
      if (n && !catalogNames.includes(n)) catalogNames.push(n);
    }
  }
  catalogNames.sort((a, b) => b.length - a.length);
  if (catalogNames.length) {
    const escaped = catalogNames.map(n => n.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|');
    const dirRe = new RegExp(`(?:^|\\s)(${escaped})(左上|左下|右上|右下|左|右|上|下|中)(?=$|[\\s,，;；])`, 'g');
    mainText = mainText.replace(dirRe, (_, name, word) => {
      const [wx, wy] = POS_WORDS[word];
      addParsedActor(name, wx, wy, true);
      return ' ';
    }).trim();

    // Standalone character tokens at the front (e.g. -r 约会装 爱音 祥子 海边散步)
    const leadRe = new RegExp(`^(${escaped})(?=$|[\\s,，;；])`);
    while (true) {
      const m = mainText.match(leadRe);
      if (!m) break;
      const idx = foundActors.length;
      const defaults = [[33, 58], [69, 45], [20, 60], [80, 50]][idx] || [50, 50];
      addParsedActor(m[1], defaults[0], defaults[1], false);
      mainText = mainText.slice(m[0].length).replace(/^[\s,，;；]+/, '').trim();
    }
  }

  // Also ensure any character mentioned in | 角色：动作 exists
  for (const [whoKey] of detailMap.entries()) {
    if (!seenKeys.has(whoKey)) {
      const c = findCharByToken(whoKey);
      const key = c ? c.id : whoKey;
      if (!seenKeys.has(key)) {
        const idx = foundActors.length;
        const defaults = [[33, 58], [69, 45], [20, 60], [80, 50]][idx] || [50, 50];
        addParsedActor(c ? c.shortName : whoKey, defaults[0], defaults[1], false);
      }
    }
  }

  // Build next actors list if any were parsed
  let nextActors = null;
  if (foundActors.length) {
    nextActors = foundActors.map((item, i) => {
      const c = item.char;
      const useDate = allDate || dateWho.has(item.key) || dateWho.has(normName(item.rawName));
      let outfitId = 'none';
      if (useDate && c) {
        const dateOutfit = (c.outfits || []).find(o => o.builtinDate);
        if (dateOutfit) outfitId = dateOutfit.id;
      } else if (c && c.outfits && c.outfits.length) {
        outfitId = 'none';
      }
      const actor = makeActor(c ? c.id : 'custom', item.x, item.y, outfitId);
      if (!c) actor.name = item.rawName;
      actor.outfitId = outfitId;
      const dKeyCandidates = [normName(actor.name), normName(actor.tagName), normName(item.rawName), item.key];
      for (const dk of dKeyCandidates) {
        if (detailMap.has(dk)) {
          actor.detail = detailMap.get(dk);
          break;
        }
      }
      if (!actor.color) actor.color = COLORS[i % COLORS.length];
      return actor;
    });
  }

  return {
    manual,
    parsedSize,
    artistVal,
    prompt: (mainText + lettering).trim(),
    actors: nextActors,
  };
}

function applyImportedCommand(raw) {
  const parsed = parseCommandToState(raw);
  $('manual').checked = parsed.manual;
  if (parsed.parsedSize) {
    $('customW').value = parsed.parsedSize.w;
    $('customH').value = parsed.parsedSize.h;
    const sz = `${parsed.parsedSize.w}x${parsed.parsedSize.h}`;
    const match = [...$('sizePreset').options].some(o => o.value === sz);
    $('sizePreset').value = match ? sz : 'custom';
  }
  if (parsed.artistVal !== null) {
    const sel = $('artist');
    const byVal = [...sel.options].find(o => o.value === parsed.artistVal);
    const byName = [...sel.options].find(o => o.textContent.toLowerCase() === parsed.artistVal.toLowerCase());
    if (byVal) sel.value = byVal.value;
    else if (byName) sel.value = byName.value;
  }
  if (parsed.actors && parsed.actors.length) {
    actors = parsed.actors;
  }
  $('prompt').value = parsed.prompt;
  renderActorsPanel();
  update();
  const whoSummary = actors.filter(a => a.on).map(a => `${a.name}@${a.x},${a.y}`).join('、');
  status(`已回填画布：${parsed.manual ? '-T 直出' : '-r 自动'} · ${currentSizeInfo().size}${whoSummary ? ' · ' + whoSummary : ''}`);
}

function makeActor(charId, x = 50, y = 50, outfitId = '') {
  const c = findChar(charId);
  const idx = (nextUid - 1) % COLORS.length;
  return {
    uid: nextUid++,
    charId: c ? c.id : 'custom',
    name: c ? c.shortName : '新角色',
    tagName: c ? c.tagName : '',
    identityTags: c ? c.identityTags : '',
    color: c ? c.color : COLORS[idx],
    x, y, on: true,
    outfitId: outfitId || (c?.outfits?.[0]?.id || 'none'),
    customOutfitTags: '',
    detail: '',
  };
}

function status(t, bad = false) {
  $('status').textContent = t;
  $('status').classList.toggle('error', bad);
}

function currentSizeInfo() {
  const w = Number($('customW').value);
  const h = Number($('customH').value);
  const validInt = Number.isInteger(w) && Number.isInteger(h);
  const inRange = validInt && w >= 512 && w <= 1756 && h >= 512 && h <= 1756 && w % 64 === 0 && h % 64 === 0;
  const pixels = validInt ? w * h : 0;
  const ok = inRange && pixels <= maxPixels;
  return { w, h, pixels, ok, size: `${w}x${h}` };
}

function resolveActorOutfit(a) {
  if (!a.outfitId || a.outfitId === 'none') return { tags: '', negative: '', builtinDate: false, label: '' };
  if (a.outfitId === 'custom') return { tags: a.customOutfitTags.trim(), negative: '', builtinDate: false, label: '' };
  const c = findChar(a.charId);
  const own = c?.outfits?.find(o => o.id === a.outfitId);
  if (own) return { tags: own.tags || '', negative: own.negative || '', builtinDate: Boolean(own.builtinDate), label: own.label };
  const universal = outfitSets.find(o => o.id === a.outfitId);
  if (universal) return { tags: universal.tags || '', negative: '', builtinDate: false, label: universal.label };
  return { tags: '', negative: '', builtinDate: false, label: '' };
}

function snapshot() {
  const sz = currentSizeInfo();
  return {
    prompt: $('prompt').value.trim(),
    artist: $('artist').value,
    size: sz.size,
    sizeOk: sz.ok,
    pixels: sz.pixels,
    seed: $('seed').value,
    manual: $('manual').checked,
    actors: actors.map(a => ({ ...a })),
  };
}

function buildPayloadActors(s) {
  return s.actors.filter(a => a.on).map(a => {
    const o = resolveActorOutfit(a);
    return {
      name: a.name.trim() || '角色',
      tag_name: a.tagName || a.name.trim(),
      x: a.x,
      y: a.y,
      identity_tags: (a.identityTags || '').trim(),
      outfit_tags: o.tags,
      negative_prompt: o.negative,
      use_date_outfit: o.builtinDate,
      detail: (a.detail || '').trim(),
    };
  });
}

function spell(s) {
  const active = s.actors.filter(a => a.on);
  const dateActors = active.filter(a => resolveActorOutfit(a).builtinDate);
  const allBuiltinDate = active.length > 0 && dateActors.length === active.length && active.every(a => ['爱音', '祥子'].includes(a.name));
  const wardrobe = allBuiltinDate
    ? ['约会装']
    : dateActors.map(a => a.name + '约会装');
  const details = s.manual
    ? active.filter(a => (a.detail || '').trim()).map(a => '| ' + a.name + '：' + a.detail.trim())
    : [];
  const otherOutfits = active
    .map(a => {
      const o = resolveActorOutfit(a);
      return (!o.builtinDate && o.label) ? `${a.name}穿${o.label}` : '';
    })
    .filter(Boolean);
  const desc = s.manual ? s.prompt : [s.prompt, ...otherOutfits].filter(Boolean).join('，');
  return [
    s.manual ? '-T' : '-r',
    s.artist ? '-s' + s.artist : '',
    ...wardrobe,
    ...active.map(a => a.name + (s.manual ? '@' + a.x + ',' + a.y : '')),
    desc,
    ...details,
  ].filter(Boolean).join(' ');
}

function fillSizePresets(sizes) {
  const sel = $('sizePreset');
  sel.replaceChildren();
  for (const sz of sizes) {
    const [w, h] = sz.split('x').map(Number);
    const orient = w > h ? '横' : w < h ? '竖' : '方';
    sel.add(new Option(`${w} × ${h}（${orient}）`, sz));
  }
  sel.add(new Option('自定义宽高', 'custom'));
  sel.value = sizes.includes('1216x832') ? '1216x832' : sizes[0];
}

function renderMarkers(s) {
  const layer = $('markersLayer');
  layer.replaceChildren();
  if (!s.manual) return;
  for (const a of actors) {
    if (!a.on) continue;
    const m = document.createElement('button');
    m.type = 'button';
    m.className = 'marker ' + a.color;
    m.style.left = a.x + '%';
    m.style.top = a.y + '%';
    m.title = `${a.name}  ${a.x} / ${a.y}`;
    m.setAttribute('aria-label', '拖动' + a.name);
    const badge = document.createElement('b');
    badge.textContent = (a.name || '角')[0];
    const tag = document.createElement('span');
    tag.textContent = a.name || '角色';
    m.append(badge, tag);
    let drag;
    m.onpointerdown = e => {
      if (e.button !== 0) return;
      e.preventDefault();
      m.focus();
      m.setPointerCapture(e.pointerId);
      drag = { x: e.clientX, y: e.clientY, px: a.x, py: a.y };
    };
    m.onpointermove = e => {
      if (!drag || !m.hasPointerCapture(e.pointerId)) return;
      const r = $('frame').getBoundingClientRect();
      a.x = clamp(drag.px + (e.clientX - drag.x) * 100 / r.width);
      a.y = clamp(drag.py + (e.clientY - drag.y) * 100 / r.height);
      m.style.left = a.x + '%';
      m.style.top = a.y + '%';
      m.title = `${a.name}  ${a.x} / ${a.y}`;
      syncDynamicUI();
    };
    m.onlostpointercapture = () => { drag = null; };
    m.onkeydown = e => {
      const d = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
      if (!d) return;
      e.preventDefault();
      const n = e.shiftKey ? 5 : 1;
      a.x = clamp(a.x + d[0] * n);
      a.y = clamp(a.y + d[1] * n);
      m.style.left = a.x + '%';
      m.style.top = a.y + '%';
      syncDynamicUI();
    };
    layer.append(m);
  }
}

function renderActorsPanel() {
  const host = $('positions');
  host.replaceChildren();
  for (const a of actors) {
    const card = document.createElement('div');
    card.className = 'person ' + a.color;

    const top = document.createElement('div');
    top.className = 'person-top';
    const onWrap = document.createElement('label');
    const onBox = document.createElement('input');
    onBox.type = 'checkbox';
    onBox.checked = a.on;
    onBox.onchange = () => { a.on = onBox.checked; update(); };
    const dot = document.createElement('span');
    dot.className = 'color-dot';
    onWrap.append(onBox, dot, '启用');

    const charSel = document.createElement('select');
    charSel.className = 'char-select';
    charSel.setAttribute('aria-label', '选择角色');
    for (const c of characterCatalog) {
      charSel.add(new Option(c.name, c.id));
    }
    charSel.add(new Option('自定义角色…', 'custom'));
    charSel.value = findChar(a.charId) ? a.charId : 'custom';
    charSel.onchange = () => {
      a.charId = charSel.value;
      const c = findChar(a.charId);
      if (c) {
        a.name = c.shortName;
        a.tagName = c.tagName;
        a.identityTags = c.identityTags;
        a.color = c.color || a.color;
        a.outfitId = c.outfits?.[0]?.id || 'none';
      } else {
        a.tagName = '';
        if (!a.name) a.name = '角色';
      }
      renderActorsPanel();
      update();
    };

    const rm = document.createElement('button');
    rm.type = 'button';
    rm.className = 'remove-btn';
    rm.textContent = '×';
    rm.title = '移除该角色';
    rm.disabled = actors.length <= 1;
    rm.onclick = () => {
      actors = actors.filter(item => item.uid !== a.uid);
      renderActorsPanel();
      update();
    };
    top.append(onWrap, charSel, rm);

    const outfitRow = document.createElement('div');
    outfitRow.className = 'person-row';
    const outfitSel = document.createElement('select');
    outfitSel.className = 'outfit-select';
    outfitSel.setAttribute('aria-label', a.name + ' 服装');
    outfitSel.add(new Option('无 / 自由填写', 'none'));
    const c = findChar(a.charId);
    if (c?.outfits?.length) {
      const grp = document.createElement('optgroup');
      grp.label = '角色服装';
      for (const o of c.outfits) grp.append(new Option(o.label, o.id));
      outfitSel.append(grp);
    }
    if (outfitSets.length) {
      const grp = document.createElement('optgroup');
      grp.label = '通用服装套组';
      for (const o of outfitSets) grp.append(new Option(o.label, o.id));
      outfitSel.append(grp);
    }
    outfitSel.add(new Option('自定义服装 tags…', 'custom'));
    const validIds = [...outfitSel.options].map(o => o.value);
    outfitSel.value = validIds.includes(a.outfitId) ? a.outfitId : 'none';
    a.outfitId = outfitSel.value;
    outfitSel.onchange = () => {
      a.outfitId = outfitSel.value;
      renderActorsPanel();
      update();
    };
    const coords = document.createElement('div');
    coords.className = 'coords';
    for (const key of ['x', 'y']) {
      const input = document.createElement('input');
      input.type = 'number';
      input.min = 0; input.max = 100; input.step = .1;
      input.dataset.uid = String(a.uid);
      input.dataset.axis = key;
      input.setAttribute('aria-label', a.name + ' ' + key);
      input.value = a[key];
      input.oninput = () => { if (input.value !== '') { a[key] = clamp(+input.value); update(false); } };
      input.onchange = () => { input.value = a[key]; };
      coords.append(key.toUpperCase(), input);
    }
    outfitRow.append(outfitSel, coords);
    card.append(top, outfitRow);

    if (a.charId === 'custom') {
      const customChar = document.createElement('div');
      customChar.className = 'custom-fields';
      const nameInput = document.createElement('input');
      nameInput.placeholder = '角色短名，如 素世';
      nameInput.value = a.name;
      nameInput.oninput = () => { a.name = nameInput.value; update(false); };
      const idInput = document.createElement('input');
      idInput.placeholder = '外观 tags，如 nagasaki_soyo, brown_hair, blue_eyes';
      idInput.value = a.identityTags;
      idInput.oninput = () => { a.identityTags = idInput.value; syncDynamicUI(); };
      customChar.append(nameInput, idInput);
      card.append(customChar);
    }

    if (a.outfitId === 'custom') {
      const customOutfit = document.createElement('div');
      customOutfit.className = 'custom-fields';
      const tagInput = document.createElement('input');
      tagInput.placeholder = '服装 tags，如 white_shirt, pleated_skirt';
      tagInput.value = a.customOutfitTags;
      tagInput.oninput = () => { a.customOutfitTags = tagInput.value; syncDynamicUI(); };
      customOutfit.append(tagInput);
      card.append(customOutfit);
    }

    host.append(card);
  }
}

function renderDetailsPanel(s) {
  const host = $('details');
  host.hidden = !s.manual;
  host.replaceChildren();
  if (!s.manual) return;
  for (const a of actors) {
    const label = document.createElement('label');
    label.className = a.color;
    const b = document.createElement('b');
    b.textContent = a.name || '角色';
    const input = document.createElement('textarea');
    input.rows = 2;
    input.placeholder = '专属动作或 tags，可留空。Text: 后用空行分段';
    input.value = a.detail || '';
    input.disabled = !a.on;
    input.setAttribute('aria-label', (a.name || '角色') + '专属提示词');
    input.oninput = () => { a.detail = input.value; syncDynamicUI(); };
    label.append(b, input);
    host.append(label);
  }
}

function syncDynamicUI() {
  const s = snapshot();
  const sz = currentSizeInfo();
  $('frame').style.aspectRatio = sz.ok || (sz.w > 0 && sz.h > 0) ? `${sz.w}/${sz.h}` : '1216/832';
  if (sz.w > 0 && sz.h > 0) $('frame').style.maxWidth = Math.round(sz.w / sz.h * 475) + 'px';
  $('dims').textContent = `${sz.w} × ${sz.h}`;
  const badge = $('pixelBadge');
  badge.textContent = `${sz.pixels.toLocaleString()} / ${maxPixels.toLocaleString()} px`;
  badge.classList.toggle('bad', !sz.ok);
  $('guides').hidden = !$('grid').checked;
  const safe = $('safe169');
  if (safe) {
    const showSafe = $('grid').checked && sz.w > 0 && sz.h > 0;
    const targetRatio = 16 / 9;
    const curRatio = sz.w / sz.h;
    if (showSafe && Math.abs(curRatio - targetRatio) > 0.02) {
      safe.hidden = false;
      if (curRatio < targetRatio) {
        const cropY = ((1 - curRatio / targetRatio) / 2) * 100;
        safe.style.top = cropY.toFixed(2) + '%';
        safe.style.bottom = cropY.toFixed(2) + '%';
        safe.style.left = '0%';
        safe.style.right = '0%';
        safe.style.width = 'auto';
        safe.style.height = 'auto';
      } else {
        const cropX = ((1 - targetRatio / curRatio) / 2) * 100;
        safe.style.left = cropX.toFixed(2) + '%';
        safe.style.right = cropX.toFixed(2) + '%';
        safe.style.top = '0%';
        safe.style.bottom = '0%';
        safe.style.width = 'auto';
        safe.style.height = 'auto';
      }
    } else {
      safe.hidden = true;
    }
  }
  $('modeHint').textContent = s.manual
    ? '直出 · -T/-t 坐标与角色服装锁定，描述原样交给 NAI，不调用 DeepSeek。'
    : '自动 · -r/-R 由 DeepSeek 编写提示词并决定人物位置（不可与 -T/-t 混用）。';
  const activeCount = actors.filter(a => a.on).length;
  $('swap').disabled = !s.manual || activeCount !== 2;
  $('reset').disabled = !s.manual;
  for (const input of $('positions').querySelectorAll('.coords input')) {
    const a = actors.find(x => String(x.uid) === input.dataset.uid);
    input.disabled = !s.manual || !a?.on;
    if (a && document.activeElement !== input) input.value = a[input.dataset.axis];
  }
  const noPeople = activeCount === 0;
  $('command').value = noPeople ? '' : '/anm ' + s.size + ' ' + spell(s);
  $('copy').disabled = noPeople || !sz.ok;
  $('run').disabled = busy || noPeople || !ready || !sz.ok;
}

function update(rerenderMarkers = true) {
  const s = snapshot();
  if (rerenderMarkers) renderMarkers(s);
  renderDetailsPanel(s);
  syncDynamicUI();
}

$('addActor').onclick = () => {
  const used = new Set(actors.map(a => a.charId));
  const next = characterCatalog.find(c => !used.has(c.id));
  const offset = (actors.length % 4) * 14;
  actors.push(makeActor(next ? next.id : 'custom', clamp(25 + offset), 52));
  renderActorsPanel();
  update();
};
$('swap').onclick = () => {
  const on = actors.filter(a => a.on);
  if (on.length !== 2) return;
  for (const k of ['x', 'y']) [on[0][k], on[1][k]] = [on[1][k], on[0][k]];
  update();
};
$('reset').onclick = () => {
  const positions = [[33, 58], [69, 45], [20, 60], [80, 50]];
  actors.forEach((a, i) => {
    const [x, y] = positions[i] || [50, 50];
    a.x = x; a.y = y;
  });
  update();
};
$('sizePreset').onchange = () => {
  const v = $('sizePreset').value;
  if (v !== 'custom') {
    const [w, h] = v.split('x').map(Number);
    $('customW').value = w;
    $('customH').value = h;
  }
  syncDynamicUI();
};
for (const id of ['customW', 'customH']) {
  $(id).addEventListener('input', () => {
    const sz = `${$('customW').value}x${$('customH').value}`;
    const match = [...$('sizePreset').options].some(o => o.value === sz);
    $('sizePreset').value = match ? sz : 'custom';
    syncDynamicUI();
  });
}
for (const id of ['prompt', 'manual', 'grid', 'artist', 'seed']) {
  $(id).addEventListener('input', () => update(id === 'manual'));
}
$('random').onclick = () => { $('seed').value = ''; syncDynamicUI(); };
$('toggleImport').onclick = () => {
  const box = $('importBox');
  box.hidden = !box.hidden;
  if (!box.hidden) $('importInput').focus();
};
$('applyImport').onclick = () => {
  try {
    applyImportedCommand($('importInput').value);
    $('importBox').hidden = true;
  } catch (e) {
    status(e.message || '指令解析失败。', true);
  }
};
$('copy').onclick = async () => {
  try { await navigator.clipboard.writeText($('command').value); }
  catch {
    $('command').parentElement.open = true; $('command').select();
    if (!document.execCommand('copy')) return status('已选中指令，请按 Ctrl+C。');
  }
  status('已复制 /anm 指令。种子和自定义角色 tags 仅在取景台内直接透传。');
};

function restore(item) {
  const s = item.settings;
  $('prompt').value = s.prompt;
  $('artist').value = s.artist;
  const [w, h] = s.size.split('x').map(Number);
  $('customW').value = w; $('customH').value = h;
  const match = [...$('sizePreset').options].some(o => o.value === s.size);
  $('sizePreset').value = match ? s.size : 'custom';
  $('manual').checked = s.manual;
  $('seed').value = item.seed;
  if (Array.isArray(s.actors)) {
    actors = s.actors.map(a => ({ ...a }));
    nextUid = Math.max(1, ...actors.map(a => a.uid || 0)) + 1;
  }
  renderActorsPanel();
  update();
  status('已恢复这张图的设置和种子，点击生成才会发起新请求。');
  window.scrollTo(0, 0);
}
function underlay(item) {
  $('underlay').hidden = !item; $('clear').hidden = !item;
  $('land').style.visibility = item ? 'hidden' : 'visible';
  if (item) $('underlay').src = item.image; else $('underlay').removeAttribute('src');
  $('label').textContent = item ? '仅供对位' : '构图参考';
  window.scrollTo(0, 0);
}
$('clear').onclick = () => underlay(null);
function action(text, fn) { const b = document.createElement('button'); b.type = 'button'; b.textContent = text; b.onclick = fn; return b; }
function draw() {
  $('compare').replaceChildren(); $('history').replaceChildren();
  $('move').disabled = !slots[1];
  slots.forEach((item, i) => {
    const slot = document.createElement('div'); slot.className = 'slot';
    const box = document.createElement('div'); box.className = 'picture';
    const label = document.createElement('b'); label.textContent = i ? 'B' : 'A'; box.append(label);
    slot.append(box); $('compare').append(slot);
    if (!item) {
      box.append(i ? '点击导入候选图' : '点击导入对照图');
      box.onclick = () => pick(i); return;
    }
    const img = new Image(); img.src = item.image; img.alt = item.name; box.append(img);
    box.onclick = () => { $('full').src = item.image; $('viewer').showModal(); };
    const actions = document.createElement('div'); actions.className = 'actions';
    if (ready) {
      const collectBtn = action(item.collectedTag ? `✓ 已收藏(${item.collectedTag})` : '★ 收藏到项目', () => openCollectDialog(item));
      collectBtn.className = 'collect-btn' + (item.collectedTag ? ' saved' : '');
      actions.append(collectBtn);
    }
    if (item.settings) actions.append(action('恢复参数', () => restore(item)));
    actions.append(action('铺到底图', () => underlay(item)), action('保存图片', () => {
      const a = document.createElement('a'); a.href = item.image; a.download = item.name; a.click();
    }), action('换图', () => pick(i)));
    const info = document.createElement('div'); info.className = 'info';
    const baseInfo = item.settings ? '种子 ' + item.seed + ' · ' + item.settings.size + '\n' + spell(item.settings) : item.name;
    info.textContent = item.collectedFile ? `已收藏 [${item.collectedTag}] ${item.collectedFile}\n` + baseInfo : baseInfo;
    slot.append(actions, info);
  });
  album.forEach(item => {
    const b = action('', () => { slots[1] = item; draw(); });
    const thumb = new Image(); thumb.src = item.image; thumb.alt = item.name; b.append(thumb, '放到 B');
    $('history').append(b);
  });
}
function put(item, i) { album.unshift(item); album = album.slice(0, 16); slots[i] = item; draw(); }
$('close').onclick = () => $('viewer').close();
function openCollectDialog(item) {
  if (!ready) return status('请先在已连接的 AstrBot 插件页使用「收藏到项目」。', true);
  activeCollectItem = item;
  $('collectThumb').src = item.image;
  $('collectTag').value = item.collectedTag || lastCollectTag || '';
  $('collectNote').value = item.collectedNote || '';
  const meta = item.settings
    ? `${item.settings.size} · seed ${item.seed ?? ''}${collectDirPath ? '\n目标：' + collectDirPath : ''}`
    : `${item.name}${collectDirPath ? '\n目标：' + collectDirPath : ''}`;
  $('collectMeta').textContent = meta;
  $('collectDialog').showModal();
  $('collectTag').focus();
}
$('collectClose').onclick = () => $('collectDialog').close();
$('collectCancel').onclick = () => $('collectDialog').close();
$('collectForm').onsubmit = async e => {
  e.preventDefault();
  if (!activeCollectItem || !bridge) return;
  const item = activeCollectItem;
  const tag = $('collectTag').value.trim();
  const note = $('collectNote').value.trim();
  const btn = $('collectSubmit');
  btn.disabled = true;
  btn.textContent = '保存中…';
  try {
    const s = item.settings;
    const artistOpt = s?.artist ? [...$('artist').options].find(o => o.value === s.artist) : null;
    const payload = {
      tag,
      note,
      sourcePath: item.outputPath || '',
      image: item.image,
      command: s ? `/anm ${s.size} ${spell(s)}` : '',
      size: s ? s.size : '',
      seed: item.seed ?? '',
      artist: artistOpt ? artistOpt.textContent : '',
      manual: s ? s.manual : null,
      prompt: s ? s.prompt : '',
      actors: s ? buildPayloadActors(s) : [],
    };
    const res = await bridge.apiPost('scene/collect', payload);
    lastCollectTag = tag || lastCollectTag;
    item.collectedTag = res.tag || tag || '未分组';
    item.collectedNote = note;
    item.collectedFile = res.file;
    $('collectDialog').close();
    draw();
    status(`已收藏到项目：${res.file}（可直接在 Gemini 中查看选图记录）`);
  } catch (err) {
    status(err.message || '收藏失败，请检查插件日志。', true);
  } finally {
    btn.disabled = false;
    btn.textContent = '确认收藏到项目';
  }
};
$('move').onclick = () => { slots[0] = slots[1]; slots[1] = null; draw(); };
function pick(i) { nextSlot = i; $('file').click(); }
$('import').onclick = () => pick(slots[0] ? 1 : 0);
$('file').onchange = async e => {
  const files = Array.from(e.target.files); e.target.value = '';
  for (const f of files.slice(0, 16)) {
    if (!['image/png', 'image/jpeg', 'image/webp'].includes(f.type)) continue;
    const image = await new Promise(resolve => { const r = new FileReader(); r.onload = () => resolve(r.result); r.onerror = () => resolve(''); r.readAsDataURL(f); });
    if (!image) continue;
    put({ image, name: f.name }, nextSlot); nextSlot = 1;
  }
};

async function generate() {
  if (busy || !ready) return;
  const s = snapshot();
  if (!s.sizeOk) return status('分辨率须在 512–1756、64 的倍数且总像素 ≤ 1024×1024。', true);
  if (!$('seed').checkValidity()) return status('种子应为 0 到 4294967295 之间的整数。', true);
  const active = s.actors.filter(a => a.on);
  if (!active.length) return;
  busy = true; syncDynamicUI(); $('run').textContent = '生成中…';
  status(s.manual ? '正在直接提交画布坐标、角色服装与原文…' : '正在请求插件优化提示词并生成…');
  try {
    const payload = { prompt: spell(s), size: s.size, seed: s.seed };
    if (s.manual) payload.actors = buildPayloadActors(s);
    let job = await bridge.apiPost('scene/render', payload);
    const id = job.id;
    while (job.state === 'running') {
      await new Promise(resolve => setTimeout(resolve, 1600));
      job = await bridge.apiGet('scene/status');
      if (job.id !== id) throw Error('任务已切换，请在插件的输出目录核对。');
    }
    if (job.state !== 'done' || !job.image) throw Error(job.message || '没有取得图片');
    const ext = job.image.split(';')[0].split('/')[1];
    put({ name: 'anima-' + job.seed + '-' + (++number) + '.' + ext, image: job.image, seed: job.seed, outputPath: job.outputPath || '', settings: s }, slots[0] ? 1 : 0);
    status('出图完成，已加入下方对比。');
  } catch (e) { status(e.message || '未取得结果，请先核对最近任务。', true); }
  finally { busy = false; $('run').textContent = '生成一张 ↗'; syncDynamicUI(); }
}
$('run').onclick = generate;

async function init() {
  fillSizePresets(DEFAULT_SIZES);
  renderActorsPanel();
  update();
  draw();
  if (!bridge) return status('本地可摆位、选角色、复制指令和导入图片。直接生图请在 AstrBot 插件页打开取景台。');
  try {
    const data = await bridge.apiGet('scene/options');
    (data.artists || []).forEach((name, i) => $('artist').add(new Option(name, String(i + 1))));
    const f3 = (data.artists || []).findIndex(t => t.toLowerCase() === 'naiflat');
    if (f3 !== -1) $('artist').value = String(f3 + 1);
    if (Array.isArray(data.characters) && data.characters.length) {
      characterCatalog = data.characters;
    }
    if (Array.isArray(data.outfitSets)) outfitSets = data.outfitSets;
    if (Number.isInteger(data.maxPixels) && data.maxPixels > 0) maxPixels = data.maxPixels;
    if (Array.isArray(data.sizes) && data.sizes.length) fillSizePresets(data.sizes);
    if (typeof data.collectDir === 'string') collectDirPath = data.collectDir;
    // Re-sync default actors against loaded catalog.
    actors = actors.map(a => {
      const c = findChar(a.charId);
      if (!c) return a;
      return { ...a, identityTags: a.identityTags || c.identityTags, color: c.color || a.color };
    });
    renderActorsPanel();
    ready = true;
    $('connection').className = 'live';
    $('connection').textContent = 'AstrBot 已连接';
    status(`已加载 ${characterCatalog.length} 名角色与 ${outfitSets.length} 套通用服装，每次生成一张。`);
    update();
  } catch { status('请重载 Anima 插件，然后从插件详情页重新打开取景台。', true); }
}
init();
