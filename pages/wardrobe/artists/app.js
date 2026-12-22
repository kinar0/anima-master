const bridge = window.AstrBotPluginPage;
const $ = id => document.getElementById(id);
const fields = ['name', 'positive', 'negative', 'cfg', 'sampler', 'scheduler'];
let state, selected = '', dirty = false, busy = false, previewRequest = 0;
let renderJob = { state: 'idle' }, renderTimer, renderTarget;

function status(message, error = false) {
  $('status').textContent = message;
  $('status').classList.toggle('error', error);
}

function freeze(value) {
  busy = value;
  for (const input of document.querySelectorAll('button,input,textarea')) input.disabled = value;
  renderControls();
}

function renderControls() {
  const disabled = busy || !state || renderJob.state === 'running';
  const hasCurrent = selected !== null && $('sample-editor').hidden && Boolean(
    selected || state?.default.positive.trim());
  $('rerun-current').disabled = disabled || !hasCurrent;
  $('rerun-all').disabled = disabled || (!state.groups.length && !state.default.positive.trim());
}

function closeRenderConfirmation() {
  $('rerun-confirmation').hidden = true;
  renderTarget = undefined;
}

function navigate() {
  if (busy || !state) return false;
  if (dirty) status('请先保存修改或点击「放弃修改」。', true);
  return !dirty;
}

function renderList() {
  const query = $('search').value.trim().toLowerCase();
  const rows = [state.default, ...state.groups].filter(row =>
    [row.name || '默认', row.positive, row.negative].some(text => text.toLowerCase().includes(query)));
  $('count').textContent = `显示 ${rows.length} 项 · ${state.previews.length} 张示例已缓存`;
  $('groups').replaceChildren(...rows.map(row => {
    const button = document.createElement('button');
    button.className = 'group';
    button.setAttribute('aria-pressed', selected === row.name);
    button.textContent = row.name || '默认画师 / 全局负面词';
    const label = document.createElement('span');
    label.textContent = [
      row.name === state.active ? '插件默认' : '',
      state.previews.includes(row.name) ? '有示例' : '暂无示例',
      `CFG ${row.cfg ?? state.cfg ?? '沿用工作流'}`,
      [row.sampler || state.sampler, row.scheduler || state.scheduler].filter(Boolean).join(' / '),
    ].filter(Boolean).join(' · ');
    button.append(label);
    button.onclick = () => { if (navigate()) select(row.name); };
    return button;
  }));
}

async function showPreview(name) {
  const version = ++previewRequest;
  $('image').hidden = true;
  $('image').removeAttribute('src');
  $('preview-note').textContent = '此画师组尚无已绑定的示例图。';
  if (name === null || !state.previews.includes(name)) return;
  $('preview-note').textContent = '正在读取本地示例…';
  try {
    const { image } = await bridge.apiGet('artist-groups/preview', { name });
    if (version !== previewRequest) return;
    if (image) {
      $('image').src = `data:image/jpeg;base64,${image}`;
      $('image').hidden = false;
    }
    $('preview-note').textContent = image ? '' : '此画师组尚无已绑定的示例图。';
  } catch (error) {
    if (version === previewRequest) $('preview-note').textContent = `预览读取失败：${error.message || error}`;
  }
}

function select(name) {
  const row = name === '' ? state.default : state.groups.find(group => group.name === name);
  if (!row && name !== null) return select('');
  selected = name;
  dirty = false;
  closeRenderConfirmation();
  $('sample-editor').hidden = true;
  $('editor').hidden = false;
  $('title').textContent = row?.name || (name === null ? '新建画师组' : '默认画师');
  for (const field of fields) $(field).value = (['cfg', 'sampler', 'scheduler'].includes(field) && name === '' ? state[field] : row?.[field]) ?? '';
  $('cfg-help').textContent = name === '' ? '统一 CFG；留空沿用原工作流，单组值优先。' : `留空继承统一 CFG（${state.cfg ?? '原工作流'}）。范围 0–30，支持 NAI。`;
  $('name').readOnly = name !== null;
  $('name').required = name === null;
  $('positive').required = name !== '';
  $('delete').hidden = !name;
  $('delete-confirmation').hidden = true;
  $('activate').hidden = name === null || name === state.active;
  $('negative-help').textContent = name === '' ? '这是未单独设置负面 tags 的组使用的全局负面词。' : '留空则继承全局负面词。';
  renderList();
  showPreview(name);
  renderControls();
}

function editSample() {
  dirty = false;
  closeRenderConfirmation();
  $('editor').hidden = true;
  $('sample-editor').hidden = false;
  $('sample-prompt').value = state.sample_prompt;
  renderControls();
}

async function refresh() {
  freeze(true);
  try {
    await bridge.ready();
    state = await bridge.apiGet('artist-groups');
    if ($('sample-editor').hidden === false) editSample();
    else select(selected);
    status('已读取画师组配置。');
    await pollRender();
  } catch (error) {
    status(`读取失败：${error.message || error}`, true);
  } finally {
    freeze(false);
  }
}

function updateRenderJob(job) {
  renderJob = job;
  $('render-status').textContent = job.message || '';
  renderControls();
}

