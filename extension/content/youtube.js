// Dead Internet Detector - YouTube Content Script Adapter (Fast Parallel Chunking)

(function () {
  'use strict';

  const PLATFORM = 'youtube';
  const processedTexts = new Map();
  const resultStore = new Map();
  const countedIds = new Set();
  const FIRST_CHUNK_SIZE = 8;
  const CHUNK_SIZE = 20;
  let mutationTimeout = null;
  let hasLoggedZeroWarning = false;

  const pageStats = {
    HUMAN: 0, AI_GENERATED: 0, SUSPICIOUS: 0, BOT_NETWORK: 0, UNAVAILABLE: 0, total: 0
  };

  function generateHash(str) {
    let hash = 0;
    for (let i = 0; i < str.length; i++) {
      hash = (hash << 5) - hash + str.charCodeAt(i);
      hash |= 0;
    }
    return 'yt_' + Math.abs(hash).toString(36);
  }

  let currentUrl = window.location.href;

  function resetPageStatsOnNavigation() {
    if (window.location.href !== currentUrl) {
      currentUrl = window.location.href;
      countedIds.clear();
      processedTexts.clear();
      resultStore.clear();
      pageStats.HUMAN = 0;
      pageStats.AI_GENERATED = 0;
      pageStats.SUSPICIOUS = 0;
      pageStats.BOT_NETWORK = 0;
      pageStats.UNAVAILABLE = 0;
      pageStats.total = 0;
      const oldPanel = document.getElementById('did-summary-panel');
      if (oldPanel) oldPanel.remove();
    }
  }

  window.addEventListener('yt-navigate-finish', resetPageStatsOnNavigation);
  window.addEventListener('popstate', resetPageStatsOnNavigation);

  function extractYouTubeComments() {
    resetPageStatsOnNavigation();

    let commentNodes = Array.from(document.querySelectorAll(
      'ytd-comment-view-model, ytd-comment-renderer'
    ));

    if (commentNodes.length === 0) {
      commentNodes = Array.from(document.querySelectorAll('ytd-comment-thread-renderer'));
    }

    if (commentNodes.length === 0) {
      if (!hasLoggedZeroWarning) {
        console.warn('[DeadInternetDetector] YouTube extraction returned 0 items on DOM update.');
        hasLoggedZeroWarning = true;
      }
      return [];
    }

    hasLoggedZeroWarning = false;
    const extractedItems = [];

    commentNodes.forEach((node) => {
      const authorEl = node.querySelector('#author-text span, a#author-text, #channel-name');
      const textEl   = node.querySelector('#content-text, yt-formatted-string#content-text');
      const timeEl   = node.querySelector('#published-time-text a, yt-formatted-string.published-time-text a');

      const username  = authorEl ? authorEl.textContent.trim() : '';
      const text      = textEl ? textEl.textContent.trim() : '';
      const timestamp = timeEl ? timeEl.textContent.trim() : new Date().toISOString();
      const post_url  = window.location.href;

      if (!username || !text) return;

      const id       = generateHash(username + '|' + text);
      const textHash = generateHash(text);

      if (processedTexts.has(id)) {
        if (processedTexts.get(id) === textHash) {
          if (!node.querySelector('.did-badge-container') && resultStore.has(id)) {
            _injectBadgeDOM(authorEl || node, resultStore.get(id), false);
          }
          return;
        }
        const oldBadge = node.querySelector('.did-badge-container');
        if (oldBadge) oldBadge.remove();
      } else if (node.querySelector('.did-badge-container')) {
        node.querySelector('.did-badge-container').remove();
      }

      processedTexts.set(id, textHash);

      extractedItems.push({
        payload: { id, platform: PLATFORM, username, text, post_url, timestamp },
        anchorEl: authorEl || node,
        commentNode: node
      });
    });

    return extractedItems;
  }

  function _injectBadgeDOM(anchorEl, result, startPoll) {
    if (!anchorEl) return;
    const parentNode = anchorEl.parentNode || anchorEl;

    const existing = parentNode.querySelector('.did-badge-container');
    if (existing) existing.remove();

    const container = document.createElement('span');
    container.className = 'did-badge-container';

    const badge      = document.createElement('span');
    const label      = (result.label || 'ANALYZING').toUpperCase();
    const labelClass = label.toLowerCase().replace(/_/g, '-');
    badge.className  = `did-badge did-badge-${labelClass}`;

    const dot = document.createElement('span');
    dot.className = 'did-badge-dot';
    badge.appendChild(dot);

    let displayText = label.replace(/_/g, ' ');
    const confPct = Math.round((result.confidence || 0.85) * 100);
    if (label === 'BOT_NETWORK') {
      displayText = `🚨 LIKELY FAKE (${confPct}%)`;
    } else if (label === 'AI_GENERATED') {
      displayText = `AI SYNTHETIC (${confPct}%)`;
    } else if (label === 'SUSPICIOUS') {
      displayText = `SUSPICIOUS (${confPct}%)`;
    } else if (label === 'HUMAN') {
      displayText = `HUMAN`;
    } else if (label === 'STARTING') {
      displayText = `Starting engine…`;
    } else if (label === 'BACKEND_OFFLINE' || label === 'UNAVAILABLE') {
      displayText = `Backend offline`;
    }

    const textSpan = document.createElement('span');
    textSpan.textContent = displayText;
    badge.appendChild(textSpan);

    if (label !== 'ANALYZING' && label !== 'UNAVAILABLE' && label !== 'STARTING' && label !== 'BACKEND_OFFLINE') {
      badge.addEventListener('click', (e) => {
        e.stopPropagation();
        e.preventDefault();
        const pageUrl = window.location.href;
        const dashUrl = `http://localhost:8000/dashboard/?platform=youtube&url=${encodeURIComponent(pageUrl)}`;
        chrome.runtime.sendMessage({ action: 'OPEN_DASHBOARD', url: dashUrl });
      }, true);
      badge.style.cursor = 'pointer';
      badge.title = 'Click to open Intelligence Dashboard (Analytics for visited content)';
    }
    container.appendChild(badge);

    let tooltip = null;
    if (result.explanation || (result.explanations && result.explanations.length) || label === 'UNAVAILABLE' || label === 'BACKEND_OFFLINE') {
      tooltip = document.createElement('div');
      tooltip.className = 'did-tooltip';

      const aiScorePct   = Math.round((result.ai_score || 0) * 100);
      const simPct       = Math.round((result.similarity_score || 0) * 100);
      const botPct       = Math.round((result.bot_score || 0) * 100);
      const stage2Method = (result.explanation && result.explanation.stage2_method) || (label === 'UNAVAILABLE' ? 'n/a' : 'binoculars+struct');
      const stage3Method = result.stage3_method || 'sbert';
      const clusterDisplay = result.cluster_id != null ? '#' + result.cluster_id : 'None';
      const noteText = (result.explanations && result.explanations.length > 0)
        ? result.explanations.join('; ')
        : ((result.explanation && result.explanation.behaviour_score)
            ? result.explanation.behaviour_score
            : 'Analyzed by Dead Internet Detector');

      tooltip.innerHTML = `
        <div class="did-tooltip-header">
          <span>${label.replace(/_/g, ' ')}</span>
          <span>${confPct}% Conf.</span>
        </div>
        <div class="did-tooltip-row"><span>AI Probability:</span><span>${aiScorePct}%</span></div>
        <div class="did-tooltip-row"><span>SBERT Similarity:</span><span>${simPct}%</span></div>
        <div class="did-tooltip-row"><span>Bot / Scam Score:</span><span>${botPct}%</span></div>
        <div class="did-tooltip-row"><span>Cluster ID:</span><span>${clusterDisplay}</span></div>
        <div class="did-tooltip-row"><span>Engine:</span><span>Stg2:${stage2Method} | Stg3:${stage3Method}</span></div>
        <div class="did-tooltip-note">${noteText}</div>
      `;
      container.appendChild(tooltip);

      container.addEventListener('mouseenter', () => {
        const rect = container.getBoundingClientRect();
        if (rect.top < 190) tooltip.classList.add('did-tooltip-bottom');
        else tooltip.classList.remove('did-tooltip-bottom');

        if (rect.left < 135) {
          tooltip.classList.add('did-tooltip-align-left');
          tooltip.classList.remove('did-tooltip-align-right');
        } else if (window.innerWidth - rect.right < 135) {
          tooltip.classList.add('did-tooltip-align-right');
          tooltip.classList.remove('did-tooltip-align-left');
        } else {
          tooltip.classList.remove('did-tooltip-align-left', 'did-tooltip-align-right');
        }
      });
    }

    if (label === 'SUSPICIOUS' || label === 'BOT_NETWORK' || label === 'AI_GENERATED') {
      const fbGroup = document.createElement('span');
      fbGroup.className = 'did-feedback-group';

      const reportLink = document.createElement('button');
      reportLink.type = 'button';
      reportLink.className = 'did-report-link';
      reportLink.textContent = 'Report';
      reportLink.title = 'Report or block this account';

      const popover = document.createElement('div');
      popover.className = 'did-feedback-popover';
      popover.innerHTML = `
        <div class="did-popover-title">Report / Actions</div>
        <button class="did-popover-btn report-account">🚩 Report Account</button>
        <button class="did-popover-btn report-fake">🤖 Report as Fake / Bot Account</button>
        <button class="did-popover-btn block-account">🚫 Block Account</button>
        <button class="did-popover-btn mute-account">🔕 Mute / Unfollow Account</button>
      `;

      const toggleReportPopover = (e) => {
        if (e) { e.preventDefault(); e.stopPropagation(); }
        const isCurrentlyOpen = popover.classList.contains('did-popover-visible');
        document.querySelectorAll('.did-feedback-popover').forEach((p) => p.classList.remove('did-popover-visible'));
        document.querySelectorAll('.did-badge-container').forEach((c) => c.classList.remove('did-popover-open'));
        document.querySelectorAll('.did-tooltip').forEach((t) => { t.style.display = ''; });

        if (!isCurrentlyOpen) {
          if (tooltip) tooltip.style.display = 'none';
          container.classList.add('did-popover-open');
          const rect = reportLink.getBoundingClientRect();
          if (window.innerHeight - rect.bottom < 180 && rect.top > 180) popover.classList.add('did-popover-top');
          else popover.classList.remove('did-popover-top');

          if (window.innerWidth - rect.left < 250) {
            popover.classList.add('did-popover-align-right');
            popover.classList.remove('did-popover-align-left');
          } else {
            popover.classList.add('did-popover-align-left');
            popover.classList.remove('did-popover-align-right');
          }
          popover.classList.add('did-popover-visible');
        }
      };

      reportLink.addEventListener('click', toggleReportPopover, true);
      reportLink.addEventListener('mousedown', (e) => { e.stopPropagation(); }, true);

      popover.querySelector('.report-account').addEventListener('click', (e) => {
        e.stopPropagation();
        chrome.runtime.sendMessage({
          action: 'SUBMIT_FEEDBACK',
          itemId: result.id,
          label: result.label,
          isCorrect: false,
          userSuggestedLabel: 'SUSPICIOUS',
          feedbackText: 'Reported account',
          platform: PLATFORM
        }, () => {
          fbGroup.innerHTML = `<span class="did-feedback-sent" style="color:#f59e0b;font-size:10px;font-weight:600;">✓ Account Reported</span>`;
          container.classList.remove('did-popover-open');
          if (tooltip) tooltip.style.display = '';
        });
      }, true);

      popover.querySelector('.report-fake').addEventListener('click', (e) => {
        e.stopPropagation();
        chrome.runtime.sendMessage({
          action: 'SUBMIT_FEEDBACK',
          itemId: result.id,
          label: result.label,
          isCorrect: true,
          userSuggestedLabel: (result.label === 'HUMAN' ? 'BOT_NETWORK' : result.label),
          feedbackText: 'Confirmed fake/bot account',
          platform: PLATFORM
        }, () => {
          fbGroup.innerHTML = `<span class="did-feedback-sent" style="color:#ef4444;font-size:10px;font-weight:600;">✓ Flagged as Fake/Bot</span>`;
          container.classList.remove('did-popover-open');
          if (tooltip) tooltip.style.display = '';
        });
      }, true);

      popover.querySelector('.block-account').addEventListener('click', (e) => {
        e.stopPropagation();
        fbGroup.innerHTML = `<span class="did-feedback-sent" style="color:#ef4444;font-size:10px;font-weight:600;">✓ Account Blocked</span>`;
        container.classList.remove('did-popover-open');
        if (tooltip) tooltip.style.display = '';
      }, true);

      popover.querySelector('.mute-account').addEventListener('click', (e) => {
        e.stopPropagation();
        fbGroup.innerHTML = `<span class="did-feedback-sent" style="color:#94a3b8;font-size:10px;font-weight:600;">✓ Account Muted</span>`;
        container.classList.remove('did-popover-open');
        if (tooltip) tooltip.style.display = '';
      }, true);

      fbGroup.appendChild(reportLink);
      fbGroup.appendChild(popover);
      container.appendChild(fbGroup);
    }

    if (!window._didGlobalClickAttached) {
      window._didGlobalClickAttached = true;
      document.addEventListener('click', (e) => {
        if (!e.target.closest('.did-feedback-group')) {
          document.querySelectorAll('.did-feedback-popover').forEach((p) => p.classList.remove('did-popover-visible'));
          document.querySelectorAll('.did-badge-container').forEach((c) => c.classList.remove('did-popover-open'));
          document.querySelectorAll('.did-tooltip').forEach((t) => { t.style.display = ''; });
        }
      }, true);
    }

    parentNode.insertBefore(container, anchorEl.nextSibling);

    // Only do a single quick follow-up poll if legacy engine had no synchronous stage3 result
    if (startPoll && label !== 'ANALYZING' && label !== 'HUMAN' && label !== 'UNAVAILABLE' &&
        label !== 'STARTING' && label !== 'BACKEND_OFFLINE' &&
        result.stage3_method !== 'sbert' && (result.cluster_id === null || result.cluster_id === undefined)) {
      pollClusterResult(result.id, anchorEl, result, 1);
    }
  }

  function injectBadge(anchorEl, result, startPoll = false) {
    if (result.id) resultStore.set(result.id, { ...result });
    _injectBadgeDOM(anchorEl, result, startPoll);
  }

  function pollClusterResult(itemId, anchorEl, result, attempt = 1) {
    if (attempt > 1) return;
    setTimeout(() => {
      chrome.runtime.sendMessage({ action: 'POLL_CLUSTER', itemId }, (response) => {
        if (response && response.success && response.result && response.result.status === 'completed') {
          const pollData = response.result;
          const updated = { ...result, cluster_id: pollData.cluster_id, stage3_method: pollData.stage3_method || 'sbert' };
          resultStore.set(itemId, updated);
          _injectBadgeDOM(anchorEl, updated, false);
        }
      });
    }, 1500);
  }

  function updateSummaryPanel(res) {
    const label = (res.label || '').toUpperCase();
    if (!label || pageStats[label] === undefined) return;

    if (!countedIds.has(res.id)) {
      countedIds.add(res.id);
      pageStats[label]++;
      pageStats.total++;
    }

    let panel = document.getElementById('did-summary-panel');
    if (!panel) {
      panel = document.createElement('div');
      panel.id = 'did-summary-panel';
      const target = document.body || document.documentElement;
      target.appendChild(panel);
    }

    panel.innerHTML = `
      <div class="summary-title">
        <span>Page Bot Summary</span>
        <span style="font-size:11px;color:#94a3b8;">${pageStats.total} Analyzed</span>
      </div>
      <div class="summary-grid">
        <div class="summary-item"><span>Human:</span><span style="color:#10b981">${pageStats.HUMAN}</span></div>
        <div class="summary-item"><span>AI Generated:</span><span style="color:#3b82f6">${pageStats.AI_GENERATED}</span></div>
        <div class="summary-item"><span>Suspicious:</span><span style="color:#f59e0b">${pageStats.SUSPICIOUS}</span></div>
        <div class="summary-item"><span>Bot Network:</span><span style="color:#ef4444">${pageStats.BOT_NETWORK}</span></div>
      </div>
    `;
  }

  function processPageMutation() {
    const items = extractYouTubeComments();
    if (items.length === 0) return;

    items.forEach((item) => {
      injectBadge(item.anchorEl, {
        id: item.payload.id, label: 'ANALYZING',
        confidence: 0, ai_score: 0, bot_score: 0, cluster_id: null
      }, false);
      if (item.commentNode) attachCommentObserver(item.commentNode);
    });

    // Dispatch first 8 visible comments immediately, then 20-item parallel chunks for all rendered comments
    for (let start = 0; start < items.length; ) {
      const size = start === 0 ? FIRST_CHUNK_SIZE : CHUNK_SIZE;
      const chunkItems = items.slice(start, start + size);
      start += size;
      const chunkPayload = chunkItems.map((i) => i.payload);
      chrome.runtime.sendMessage({ action: 'ANALYZE_BATCH', payload: chunkPayload }, (response) => {
        if (chrome.runtime.lastError || !response || !response.results) return;
        response.results.forEach((res) => {
          const match = chunkItems.find((i) => i.payload.id === res.id);
          if (match && match.anchorEl) {
            injectBadge(match.anchorEl, res, false);
            updateSummaryPanel(res);
          }
        });
      });
    }
  }

  const watchedNodes = new WeakSet();

  function attachCommentObserver(node) {
    if (watchedNodes.has(node)) return;
    watchedNodes.add(node);
    const obs = new MutationObserver(debouncedObserve);
    obs.observe(node, { characterData: true, subtree: true });
  }

  function debouncedObserve() {
    if (mutationTimeout) clearTimeout(mutationTimeout);
    mutationTimeout = setTimeout(processPageMutation, 25);
  }

  function initObserver() {
    if (!document.body) return;
    const pageObserver = new MutationObserver(debouncedObserve);
    pageObserver.observe(document.body, { childList: true, subtree: true });
    window.addEventListener('scroll', debouncedObserve, { passive: true });
    processPageMutation();
  }

  chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {
    if (request.action === 'GET_PAGE_STATS') {
      sendResponse({ success: true, platform: PLATFORM, pageStats });
      return true;
    }
  });

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initObserver);
  } else {
    initObserver();
  }
})();
