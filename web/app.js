const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

const ICON_PLAY = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5.5v13l11-6.5-11-6.5Z" fill="currentColor"/></svg>';
const ICON_PAUSE = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="7" y="5" width="3.5" height="14" rx="1" fill="currentColor"/><rect x="13.5" y="5" width="3.5" height="14" rx="1" fill="currentColor"/></svg>';
const ICON_AUDIO = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 18V6l10-2v12" stroke="currentColor" stroke-width="1.7" fill="none" stroke-linecap="round" stroke-linejoin="round"/><circle cx="7" cy="18" r="2.4" stroke="currentColor" stroke-width="1.7" fill="none"/><circle cx="17" cy="16" r="2.4" stroke="currentColor" stroke-width="1.7" fill="none"/></svg>';
const ICON_VIDEO = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3.5" y="6" width="12" height="12" rx="2.5" stroke="currentColor" stroke-width="1.7" fill="none"/><path d="m15.5 10 5-2.5v9l-5-2.5" stroke="currentColor" stroke-width="1.7" fill="none" stroke-linejoin="round"/></svg>';
const ICON_TRASH = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 7h14M10 7V5h4v2m-7 0 .7 12h6.6L15 7" stroke="currentColor" stroke-width="1.7" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>';

const FALLBACK_LANG_NAMES = {
  en: 'English', ru: 'Russian', uk: 'Ukrainian', es: 'Spanish', it: 'Italian', pt: 'Portuguese',
  fr: 'French', de: 'German', pl: 'Polish', nl: 'Dutch', ja: 'Japanese', zh: 'Chinese', ko: 'Korean',
  ar: 'Arabic', tr: 'Turkish', hi: 'Hindi', am: 'Amharic', be: 'Belarusian', bg: 'Bulgarian',
  bn: 'Bengali', bs: 'Bosnian', cs: 'Czech', da: 'Danish', el: 'Greek', et: 'Estonian', fa: 'Persian',
  fi: 'Finnish', gu: 'Gujarati', he: 'Hebrew', hr: 'Croatian', hu: 'Hungarian', hy: 'Armenian',
  id: 'Indonesian', is: 'Icelandic', ka: 'Georgian', kk: 'Kazakh', km: 'Khmer', kn: 'Kannada',
  ku: 'Kurdish', ky: 'Kyrgyz', lo: 'Lao', lt: 'Lithuanian', lv: 'Latvian', mk: 'Macedonian',
  ml: 'Malayalam', mn: 'Mongolian', mr: 'Marathi', ms: 'Malay', my: 'Burmese', no: 'Norwegian',
  or: 'Odia', pa: 'Punjabi', ro: 'Romanian', si: 'Sinhala', sk: 'Slovak', sl: 'Slovenian',
  sq: 'Albanian', sr: 'Serbian', sv: 'Swedish', ta: 'Tamil', te: 'Telugu', tg: 'Tajik', th: 'Thai',
  tk: 'Turkmen', tt: 'Tatar', ur: 'Urdu', uz: 'Uzbek', vi: 'Vietnamese', yue: 'Cantonese',
  af: 'Afrikaans', as: 'Assamese', az: 'Azerbaijani', ba: 'Bashkir',
};

const state = {
  health: null,
  models: null,
  mediaList: [],
  media: null,
  mediaEl: null,
  peaks: [],
  duration: 0,
  selection: null,
  view: { start: 0, end: 0 },
  drag: null,
  playUntil: null,
  job: null,
  pollTimer: null,
  lastRenderKey: '',
  selectedSegments: new Set(),
  autoSelect: false,
  wordEls: [],
  activeWordEl: null,
  clips: [],
  translation: null,
  translating: false,
  detecting: false,
  packId: null,
  language: 'auto',
  backend: 'gpu',
  target: null,
  modelJobs: {},
  modelBulkActive: false,
  modelModalOpen: false,
  drawScheduled: false,
  uploadBusy: false,
  progressHideTimer: null,
};

const els = {};

function cacheEls() {
  const ids = [
    'engineStatus', 'openModels', 'dropzone', 'fileInput', 'uploadProgress', 'uploadLabel', 'uploadPct', 'uploadBar',
    'mediaCount', 'mediaList', 'fileName', 'fileMeta', 'fileActions', 'mediaPreview', 'playBtn', 'playSelBtn',
    'zoomOut', 'zoomIn', 'zoomReset', 'waveform', 'waveTooltip', 'selStartInput', 'selEndInput', 'clearSelBtn',
    'transcribeSelBtn', 'cutAudioBtn', 'cutVideoBtn', 'progressCard', 'progressLabel', 'progressPct', 'progressBar',
    'progressDetail', 'cancelJobBtn', 'clips', 'transcriptStatus',     'selectAllBtn', 'selectNoneBtn', 'packSelect',
    'langSelect', 'backendSelect', 'beamSelect', 'threadsSelect', 'detectBtn', 'transcribeBtn', 'hotwordsInput', 'contextTitle',
    'contextDesc', 'contextCaption', 'contextScore', 'transcriptBody', 'targetLang', 'translateBtn',
    'translationResult', 'exportTxt', 'exportSrt', 'exportVtt', 'exportJson', 'copyTranscript', 'modelModal',
    'supportStatus', 'packSearch', 'downloadAllPacks', 'packList', 'toasts',
  ];
  for (const id of ids) els[id] = document.getElementById(id);
}

function langName(code) {
  if (!code) return 'Unknown';
  const names = (state.models && state.models.language_names) || FALLBACK_LANG_NAMES;
  const key = String(code).split('-')[0].toLowerCase();
  return names[code] || names[key] || String(code).toUpperCase();
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (ch) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
}

function fmtTime(sec, digits = 1) {
  if (!isFinite(sec) || sec < 0) sec = 0;
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  const width = digits > 0 ? 3 + digits : 2;
  const sText = s.toFixed(digits).padStart(width, '0');
  if (h > 0) return `${h}:${String(m).padStart(2, '0')}:${sText}`;
  return `${m}:${sText}`;
}

function parseTime(raw) {
  if (!raw) return null;
  const parts = String(raw).trim().replace(',', '.').split(':').map((p) => Number(p));
  if (!parts.length || parts.some((n) => !Number.isFinite(n) || n < 0)) return null;
  if (parts.length === 1) return parts[0];
  if (parts.length === 2) return parts[0] * 60 + parts[1];
  if (parts.length === 3) return parts[0] * 3600 + parts[1] * 60 + parts[2];
  return null;
}

function fmtBytes(num) {
  if (!num && num !== 0) return '';
  num = Number(num);
  for (const unit of ['B', 'KB', 'MB', 'GB']) {
    if (num < 1024 || unit === 'GB') return `${num.toFixed(unit === 'B' ? 0 : 1)} ${unit}`;
    num /= 1024;
  }
  return `${num.toFixed(1)} GB`;
}

async function api(path, options = {}) {
  const response = await fetch(path, options);
  let data = null;
  try { data = await response.json(); } catch (_) { data = null; }
  if (!response.ok) {
    throw new Error((data && data.error) || `Request failed (${response.status})`);
  }
  return data;
}