async function pollRender() {
  clearTimeout(renderTimer);
  try {
    const { job, previews } = await bridge.apiGet('artist-groups/render-status');
    const wasRunning = renderJob.state === 'running';
    const previousCount = renderJob.updated ?? 0;
    const gainedPreview = previews.includes(selected) && !state.previews.includes(selected);
    state.previews = previews;
    updateRenderJob(job);
    renderList();
    if (gainedPreview || wasRunning && (job.state === 'done' || (job.updated ?? 0) > previousCount)) {
      showPreview(selected);
    }
  } catch (error) {
    $('render-status').textContent = `生成状态读取失败：${error.message || error}`;
  }
  if (renderJob.state === 'running') renderTimer = setTimeout(pollRender, 3000);
}

function prepareRender(name) {
  if (!navigate() || renderJob.state === 'running') return;
  renderTarget = name;
  const label = name === null ? '全部画师组' : `「${name || '默认画师'}」`;
  $('rerun-description').textContent = `重新生成${label}的示例图？会消耗后端生成资源，成功后替换对应缓存。`;
  $('rerun-confirmation').hidden = false;
  $('cancel-rerun').focus();
}

async function submitRender() {
  if (!navigate() || renderTarget === undefined || renderJob.state === 'running') return;
  const name = renderTarget;
  closeRenderConfirmation();
  freeze(true);
  try {
    updateRenderJob(await bridge.apiPost('artist-groups/render', { name, revision: state.revision }));
    await pollRender();
  } catch (error) {
    $('render-status').textContent = `启动生成失败：${error.message || error}`;
  } finally {
    freeze(false);
  }
}

async function save(action) {
  if (busy || !state) return;
  const name = selected ?? $('name').value.trim();
  freeze(true);
  try {
    state = await bridge.apiPost('artist-groups/save', {
      revision: state.revision, action, name,
      positive: $('positive').value, negative: $('negative').value, cfg: $('cfg').value, sampler: $('sampler').value, scheduler: $('scheduler').value,
    });
    select(action === 'delete' ? '' : name);
    status('已保存，配置即时生效。');
  } catch (error) {
    status(`保存失败：${error.message || error}`, true);
  } finally {
    freeze(false);
  }
}

async function saveSample() {
  if (busy || !state) return;
  freeze(true);
  try {
    state = await bridge.apiPost('artist-groups/save', {
      revision: state.revision, action: 'sample_prompt', sample_prompt: $('sample-prompt').value,
    });
    select(selected);
    editSample();
    status('已保存共用提示词。要更新示例图，请执行 /anm 生成画师组示例图。');
  } catch (error) {
    status(`保存失败：${error.message || error}`, true);
  } finally {
    freeze(false);
  }
}

for (const field of [...fields, 'sample-prompt']) $(field).oninput = () => { dirty = true; status('有未保存的修改。'); };
$('sampling-all').onclick = async () => {
  if (busy || !state || !$('sampler').reportValidity() || !$('scheduler').reportValidity()) return;
  freeze(true);
  try {
    state = await bridge.apiPost('artist-groups/save', {
      revision: state.revision, action: 'sampling_all', sampler: $('sampler').value, scheduler: $('scheduler').value,
    });
    select(selected);
    status('已统一采样器与调度器，全部对应单组覆盖已清除；其他未保存字段已放弃。');
  } catch (error) { status(`统一失败：${error.message || error}`, true); }
  finally { freeze(false); }
};
$('cfg-all').onclick = async () => {
  if (busy || !state || !$('cfg').reportValidity()) return;
  freeze(true);
  try {
    state = await bridge.apiPost('artist-groups/save', {
      revision: state.revision, action: 'cfg_all', cfg: $('cfg').value,
    });
    select(selected);
    status('已统一 CFG，全部单组覆盖已清除；其他未保存字段已放弃。');
  } catch (error) {
    status(`统一失败：${error.message || error}`, true);
  } finally { freeze(false); }
};
$('search').oninput = () => { if (state && !busy) renderList(); };
$('refresh').onclick = () => { if (!state || navigate()) refresh(); };
$('edit-sample').onclick = () => { if (navigate()) { editSample(); $('sample-prompt').focus(); } };
$('cancel-sample').onclick = () => { if (!busy) { select(selected); status('已返回画师组，未保存的修改已放弃。'); } };
$('sample-editor').onsubmit = event => { event.preventDefault(); saveSample(); };
$('new').onclick = () => { if (navigate()) { select(null); $('name').focus(); } };
$('rerun-all').onclick = () => prepareRender(null);
$('rerun-current').onclick = () => prepareRender(selected);
$('confirm-rerun').onclick = submitRender;
$('cancel-rerun').onclick = closeRenderConfirmation;
$('discard').onclick = () => { if (!busy) { select(selected ?? ''); status('已放弃修改。'); } };
$('activate').onclick = () => { if (navigate()) save('activate'); };
$('delete').onclick = () => {
  if (!navigate() || !selected) return;
  $('delete-description').textContent = `删除画师组「${selected}」？仍选用此组的会话将切回默认画师。`;
  $('delete-confirmation').hidden = false;
  $('cancel-delete').focus();
};
$('cancel-delete').onclick = () => {
  $('delete-confirmation').hidden = true;
  $('delete').focus();
};
$('confirm-delete').onclick = () => {
  if (navigate() && selected && !$('delete-confirmation').hidden) save('delete');
};
$('editor').onsubmit = event => { event.preventDefault(); save(selected === null ? 'create' : 'update'); };
$('return-wardrobe')?.addEventListener('click', event => { if (!navigate()) event.preventDefault(); });
window.addEventListener('beforeunload', event => { if (dirty) event.preventDefault(); });
if (bridge) refresh();
else { freeze(true); status('请从 AstrBot WebUI 打开画师组管理。', true); }
