// Dead Internet Detector - Background Service Worker (Manifest V3)
// High-speed cached & parallel batch dispatch with live health gating

const DEFAULT_SETTINGS = {
  backendUrl: 'http://127.0.0.1:8000',
  apiKey: '',
  sensitivity: 0.5,
  enabledPlatforms: {
    youtube: true,
    reddit: true,
    twitter: true,
    instagram: true,
    flipkart: true
  },
  detectionFeatures: {
    profile: true,
    content: true,
    network: true
  }
};

console.log('[DID] Background service worker loaded');

chrome.runtime.onInstalled.addListener(() => {
  chrome.alarms.create('keepAlive', { periodInMinutes: 1 });
});
chrome.runtime.onStartup.addListener(() => {
  chrome.alarms.create('keepAlive', { periodInMinutes: 1 });
});
chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === 'keepAlive') {
    getSettings().then((settings) => {
      const backendUrl = (settings.backendUrl || 'http://127.0.0.1:8000').replace(/\/+$/, '');
      fetch(`${backendUrl}/api/v1/health`, { method: 'GET' }).catch(() => {});
    });
  }
  if (alarm.name === 'healthPoll') {
    _pollHealthAlarmTick();
  }
});

chrome.runtime.onInstalled.addListener((details) => {
  chrome.storage.local.get(['did_settings', 'did_privacy_accepted'], (result) => {
    if (!result.did_settings) {
      chrome.storage.local.set({ did_settings: DEFAULT_SETTINGS });
    }
    if (details.reason === 'install' && !result.did_privacy_accepted) {
      chrome.tabs.create({ url: chrome.runtime.getURL('options/options.html') + '?firstRun=1' });
    }
  });
});

// ── Bounded LRU In-memory results cache (5000 items max) ──────────────────
const resultsCache = new Map();
const MAX_CACHE_ITEMS = 5000;
const inFlightItemPromises = new Map();

function itemCacheKey(platform, item) {
  const txt = item.text || '';
  const handle = (item.author_handle || item.username || '').trim().toLowerCase();
  const foll = item.followers ?? '';
  const folw = item.following ?? '';
  const str = `${platform}|${handle}|${foll}|${folw}|${txt}`;
  let hash = 0;
  for (let i = 0; i < str.length; i++) {
    hash = (hash << 5) - hash + str.charCodeAt(i);
    hash |= 0;
  }
  return `${platform}_${Math.abs(hash).toString(36)}_${txt.length}`;
}

function cacheSet(key, val) {
  if (resultsCache.size >= MAX_CACHE_ITEMS) {
    const oldestKey = resultsCache.keys().next().value;
    resultsCache.delete(oldestKey);
  }
  resultsCache.set(key, val);
}

// ── Backend health polling state ──────────────────────────────────────────
let _healthPollStart = 0;
let _backendOnline = false;
let _pendingRequests = [];
const HEALTH_POLL_FAST_MS  = 2000;
const HEALTH_POLL_SLOW_MS  = 15000;
const HEALTH_POLL_MAX_MS   = 90000;

let _cachedSettings = null;
let _cachedSettingsAt = 0;

async function getSettings() {
  const now = Date.now();
  if (_cachedSettings && (now - _cachedSettingsAt) < 5000) {
    return _cachedSettings;
  }
  return new Promise((resolve) => {
    chrome.storage.local.get(['did_settings'], (res) => {
      _cachedSettings = res.did_settings || DEFAULT_SETTINGS;
      _cachedSettingsAt = Date.now();
      resolve(_cachedSettings);
    });
  });
}

async function getBackendUrl() {
  const s = await getSettings();
  return (s.backendUrl || 'http://127.0.0.1:8000').replace(/\/+$/, '');
}

async function checkBackendHealth() {
  const backendUrl = await getBackendUrl();
  const urls = [backendUrl];
  if (backendUrl.includes('127.0.0.1')) {
    urls.push(backendUrl.replace('127.0.0.1', 'localhost'));
  } else if (backendUrl.includes('localhost')) {
    urls.push(backendUrl.replace('localhost', '127.0.0.1'));
  }
  for (const url of urls) {
    try {
      const r = await fetch(`${url}/api/v1/health`, { method: 'GET' });
      if (r.ok) return true;
    } catch (_) {}
  }
  return false;
}