function postJson(path, body) {
  return api(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
}

function toast(message, type = 'info', duration = 4200) {
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  el.textContent = message;
  els.toasts.appendChild(el);
  window.setTimeout(() => {
    el.style.opacity = '0';
    el.style.transform = 'translateY(4px)';
    el.style.transition = 'opacity .18s ease, transform .18s ease';
    window.setTimeout(() => el.remove(), 220);
  }, duration);
}

function isBusy() {
  return !!(state.job && ['queued', 'running'].includes(state.job.status));
}

function hasValidSelection() {
  return !!(state.selection && state.duration > 0 && state.selection.end - state.selection.start >= 0.05);
}

function selectedPack() {
  if (!state.models || !state.packId) return null;
  return state.models.packs.find((p) => p.id === state.packId) || null;
}

function downloadedPacks() {
  return state.models ? state.models.packs.filter((p) => p.downloaded) : [];
}

function currentSegments() {
  return (state.job && Array.isArray(state.job.segments)) ? state.job.segments : [];
}

function selectedSegments() {
  const segments = currentSegments();
  return segments.filter((s) => state.selectedSegments.has(s.id));
}

function segmentText(segments) {
  return segments.map((s) => s.text).join('\n');
}

/* ---------- Models ---------- */

function allKnownLanguageCodes() {
  const codes = [];
  for (const pack of downloadedPacks()) {
    for (const code of pack.languages) {
      if (!codes.includes(code)) codes.push(code);
    }
  }
  return codes;
}

function resolveKnownLanguage(lang) {
  if (!lang) return null;
  const codes = allKnownLanguageCodes();
  const lower = String(lang).toLowerCase();
  const exact = codes.find((code) => code.toLowerCase() === lower);
  if (exact) return exact;
  const base = lower.split('-')[0].split('_')[0];
  return codes.find((code) => code.toLowerCase().split('-')[0].split('_')[0] === base) || null;
}

function syncPackForLanguage(lang) {
  if (!lang || lang === 'auto') return;
  const base = String(lang).toLowerCase().split('-')[0].split('_')[0];
  let pack = null;
  if (state.backend === 'gpu') {
    if (base === 'en') pack = downloadedPacks().find((item) => item.id === 'en-ru-uk');
    else if (base === 'bn') pack = downloadedPacks().find((item) => item.id === 'bn');
  }
  if (!pack) {
    const current = selectedPack();
    if (current && current.languages.includes(lang)) pack = current;
  }
  if (!pack) pack = downloadedPacks().find((item) => item.languages.includes(lang));
  if (!pack) {
    pack = downloadedPacks().find((item) =>
      item.languages.some((code) => code.toLowerCase().split('-')[0].split('_')[0] === base)
    );
  }
  if (!pack) return;
  state.packId = pack.id;
  localStorage.setItem('tinyasr.pack.v2', pack.id);
  if (els.packSelect.value !== pack.id) els.packSelect.value = pack.id;
}

function renderBackendSelect() {
  const select = els.backendSelect;
  const gpuOk = !!(state.health && state.health.gpu_available);
  select.innerHTML = '';
  const gpu = document.createElement('option');
  gpu.value = 'gpu';
  gpu.textContent = 'GPU (CUDA)';
  gpu.disabled = !gpuOk;
  gpu.title = gpuOk ? (state.health.gpu_name || 'CUDA') : (state.health.gpu_reason || 'No CUDA GPU available');
  const cpu = document.createElement('option');
  cpu.value = 'cpu';
  cpu.textContent = 'CPU';
  select.append(gpu, cpu);
  const saved = localStorage.getItem('tinyasr.backend.v2');
  if (saved === 'cpu' || (saved === 'gpu' && gpuOk)) state.backend = saved;
  else state.backend = gpuOk ? 'gpu' : 'cpu';
  select.value = state.backend;
}

function updateEngineStatus() {
  const packs = downloadedPacks();
  if (state.models && state.models.ready && packs.length) {
    const gpuOk = !!(state.health && state.health.gpu_available);
    const mode = state.backend === 'gpu' && gpuOk ? 'GPU CUDA' : 'CPU';
    els.engineStatus.textContent = `TinyASR ready · ${mode} · ${packs.length} pack${packs.length === 1 ? '' : 's'}`;
    els.engineStatus.className = 'status-pill status-ok';
  } else {
    els.engineStatus.textContent = 'Model setup needed';
    els.engineStatus.className = 'status-pill status-warn';
  }
}

function renderPackSelect() {
  const select = els.packSelect;
  const packs = downloadedPacks();
  select.innerHTML = '';
  if (!packs.length) {
    const opt = document.createElement('option');
    opt.value = '';
    opt.textContent = 'No packs downloaded. Open Models.';
    select.appendChild(opt);
    select.value = '';
    select.disabled = true;
    state.packId = null;
    return;
  }
  select.disabled = false;
  for (const pack of packs) {
    const opt = document.createElement('option');
    opt.value = pack.id;
    opt.textContent = `${pack.label} · ${pack.size_mb} MB`;
    select.appendChild(opt);
  }
  const preferred = 'en-es-it-pt';
  const saved = localStorage.getItem('tinyasr.pack.v2');
  if (!state.packId || !packs.some((p) => p.id === state.packId)) {
    if (packs.some((p) => p.id === saved)) state.packId = saved;
    else if (packs.some((p) => p.id === preferred)) state.packId = preferred;
    else state.packId = packs[0].id;
  }
  select.value = state.packId;
}

function renderLanguageSelect() {
  const select = els.langSelect;
  const codes = allKnownLanguageCodes();
  select.innerHTML = '';
  const auto = document.createElement('option');
  auto.value = 'auto';
  auto.textContent = 'Auto-detect (tinylid)';
  select.appendChild(auto);
  const sorted = codes.slice().sort((a, b) => langName(a).localeCompare(langName(b)) || a.localeCompare(b));
  for (const code of sorted) {
    const opt = document.createElement('option');
    opt.value = code;
    opt.textContent = `${langName(code)} (${code})`;
    select.appendChild(opt);
  }
  if (state.language !== 'auto' && !codes.includes(state.language)) state.language = 'auto';
  select.value = state.language;
  select.disabled = !codes.length;
}

function setPack(packId) {
  if (!state.models) return;
  const pack = state.models.packs.find((p) => p.id === packId && p.downloaded);
  if (!pack) return;
  state.packId = packId;
  localStorage.setItem('tinyasr.pack.v2', packId);
  if (state.language !== 'auto' && !pack.languages.includes(state.language)) state.language = 'auto';
  renderPackSelect();
  renderLanguageSelect();
  updateActionButtons();
  updateEngineStatus();
  if (state.modelModalOpen) renderPackList();
}

function supportBadgesHtml() {
  const support = (state.models && state.models.support) || {};
  const labels = { vad: 'Silero VAD', para: 'Paragraph model', tinylid: 'Language ID' };
  const badges = Object.keys(labels).map((key) => {
    const ok = support[key] && support[key].downloaded;
    return `<span class="support-badge ${ok ? 'ok' : 'missing'}">${ok ? '✓' : '·'} ${labels[key]}</span>`;
  });
  const packs = (state.models && state.models.packs) || [];
  const downloaded = packs.filter((p) => p.downloaded).length;
  if (packs.length) {
    const all = downloaded === packs.length;
    badges.push(`<span class="support-badge ${all ? 'ok' : 'missing'}">${downloaded} of ${packs.length} packs downloaded</span>`);
  }
  return badges.join('');
}

function packActionHtml(pack) {
  const job = state.modelJobs[pack.id];
  if (pack.downloaded) {
    if (pack.id === state.packId) return '<span class="support-badge ok">In use</span>';
    return `<button class="btn btn-secondary btn-small" data-action="use" data-pack="${escapeHtml(pack.id)}">Use</button>`;
  }
  if (job && job.status === 'running') {
    const pct = Math.round((job.progress || 0) * 100);
    return `<div class="pack-progress"><div class="progress-meta"><span>${escapeHtml(job.message || 'Downloading…')}</span><span>${pct}%</span></div><div class="progress-track"><div class="progress-fill" style="width:${pct}%"></div></div></div>`;
  }
  if (job && job.status === 'error') {
    return `<div class="pack-error">${escapeHtml(job.message || 'Download failed')}</div><button class="btn btn-secondary btn-small" data-action="download" data-pack="${escapeHtml(pack.id)}">Retry</button>`;
  }
  return `<button class="btn btn-secondary btn-small" data-action="download" data-pack="${escapeHtml(pack.id)}">Download</button>`;
}

function updatePackRow(packId) {
  const pack = state.models && state.models.packs.find((p) => p.id === packId);
  const row = els.packList.querySelector(`.pack-row[data-pack="${CSS.escape(packId)}"]`);
  if (!row || !pack) return;
  const action = row.querySelector('.pack-action');
  if (action) action.innerHTML = packActionHtml(pack);
}

function renderPackList() {
  if (!state.modelModalOpen) return;
  const query = (els.packSearch.value || '').trim().toLowerCase();
  const packs = (state.models && state.models.packs) || [];
  const filtered = packs.filter((p) => {
    if (!query) return true;
    const hay = `${p.label} ${p.id} ${p.languages.join(' ')}`.toLowerCase();
    return hay.includes(query);
  });
  if (!filtered.length) {
    els.packList.innerHTML = '<div class="transcript-empty"><strong>No matching packs</strong><p>Try another language name or code.</p></div>';
    return;
  }
  els.packList.innerHTML = filtered.map((pack) => `
    <div class="pack-row ${pack.id === state.packId ? 'current' : ''}" data-pack="${escapeHtml(pack.id)}">
      <div class="pack-info">
        <div class="pack-name">${escapeHtml(pack.label)} <span class="pack-id">${escapeHtml(pack.id)}</span></div>
        <div class="pack-meta">${pack.languages.length} language${pack.languages.length === 1 ? '' : 's'} · ${pack.size_mb} MB · ${pack.languages.map((c) => langName(c)).join(', ')}</div>
      </div>
      <div class="pack-action">${packActionHtml(pack)}</div>
    </div>
  `).join('');
}

function renderModelModal() {
  if (!state.models) return;
  els.supportStatus.innerHTML = supportBadgesHtml();
  updateDownloadAllButton();
  renderPackList();
}

function openModelModal() {
  state.modelModalOpen = true;
  els.modelModal.classList.remove('hidden');
  if (state.models) renderModelModal();
  window.setTimeout(() => els.packSearch.focus(), 30);
}

function closeModelModal() {
  state.modelModalOpen = false;
  els.modelModal.classList.add('hidden');
}

async function refreshModels() {
  state.models = await api('/api/models');
  const packs = downloadedPacks();
  if (!state.packId || !packs.some((p) => p.id === state.packId)) {
    const preferred = 'en-es-it-pt';
    const saved = localStorage.getItem('tinyasr.pack.v2');
    if (packs.some((p) => p.id === saved)) state.packId = saved;
    else if (packs.some((p) => p.id === preferred)) state.packId = preferred;
    else state.packId = packs.length ? packs[0].id : null;
  }
  renderPackSelect();
  renderLanguageSelect();
  updateEngineStatus();
  updateActionButtons();
  updateDownloadAllButton();
  if (state.modelModalOpen) renderModelModal();
}

function updateDownloadAllButton() {
  const button = els.downloadAllPacks;
  if (!button) return;
  const packs = (state.models && state.models.packs) || [];
  const missing = packs.filter((pack) => !pack.downloaded);
  const running = Object.values(state.modelJobs).filter((job) => job && job.status === 'running').length;
  if (!packs.length || !missing.length) {
    button.textContent = packs.length ? 'All packs downloaded' : 'Download all missing';
    button.disabled = true;
    return;
  }
  if (state.modelBulkActive) {
    button.textContent = `Downloading all… (${missing.length} left)`;
    button.disabled = true;
    return;
  }
  button.textContent = running ? `Download remaining (${missing.length})` : `Download all missing (${missing.length})`;
  button.disabled = false;
}

async function downloadAllPacks() {
  if (state.modelBulkActive || !state.models) return;
  const targets = state.models.packs.filter((pack) => !pack.downloaded && !(state.modelJobs[pack.id] && state.modelJobs[pack.id].status === 'running'));
  if (!targets.length) {
    if (!state.models.packs.some((pack) => !pack.downloaded)) toast('All packs are already downloaded.', 'info', 2600);
    updateDownloadAllButton();
    return;
  }
  state.modelBulkActive = true;
  updateDownloadAllButton();
  let ok = 0;
  let failed = 0;
  for (const pack of targets) {
    if (state.models.packs.some((item) => item.id === pack.id && item.downloaded)) {
      ok += 1;
      continue;
    }
    downloadPack(pack.id);
    await new Promise((resolve) => {
      const poll = () => {
        const record = state.modelJobs[pack.id];
        if (!record || record.status !== 'running') {
          resolve();
          return;
        }
        window.setTimeout(poll, 250);
      };
      poll();
    });
    const record = state.modelJobs[pack.id];
    if (record && record.status === 'done') ok += 1;
    else failed += 1;
    updateDownloadAllButton();
  }
  try { await refreshModels(); } catch (_) { /* ignore */ }
  state.modelBulkActive = false;
  updateDownloadAllButton();
  if (failed) toast(`Downloaded ${ok} pack${ok === 1 ? '' : 's'}, ${failed} failed`, 'error', 5000);
  else toast(`Downloaded ${ok} pack${ok === 1 ? '' : 's'}. All selected packs are ready.`, 'ok', 3500);
}

async function downloadPack(packId) {
  if (state.modelJobs[packId] && state.modelJobs[packId].status === 'running') return;
  state.modelJobs[packId] = { jobId: null, status: 'running', progress: 0, message: 'Starting…' };
  updatePackRow(packId);
  updateDownloadAllButton();
  try {
    const response = await postJson('/api/models/download', { pack: packId });
    state.modelJobs[packId] = { jobId: response.job_id, status: 'running', progress: 0, message: 'Queued' };
    updatePackRow(packId);
    pollModelJob(packId, response.job_id);
  } catch (exc) {
    state.modelJobs[packId] = { jobId: null, status: 'error', progress: 0, message: exc.message };
    updatePackRow(packId);
    updateDownloadAllButton();
    toast(exc.message, 'error');
  }
}

function pollModelJob(packId, jobId) {
  const tick = async () => {
    try {
      const job = await api(`/api/jobs/${jobId}`);
      const record = state.modelJobs[packId] || {};
      if (record.jobId !== jobId) return;
      state.modelJobs[packId] = { jobId, status: job.status, progress: job.progress || 0, message: job.message || job.error || '' };
      updatePackRow(packId);
      updateDownloadAllButton();
      if (['done', 'error', 'cancelled'].includes(job.status)) {
        if (job.status === 'done') {
          await refreshModels();
          updatePackRow(packId);
          const readyPack = state.models && state.models.packs.find((p) => p.id === packId);
          toast(`${readyPack ? readyPack.label : packId} ready`, 'ok', 2500);
        } else if (job.status === 'error') {
          state.modelJobs[packId] = { jobId, status: 'error', progress: 0, message: job.error || 'Download failed' };
          updatePackRow(packId);
          toast(job.error || 'Download failed', 'error');
        }
        return;
      }
      window.setTimeout(tick, 350);
    } catch (exc) {
      state.modelJobs[packId] = { jobId, status: 'error', progress: 0, message: exc.message };
      updatePackRow(packId);
      toast(exc.message, 'error');
    }
  };
  tick();
}

/* ---------- Upload / library ---------- */

function resetUploadProgress() {
  els.uploadProgress.classList.add('hidden');
  els.uploadBar.style.width = '0%';
  els.uploadPct.textContent = '0%';
  els.dropzone.classList.remove('busy');
  state.uploadBusy = false;
}

function uploadFile(file) {
  if (!file || state.uploadBusy) return;
  state.uploadBusy = true;
  els.dropzone.classList.add('busy');
  els.uploadProgress.classList.remove('hidden');
  els.uploadLabel.textContent = `Uploading ${file.name}`;
  els.uploadBar.style.width = '0%';
  els.uploadPct.textContent = '0%';
  const form = new FormData();
  form.append('file', file);
  const xhr = new XMLHttpRequest();
  xhr.open('POST', '/api/upload');
  xhr.upload.onprogress = (event) => {
    if (!event.lengthComputable) return;
    const pct = Math.round((event.loaded / event.total) * 100);
    els.uploadBar.style.width = `${pct}%`;
    els.uploadPct.textContent = `${pct}%`;
    els.uploadLabel.textContent = `Uploading ${file.name} · ${fmtBytes(event.loaded)} / ${fmtBytes(event.total)}`;
  };
  xhr.onload = async () => {
    resetUploadProgress();
    if (xhr.status >= 200 && xhr.status < 300) {
      try {
        const meta = JSON.parse(xhr.responseText);
        await refreshMediaList();
        await loadMedia(meta);
        toast(`Loaded ${meta.name}`, 'ok', 2600);
      } catch (exc) {
        toast(exc.message || 'Upload failed', 'error');
      }
    } else {
      let message = `Upload failed (${xhr.status})`;
      try { message = JSON.parse(xhr.responseText).error || message; } catch (_) { /* ignore */ }
      toast(message, 'error');
    }
  };
  xhr.onerror = () => {
    resetUploadProgress();
    toast('Upload failed. Is the local server still running?', 'error');
  };
  xhr.send(form);
}

async function refreshMediaList() {
  state.mediaList = await api('/api/media');
  renderMediaList();
}

function renderMediaList() {
  const list = els.mediaList;
  list.innerHTML = '';
  els.mediaCount.textContent = String(state.mediaList.length);
  if (!state.mediaList.length) {
    const empty = document.createElement('div');
    empty.className = 'empty-library';
    empty.textContent = 'No files yet. Upload one to get started.';
    list.appendChild(empty);
    return;
  }
  for (const meta of state.mediaList) {
    const item = document.createElement('div');
    item.className = 'media-item' + (state.media && state.media.id === meta.id ? ' active' : '');
    const main = document.createElement('button');
    main.type = 'button';
    main.className = 'media-item-main';
    main.title = meta.name;
    main.setAttribute('aria-label', `Open ${meta.name}`);
    const icon = document.createElement('span');
    icon.className = 'media-icon';
    icon.innerHTML = meta.has_video ? ICON_VIDEO : ICON_AUDIO;
    const info = document.createElement('span');
    info.className = 'media-info';
    const name = document.createElement('span');
    name.className = 'media-name';
    name.textContent = meta.name;
    const line = document.createElement('span');
    line.className = 'media-meta';
    line.textContent = `${meta.has_video ? 'Video' : 'Audio'} · ${fmtTime(meta.duration, 0)} · ${meta.size_human || fmtBytes(meta.size_bytes)}`;
    info.append(name, line);
    main.append(icon, info);
    main.addEventListener('click', () => loadMedia(meta));
    const del = document.createElement('button');
    del.type = 'button';
    del.className = 'media-delete';
    del.title = 'Remove from library';
    del.setAttribute('aria-label', `Delete ${meta.name}`);
    del.innerHTML = ICON_TRASH;
    del.addEventListener('click', async () => {
      if (!window.confirm(`Remove "${meta.name}" and its transcripts from the library?`)) return;
      try {
        await api(`/api/media/${meta.id}`, { method: 'DELETE' });
        if (state.media && state.media.id === meta.id) clearMediaUI();
        await refreshMediaList();
        toast('Removed from library', 'info', 2200);
      } catch (exc) {
        toast(exc.message, 'error');
      }
    });
    item.append(main, del);
    list.appendChild(item);
  }
}

/* ---------- Media preview / waveform ---------- */

function attachMediaEvents(el) {
  el.addEventListener('timeupdate', onTimeUpdate);
  el.addEventListener('ended', () => {
    state.playUntil = null;
    updatePlayButton();
    scheduleDraw();
  });
  el.addEventListener('pause', updatePlayButton);
  el.addEventListener('play', updatePlayButton);
  el.addEventListener('loadedmetadata', () => {
    scheduleDraw();
  });
  el.addEventListener('error', () => {
    if (state.media && state.media.has_video && el === state.mediaEl) {
      toast('Video preview is unavailable in this browser; using the audio track instead.', 'warn');
      const audio = document.createElement('audio');
      audio.src = state.media.audio_url;
      audio.controls = true;
      audio.preload = 'metadata';
      els.mediaPreview.innerHTML = '';
      els.mediaPreview.appendChild(audio);
      state.mediaEl = audio;
      attachMediaEvents(audio);
      updatePlayButton();
    }
  });
}

function renderMediaPreview(meta) {
  const frame = els.mediaPreview;
  frame.innerHTML = '';
  frame.classList.remove('empty');
  const el = document.createElement(meta.has_video ? 'video' : 'audio');
  if (meta.has_video) {
    el.width = meta.width || 640;
    el.height = meta.height || 360;
  }
  el.controls = true;
  el.preload = 'metadata';
  el.playsInline = true;
  el.src = meta.has_video ? meta.file_url : meta.audio_url;
  el.className = 'media-el';
  frame.appendChild(el);
  state.mediaEl = el;
  attachMediaEvents(el);
  updatePlayButton();
}

function renderEmptyPreview() {
  els.mediaPreview.innerHTML = `
    <div class="empty-state">
      <div class="empty-wave" aria-hidden="true"><span></span><span></span><span></span><span></span><span></span><span></span><span></span><span></span><span></span></div>
      <p>Upload an audio or video file to preview it here.</p>
    </div>`;
  els.mediaPreview.classList.add('empty');
  state.mediaEl = null;
}

function renderFileHeader(meta) {
  if (!meta) {
    els.fileName.textContent = 'No file selected';
    els.fileMeta.innerHTML = '';
    els.fileActions.innerHTML = '';
    document.title = 'TinyASR Studio';
    return;
  }
  els.fileName.textContent = meta.name;
  els.fileName.title = meta.name;
  document.title = `${meta.name} · TinyASR Studio`;
  const chips = [];
  chips.push(`<span class="meta-chip ${meta.has_video ? 'kind-video' : 'kind-audio'}">${meta.has_video ? 'Video' : 'Audio'}</span>`);
  chips.push(`<span class="meta-chip">${fmtTime(meta.duration, 1)}</span>`);
  if (meta.size_human) chips.push(`<span class="meta-chip">${escapeHtml(meta.size_human)}</span>`);
  const ext = (meta.name || '').split('.').pop();
  const formatLabel = ext && ext.length <= 5 && ext !== meta.name ? ext.toUpperCase() : (meta.format_name ? String(meta.format_name).split(',')[0].toUpperCase() : '');
  if (formatLabel) chips.push(`<span class="meta-chip">${escapeHtml(formatLabel)}</span>`);
  if (meta.has_video && meta.width && meta.height) chips.push(`<span class="meta-chip">${meta.width}×${meta.height}</span>`);
  if (meta.audio_codec && meta.audio_codec.toLowerCase() !== String(ext || '').toLowerCase()) {
    chips.push(`<span class="meta-chip">${escapeHtml(meta.audio_codec)}</span>`);
  }
  els.fileMeta.innerHTML = chips.join('');
  els.fileActions.innerHTML = `<a class="btn btn-ghost btn-small" href="${meta.file_url}?download=1">Download original</a>`;
}

function clearMediaUI() {
  stopPolling();
  state.media = null;
  state.mediaEl = null;
  state.peaks = [];
  state.duration = 0;
  state.selection = null;
  state.view = { start: 0, end: 0 };
  state.job = null;
  state.selectedSegments.clear();
  state.autoSelect = false;
  state.lastRenderKey = '';
  state.clips = [];
  state.translation = null;
  state.wordEls = [];
  state.activeWordEl = null;
  state.playUntil = null;
  renderEmptyPreview();
  renderFileHeader(null);
  renderTranscript();
  renderTranslation();
  renderClips();
  renderMediaList();
  setProgressVisible(false);
  updateSelectionUI();
  updateActionButtons();
  scheduleDraw();
}

async function loadMedia(meta) {
  if (!meta) return;
  if (state.job && ['queued', 'running'].includes(state.job.status)) {
    try { await postJson(`/api/jobs/${state.job.id}/cancel`, {}); } catch (_) { /* ignore */ }
  }
  stopPolling();
  state.media = meta;
  state.job = null;
  state.selectedSegments.clear();
  state.autoSelect = false;
  state.lastRenderKey = '';
  state.clips = [];
  state.translation = null;
  state.wordEls = [];
  state.activeWordEl = null;
  state.playUntil = null;
  state.duration = Number(meta.duration) || 0;
  state.view = { start: 0, end: state.duration };
  state.selection = null;
  state.peaks = [];
  try {
    const peaks = await api(meta.waveform_url);
    state.peaks = Array.isArray(peaks) ? peaks : [];
  } catch (_) {
    state.peaks = [];
  }
  renderMediaPreview(meta);
  renderFileHeader(meta);
  renderMediaList();
  renderTranscript();
  renderTranslation();
  renderClips();
  setProgressVisible(false);
  updateSelectionUI();
  updateActionButtons();
  if (state.mediaEl) state.mediaEl.currentTime = 0;
  scheduleDraw();
}

function onTimeUpdate() {
  if (!state.mediaEl) return;
  if (state.playUntil !== null && state.mediaEl.currentTime >= state.playUntil - 0.02) {
    state.mediaEl.pause();
    state.playUntil = null;
  }
  updatePlayButton();
  updateActiveWord(state.mediaEl.currentTime);
  scheduleDraw();
}

function updatePlayButton() {
  const playing = state.mediaEl && !state.mediaEl.paused;
  els.playBtn.innerHTML = playing ? ICON_PAUSE : ICON_PLAY;
  els.playBtn.setAttribute('aria-label', playing ? 'Pause' : 'Play');
  els.playBtn.disabled = !state.mediaEl;
}

function togglePlay() {
  if (!state.mediaEl) return;
  if (state.mediaEl.paused) {
    state.playUntil = null;
    state.mediaEl.play().catch(() => toast('Playback failed.', 'error'));
  } else {
    state.mediaEl.pause();
  }
}

function seek(seconds) {
  if (!state.mediaEl) return;
  const t = Math.max(0, Math.min(state.duration, Number(seconds) || 0));
  try { state.mediaEl.currentTime = t; } catch (_) { /* ignore */ }
  updateActiveWord(t);
  scheduleDraw();
}

function playSelection() {
  if (!state.mediaEl || !hasValidSelection()) return;
  state.playUntil = state.selection.end;
  state.mediaEl.currentTime = state.selection.start;
  state.mediaEl.play().catch(() => toast('Playback failed.', 'error'));
}

function zoomWave(factor) {
  if (!state.media || !state.duration) return;
  const span = Math.max(0.001, state.view.end - state.view.start);
  const current = state.mediaEl ? state.mediaEl.currentTime : 0;
  let center = (state.view.start + state.view.end) / 2;
  if (current >= state.view.start && current <= state.view.end) center = current;
  else if (hasValidSelection()) center = (state.selection.start + state.selection.end) / 2;
  const minSpan = Math.min(Math.max(0.5, state.duration / 100), state.duration);
  const newSpan = Math.max(minSpan, Math.min(state.duration, span / factor));
  let start = center - newSpan / 2;
  start = Math.max(0, Math.min(state.duration - newSpan, start));
  state.view = { start, end: start + newSpan };
  scheduleDraw();
}

function resetZoom() {
  if (!state.media) return;
  state.view = { start: 0, end: state.duration };
  scheduleDraw();
}

function mediaWidth() {
  const rect = els.waveform.getBoundingClientRect();
  return Math.max(1, rect.width);
}

function timeToX(t, width) {
  const span = Math.max(0.001, state.view.end - state.view.start);
  return ((t - state.view.start) / span) * width;
}

function xToTime(clientX) {
  const rect = els.waveform.getBoundingClientRect();
  const x = Math.max(0, Math.min(rect.width, clientX - rect.left));
  const span = state.view.end - state.view.start;
  return state.view.start + (x / Math.max(1, rect.width)) * span;
}

function scheduleDraw() {
  if (state.drawScheduled) return;
  state.drawScheduled = true;
  requestAnimationFrame(() => {
    state.drawScheduled = false;
    drawWaveform();
  });
}

function drawWaveform() {
  const canvas = els.waveform;
  const rect = canvas.getBoundingClientRect();
  if (!rect.width) return;
  const W = Math.max(1, Math.floor(rect.width));
  const H = 180;
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  if (canvas.width !== Math.round(W * dpr) || canvas.height !== Math.round(H * dpr)) {
    canvas.width = Math.round(W * dpr);
    canvas.height = Math.round(H * dpr);
  }
  const ctx = canvas.getContext('2d');
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, W, H);

  if (!state.media || !state.duration) {
    ctx.fillStyle = 'rgba(100, 114, 154, 0.65)';
    ctx.font = '12px Inter, Segoe UI, sans-serif';
    ctx.textAlign = 'center';
    ctx.fillText('Waveform will appear after you load a file', W / 2, H / 2);
    return;
  }
  const peaks = state.peaks;
  const duration = state.duration;
  const view = state.view;
  const span = Math.max(0.001, view.end - view.start);

  // background center line
  ctx.strokeStyle = 'rgba(137, 156, 214, 0.12)';
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(0, H / 2);
  ctx.lineTo(W, H / 2);
  ctx.stroke();

  // time ticks
  const tickCount = Math.max(3, Math.min(8, Math.floor(W / 130)));
  ctx.font = '10px ui-monospace, Consolas, monospace';
  ctx.textBaseline = 'bottom';
  for (let i = 0; i <= tickCount; i++) {
    const x = (i / tickCount) * W;
    const t = view.start + (i / tickCount) * span;
    ctx.strokeStyle = 'rgba(137, 156, 214, 0.09)';
    ctx.beginPath();
    ctx.moveTo(x + 0.5, 0);
    ctx.lineTo(x + 0.5, H - 16);
    ctx.stroke();
    ctx.fillStyle = 'rgba(142, 155, 196, 0.62)';
    ctx.textAlign = i === 0 ? 'left' : (i === tickCount ? 'right' : 'center');
    ctx.fillText(fmtTime(t, 0), Math.max(2, Math.min(W - 2, x)), H - 3);
  }

  if (!peaks.length) {
    ctx.fillStyle = 'rgba(100, 114, 154, 0.65)';
    ctx.font = '12px Inter, Segoe UI, sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText('Waveform is unavailable for this file', W / 2, H / 2);
    return;
  }

  const N = peaks.length;
  const center = H / 2;
  const maxBar = H * 0.36;
  const sel = hasValidSelection() ? state.selection : null;
  const cols = Math.max(1, Math.floor(W));
  for (let x = 0; x < cols; x++) {
    const t0 = view.start + (x / cols) * span;
    const t1 = view.start + ((x + 1) / cols) * span;
    let i0 = Math.floor((t0 / duration) * (N - 1));
    let i1 = Math.floor((t1 / duration) * (N - 1));
    i0 = Math.max(0, Math.min(N - 1, i0));
    i1 = Math.max(0, Math.min(N - 1, i1));
    if (i1 < i0) i1 = i0;
    let amp = 0;
    for (let i = i0; i <= i1; i++) if (peaks[i] > amp) amp = peaks[i];
    if (amp < 0.006) continue;
    const h = Math.max(1.2, amp * maxBar);
    const mid = (t0 + t1) / 2;
    ctx.fillStyle = sel && mid >= sel.start && mid <= sel.end ? 'rgba(94, 234, 212, 0.92)' : 'rgba(148, 163, 184, 0.50)';
    ctx.fillRect(x, center - h, 1.15, h * 2);
  }

  // transcript segment markers
  const segments = currentSegments();
  if (segments.length) {
    ctx.fillStyle = 'rgba(251, 191, 36, 0.62)';
    for (const seg of segments) {
      if (seg.start < view.start || seg.start > view.end) continue;
      const x = timeToX(seg.start, W);
      ctx.fillRect(x - 0.75, H - 15, 1.5, 7);
    }
  }

  // selection
  if (sel) {
    const x1 = Math.max(0, Math.min(W, timeToX(sel.start, W)));
    const x2 = Math.max(0, Math.min(W, timeToX(sel.end, W)));
    ctx.fillStyle = 'rgba(129, 140, 248, 0.16)';
    ctx.fillRect(x1, 0, Math.max(0, x2 - x1), H);
    ctx.strokeStyle = 'rgba(129, 140, 248, 0.9)';
    ctx.lineWidth = 1.25;
    ctx.beginPath();
    ctx.moveTo(x1 + 0.5, 0);
    ctx.lineTo(x1 + 0.5, H);
    ctx.moveTo(x2 - 0.5, 0);
    ctx.lineTo(x2 - 0.5, H);
    ctx.stroke();
    ctx.fillStyle = 'rgba(129, 140, 248, 0.95)';
    ctx.fillRect(x1 - 1.5, 0, 3, 13);
    ctx.fillRect(x2 - 1.5, 0, 3, 13);
    ctx.fillRect(x1 - 1.5, H - 13, 3, 13);
    ctx.fillRect(x2 - 1.5, H - 13, 3, 13);
  }

  // playhead
  const current = state.mediaEl ? state.mediaEl.currentTime : 0;
  if (current >= view.start && current <= view.end) {
    const x = timeToX(current, W);
    ctx.strokeStyle = 'rgba(244, 114, 182, 0.96)';
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.moveTo(x, 0);
    ctx.lineTo(x, H);
    ctx.stroke();
    ctx.fillStyle = 'rgba(244, 114, 182, 0.98)';
    ctx.beginPath();
    ctx.moveTo(x - 4.5, 0);
    ctx.lineTo(x + 4.5, 0);
    ctx.lineTo(x, 8);
    ctx.closePath();
    ctx.fill();
  }
}

