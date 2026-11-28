/**
 * Plan Your House Studio Controller
 * Connects NLP -> 2D CAD Architectural Generation -> PNG Download -> Interactive 3D Three.js View.
 */
import { House3DEngine } from './house3d.js';
import {
  computeOtsuThreshold,
  preprocessImage,
  extractWallsFromPreprocessed,
  buildPlanModel,
} from './plan2d.js';

const $ = (id) => document.getElementById(id);

const els = {
  pillNlp: $('pillNlp'),
  pillNlpTxt: $('pillNlpTxt'),
  pill2d: $('pill2d'),
  pill3d: $('pill3d'),

  promptInput: $('promptInput'),
  aiProviderSelect: $('aiProviderSelect'),
  aiModelWrap: $('aiModelWrap'),
  aiModelSelect: $('aiModelSelect'),
  aiModelSuggestions: $('aiModelSuggestions'),
  aiApiKeyWrap: $('aiApiKeyWrap'),
  aiApiKeyInput: $('aiApiKeyInput'),
  aiOllamaWrap: $('aiOllamaWrap'),
  ollamaUrlInput: $('ollamaUrlInput'),
  btnRefreshOllama: $('btnRefreshOllama'),
  aiProviderHint: $('aiProviderHint'),
  houseTypeSelect: $('houseTypeSelect'),
  entranceSelect: $('entranceSelect'),
  plotWidthInput: $('plotWidthInput'),
  plotLengthInput: $('plotLengthInput'),
  unitsSelect: $('unitsSelect'),
  showFurnitureChk: $('showFurnitureChk'),
  style2dSelect: $('style2dSelect'),
  wallColorSelect: $('wallColorSelect'),
  floorMatSelect: $('floorMatSelect'),
  interiorStyleSelect: $('interiorStyleSelect'),

  statusBox: $('statusBox'),
  statusMsg: $('statusMsg'),
  statusSuggestions: $('statusSuggestions'),
  progressWrap: $('progressWrap'),
  progressFill: $('progressFill'),

  btnGenerate2d: $('btnGenerate2d'),
  btnRegenerate: $('btnRegenerate'),
  btnClear: $('btnClear'),

  tabBtn2d: $('tabBtn2d'),
  tabBtn3d: $('tabBtn3d'),
  panel2d: $('panel2d'),
  panel3d: $('panel3d'),
  genBadge: $('genBadge'),

  emptyState2d: $('emptyState2d'),
  active2dWrap: $('active2dWrap'),
  viewport2d: $('viewport2d'),
  floorplanImg: $('floorplanImg'),
  zoomLabel: $('zoomLabel'),
  btnZoomIn: $('btnZoomIn'),
  btnZoomOut: $('btnZoomOut'),
  btnZoomFit: $('btnZoomFit'),
  btnZoomReset: $('btnZoomReset'),
  btnFullscreen2d: $('btnFullscreen2d'),
  btnDownloadPng: $('btnDownloadPng'),
  btnGenerate3d: $('btnGenerate3d'),

  summaryCard: $('summaryCard'),
  metricsRow: $('metricsRow'),
  roomPills: $('roomPills'),
  metaNotes: $('metaNotes'),

  emptyState3d: $('emptyState3d'),
  stage3d: $('stage3d'),
  canvas3d: $('canvas3d'),
  btnOrbit3d: $('btnOrbit3d'),
  btnWalk3d: $('btnWalk3d'),
  btnCamIso: $('btnCamIso'),
  btnCamTop: $('btnCamTop'),
  btnZoomIn3d: $('btnZoomIn3d'),
  btnZoomOut3d: $('btnZoomOut3d'),
  btnCeiling3d: $('btnCeiling3d'),
  btnFloor3d: $('btnFloor3d'),
  btnFullscreen3d: $('btnFullscreen3d'),
  btnExportGlb: $('btnExportGlb'),
  btnExportJson3d: $('btnExportJson3d'),
  walkHudTop: $('walkHudTop'),
  walkHudExtra: $('walkHudExtra'),

  // Import 2D modal
  btnOpenImport: $('btnOpenImport'),
  importModal: $('importModal'),
  btnCloseImport: $('btnCloseImport'),
  importFileInput: $('importFileInput'),
  importWidthM: $('importWidthM'),
  importWallH: $('importWallH'),
  importPreviewCanvas: $('importPreviewCanvas'),
  btnTraceBuild3d: $('btnTraceBuild3d'),
};