function _startHealthPolling() {
  if (_healthPollStart > 0) return;
  _healthPollStart = Date.now();
  chrome.alarms.create('healthPoll', { periodInMinutes: HEALTH_POLL_FAST_MS / 60000 });
}

function _stopHealthPolling() {
  chrome.alarms.clear('healthPoll');
  _healthPollStart = 0;
}

async function _pollHealthAlarmTick() {
  const alive = await checkBackendHealth();
  if (alive) {
    _backendOnline = true;
    _stopHealthPolling();
    const queued = _pendingRequests.splice(0);
    for (const req of queued) {
      try {
        const results = await _doInspectBatch(req.payload, req.platform);
        req.resolve({ success: true, results });
      } catch (err) {
        req.reject(err);
      }
    }
  } else {
    const elapsed = Date.now() - _healthPollStart;
    if (elapsed > HEALTH_POLL_MAX_MS) {
      chrome.alarms.clear('healthPoll');
      chrome.alarms.create('healthPoll', { periodInMinutes: HEALTH_POLL_SLOW_MS / 60000 });
      const queued = _pendingRequests.splice(0);
      for (const req of queued) {
        req.resolve({ success: false, backend_offline: true, results: req.payload.map(item => _offlineResult(item)) });
      }
    }
  }
}

function _startingResult(item) {
  return {
    id: item.id,
    tier: 'STARTING',
    label: 'STARTING',
    final_risk: 0,
    confidence: 0,
    ai_score: 0,
    similarity_score: 0,
    bot_score: 0,
    cluster_id: null,
    explanations: ['Backend starting — please wait…']
  };
}

function _offlineResult(item) {
  return {
    id: item.id,
    tier: 'BACKEND_OFFLINE',
    label: 'BACKEND_OFFLINE',
    final_risk: 0,
    confidence: 0,
    ai_score: 0,
    similarity_score: 0,
    bot_score: 0,
    cluster_id: null,
    explanations: ['Backend offline — retrying in background']
  };
}

async function fetchWithFailover(primaryUrl, options = {}) {
  const candidateUrls = [primaryUrl];
  if (primaryUrl.includes('localhost:8000')) {
    candidateUrls.push(primaryUrl.replace('localhost:8000', '127.0.0.1:8000'));
  } else if (primaryUrl.includes('127.0.0.1:8000')) {
    candidateUrls.push(primaryUrl.replace('127.0.0.1:8000', 'localhost:8000'));
  }
  let lastError = null;
  for (const url of candidateUrls) {
    try {
      const response = await fetch(url, options);
      return response;
    } catch (err) {
      lastError = err;
    }
  }
  throw lastError || new Error('Network request failed');
}