function showWaveTooltip(event) {
  if (!state.media || !state.duration) return;
  const rect = els.waveform.getBoundingClientRect();
  const x = Math.max(0, Math.min(rect.width, event.clientX - rect.left));
  const t = xToTime(event.clientX);
  els.waveTooltip.textContent = fmtTime(t, 1);
  els.waveTooltip.style.left = `${x}px`;
  els.waveTooltip.classList.remove('hidden');
}

function hideWaveTooltip() {
  els.waveTooltip.classList.add('hidden');
}

function onWavePointerDown(event) {
  if (!state.media || !state.duration) return;
  event.preventDefault();
  try { els.waveform.setPointerCapture(event.pointerId); } catch (_) { /* ignore */ }
  state.drag = { anchor: xToTime(event.clientX), startX: event.clientX, moved: false };
  hideWaveTooltip();
}

function onWavePointerMove(event) {
  if (!state.media || !state.duration) return;
  if (state.drag) {
    if (Math.abs(event.clientX - state.drag.startX) >= 4) {
      state.drag.moved = true;
      const t = xToTime(event.clientX);
      state.selection = {
        start: Math.max(0, Math.min(t, state.drag.anchor)),
        end: Math.min(state.duration, Math.max(t, state.drag.anchor)),
      };
      if (state.selection.end - state.selection.start < 0.05) state.selection = null;
      updateSelectionUI();
      scheduleDraw();
    }
  } else {
    showWaveTooltip(event);
  }
}