const state = {
  apiBase: '',
  backendOnline: false,
  providers: {},
  generationId: null,
  lastDesignSig: null,
  nextVariantIndex: 0,
  has3d: false,
  layoutData: null,
  model3d: null,
  zoom2d: { mode: 'fit', scale: 1, panX: 0, panY: 0, dragging: false, startX: 0, startY: 0 },
  activeReqToken: 0,
  abortCtrl: null,
  busy: false,
  engine3d: null,
  importedImg: null,
};

function resolveApiUrl(path) {
  return `${state.apiBase}${path}`;
}

async function detectBackend() {
  const isStaticDevPort = window.location.port === '8765' || window.location.protocol === 'file:';
  const candidates = isStaticDevPort
    ? ['http://127.0.0.1:5000', 'http://localhost:5000']
    : ['', 'http://127.0.0.1:5000'];

  for (const base of candidates) {
    try {
      const resp = await fetch(`${base}/api/health`, { cache: 'no-store' });
      const ct = resp.headers.get('content-type') || '';
      if (resp.ok && ct.includes('application/json')) {
        const data = await resp.json();
        state.apiBase = base;
        state.backendOnline = true;
        updateHealthPills(data);
        return;
      }
    } catch (_) { /* try next */ }
  }
  state.backendOnline = false;
  els.pillNlp.className = 'health-pill err';
  els.pillNlpTxt.textContent = 'Backend Offline';
  els.pill2d.className = 'health-pill err';
  els.pill3d.className = 'health-pill err';
  if (!state.generationId && !els.statusBox.classList.contains('error')) {
    setStatus(
      'warn',
      'Backend API server on port 5000 is not running. Run start_all.bat in the project folder and open http://127.0.0.1:5000/.'
    );
  }
}

function updateHealthPills(data) {
  const nlp = data.nlp || {};
  state.providers = nlp.providers || {};
  const nlpReady = Boolean(nlp.available || nlp.status === 'ready' || nlp.status === 'configured');
  els.pillNlp.className = nlpReady ? 'health-pill ok' : 'health-pill warn';
  const activeProv = nlp.provider || 'local_nlp_parser';
  const labelMap = {
    local_nlp_parser: 'NLP: Local Rule Engine',
    gemini: 'NLP: Gemini Ready',
    openai: 'NLP: OpenAI Ready',
    ollama: 'NLP: Ollama Ready',
  };
  els.pillNlpTxt.textContent = labelMap[activeProv] || `NLP: ${activeProv}`;
  els.pill2d.className = data.renderer_2d?.ready ? 'health-pill ok' : 'health-pill err';
  els.pill3d.className = data.converter_3d?.ready ? 'health-pill ok' : 'health-pill err';
  updateAiProviderUi(false);
}

function updateAiProviderUi(resetModel = true) {
  const prov = els.aiProviderSelect.value;
  const info = state.providers[prov] || {};
  const defaults = {
    openai: { list: ['gpt-4o-mini', 'gpt-4o', 'gpt-4.1-mini', 'gpt-4.1'], def: info.model || 'gpt-4o-mini' },
    gemini: { list: ['gemini-2.5-flash', 'gemini-2.5-pro', 'gemini-2.0-flash'], def: info.model || 'gemini-2.5-flash' },
    ollama: { list: info.models?.length ? info.models : ['llama3.2', 'llama3.1', 'qwen2.5:7b', 'mistral'], def: info.model || 'llama3.2' },
  };

  els.aiModelWrap.style.display = (prov === 'openai' || prov === 'gemini' || prov === 'ollama') ? 'block' : 'none';
  els.aiApiKeyWrap.style.display = (prov === 'openai' || prov === 'gemini') ? 'block' : 'none';
  els.aiOllamaWrap.style.display = (prov === 'ollama') ? 'block' : 'none';

  if (defaults[prov]) {
    els.aiModelSuggestions.innerHTML = defaults[prov].list.map((m) => `<option value="${escapeHtml(m)}"></option>`).join('');
    if (resetModel || !els.aiModelSelect.value) {
      els.aiModelSelect.value = defaults[prov].def;
    }
  }

  if (prov === 'local') {
    els.aiProviderHint.textContent = 'Built-in deterministic NLP engine active — works offline with zero API keys.';
  } else if (prov === 'auto') {
    els.aiProviderHint.textContent = 'Auto selects Gemini/ChatGPT/Ollama when available in .env, else Local Rule Engine.';
  } else if (prov === 'openai') {
    els.aiProviderHint.textContent = info.env_configured
      ? 'OpenAI key detected in .env. Optionally paste a custom key or switch GPT model above.'
      : 'Paste your OpenAI API key above (or set OPENAI_API_KEY in .env). Falls back to Local Engine if left empty.';
  } else if (prov === 'gemini') {
    els.aiProviderHint.textContent = info.env_configured
      ? 'Gemini key detected in .env. Optionally paste a custom key or switch Gemini model above.'
      : 'Paste your Gemini API key above (or set GEMINI_API_KEY in .env). Falls back to Local Engine if left empty.';
  } else if (prov === 'ollama') {
    const installed = info.models?.length ? `Detected models: ${info.models.join(', ')}` : 'Ollama server offline or no models detected — verify http://localhost:11434 or click Detect.';
    els.aiProviderHint.textContent = installed;
  }
}

