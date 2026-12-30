/**
 * Dead Internet Detector - Shared Content Script Module (DIDCommon)
 * Fast DOM observation, progressive parallel batching, and Shadow DOM badge rendering.
 */

(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.DIDCommon = factory();
  }
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  function generateHash(str, prefix = 'did') {
    let hash = 0;
    for (let i = 0; i < str.length; i++) {
      hash = (hash << 5) - hash + str.charCodeAt(i);
      hash |= 0;
    }
    return `${prefix}_${Math.abs(hash).toString(36)}`;
  }

  class Deduplicator {
    constructor() {
      this.processedIds = new Map();
      this.resultStore = new Map();
      this.countedIds = new Set();
    }
    isProcessed(id, text) {
      const textHash = generateHash(text);
      if (this.processedIds.has(id)) {
        return this.processedIds.get(id) === textHash;
      }
      return false;
    }
    markProcessed(id, text, result = null) {
      const textHash = generateHash(text);
      this.processedIds.set(id, textHash);
      if (result) this.resultStore.set(id, result);
    }
    getResult(id) { return this.resultStore.get(id) || null; }
    setResult(id, result) { this.resultStore.set(id, result); }
    reset() {
      this.processedIds.clear();
      this.resultStore.clear();
      this.countedIds.clear();
    }
  }

  class BatchQueue {
    constructor(options = {}) {
      this.debounceMs = options.debounceMs ?? 30;
      this.batchSize = options.batchSize ?? 10;
      this.queue = [];
      this.timer = null;
      this.onResultsCallback = options.onResults || null;
      this.onErrorCallback = options.onError || null;
      this.platform = options.platform || 'general';
    }
    add(item) {
      if (!this.queue.some(q => q.payload.id === item.payload.id)) {
        this.queue.push(item);
      }
      this.scheduleFlush();
    }
    scheduleFlush() {
      if (this.timer) clearTimeout(this.timer);
      this.timer = setTimeout(() => this.flush(), this.debounceMs);
    }
    flush() {
      if (this.queue.length === 0) return;
      // Dispatch first 8 items immediately for instant top results, then larger 20-item chunks
      let first = true;
      while (this.queue.length > 0) {
        const size = first ? Math.min(8, this.batchSize) : Math.max(this.batchSize, 20);
        first = false;
        const itemsToSend = this.queue.splice(0, size);
        const payloads = itemsToSend.map(i => i.payload);
        this._dispatchChunk(payloads, itemsToSend, true);
      }
    }
    _dispatchChunk(payload, itemsToSend, retry) {
      chrome.runtime.sendMessage({ action: 'INSPECT_BATCH', payload, platform: this.platform }, (response) => {
        if (chrome.runtime.lastError || !response || (!response.success && !response.starting && !response.backend_offline)) {
          if (retry) {
            setTimeout(() => this._dispatchChunk(payload, itemsToSend, false), 100);
          } else {
            const err = chrome.runtime.lastError ? chrome.runtime.lastError.message : (response?.error || 'Failed');
            if (this.onErrorCallback) this.onErrorCallback(err, itemsToSend);
          }
          return;
        }
        if (this.onResultsCallback) {
          this.onResultsCallback(response.results || [], itemsToSend);
        }
      });
    }
  }

  const SHADOW_CSS = `
    :host {
      all: initial;
      display: inline-flex !important;
      align-items: center;
      vertical-align: middle;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif !important;
      font-size: 11px !important;
      position: relative !important;
      margin: 0 6px !important;
      z-index: 99999;
    }
    .did-badge {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      padding: 2px 7px;
      border-radius: 9999px;
      font-weight: 600;
      letter-spacing: 0.02em;
      cursor: pointer;
      user-select: none;
      border: 1px solid transparent;
      box-shadow: 0 1px 2px rgba(0,0,0,0.06);
      transition: all 0.15s ease-in-out;
    }
    .did-badge:hover {
      filter: brightness(0.95);
      transform: translateY(-0.5px);
    }
    .did-dot {
      width: 6px;
      height: 6px;
      border-radius: 50%;
      flex-shrink: 0;
    }
    .did-badge-human { background: #ecfdf5; color: #047857; border-color: #a7f3d0; }
    .did-badge-human .did-dot { background: #10b981; }

    .did-badge-suspicious { background: #fffbeb; color: #b45309; border-color: #fde68a; }
    .did-badge-suspicious .did-dot { background: #f59e0b; }

    .did-badge-ai-generated { background: #eff6ff; color: #1d4ed8; border-color: #bfdbfe; }
    .did-badge-ai-generated .did-dot { background: #3b82f6; }

    .did-badge-bot-network { background: #fef2f2; color: #b91c1c; border-color: #fecaca; }
    .did-badge-bot-network .did-dot { background: #ef4444; }

    .did-badge-critical { background: #450a0a; color: #fecaca; border-color: #7f1d1d; }
    .did-badge-critical .did-dot { background: #f87171; }

    .did-badge-starting { background: #f8fafc; color: #0284c7; border-color: #bae6fd; }
    .did-badge-starting .did-dot { background: #0ea5e9; }

    .did-badge-analyzing { background: #f1f5f9; color: #475569; border-color: #e2e8f0; }
    .did-badge-analyzing .did-dot { background: #94a3b8; }

    .did-badge-unavailable, .did-badge-backend-offline { background: #f1f5f9; color: #64748b; border-color: #cbd5e1; }
    .did-badge-unavailable .did-dot, .did-badge-backend-offline .did-dot { background: #94a3b8; }

    .did-card {
      display: none;
      position: absolute;
      top: calc(100% + 6px);
      left: 0;
      width: 280px;
      background: #ffffff;
      border: 1px solid #e2e8f0;
      border-radius: 8px;
      box-shadow: 0 10px 25px -5px rgba(0,0,0,0.1), 0 8px 10px -6px rgba(0,0,0,0.1);
      padding: 12px;
      z-index: 100000;
      box-sizing: border-box;
      color: #1e293b;
      cursor: default;
    }
    .did-card.visible { display: block; }
    .did-card-header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-weight: 700;
      font-size: 12px;
      padding-bottom: 8px;
      border-bottom: 1px solid #f1f5f9;
      margin-bottom: 8px;
    }
    .did-card-scores { display: flex; flex-direction: column; gap: 6px; font-size: 11px; margin-bottom: 8px; }
    .did-score-row { display: flex; justify-content: space-between; align-items: center; }
    .did-progress-bar-bg { width: 90px; height: 6px; background: #e2e8f0; border-radius: 9999px; overflow: hidden; }
    .did-progress-bar-fill { height: 100%; border-radius: 9999px; }
    .did-explanations { font-size: 11px; color: #475569; border-top: 1px solid #f1f5f9; padding-top: 8px; margin-bottom: 8px; max-height: 120px; overflow-y: auto; }
    .did-explanations ul { margin: 4px 0 0 14px; padding: 0; }
    .did-explanations li { margin-bottom: 3px; }
    .did-card-actions { display: flex; gap: 6px; margin-top: 8px; border-top: 1px solid #f1f5f9; padding-top: 8px; }
    .did-btn {
      flex: 1;
      padding: 5px 8px;
      font-size: 10px;
      font-weight: 600;
      border-radius: 4px;
      border: 1px solid #cbd5e1;
      background: #f8fafc;
      color: #334155;
      cursor: pointer;
      text-align: center;
      transition: background 0.1s ease;
    }
    .did-btn:hover { background: #e2e8f0; }
    .did-btn-dashboard { background: #3b82f6; color: #ffffff; border-color: #2563eb; }
    .did-btn-dashboard:hover { background: #2563eb; }
  `;

  class ShadowBadgeRenderer {
    static renderBadge(anchorEl, result, options = {}) {
      if (!anchorEl) return;
      let host = anchorEl.querySelector('.did-shadow-host') ||
        (anchorEl.nextElementSibling && anchorEl.nextElementSibling.classList.contains('did-shadow-host') ? anchorEl.nextElementSibling : null);
      let shadowRoot = null;
      if (!host) {
        host = document.createElement('span');
        host.className = 'did-shadow-host';
        shadowRoot = host.attachShadow({ mode: 'open' });
        const style = document.createElement('style');
        style.textContent = SHADOW_CSS;
        shadowRoot.appendChild(style);
        const container = document.createElement('span');
        container.className = 'did-container';
        shadowRoot.appendChild(container);
        if (anchorEl.parentNode) {
          anchorEl.parentNode.insertBefore(host, anchorEl.nextSibling);
        } else {
          anchorEl.appendChild(host);
        }
      } else {
        shadowRoot = host.shadowRoot;
      }
      const container = shadowRoot.querySelector('.did-container');
      const tier = (result.tier || result.label || 'ANALYZING').toUpperCase();
      const tierClass = tier.toLowerCase().replace(/_/g, '-');
      const riskPct = Math.round((result.final_risk || result.confidence || 0) * 100);
      let badgeLabel = tier.replace(/_/g, ' ');
      if (tier === 'BOT_NETWORK') badgeLabel = `LIKELY FAKE (${riskPct}%)`;
      else if (tier === 'AI_GENERATED') badgeLabel = `AI REVIEW (${riskPct}%)`;
      else if (tier === 'SUSPICIOUS') badgeLabel = `SUSPICIOUS (${riskPct}%)`;
      else if (tier === 'HUMAN') badgeLabel = `HUMAN`;
      else if (tier === 'STARTING') badgeLabel = `Starting engine…`;
      else if (tier === 'ANALYZING') badgeLabel = options.stage1 ? `STAGE 1 (${riskPct}%)` : `ANALYZING`;
      else if (tier === 'UNAVAILABLE' || tier === 'BACKEND_OFFLINE') badgeLabel = `Backend offline`;

      container.innerHTML = `
        <div class="did-badge did-badge-${tierClass}" title="Click to view detector analysis details">
          <span class="did-dot"></span>
          <span>${badgeLabel}</span>
        </div>
        <div class="did-card">
          <div class="did-card-header">
            <span>Dead Internet Detector</span>
            <span style="color:#64748b; font-weight:normal;">${tier.replace(/_/g, ' ')} (${riskPct}%)</span>
          </div>
          <div class="did-card-scores">
            <div class="did-score-row">
              <span>Profile / Heuristic:</span>
              <div class="did-progress-bar-bg">
                <div class="did-progress-bar-fill" style="width:${Math.round(((result.engine_scores?.profile_score ?? result.bot_score) || 0) * 100)}%; background:#3b82f6;"></div>
              </div>
              <span>${Math.round(((result.engine_scores?.profile_score ?? result.bot_score) || 0) * 100)}%</span>
            </div>
            <div class="did-score-row">
              <span>Content / AI Engine:</span>
              <div class="did-progress-bar-bg">
                <div class="did-progress-bar-fill" style="width:${Math.round(((result.engine_scores?.content_ai_score ?? result.ai_score) || 0) * 100)}%; background:#2563eb;"></div>
              </div>
              <span>${Math.round(((result.engine_scores?.content_ai_score ?? result.ai_score) || 0) * 100)}%</span>
            </div>
            <div class="did-score-row">
              <span>Network / SBERT:</span>
              <div class="did-progress-bar-bg">
                <div class="did-progress-bar-fill" style="width:${Math.round(((result.engine_scores?.similarity_score ?? result.similarity_score) || 0) * 100)}%; background:#f97316;"></div>
              </div>
              <span>${Math.round(((result.engine_scores?.similarity_score ?? result.similarity_score) || 0) * 100)}%</span>
            </div>
          </div>
          <div class="did-explanations">
            <strong>Analysis Reasons:</strong>
            ${(result.explanations && result.explanations.length > 0)
              ? `<ul>${result.explanations.map(e => `<li>${e}</li>`).join('')}</ul>`
              : `<p style="margin:2px 0;">${tier === 'UNAVAILABLE' ? 'Backend service temporarily offline' : 'No suspicious anomalies detected.'}</p>`}
          </div>
          <div class="did-card-actions">
            <button class="did-btn did-btn-dashboard">Open Dashboard</button>
            <button class="did-btn did-btn-report">Report Incorrect</button>
          </div>
        </div>
      `;
      const badge = container.querySelector('.did-badge');
      const card = container.querySelector('.did-card');
      badge.addEventListener('click', (e) => {
        e.stopPropagation();
        const isOpen = card.classList.contains('visible');
        document.querySelectorAll('.did-shadow-host').forEach(h => {
          const c = h.shadowRoot?.querySelector('.did-card');
          if (c) c.classList.remove('visible');
        });
        if (!isOpen) card.classList.add('visible');
      });
      const btnDash = container.querySelector('.did-btn-dashboard');
      if (btnDash) {
        btnDash.addEventListener('click', (e) => {
          e.stopPropagation();
          chrome.runtime.sendMessage({
            action: 'OPEN_DASHBOARD',
            url: `http://localhost:8000/dashboard/?platform=${encodeURIComponent(result.platform || 'flipkart')}`
          });
        });
      }
      const btnReport = container.querySelector('.did-btn-report');
      if (btnReport) {
        btnReport.addEventListener('click', (e) => {
          e.stopPropagation();
          chrome.runtime.sendMessage({
            action: 'SUBMIT_FEEDBACK',
            itemId: result.id,
            label: tier,
            isCorrect: false,
            platform: result.platform || 'flipkart'
          }, () => {
            btnReport.textContent = '✓ Reported';
            btnReport.disabled = true;
          });
        });
      }
      document.addEventListener('click', (e) => {
        if (!host.contains(e.target)) {
          card.classList.remove('visible');
        }
      });
    }
  }

  const SUMMARY_BAR_CSS = `
    :host { all: initial; display: block !important; margin: 12px 0 16px 0 !important; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif !important; font-size: 13px !important; line-height: 1.4 !important; z-index: 999; }
    .did-summary-banner { background: #f8fafc; border: 1px solid #e2e8f0; border-left: 4px solid #3b82f6; border-radius: 8px; padding: 12px 16px; box-shadow: 0 2px 4px rgba(0,0,0,0.05); color: #1e293b; }
    .did-summary-banner.warning { background: #fffbeb; border-color: #fde68a; border-left-color: #f59e0b; }
    .did-summary-banner.danger { background: #fef2f2; border-color: #fecaca; border-left-color: #ef4444; }
    .did-banner-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
    .did-banner-title { font-weight: 700; font-size: 14px; display: flex; align-items: center; gap: 6px; }
    .did-banner-stats { display: flex; gap: 16px; font-size: 12px; margin-top: 6px; }
    .did-stat-item { display: flex; align-items: center; gap: 4px; }
    .did-stat-dot { width: 8px; height: 8px; border-radius: 50%; }
  `;

  class ProductSummaryRenderer {
    static renderSummaryBar(anchorHeaderEl, stats) {
      if (!anchorHeaderEl) return;
      let host = document.getElementById('did-product-summary-host');
      if (!host) {
        host = document.createElement('div');
        host.id = 'did-product-summary-host';
        const shadow = host.attachShadow({ mode: 'open' });
        const style = document.createElement('style');
        style.textContent = SUMMARY_BAR_CSS;
        shadow.appendChild(style);
        const container = document.createElement('div');
        container.className = 'did-summary-container';
        shadow.appendChild(container);
        anchorHeaderEl.parentNode.insertBefore(host, anchorHeaderEl.nextSibling);
      }
      const shadow = host.shadowRoot;
      const container = shadow.querySelector('.did-summary-container');
      const total = stats.total || (stats.human + stats.ai + stats.suspicious + stats.bot);
      if (total === 0) return;
      const fakeCount = (stats.ai || 0) + (stats.suspicious || 0) + (stats.bot || 0);
      const fakePct = Math.round((fakeCount / total) * 100);
      let bannerClass = 'did-summary-banner';
      let statusIcon = '🛡️';
      if (fakePct > 40) { bannerClass += ' danger'; statusIcon = '🚨'; }
      else if (fakePct > 15) { bannerClass += ' warning'; statusIcon = '⚠️'; }
      container.innerHTML = `
        <div class="${bannerClass}">
          <div class="did-banner-header">
            <span class="did-banner-title">
              <span>${statusIcon}</span>
              <span>Dead Internet Detector — Shopping Review Integrity</span>
            </span>
            <span style="font-weight:700; font-size:13px; color:${fakePct > 30 ? '#dc2626' : '#16a34a'};">
              ${fakePct}% Flagged as AI / Suspicious
            </span>
          </div>
          <p style="margin: 0; font-size: 12px; color: #475569;">
            ${fakePct}% of reviews (${fakeCount} of ${total} analyzed on this page) show characteristics of AI generation or coordination.
          </p>
          <div class="did-banner-stats">
            <div class="did-stat-item">
              <span class="did-stat-dot" style="background:#10b981;"></span>
              <span>Human: <strong>${stats.human || 0}</strong></span>
            </div>
            <div class="did-stat-item">
              <span class="did-stat-dot" style="background:#3b82f6;"></span>
              <span>AI Generated: <strong>${stats.ai || 0}</strong></span>
            </div>
            <div class="did-stat-item">
              <span class="did-stat-dot" style="background:#f97316;"></span>
              <span>Suspicious: <strong>${stats.suspicious || 0}</strong></span>
            </div>
            <div class="did-stat-item">
              <span class="did-stat-dot" style="background:#ef4444;"></span>
              <span>Coordinated: <strong>${stats.bot || 0}</strong></span>
            </div>
          </div>
        </div>
      `;
    }
  }

  class DOMObserver {
    constructor(callback, debounceMs = 40) {
      this.callback = callback;
      this.debounceMs = debounceMs;
      this.timer = null;
      this.observer = null;
    }
    start() {
      if (this.observer) return;
      this.observer = new MutationObserver(() => {
        if (this.timer) clearTimeout(this.timer);
        this.timer = setTimeout(this.callback, this.debounceMs);
      });
      this.observer.observe(document.body, { childList: true, subtree: true });
      this.callback();
    }
    stop() {
      if (this.observer) {
        this.observer.disconnect();
        this.observer = null;
      }
      if (this.timer) clearTimeout(this.timer);
    }
  }

  return {
    generateHash,
    Deduplicator,
    BatchQueue,
    ShadowBadgeRenderer,
    ProductSummaryRenderer,
    DOMObserver
  };
});