function onWavePointerUp(event) {
  if (!state.drag) return;
  const drag = state.drag;
  state.drag = null;
  try { els.waveform.releasePointerCapture(event.pointerId); } catch (_) { /* ignore */ }
  if (!drag.moved) {
    seek(drag.anchor);
  } else {
    updateSelectionUI();
    scheduleDraw();
  }
}

function setSelection(start, end) {
  if (!state.media || !state.duration) return;
  let a = Math.max(0, Math.min(state.duration, Number(start)));
  let b = Math.max(0, Math.min(state.duration, Number(end)));
  if (!isFinite(a) || !isFinite(b)) return;
  if (b < a) [a, b] = [b, a];
  if (b - a < 0.05) {
    state.selection = null;
  } else {
    state.selection = { start: a, end: b };
  }
  updateSelectionUI();
  scheduleDraw();
}

function applySelectionInputs() {
  const rawStart = els.selStartInput.value.trim();
  const rawEnd = els.selEndInput.value.trim();
  if (!rawStart || !rawEnd) return;
  const a = parseTime(rawStart);
  const b = parseTime(rawEnd);
  if (a === null || b === null) {
    toast('Use time like 0:05.2 or 12.5 seconds.', 'warn', 3000);
    updateSelectionUI();
    return;
  }
  setSelection(a, b);
}