function setStatus(kind, msg, suggestions = [], progressPct = null) {
  if (!kind) {
    els.statusBox.className = 'alert-box';
    els.statusMsg.textContent = '';
    els.statusSuggestions.style.display = 'none';
    els.progressWrap.style.display = 'none';
    return;
  }
  els.statusBox.className = `alert-box show ${kind}`;
  els.statusMsg.textContent = msg;
  if (suggestions && suggestions.length) {
    els.statusSuggestions.innerHTML = suggestions.map((s) => `<li>${escapeHtml(s)}</li>`).join('');
    els.statusSuggestions.style.display = 'block';
  } else {
    els.statusSuggestions.style.display = 'none';
  }
  if (progressPct !== null) {
    els.progressWrap.style.display = 'block';
    els.progressFill.style.width = `${Math.max(0, Math.min(100, progressPct))}%`;
  } else {
    els.progressWrap.style.display = 'none';
  }
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
}

function switchTab(tab) {
  const is2d = tab === '2d';
  els.tabBtn2d.classList.toggle('active', is2d);
  els.tabBtn3d.classList.toggle('active', !is2d);
  els.panel2d.classList.toggle('active', is2d);
  els.panel3d.classList.toggle('active', !is2d);
  if (is2d && state.generationId) {
    requestAnimationFrame(() => apply2dTransform());
  } else if (!is2d && state.engine3d) {
    requestAnimationFrame(() => state.engine3d.resize());
  }
}

function initEngine3d() {
  if (state.engine3d) return state.engine3d;
  state.engine3d = new House3DEngine(els.canvas3d, {
    toast: $('toast'),
    toastName: $('toastName'),
    chip: $('chip'),
    count: $('count'),
    dots: $('dots'),
    mapCanvas: $('mapCanvas'),
    stick: $('joys'),
    knob: $('joyKnob'),
    ripple: $('ripple'),
  });
  return state.engine3d;
}

// 2D Pan & Zoom Math
function computeFitScale() {
  const vpW = els.viewport2d.clientWidth || 700;
  const vpH = els.viewport2d.clientHeight || 520;
  const imgW = els.floorplanImg.naturalWidth || 2600;
  const imgH = els.floorplanImg.naturalHeight || 1960;
  return Math.min((vpW - 32) / imgW, (vpH - 32) / imgH);
}

function apply2dTransform() {
  if (!els.floorplanImg.naturalWidth) return;
  if (state.zoom2d.mode === 'fit') {
    state.zoom2d.scale = computeFitScale();
    state.zoom2d.panX = 0;
    state.zoom2d.panY = 0;
  }
  const s = state.zoom2d.scale;
  els.floorplanImg.style.transform = `translate(${state.zoom2d.panX}px, ${state.zoom2d.panY}px) scale(${s})`;
  els.zoomLabel.textContent = state.zoom2d.mode === 'fit' ? 'Fit' : `${Math.round(s * 100)}%`;
}

function set2dZoom(modeOrDelta) {
  if (!els.floorplanImg.naturalWidth) return;
  if (modeOrDelta === 'fit') {
    state.zoom2d.mode = 'fit';
  } else if (modeOrDelta === 'reset') {
    state.zoom2d.mode = 'custom';
    state.zoom2d.scale = Math.max(0.45, Math.min(1.0, computeFitScale() * 1.65));
    state.zoom2d.panX = 0;
    state.zoom2d.panY = 0;
  } else {
    state.zoom2d.mode = 'custom';
    state.zoom2d.scale = Math.max(0.15, Math.min(2.5, state.zoom2d.scale * modeOrDelta));
  }
  apply2dTransform();
}