async function _doInspectBatch(items, platform) {
  const outResults = new Array(items.length);
  const uncachedItems = [];
  const uncachedIndices = [];
  const coalescedPromises = [];

  for (let i = 0; i < items.length; i++) {
    const item = items[i];
    const plat = platform || item.platform || 'general';
    const key = itemCacheKey(plat, item);
    if (resultsCache.has(key)) {
      const cached = resultsCache.get(key);
      outResults[i] = { ...cached, id: item.id };
    } else if (inFlightItemPromises.has(key)) {
      const idx = i;
      const itemId = item.id;
      const fallbackItem = item;
      coalescedPromises.push(
        inFlightItemPromises.get(key).then((res) => {
          outResults[idx] = res ? { ...res, id: itemId } : _offlineResult(fallbackItem);
        })
      );
    } else {
      uncachedItems.push(item);
      uncachedIndices.push(i);
    }
  }

  if (uncachedItems.length === 0) {
    if (coalescedPromises.length > 0) await Promise.all(coalescedPromises);
    return outResults;
  }

  const resolvers = new Map();
  for (let k = 0; k < uncachedItems.length; k++) {
    const item = uncachedItems[k];
    const key = itemCacheKey(platform || item.platform || 'general', item);
    const p = new Promise((resolve) => {
      resolvers.set(k, { key, resolve });
    });
    inFlightItemPromises.set(key, p);
  }

  const settings = await getSettings();
  const backendUrl = (settings.backendUrl || 'http://127.0.0.1:8000').replace(/\/+$/, '');
  const targetUrl = `${backendUrl}/api/v1/inspect/batch`;

  const mapped = uncachedItems.map(item => ({
    id: item.id,
    platform: platform || item.platform || 'general',
    content_type: item.content_type || 'comment',
    text: item.text || '',
    author_handle: item.author_handle || item.username || '',
    rating: (item.rating !== undefined && item.rating !== null) ? item.rating : null,
    timestamp: item.timestamp || new Date().toISOString(),
    product_id: item.product_id || null,
    product_name: item.product_name || null,
    verified_purchase: (item.verified_purchase !== undefined) ? item.verified_purchase : null,
    helpful_count: (item.helpful_count !== undefined) ? item.helpful_count : null,
    followers: (item.followers !== undefined) ? item.followers : null,
    following: (item.following !== undefined) ? item.following : null,
    posts_count: (item.posts_count !== undefined) ? item.posts_count : null,
    profile_name: item.profile_name || null,
    has_default_pfp: (item.has_default_pfp !== undefined) ? item.has_default_pfp : null,
    post_url: item.post_url || ''
  }));

  try {
    const response = await fetchWithFailover(targetUrl, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(settings.apiKey ? { 'X-API-Key': settings.apiKey.trim() } : {})
      },
      body: JSON.stringify({ items: mapped })
    });

    if (!response.ok) {
      throw new Error(`HTTP ${response.status} ${response.statusText}`);
    }
    const data = await response.json();
    const serverResults = data.results || [];

    for (let k = 0; k < serverResults.length; k++) {
      const r = serverResults[k];
      const es = r.engine_scores || {};
      const normalized = {
        ...r,
        ai_score:         es.content_ai_score  ?? r.ai_score         ?? 0,
        bot_score:        es.content_bot_score ?? r.bot_score        ?? 0,
        similarity_score: es.similarity_score  ?? r.similarity_score ?? 0,
        final_risk:       r.risk_score ?? r.final_risk ?? 0,
        stage3_method:    'sbert',
      };

      const originalIdx = uncachedIndices[k];
      outResults[originalIdx] = normalized;

      const item = uncachedItems[k];
      if (item && item.text) {
        const key = itemCacheKey(platform || item.platform || 'general', item);
        cacheSet(key, normalized);
      }
      const entry = resolvers.get(k);
      if (entry) {
        inFlightItemPromises.delete(entry.key);
        entry.resolve(normalized);
      }
    }
  } finally {
    for (const entry of resolvers.values()) {
      inFlightItemPromises.delete(entry.key);
      entry.resolve(null);
    }
  }

  if (coalescedPromises.length > 0) await Promise.all(coalescedPromises);
  return outResults;
}

async function inspectBatchWithHealthGate(items, platform) {
  try {
    const results = await _doInspectBatch(items, platform);
    _backendOnline = true;
    if (_healthPollStart > 0) _stopHealthPolling();
    return { success: true, results };
  } catch (err) {
    _backendOnline = false;
    _startHealthPolling();
    const elapsed = _healthPollStart > 0 ? Date.now() - _healthPollStart : 0;
    if (elapsed > HEALTH_POLL_MAX_MS) {
      return { success: false, backend_offline: true, results: items.map(_offlineResult) };
    }
    return new Promise((resolve, reject) => {
      _pendingRequests.push({ resolve, reject, payload: items, platform });
      resolve({ success: false, starting: true, results: items.map(_startingResult) });
    });
  }
}

chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {

  if (request.action === 'GET_SETTINGS') {
    getSettings().then((settings) => sendResponse({ success: true, settings }));
    return true;
  }

  if (request.action === 'UPDATE_SETTINGS') {
    _cachedSettings = request.settings;
    _cachedSettingsAt = Date.now();
    chrome.storage.local.set({ did_settings: request.settings }, () => {
      sendResponse({ success: true });
    });
    return true;
  }

  if (request.action === 'ANALYZE_BATCH') {
    const payload = request.payload || [];
    if (payload.length === 0) {
      sendResponse({ success: true, results: [] });
      return true;
    }
    let platform = (payload[0] && payload[0].platform) || 'general';
    if (!platform || platform === 'general') {
      const url = sender.url || sender.tab?.url || '';
      if (url.includes('youtube.com')) platform = 'youtube';
      else if (url.includes('reddit.com')) platform = 'reddit';
      else if (url.includes('twitter.com') || url.includes('x.com')) platform = 'x';
      else if (url.includes('instagram.com')) platform = 'instagram';
    }
    inspectBatchWithHealthGate(payload, platform)
      .then((r) => sendResponse(r))
      .catch((err) => {
        sendResponse({ success: false, error: err.message, results: payload.map(_offlineResult) });
      });
    return true;
  }

  if (request.action === 'INSPECT_BATCH') {
    const payload = request.payload || [];
    if (payload.length === 0) {
      sendResponse({ success: true, results: [] });
      return true;
    }
    const platform = request.platform || 'general';
    getSettings().then(async (settings) => {
      const platformKey = platform.toLowerCase();
      if (settings.enabledPlatforms && settings.enabledPlatforms[platformKey] === false) {
        sendResponse({ success: true, disabled: true, results: [] });
        return;
      }
      const r = await inspectBatchWithHealthGate(payload, platform);
      sendResponse(r);
    });
    return true;
  }

  if (request.action === 'GET_PRODUCT_SUMMARY') {
    handleProductSummary(request.platform, request.productId)
      .then((summary) => sendResponse({ success: true, summary }))
      .catch((err) => sendResponse({ success: false, error: err.message }));
    return true;
  }

  if (request.action === 'POLL_CLUSTER') {
    handleClusterPoll(request.itemId)
      .then((result) => sendResponse({ success: true, result }))
      .catch((err) => sendResponse({ success: false, error: err.message }));
    return true;
  }

  if (request.action === 'ACCEPT_PRIVACY') {
    chrome.storage.local.set({ did_privacy_accepted: true }, () => {
      sendResponse({ success: true });
    });
    return true;
  }

  if (request.action === 'SUBMIT_FEEDBACK') {
    getSettings().then(async (settings) => {
      const backendUrl = (settings.backendUrl || 'http://127.0.0.1:8000').replace(/\/+$/, '');
      try {
        const response = await fetchWithFailover(`${backendUrl}/api/v1/feedback`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            ...(settings.apiKey ? { 'X-API-Key': settings.apiKey.trim() } : {})
          },
          body: JSON.stringify({
            item_id: request.itemId,
            label: request.label,
            is_correct: request.isCorrect,
            user_suggested_label: request.userSuggestedLabel || request.label,
            feedback_text: request.feedbackText || '',
            platform: request.platform || ''
          })
        });
        sendResponse({ success: response.ok });
      } catch (err) {
        sendResponse({ success: false, error: err.message });
      }
    });
    return true;
  }

  if (request.action === 'OPEN_DASHBOARD') {
    const dashUrl = request.url || 'http://127.0.0.1:8000/dashboard/';
    chrome.tabs.create({ url: dashUrl, active: true });
    sendResponse({ success: true });
    return true;
  }

  if (request.action === 'GET_GLOBAL_STATS') {
    getSettings().then(async (settings) => {
      const backendUrl = (settings.backendUrl || 'http://127.0.0.1:8000').replace(/\/+$/, '');
      try {
        const res = await fetchWithFailover(`${backendUrl}/api/v1/stats`);
        if (res.ok) {
          const stats = await res.json();
          sendResponse({ success: true, stats });
        } else {
          sendResponse({ success: false, error: `HTTP ${res.status}` });
        }
      } catch (err) {
        sendResponse({ success: false, error: err.message });
      }
    });
    return true;
  }

  if (request.action === 'CHECK_HEALTH') {
    checkBackendHealth().then((alive) => {
      sendResponse({ success: true, alive, models_ready: _backendOnline });
    }).catch(() => sendResponse({ success: false, alive: false }));
    return true;
  }
});

async function handleProductSummary(platform, productId) {
  const backendUrl = await getBackendUrl();
  const targetUrl = `${backendUrl}/api/v1/product/${encodeURIComponent(platform)}/${encodeURIComponent(productId)}/summary`;
  const response = await fetchWithFailover(targetUrl, { method: 'GET' });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}

async function handleClusterPoll(itemId) {
  const backendUrl = await getBackendUrl();
  const targetUrl = `${backendUrl}/api/v1/cluster/${encodeURIComponent(itemId)}`;
  const response = await fetchWithFailover(targetUrl, { method: 'GET' });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}