function clearSelection() {
  state.selection = null;
  updateSelectionUI();
  scheduleDraw();
}

function updateSelectionUI() {
  const hasMedia = !!state.media;
  const sel = hasValidSelection() ? state.selection : null;
  els.selStartInput.disabled = !hasMedia;
  els.selEndInput.disabled = !hasMedia;
  if (sel) {
    els.selStartInput.value = fmtTime(sel.start, 1);
    els.selEndInput.value = fmtTime(sel.end, 1);
  } else {
    els.selStartInput.value = '';
    els.selEndInput.value = '';
  }
  els.clearSelBtn.disabled = !sel;
  updateActionButtons();
}

function updateActionButtons() {
  const busy = isBusy() || state.detecting;
  const hasMedia = !!state.media;
  const pack = selectedPack();
  const hasPack = !!(pack && pack.downloaded);
  const sel = hasValidSelection();

  els.transcribeBtn.disabled = !hasMedia || !hasPack || busy;
  els.transcribeBtn.textContent = isBusy() ? 'Transcribing…' : 'Transcribe';
  els.detectBtn.disabled = !hasMedia || !hasPack || busy;
  els.detectBtn.textContent = state.detecting ? 'Detecting…' : 'Detect';
  els.packSelect.disabled = busy || !state.models || !downloadedPacks().length;
  els.langSelect.disabled = busy || !hasPack;
  els.backendSelect.disabled = busy || !state.health;
  els.beamSelect.disabled = busy;
  els.threadsSelect.disabled = busy;
  els.playSelBtn.disabled = !sel || !state.mediaEl;
  els.transcribeSelBtn.disabled = !sel || !hasMedia || !hasPack || busy;
  els.transcribeSelBtn.textContent = state.job && state.job.range && isBusy() ? 'Transcribing…' : 'Transcribe selection';
  els.cutAudioBtn.disabled = !sel || busy;
  els.cutVideoBtn.disabled = !sel || !state.media || !state.media.has_video || busy;
  els.cancelJobBtn.classList.toggle('hidden', !isBusy());
  els.zoomIn.disabled = !hasMedia;
  els.zoomOut.disabled = !hasMedia;
  els.zoomReset.disabled = !hasMedia;
  els.playBtn.disabled = !state.mediaEl;
  updateTranscriptActions();
}