function buildPayload(isRegenerate = false) {
  const payload = {
    prompt: els.promptInput.value.trim(),
    floorplan_style: els.style2dSelect.value,
    show_furniture: els.showFurnitureChk.checked,
    ai_provider: els.aiProviderSelect.value,
  };
  if (els.aiProviderSelect.value === 'openai' || els.aiProviderSelect.value === 'gemini' || els.aiProviderSelect.value === 'ollama') {
    const mdl = els.aiModelSelect.value.trim();
    if (mdl) payload.ai_model = mdl;
  }
  if ((els.aiProviderSelect.value === 'openai' || els.aiProviderSelect.value === 'gemini') && els.aiApiKeyInput.value.trim()) {
    payload.ai_api_key = els.aiApiKeyInput.value.trim();
  }
  if (els.aiProviderSelect.value === 'ollama' && els.ollamaUrlInput.value.trim()) {
    payload.ollama_url = els.ollamaUrlInput.value.trim();
  }
  if (els.houseTypeSelect.value !== 'auto') payload.house_type = els.houseTypeSelect.value;
  if (els.entranceSelect.value !== 'auto') payload.entrance_direction = els.entranceSelect.value;
  const pw = parseFloat(els.plotWidthInput.value);
  const pl = parseFloat(els.plotLengthInput.value);
  if (!Number.isNaN(pw) && pw > 0 && !Number.isNaN(pl) && pl > 0) {
    payload.plot_width = pw;
    payload.plot_length = pl;
  }
  if (els.unitsSelect.value) payload.units = els.unitsSelect.value;
  if (els.wallColorSelect.value !== 'auto') payload.wall_color = els.wallColorSelect.value;
  if (els.floorMatSelect.value !== 'auto') payload.floor_material = els.floorMatSelect.value;
  if (els.interiorStyleSelect.value !== 'auto') payload.interior = els.interiorStyleSelect.value;

  const sig = JSON.stringify([
    payload.prompt, payload.house_type, payload.entrance_direction,
    payload.plot_width, payload.plot_length, payload.units,
    payload.wall_color, payload.floor_material, payload.interior,
  ]);
  if (isRegenerate || (state.generationId && sig === state.lastDesignSig)) {
    state.nextVariantIndex = (state.nextVariantIndex || 0) + 1;
    payload.variant_index = state.nextVariantIndex;
    if (state.generationId) payload.regenerate_from_id = state.generationId;
  } else {
    state.nextVariantIndex = 0;
    payload.variant_index = 0;
  }
  state.lastDesignSig = sig;
  return payload;
}

function renderSummaryStrip(data) {
  const layout = data.layout;
  const req = data.requirements;
  const unitLbl = layout.units === 'meters' ? 'm' : 'ft';
  const pwDisp = layout.units === 'meters' ? layout.plot_width_m.toFixed(1) : Math.round(layout.plot_width_m / 0.3048);
  const plDisp = layout.units === 'meters' ? layout.plot_length_m.toFixed(1) : Math.round(layout.plot_length_m / 0.3048);

  els.metricsRow.innerHTML = [
    `<div class="metric-kv"><strong>${escapeHtml(layout.house_type)}</strong> <span>• ${layout.entrance_direction.toUpperCase()} Entrance</span></div>`,
    `<div class="metric-kv"><span>Plot:</span> <strong>${pwDisp} × ${plDisp} ${unitLbl}</strong> (${Math.round(layout.plot_area_sqft)} sq.ft)</div>`,
    `<div class="metric-kv"><span>Built-up:</span> <strong>${Math.round(layout.built_up_area_sqft)} sq.ft</strong> (${layout.built_up_area_m2.toFixed(1)} m²)</div>`,
    `<div class="metric-kv"><span>Resolution:</span> <strong>${data.render?.width_px || 2600}×${data.render?.height_px || 1960}px</strong></div>`,
    `<div class="metric-kv"><span>Validation:</span> <strong style="color:${layout.validation?.valid ? 'var(--success)' : 'var(--error)'}">${layout.validation?.valid ? 'Valid Connected Layout' : 'Check Needed'}</strong></div>`,
  ].join('');

  els.roomPills.innerHTML = layout.rooms.map((rm) => {
    const dim = layout.units === 'meters'
      ? `${rm.width_m.toFixed(1)}×${rm.length_m.toFixed(1)}m`
      : `${(rm.width_m / 0.3048).toFixed(1)}×${(rm.length_m / 0.3048).toFixed(1)}ft`;
    return `<span class="room-pill"><strong>${escapeHtml(rm.name)}</strong> (${dim}, ${Math.round(rm.area_sqft)} sq.ft)</span>`;
  }).join('');

  const notes = [];
  if (req.conflicts?.length) notes.push(`Overrides: ${req.conflicts.join(' | ')}`);
  if (req.assumptions?.length) notes.push(`Assumptions: ${req.assumptions.slice(0, 3).join(' • ')}`);
  if (layout.variant_note) notes.push(layout.variant_note);
  notes.push(`Parser: ${layout.provider_used}`);
  els.metaNotes.textContent = notes.join('  —  ');
  els.summaryCard.classList.add('show');
}