/* ---------- Transcript ---------- */

function updateTranscriptActions() {
  const segments = currentSegments();
  const hasSegments = segments.length > 0;
  const busy = isBusy();
  els.selectAllBtn.disabled = !hasSegments;
  els.selectNoneBtn.disabled = !hasSegments;
  els.exportTxt.disabled = !hasSegments;
  els.exportSrt.disabled = !hasSegments;
  els.exportVtt.disabled = !hasSegments;
  els.exportJson.disabled = !hasSegments;
  els.copyTranscript.disabled = !hasSegments;
  els.translateBtn.disabled = !hasSegments || state.selectedSegments.size === 0 || state.translating || busy;
  els.translateBtn.textContent = state.translating ? 'Translating…' : 'Translate selected';
}

function updateTranscriptHeader() {
  const job = state.job;
  const status = els.transcriptStatus;
  status.className = 'status-text';
  if (!state.media) {
    status.textContent = 'No file selected';
    return;
  }
  if (!job) {
    status.textContent = 'No transcript yet';
    return;
  }
  if (job.status === 'queued' || job.status === 'running') {
    status.textContent = job.indeterminate
      ? 'Transcribing on GPU…'
      : `Transcribing… ${Math.round((job.progress || 0) * 100)}%`;
    status.classList.add('busy');
    return;
  }
  if (job.status === 'error') {
    status.textContent = 'Transcription failed';
    status.classList.add('error');
    return;
  }
  if (job.status === 'cancelled') {
    status.textContent = 'Cancelled';
    return;
  }
  if (job.status === 'done') {
    const segs = currentSegments();
    const language = job.language ? langName(job.language) : 'Unknown language';
    const speed = job.speed ? ` · ${Number(job.speed).toFixed(1)}× realtime` : '';
    const range = job.range ? ` · selection ${fmtTime(job.range.start, 1)} to ${fmtTime(job.range.end, 1)}` : '';
    const backend = job.backend ? ` · ${String(job.backend).toUpperCase().includes('CUDA') ? 'GPU' : 'CPU'}` : '';
    const warning = job.warning ? ` · ${job.warning}` : '';
    status.textContent = `${language}${backend} · ${segs.length} segment${segs.length === 1 ? '' : 's'}${speed}${range}${warning}`;
    status.classList.add('ok');
  }
}

function buildSegmentElement(seg) {
  const row = document.createElement('div');
  row.className = 'segment' + (state.selectedSegments.has(seg.id) ? ' selected' : '');
  row.dataset.id = String(seg.id);

  const checkWrap = document.createElement('label');
  checkWrap.className = 'seg-check';
  const checkbox = document.createElement('input');
  checkbox.type = 'checkbox';
  checkbox.checked = state.selectedSegments.has(seg.id);
  checkbox.setAttribute('aria-label', `Select segment ${seg.id + 1}`);
  checkbox.addEventListener('change', () => {
    if (checkbox.checked) state.selectedSegments.add(seg.id);
    else state.selectedSegments.delete(seg.id);
    row.classList.toggle('selected', checkbox.checked);
    updateTranscriptActions();
  });
  checkWrap.appendChild(checkbox);

  const main = document.createElement('div');
  main.className = 'seg-main';
  const timeBtn = document.createElement('button');
  timeBtn.type = 'button';
  timeBtn.className = 'seg-time';
  timeBtn.textContent = `${fmtTime(seg.start, 1)} → ${fmtTime(seg.end, 1)}`;
  timeBtn.title = 'Jump to this segment';
  timeBtn.addEventListener('click', () => seek(seg.start));
  const textDiv = document.createElement('div');
  textDiv.className = 'seg-text';

  const words = Array.isArray(seg.words) ? seg.words : [];
  if (words.length) {
    for (let i = 0; i < words.length; i++) {
      const word = words[i];
      if (i > 0 && !word.join) {
        const prevText = String(words[i - 1].text || '');
        const currentText = String(word.text || '');
        if (prevText && !prevText.endsWith('\n') && currentText && !currentText.startsWith('\n')) {
          textDiv.appendChild(document.createTextNode(' '));
        }
      }
      const span = document.createElement('span');
      span.className = 'word';
      span.dataset.start = String(word.start);
      span.dataset.end = String(word.end);
      const parts = String(word.text || '').split('\n');
      parts.forEach((part, index) => {
        if (index > 0) span.appendChild(document.createElement('br'));
        if (part) span.appendChild(document.createTextNode(part));
      });
      textDiv.appendChild(span);
      state.wordEls.push({ start: Number(word.start), end: Number(word.end), el: span });
    }
  } else {
    textDiv.textContent = seg.text;
  }

  main.append(timeBtn, textDiv);
  row.append(checkWrap, main);
  return row;
}

function renderTranscript() {
  const body = els.transcriptBody;
  const job = state.job;
  const segments = currentSegments();
  const signature = `${state.media ? state.media.id : 'none'}:${job ? job.id : 'none'}:${job ? job.status : 'none'}:${segments.length}:${!segments.length && job ? (job.partial_text || '').slice(-90) : ''}`;
  updateTranscriptHeader();
  updateTranscriptActions();
  if (signature === state.lastRenderKey) return;
  state.lastRenderKey = signature;
  body.innerHTML = '';
  state.wordEls = [];
  state.activeWordEl = null;

  if (!state.media) {
    body.innerHTML = '<div class="transcript-empty"><strong>No file selected</strong><p>Upload an audio or video file, then press Transcribe.</p></div>';
    return;
  }
  if (!job) {
    body.innerHTML = '<div class="transcript-empty"><strong>No transcript yet</strong><p>Leave Auto-detect selected or choose a language, then press <b>Transcribe</b>. Word timestamps appear here.</p></div>';
    return;
  }
  if (!segments.length) {
    if (job.status === 'queued' || job.status === 'running') {
      const live = document.createElement('div');
      live.className = 'live-card';
      const strong = document.createElement('strong');
      strong.textContent = 'Listening… ';
      live.appendChild(strong);
      live.appendChild(document.createTextNode(job.partial_text || 'TinyASR is working through the audio.'));
      body.appendChild(live);
      return;
    }
    if (job.status === 'error') {
      const err = document.createElement('div');
      err.className = 'error-card';
      err.textContent = job.error || 'Transcription failed.';
      body.appendChild(err);
      return;
    }
    if (job.status === 'cancelled') {
      body.innerHTML = '<div class="transcript-empty"><strong>Cancelled</strong><p>Start a new transcription when you are ready.</p></div>';
      return;
    }
    body.innerHTML = '<div class="transcript-empty"><strong>No speech found</strong><p>Try a different range or language.</p></div>';
    return;
  }

  const frag = document.createDocumentFragment();
  for (const seg of segments) frag.appendChild(buildSegmentElement(seg));
  body.appendChild(frag);
  updateActiveWord(state.mediaEl ? state.mediaEl.currentTime : 0);
}

function updateActiveWord(t) {
  let found = null;
  for (const item of state.wordEls) {
    if (t >= item.start - 0.02 && t <= item.end + 0.02) {
      found = item.el;
      break;
    }
  }
  if (state.activeWordEl === found) return;
  if (state.activeWordEl) state.activeWordEl.classList.remove('active');
  state.activeWordEl = found;
  if (found) found.classList.add('active');
}

/* ---------- Job progress ---------- */

function setProgressVisible(visible) {
  els.progressCard.classList.toggle('hidden', !visible);
  if (!visible) {
    els.progressCard.classList.remove('error');
    els.cancelJobBtn.classList.add('hidden');
    els.progressBar.classList.remove('indeterminate');
  }
}

function renderProgress(job) {
  if (!job) {
    setProgressVisible(false);
    return;
  }
  if (job.status === 'queued' || job.status === 'running') {
    setProgressVisible(true);
    els.progressCard.classList.remove('error');
    const indeterminate = !!job.indeterminate;
    const pct = Math.max(0, Math.min(99, Math.round((job.progress || 0) * 100)));
    els.progressLabel.textContent = job.message || 'Working…';
    els.progressBar.classList.toggle('indeterminate', indeterminate);
    if (indeterminate) {
      els.progressPct.textContent = '';
      els.progressBar.style.width = '';
    } else {
      els.progressPct.textContent = `${pct}%`;
      els.progressBar.style.width = `${pct}%`;
    }
    let detail = '';
    if (job.range) detail += `Selection ${fmtTime(job.range.start, 1)} to ${fmtTime(job.range.end, 1)}`;
    if (job.detected && job.detected.language) {
      if (detail) detail += ' · ';
      detail += `Detected ${langName(job.detected.language)} (${Math.round((job.detected.probability || 0) * 100)}%)`;
    }
    if (job.warning) detail += (detail ? ' · ' : '') + job.warning;
    els.progressDetail.textContent = detail;
  } else if (job.status === 'done') {
    setProgressVisible(true);
    els.progressCard.classList.remove('error');
    els.progressBar.classList.remove('indeterminate');
    els.progressLabel.textContent = 'Transcription complete';
    els.progressPct.textContent = '100%';
    els.progressBar.style.width = '100%';
    const mode = job.backend ? (String(job.backend).toUpperCase().includes('CUDA') ? 'GPU' : 'CPU') : '';
    els.progressDetail.textContent = job.speed ? `${mode ? mode + ' · ' : ''}${Number(job.speed).toFixed(1)}× realtime · ${job.elapsed ? Number(job.elapsed).toFixed(2) + 's' : ''}` : '';
    els.cancelJobBtn.classList.add('hidden');
  } else if (job.status === 'error') {
    setProgressVisible(true);
    els.progressCard.classList.add('error');
    els.progressBar.classList.remove('indeterminate');
    els.progressLabel.textContent = 'Transcription failed';
    els.progressPct.textContent = '';
    els.progressBar.style.width = '0%';
    els.progressDetail.textContent = job.error || job.message || 'Unknown error';
    els.cancelJobBtn.classList.add('hidden');
  } else {
    setProgressVisible(false);
  }
}

function handleJob(job) {
  if (!job) return;
  const previousId = state.job ? state.job.id : null;
  state.job = job;
  const segments = currentSegments();
  if (state.autoSelect) {
    for (const seg of segments) state.selectedSegments.add(seg.id);
  }
  if (job.status === 'done' && state.autoSelect) state.autoSelect = false;
  if (job.status === 'done' && job.language) {
    const resolved = resolveKnownLanguage(job.language) || job.language;
    if (Array.from(els.langSelect.options).some((o) => o.value === resolved)) {
      els.langSelect.value = resolved;
      state.language = resolved;
    }
    syncPackForLanguage(resolved);
  }
  renderProgress(job);
  renderTranscript();
  updateSelectionUI();

  if (['done', 'error', 'cancelled'].includes(job.status)) {
    stopPolling();
    if (job.status === 'done') {
      if (previousId !== job.id || job.progress === 1) {
        const speed = job.speed ? ` in ${Number(job.elapsed || 0).toFixed(2)}s (${Number(job.speed).toFixed(1)}× realtime)` : '';
        toast(`Transcription complete${speed}`, 'ok', 3200);
      }
      window.clearTimeout(state.progressHideTimer);
      state.progressHideTimer = window.setTimeout(() => {
        if (state.job && state.job.id === job.id) setProgressVisible(false);
      }, 2200);
    } else if (job.status === 'error') {
      toast(job.error || 'Transcription failed', 'error', 6000);
    }
    updateActionButtons();
  }
}

function stopPolling() {
  if (state.pollTimer) {
    clearInterval(state.pollTimer);
    state.pollTimer = null;
  }
}

function pollJob(jobId) {
  stopPolling();
  const tick = async () => {
    if (!state.job || state.job.id !== jobId) {
      stopPolling();
      return;
    }
    try {
      const job = await api(`/api/jobs/${jobId}`);
      if (!state.job || state.job.id !== jobId) return;
      handleJob(job);
    } catch (exc) {
      stopPolling();
      setIsIdleAfterError(exc.message);
    }
  };
  tick();
  state.pollTimer = setInterval(tick, 320);
}

function setIsIdleAfterError(message) {
  if (state.job) {
    state.job.status = 'error';
    state.job.error = message;
    renderProgress(state.job);
  }
  updateActionButtons();
  toast(message, 'error', 5000);
}

async function startTranscribe(range) {
  if (!state.media) {
    toast('Upload a file first.', 'warn');
    return;
  }
  const pack = selectedPack();
  if (!pack || !pack.downloaded) {
    toast('Download and select a TinyASR language pack first.', 'warn');
    openModelModal();
    return;
  }
  if (isBusy()) return;
  const payload = {
    media_id: state.media.id,
    pack: pack.id,
    language: state.language,
    backend: state.backend,
    beam: Number(els.beamSelect.value) || 4,
    threads: Number(els.threadsSelect.value) || 0,
    hotwords: els.hotwordsInput.value.trim(),
    context_title: els.contextTitle.value.trim(),
    context_description: els.contextDesc.value.trim(),
    context_caption: els.contextCaption.value.trim(),
    context_score: Number(els.contextScore.value) || 1.5,
  };
  if (range) {
    payload.start = range.start;
    payload.end = range.end;
  }
  window.clearTimeout(state.progressHideTimer);
  stopPolling();
  state.selectedSegments.clear();
  state.autoSelect = true;
  state.translation = null;
  renderTranslation();
  state.lastRenderKey = '';
  state.job = {
    id: 'pending',
    status: 'queued',
    progress: 0,
    message: state.backend === 'gpu' ? 'Starting GPU transcription…' : 'Starting CPU transcription…',
    backend: state.backend,
    indeterminate: state.backend === 'gpu',
    segments: [],
    range: range ? { start: range.start, end: range.end } : null,
  };
  renderProgress(state.job);
  renderTranscript();
  updateSelectionUI();
  updateActionButtons();
  try {
    const response = await postJson('/api/transcribe', payload);
    state.job = { ...state.job, id: response.job_id };
    pollJob(response.job_id);
  } catch (exc) {
    state.job = null;
    state.autoSelect = false;
    setProgressVisible(false);
    updateActionButtons();
    renderTranscript();
    toast(exc.message, 'error', 5500);
  }
}

function startTranscribeSelection() {
  if (!hasValidSelection()) {
    toast('Drag on the waveform or type start/end times first.', 'warn');
    return;
  }
  startTranscribe({ ...state.selection });
}

async function cancelJob() {
  if (!state.job || !state.job.id || state.job.id === 'pending') return;
  els.cancelJobBtn.disabled = true;
  try {
    await postJson(`/api/jobs/${state.job.id}/cancel`, {});
    toast('Cancelling…', 'info', 1800);
  } catch (exc) {
    toast(exc.message, 'error');
  } finally {
    els.cancelJobBtn.disabled = false;
  }
}

async function detectLanguage() {
  if (!state.media || state.detecting) return;
  const packs = downloadedPacks().map((p) => p.id);
  if (!packs.length) {
    toast('Download a model pack first.', 'warn');
    return;
  }
  state.detecting = true;
  updateActionButtons();
  try {
    const result = await postJson('/api/detect', {
      media_id: state.media.id,
      packs,
      threads: Number(els.threadsSelect.value) || 0,
    });
    const resolved = result.language ? resolveKnownLanguage(result.language) : null;
    if (resolved) {
      if (Array.from(els.langSelect.options).some((o) => o.value === resolved)) {
        els.langSelect.value = resolved;
        state.language = resolved;
      }
      syncPackForLanguage(resolved);
      toast(`Detected ${langName(resolved)} (${Math.round((result.probability || 0) * 100)}%)`, 'ok', 3200);
    } else {
      toast('No speech detected in the first 30 seconds.', 'warn');
    }
  } catch (exc) {
    toast(exc.message, 'error', 5000);
  } finally {
    state.detecting = false;
    updateEngineStatus();
    updateActionButtons();
  }
}

/* ---------- Selection, clips, translation, export ---------- */

async function cutSelection(mode) {
  if (!state.media || !hasValidSelection()) {
    toast('Select a range on the waveform first.', 'warn');
    return;
  }
  updateActionButtons();
  try {
    const result = await postJson('/api/cut', {
      media_id: state.media.id,
      start: state.selection.start,
      end: state.selection.end,
      mode,
    });
    state.clips.push(result);
    renderClips();
    toast(`${mode === 'video' ? 'Video' : 'Audio'} clip ready (${result.size_human})`, 'ok', 3200);
  } catch (exc) {
    toast(exc.message, 'error', 5000);
  } finally {
    updateActionButtons();
  }
}

function renderClips() {
  const container = els.clips;
  if (!state.clips.length) {
    container.classList.add('hidden');
    container.innerHTML = '';
    return;
  }
  container.classList.remove('hidden');
  container.innerHTML = '<div class="clips-title">Clips</div><div class="clip-list"></div>';
  const list = container.querySelector('.clip-list');
  for (const clip of state.clips) {
    const card = document.createElement('div');
    card.className = 'clip-card';
    const info = document.createElement('div');
    info.className = 'clip-info';
    const name = document.createElement('div');
    name.className = 'clip-name';
    name.textContent = clip.filename;
    const meta = document.createElement('div');
    meta.className = 'clip-meta';
    meta.textContent = `${clip.mode === 'video' ? 'Video' : 'Audio'} · ${fmtTime(clip.start, 1)} to ${fmtTime(clip.end, 1)} · ${clip.size_human || fmtBytes(clip.size_bytes)}`;
    info.append(name, meta);
    const player = document.createElement(clip.mode === 'video' ? 'video' : 'audio');
    player.controls = true;
    player.preload = 'metadata';
    player.src = clip.url;
    const download = document.createElement('a');
    download.className = 'btn btn-secondary btn-small';
    download.href = `${clip.url}?download=1`;
    download.textContent = 'Download';
    card.append(info, player, download);
    list.appendChild(card);
  }
}

async function translateSelected() {
  const selected = selectedSegments();
  if (!selected.length) {
    toast('Select at least one transcript segment first.', 'warn');
    return;
  }
  const target = els.targetLang.value || state.target || 'it';
  const text = segmentText(selected);
  state.translating = true;
  updateTranscriptActions();
  try {
    const result = await postJson('/api/translate', {
      text,
      source: state.job && state.job.language ? state.job.language : 'auto',
      target,
    });
    state.translation = result;
    renderTranslation();
    toast(`Translated ${selected.length} segment${selected.length === 1 ? '' : 's'} to ${langName(target)}`, 'ok', 2600);
  } catch (exc) {
    toast(exc.message, 'error', 6000);
  } finally {
    state.translating = false;
    updateTranscriptActions();
  }
}