async function handleGenerate2d(isRegenerate = false) {
  const prompt = els.promptInput.value.trim();
  if (!prompt) {
    setStatus('error', 'Please enter a description of the house you want to generate.', [
      'Example: Design a 2BHK house on a 30x40 feet plot with two bedrooms, two bathrooms, a living room and a kitchen.',
    ]);
    return;
  }

  if (state.abortCtrl) state.abortCtrl.abort();
  state.abortCtrl = new AbortController();
  const reqToken = ++state.activeReqToken;

  state.busy = true;
  els.btnGenerate2d.disabled = true;
  els.btnRegenerate.disabled = true;
  setStatus('info', isRegenerate ? 'Generating alternate valid 2D layout variant...' : 'Step 1/3: Extracting structured house requirements...', [], 28);

  const stageTimer = setTimeout(() => {
    if (reqToken === state.activeReqToken && state.busy) {
      setStatus('info', 'Step 2/3: Solving architectural zoning & validating geometry...', [], 65);
    }
  }, 450);

  try {
    if (!state.backendOnline) {
      await detectBackend();
      if (!state.backendOnline) {
        setStatus('error', 'Backend API server on port 5000 is offline.', [
          'Double-click or run start_all.bat inside C:\\Users\\91903\\Downloads\\tour-starter-kit\\tour-starter-kit.',
          'Then open http://127.0.0.1:5000/ (or refresh this tab once port 5000 is running).',
        ]);
        return;
      }
    }
    const resp = await fetch(resolveApiUrl('/api/generate-2d'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(buildPayload(isRegenerate)),
      signal: state.abortCtrl.signal,
    });
    clearTimeout(stageTimer);
    if (reqToken !== state.activeReqToken) return;

    const ct = resp.headers.get('content-type') || '';
    if (!ct.includes('application/json')) {
      throw new Error(`Unexpected response from server (HTTP ${resp.status}). Ensure Flask app.py is running on port 5000.`);
    }
    const data = await resp.json();
    if (!resp.ok) {
      setStatus('error', data.error || 'Failed to generate floor plan.', data.suggestions || [], null);
      return;
    }

    setStatus('info', 'Step 3/3: Loading high-resolution 2D architectural plan...', [], 92);

    state.generationId = data.generation_id;
    state.has3d = false;
    state.model3d = null;
    state.layoutData = data;

    // Reset 3D view for new 2D generation until user clicks Generate 3D Model
    els.btnGenerate3d.textContent = 'Generate 3D Model';
    els.btnGenerate3d.disabled = false;
    if (state.engine3d) state.engine3d.clear();
    els.stage3d.style.display = 'none';
    els.emptyState3d.style.display = 'flex';

    els.genBadge.textContent = `ID: ${data.generation_id}`;
    els.genBadge.className = 'gen-badge ready';

    // Load rendered PNG with cache bust
    const previewUrl = resolveApiUrl(`${data.preview_url}?t=${Date.now()}`);
    await new Promise((resolve, reject) => {
      els.floorplanImg.onload = () => resolve();
      els.floorplanImg.onerror = () => reject(new Error('Preview PNG failed to load'));
      els.floorplanImg.src = previewUrl;
    });
    if (reqToken !== state.activeReqToken) return;

    els.emptyState2d.style.display = 'none';
    els.active2dWrap.style.display = 'flex';
    state.zoom2d.mode = 'fit';
    switchTab('2d');
    apply2dTransform();
    renderSummaryStrip(data);

    const hasConflicts = data.requirements?.conflicts?.length > 0;
    setStatus(
      hasConflicts ? 'warn' : 'ok',
      hasConflicts
        ? `2D Floor Plan generated (${data.layout.rooms.length} rooms). Applied sidebar overrides.`
        : `2D Floor Plan generated successfully (${data.layout.rooms.length} rooms, ${data.render?.width_px}×${data.render?.height_px}px).`,
      hasConflicts ? data.requirements.conflicts : [],
      null
    );
  } catch (err) {
    clearTimeout(stageTimer);
    if (err.name === 'AbortError' || reqToken !== state.activeReqToken) return;
    setStatus('error', err.message || 'Network or server error while generating 2D plan.');
  } finally {
    if (reqToken === state.activeReqToken) {
      state.busy = false;
      els.btnGenerate2d.disabled = false;
      els.btnRegenerate.disabled = !state.generationId;
    }
  }
}