function renderTranslation() {
  const box = els.translationResult;
  if (!state.translation) {
    box.classList.add('hidden');
    box.innerHTML = '';
    return;
  }
  box.classList.remove('hidden');
  box.innerHTML = '';
  const meta = document.createElement('div');
  meta.className = 'translation-meta';
  const left = document.createElement('span');
  left.innerHTML = `<strong>${escapeHtml(langName(state.translation.source))}</strong> → <strong>${escapeHtml(langName(state.translation.target))}</strong> · Google Translate (online)`;
  const copy = document.createElement('button');
  copy.type = 'button';
  copy.className = 'btn btn-ghost btn-small';
  copy.textContent = 'Copy';
  copy.addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(state.translation.text || ''); toast('Translation copied', 'ok', 1800); }
    catch (_) { toast('Clipboard unavailable', 'warn'); }
  });
  meta.append(left, copy);
  const text = document.createElement('div');
  text.className = 'translation-text';
  text.textContent = state.translation.text || '';
  box.append(meta, text);
}

function selectedIdsParam() {
  const segments = currentSegments();
  if (!segments.length) return '';
  if (state.selectedSegments.size === 0 || state.selectedSegments.size === segments.length) return '';
  return Array.from(state.selectedSegments).sort((a, b) => a - b).join(',');
}

function exportTranscript(format) {
  if (!state.job || !currentSegments().length) {
    toast('No transcript to export yet.', 'warn');
    return;
  }
  const ids = selectedIdsParam();
  const target = ids ? `&segments=${encodeURIComponent(ids)}` : '';
  const link = document.createElement('a');
  link.href = `/api/jobs/${state.job.id}/export?format=${format}${target}`;
  link.download = '';
  document.body.appendChild(link);
  link.click();
  link.remove();
}

async function copyTranscript() {
  const segments = currentSegments();
  if (!segments.length) return;
  const chosen = state.selectedSegments.size ? selectedSegments() : segments;
  try {
    await navigator.clipboard.writeText(segmentText(chosen));
    toast('Transcript copied', 'ok', 1800);
  } catch (_) {
    toast('Clipboard unavailable', 'warn');
  }
}

function selectAllSegments() {
  for (const seg of currentSegments()) state.selectedSegments.add(seg.id);
  state.autoSelect = false;
  state.lastRenderKey = '';
  renderTranscript();
  updateTranscriptActions();
}

function selectNoSegments() {
  state.selectedSegments.clear();
  state.autoSelect = false;
  state.lastRenderKey = '';
  renderTranscript();
  updateTranscriptActions();
}

/* ---------- Initialization / events ---------- */

function bindEvents() {
  els.dropzone.addEventListener('click', () => els.fileInput.click());
  els.dropzone.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); els.fileInput.click(); }
  });
  els.fileInput.addEventListener('change', () => {
    const file = els.fileInput.files && els.fileInput.files[0];
    els.fileInput.value = '';
    if (file) uploadFile(file);
  });
  for (const type of ['dragenter', 'dragover']) {
    els.dropzone.addEventListener(type, (event) => {
      event.preventDefault();
      els.dropzone.classList.add('dragover');
    });
  }
  for (const type of ['dragleave', 'drop']) {
    els.dropzone.addEventListener(type, (event) => {
      event.preventDefault();
      els.dropzone.classList.remove('dragover');
    });
  }
  els.dropzone.addEventListener('drop', (event) => {
    const files = event.dataTransfer && event.dataTransfer.files;
    if (files && files.length) uploadFile(files[0]);
  });

  els.openModels.addEventListener('click', openModelModal);
  $$('[data-close-model]').forEach((el) => el.addEventListener('click', closeModelModal));
  window.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && state.modelModalOpen) closeModelModal();
  });
  els.packSearch.addEventListener('input', renderPackList);
  els.downloadAllPacks.addEventListener('click', downloadAllPacks);
  els.packList.addEventListener('click', (event) => {
    const button = event.target.closest('button[data-action]');
    if (!button) return;
    const packId = button.dataset.pack;
    if (button.dataset.action === 'download') downloadPack(packId);
    else if (button.dataset.action === 'use') {
      setPack(packId);
      closeModelModal();
    }
  });

  els.packSelect.addEventListener('change', () => setPack(els.packSelect.value));
  els.langSelect.addEventListener('change', () => {
    state.language = els.langSelect.value;
    if (state.language !== 'auto') syncPackForLanguage(state.language);
    updateActionButtons();
  });
  els.backendSelect.addEventListener('change', () => {
    state.backend = els.backendSelect.value;
    localStorage.setItem('tinyasr.backend.v2', state.backend);
    if (state.language !== 'auto') syncPackForLanguage(state.language);
    updateEngineStatus();
    updateActionButtons();
  });
  els.beamSelect.addEventListener('change', updateActionButtons);
  els.threadsSelect.addEventListener('change', updateActionButtons);
  els.detectBtn.addEventListener('click', detectLanguage);
  els.transcribeBtn.addEventListener('click', () => startTranscribe(null));
  els.transcribeSelBtn.addEventListener('click', startTranscribeSelection);
  els.cancelJobBtn.addEventListener('click', cancelJob);

  els.playBtn.addEventListener('click', togglePlay);
  els.playSelBtn.addEventListener('click', playSelection);
  els.zoomIn.addEventListener('click', () => zoomWave(2));
  els.zoomOut.addEventListener('click', () => zoomWave(0.5));
  els.zoomReset.addEventListener('click', resetZoom);
  els.clearSelBtn.addEventListener('click', clearSelection);
  els.selStartInput.addEventListener('change', applySelectionInputs);
  els.selEndInput.addEventListener('change', applySelectionInputs);
  els.selStartInput.addEventListener('keydown', (event) => { if (event.key === 'Enter') applySelectionInputs(); });
  els.selEndInput.addEventListener('keydown', (event) => { if (event.key === 'Enter') applySelectionInputs(); });
  els.cutAudioBtn.addEventListener('click', () => cutSelection('audio'));
  els.cutVideoBtn.addEventListener('click', () => cutSelection('video'));

  els.selectAllBtn.addEventListener('click', selectAllSegments);
  els.selectNoneBtn.addEventListener('click', selectNoSegments);
  els.translateBtn.addEventListener('click', translateSelected);
  els.targetLang.addEventListener('change', () => {
    state.target = els.targetLang.value;
    localStorage.setItem('tinyasr.target', state.target);
  });
  els.exportTxt.addEventListener('click', () => exportTranscript('txt'));
  els.exportSrt.addEventListener('click', () => exportTranscript('srt'));
  els.exportVtt.addEventListener('click', () => exportTranscript('vtt'));
  els.exportJson.addEventListener('click', () => exportTranscript('json'));
  els.copyTranscript.addEventListener('click', copyTranscript);

  const canvas = els.waveform;
  canvas.addEventListener('pointerdown', onWavePointerDown);
  canvas.addEventListener('pointermove', onWavePointerMove);
  canvas.addEventListener('pointerup', onWavePointerUp);
  canvas.addEventListener('pointercancel', () => { state.drag = null; hideWaveTooltip(); });
  canvas.addEventListener('pointerleave', hideWaveTooltip);

  if (window.ResizeObserver) {
    new ResizeObserver(() => scheduleDraw()).observe(canvas.parentElement);
  } else {
    window.addEventListener('resize', scheduleDraw);
  }
}

function renderTargetSelect() {
  const select = els.targetLang;
  select.innerHTML = '';
  const languages = (state.health && state.health.translation_languages) || [
    ['it', 'Italian'], ['en', 'English'], ['ru', 'Russian'], ['es', 'Spanish'], ['fr', 'French'], ['de', 'German'],
  ];
  for (const [code, label] of languages) {
    const opt = document.createElement('option');
    opt.value = code;
    opt.textContent = label;
    select.appendChild(opt);
  }
  const saved = localStorage.getItem('tinyasr.target');
  const values = languages.map(([code]) => code);
  state.target = values.includes(saved) ? saved : (values.includes('it') ? 'it' : values[0]);
  select.value = state.target;
}

async function init() {
  cacheEls();
  bindEvents();
  try {
    const [health, models, media] = await Promise.all([
      api('/api/health'),
      api('/api/models'),
      api('/api/media'),
    ]);
    state.health = health;
    state.models = models;
    state.mediaList = media;
    renderBackendSelect();
    renderTargetSelect();
    renderPackSelect();
    renderLanguageSelect();
    renderMediaList();
    renderModelModal();
    updateEngineStatus();
    if (media.length) {
      await loadMedia(media[0]);
    } else {
      renderTranscript();
      updateSelectionUI();
      updateActionButtons();
      scheduleDraw();
    }
    if (!models.ready || !downloadedPacks().length) {
      openModelModal();
      toast('Download a TinyASR language pack to start transcribing.', 'warn', 5000);
    }
  } catch (exc) {
    els.engineStatus.textContent = 'Server unavailable';
    els.engineStatus.className = 'status-pill status-warn';
    toast(`Could not reach the local server: ${exc.message}`, 'error', 8000);
  }
}

document.addEventListener('DOMContentLoaded', init);