async function handleGenerate3d() {
  if (!state.generationId) return;
  if (state.has3d && state.model3d) {
    switchTab('3d');
    return;
  }

  const reqToken = state.activeReqToken;
  els.btnGenerate3d.disabled = true;
  els.btnGenerate3d.textContent = 'Building 3D House...';
  setStatus('info', 'Converting validated 2D plan to architectural 3D geometry...', [], 55);

  try {
    const resp = await fetch(resolveApiUrl('/api/generate-3d'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ generation_id: state.generationId }),
    });
    if (reqToken !== state.activeReqToken) return;
    const data = await resp.json();
    if (!resp.ok) {
      setStatus('error', data.error || 'Failed to build 3D house model.');
      return;
    }

    state.has3d = true;
    state.model3d = data.model_3d;

    // Preload cropped minimap image aligned 1:1 with footprint
    const mmImg = new Image();
    mmImg.crossOrigin = 'anonymous';
    await new Promise((resolve) => {
      mmImg.onload = () => resolve();
      mmImg.onerror = () => resolve();
      mmImg.src = resolveApiUrl(`${data.minimap_url}?t=${Date.now()}`);
    });
    if (reqToken !== state.activeReqToken) return;

    els.emptyState3d.style.display = 'none';
    els.stage3d.style.display = 'flex';
    switchTab('3d');

    const eng = initEngine3d();
    eng.loadArchitecturalPlan(data.model_3d, mmImg);
    sync3dModeButtons('orbit');
    els.btnFloor3d.textContent = `Floor: ${eng.floorFinishMode.toUpperCase()}`;
    els.btnCeiling3d.textContent = `Ceiling: ${eng.showRoof ? 'On' : 'Off'}`;
    els.btnCeiling3d.classList.toggle('on', eng.showRoof);
    els.btnGenerate3d.textContent = 'View in 3D';
    setStatus('ok', `3D House generated & verified (${data.consistency?.room_count_3d || ''} rooms, ${data.consistency?.opening_count_3d || ''} openings matched 1:1).`);
  } catch (err) {
    if (reqToken === state.activeReqToken) {
      setStatus('error', err.message || 'Failed to launch 3D viewer.');
    }
  } finally {
    if (reqToken === state.activeReqToken) {
      els.btnGenerate3d.disabled = false;
      if (!state.has3d) els.btnGenerate3d.textContent = 'Generate 3D Model';
    }
  }
}

function sync3dModeButtons(mode) {
  els.btnOrbit3d.classList.toggle('on', mode === 'orbit');
  els.btnWalk3d.classList.toggle('on', mode === 'walk');
  els.walkHudTop.classList.toggle('show', mode === 'walk');
  els.walkHudExtra.classList.toggle('show', mode === 'walk');
}

async function handleClearWorkspace() {
  if (state.abortCtrl) state.abortCtrl.abort();
  state.activeReqToken += 1;
  const oldId = state.generationId;

  state.busy = false;
  state.generationId = null;
  state.lastDesignSig = null;
  state.nextVariantIndex = 0;
  state.has3d = false;
  state.layoutData = null;
  state.model3d = null;

  els.promptInput.value = '';
  els.houseTypeSelect.value = 'auto';
  els.entranceSelect.value = 'auto';
  els.plotWidthInput.value = '';
  els.plotLengthInput.value = '';
  els.unitsSelect.value = '';
  els.style2dSelect.value = 'architectural_bw';
  els.wallColorSelect.value = 'auto';
  els.floorMatSelect.value = 'auto';
  els.interiorStyleSelect.value = 'auto';
  els.showFurnitureChk.checked = true;

  els.floorplanImg.removeAttribute('src');
  els.active2dWrap.style.display = 'none';
  els.emptyState2d.style.display = 'flex';
  els.summaryCard.classList.remove('show');
  els.stage3d.style.display = 'none';
  els.emptyState3d.style.display = 'flex';
  els.btnRegenerate.disabled = true;
  els.btnGenerate2d.disabled = false;
  els.btnGenerate3d.textContent = 'Generate 3D Model';
  els.genBadge.textContent = 'No active floor plan';
  els.genBadge.className = 'gen-badge';
  setStatus(null, '');
  if (state.engine3d) state.engine3d.clear();
  switchTab('2d');

  if (oldId) {
    try {
      await fetch(resolveApiUrl('/api/clear'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ generation_id: oldId }),
      });
    } catch (_) { /* non-blocking cleanup */ }
  }
}

function wireEvents() {
  els.aiProviderSelect.addEventListener('change', () => updateAiProviderUi(true));
  els.btnRefreshOllama.addEventListener('click', async () => {
    const url = els.ollamaUrlInput.value.trim() || 'http://localhost:11434';
    els.btnRefreshOllama.disabled = true;
    try {
      const r = await fetch(resolveApiUrl(`/api/ollama-models?url=${encodeURIComponent(url)}`));
      const data = await r.json();
      state.providers.ollama = { ...(state.providers.ollama || {}), models: data.models || [], url };
      updateAiProviderUi(true);
    } catch (_) {
      els.aiProviderHint.textContent = 'Unable to reach Ollama endpoint at ' + url;
    } finally {
      els.btnRefreshOllama.disabled = false;
    }
  });

  // Sample prompt chips
  $('sampleChips').addEventListener('click', (e) => {
    const chip = e.target.closest('.sample-chip');
    if (!chip) return;
    els.promptInput.value = chip.dataset.prompt || '';
    els.promptInput.focus();
    setStatus(null, '');
  });

  els.btnGenerate2d.addEventListener('click', () => handleGenerate2d(false));
  els.btnRegenerate.addEventListener('click', () => handleGenerate2d(true));
  els.btnClear.addEventListener('click', handleClearWorkspace);
  els.btnGenerate3d.addEventListener('click', handleGenerate3d);

  els.tabBtn2d.addEventListener('click', () => switchTab('2d'));
  els.tabBtn3d.addEventListener('click', () => switchTab('3d'));

  els.btnDownloadPng.addEventListener('click', () => {
    if (!state.generationId) return;
    const a = document.createElement('a');
    a.href = resolveApiUrl(`/api/download/${state.generationId}`);
    a.download = `plan_your_house_${state.generationId}.png`;
    document.body.appendChild(a);
    a.click();
    a.remove();
  });

  // 2D Zoom & Pan controls
  els.btnZoomIn.addEventListener('click', () => set2dZoom(1.22));
  els.btnZoomOut.addEventListener('click', () => set2dZoom(0.82));
  els.btnZoomFit.addEventListener('click', () => set2dZoom('fit'));
  els.btnZoomReset.addEventListener('click', () => set2dZoom('reset'));
  els.btnFullscreen2d.addEventListener('click', () => {
    if (!document.fullscreenElement) els.active2dWrap.requestFullscreen?.();
    else document.exitFullscreen?.();
  });

  els.viewport2d.addEventListener('wheel', (e) => {
    if (!els.floorplanImg.naturalWidth) return;
    e.preventDefault();
    set2dZoom(e.deltaY < 0 ? 1.12 : 0.89);
  }, { passive: false });

  els.viewport2d.addEventListener('pointerdown', (e) => {
    if (!els.floorplanImg.naturalWidth) return;
    state.zoom2d.dragging = true;
    state.zoom2d.startX = e.clientX - state.zoom2d.panX;
    state.zoom2d.startY = e.clientY - state.zoom2d.panY;
    els.viewport2d.setPointerCapture(e.pointerId);
  });
  els.viewport2d.addEventListener('pointermove', (e) => {
    if (!state.zoom2d.dragging) return;
    state.zoom2d.mode = 'custom';
    state.zoom2d.panX = e.clientX - state.zoom2d.startX;
    state.zoom2d.panY = e.clientY - state.zoom2d.startY;
    apply2dTransform();
  });
  els.viewport2d.addEventListener('pointerup', () => { state.zoom2d.dragging = false; });
  els.viewport2d.addEventListener('pointercancel', () => { state.zoom2d.dragging = false; });
  window.addEventListener('resize', () => {
    if (state.zoom2d.mode === 'fit') apply2dTransform();
  });

  // 3D Stage Controls
  els.btnOrbit3d.addEventListener('click', () => {
    if (!state.engine3d) return;
    state.engine3d.setMode('orbit');
    sync3dModeButtons('orbit');
  });
  els.btnWalk3d.addEventListener('click', () => {
    if (!state.engine3d) return;
    state.engine3d.setMode('walk');
    sync3dModeButtons('walk');
  });
  els.btnCamIso.addEventListener('click', () => {
    if (!state.engine3d) return;
    state.engine3d.setCameraPreset('iso');
    sync3dModeButtons('orbit');
  });
  els.btnCamTop.addEventListener('click', () => {
    if (!state.engine3d) return;
    state.engine3d.setCameraPreset('top');
    sync3dModeButtons('orbit');
  });
  els.btnZoomIn3d.addEventListener('click', () => state.engine3d?.zoomBy(0.8));
  els.btnZoomOut3d.addEventListener('click', () => state.engine3d?.zoomBy(1.25));
  els.btnCeiling3d.addEventListener('click', () => {
    if (!state.engine3d) return;
    const on = state.engine3d.toggleRoof(!state.engine3d.showRoof);
    els.btnCeiling3d.textContent = `Ceiling: ${on ? 'On' : 'Off'}`;
    els.btnCeiling3d.classList.toggle('on', on);
  });
  els.btnFloor3d.addEventListener('click', () => {
    if (!state.engine3d) return;
    const lbl = state.engine3d.toggleFloorFinish();
    els.btnFloor3d.textContent = `Floor: ${lbl}`;
  });
  els.btnFullscreen3d.addEventListener('click', () => {
    if (!document.fullscreenElement) els.stage3d.requestFullscreen?.();
    else document.exitFullscreen?.();
  });
  els.btnExportGlb.addEventListener('click', async () => {
    if (!state.engine3d || !state.engine3d.planModel) return;
    const blob = await state.engine3d.exportGLB();
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `${state.generationId || 'house'}.glb`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1500);
  });
  els.btnExportJson3d.addEventListener('click', () => {
    if (!state.model3d) return;
    const blob = new Blob([JSON.stringify(state.model3d, null, 2)], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `${state.generationId || 'house'}_model_3d.json`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1500);
  });

  // Secondary Import 2D Image Modal (preserving plan2d.js feature)
  els.btnOpenImport.addEventListener('click', () => els.importModal.classList.add('show'));
  els.btnCloseImport.addEventListener('click', () => els.importModal.classList.remove('show'));
  els.importFileInput.addEventListener('change', (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const img = new Image();
    img.onload = () => {
      state.importedImg = img;
      const cv = els.importPreviewCanvas;
      const scale = Math.min(640 / img.width, 300 / img.height, 1);
      cv.width = Math.round(img.width * scale);
      cv.height = Math.round(img.height * scale);
      cv.getContext('2d').drawImage(img, 0, 0, cv.width, cv.height);
      cv.style.display = 'block';
      els.btnTraceBuild3d.disabled = false;
    };
    img.src = URL.createObjectURL(file);
  });

  els.btnTraceBuild3d.addEventListener('click', () => {
    if (!state.importedImg) return;
    const img = state.importedImg;
    const cv = document.createElement('canvas');
    cv.width = img.width; cv.height = img.height;
    const ctx = cv.getContext('2d');
    ctx.drawImage(img, 0, 0);
    const idata = ctx.getImageData(0, 0, cv.width, cv.height);
    const thr = computeOtsuThreshold(idata.data);
    const prep = preprocessImage(idata.data, cv.width, cv.height, thr);
    const wallsPx = extractWallsFromPreprocessed(prep.binary, cv.width, cv.height);
    const widthM = parseFloat(els.importWidthM.value) || 12;
    const wallH = parseFloat(els.importWallH.value) || 2.8;
    const model = buildPlanModel(wallsPx, cv.width, cv.height, widthM, wallH);

    state.generationId = 'imported_image';
    state.has3d = true;
    state.model3d = model;
    els.importModal.classList.remove('show');
    els.emptyState3d.style.display = 'none';
    els.stage3d.style.display = 'flex';
    els.genBadge.textContent = `Imported 2D Trace (${wallsPx.length} walls)`;
    els.genBadge.className = 'gen-badge ready';
    switchTab('3d');
    const eng = initEngine3d();
    eng.loadPlan(model, img);
    sync3dModeButtons('orbit');
  });
}

wireEvents();
detectBackend();
setInterval(detectBackend, 15000);
