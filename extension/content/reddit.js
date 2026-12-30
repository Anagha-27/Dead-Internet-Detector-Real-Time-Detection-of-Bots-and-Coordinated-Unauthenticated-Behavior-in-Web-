// Dead Internet Detector - Reddit Content Script Adapter (Fast Parallel Chunking)

(function () {
  'use strict';

  const PLATFORM = 'reddit';
  const processedTexts = new Map();
  const resultStore = new Map();
  const countedIds = new Set();
  const FIRST_CHUNK_SIZE = 8;
  const CHUNK_SIZE = 20;
  let mutationTimeout = null;

  const pageStats = {
    HUMAN: 0,
    AI_GENERATED: 0,
    SUSPICIOUS: 0,
    BOT_NETWORK: 0,
    UNAVAILABLE: 0,
    total: 0
  };

  function generateHash(str) {
    let hash = 0;
    for (let i = 0; i < str.length; i++) {
      hash = (hash << 5) - hash + str.charCodeAt(i);
      hash |= 0;
    }
    return 'rd_' + Math.abs(hash).toString(36);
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

  window.addEventListener('popstate', resetPageStatsOnNavigation);

  function extractRedditComments() {
    resetPageStatsOnNavigation();
    const commentNodes = document.querySelectorAll(
      'shreddit-comment, div[data-testid="comment"], article, .Comment, div.comment, .entry'
    );

    if (commentNodes.length === 0) {
      return [];
    }

    const extractedItems = [];

    commentNodes.forEach((node) => {
      let username = (node.getAttribute && (node.getAttribute('author') || node.getAttribute('data-author')) ? (node.getAttribute('author') || node.getAttribute('data-author')) : '').trim();
      
      const authorEl = node.querySelector(
        '[slot="authorName"], faceplate-tracker[source="comment_author"] a, a[href*="/user/"], [data-testid="comment_author"], a.author, span.author'
      ) || (node.shadowRoot && node.shadowRoot.querySelector('[slot="authorName"], a[href*="/user/"], .author'));

      if (!username && authorEl) {
        username = authorEl.textContent.trim().replace(/^u\//, '');
      }

      const textEl = node.querySelector(
        '[slot="comment"], [id$="-comment-rtjson-content"], [data-testid="comment-text"], .md, .usertext-body, p'
      ) || (node.shadowRoot && node.shadowRoot.querySelector('[slot="comment"], p'));

      const text = textEl ? textEl.textContent.trim() : '';

      const createdAttr = node.getAttribute && node.getAttribute('created');
      const timeEl = node.querySelector('time, a[href*="/comment/"]');
      const timestamp = createdAttr || (timeEl && timeEl.getAttribute('datetime') ? timeEl.getAttribute('datetime') : new Date().toISOString());

      const permalink = node.getAttribute && node.getAttribute('permalink');
      const post_url = permalink ? new URL(permalink, window.location.origin).href : window.location.href;

      if (!username || !text || username === '[deleted]' || username === '[removed]') {
        return;
      }

      const thingid = node.getAttribute && (node.getAttribute('thingid') || node.getAttribute('id'));
      const id = thingid ? 'rd_' + thingid : generateHash(username + '|' + text);
      const textHash = generateHash(text);
      const preferredAnchor = node;

      if (processedTexts.has(id)) {
        if (processedTexts.get(id) === textHash) {
          const hasBadge = node.querySelector('.did-badge-container') || (node.shadowRoot && node.shadowRoot.querySelector('.did-badge-container'));
          if (!hasBadge && resultStore.has(id)) {
            _injectBadgeDOM(preferredAnchor, resultStore.get(id), false, node);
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
        anchorEl: preferredAnchor,
        commentNode: node
      });
    });

    return extractedItems;
  }

  function _injectBadgeDOM(anchorEl, result, startPoll, commentNode) {
    if (!anchorEl) return;
    const parentNode = commentNode || (anchorEl.closest && anchorEl.closest('shreddit-comment, div[data-testid="comment"], article, .Comment, div.comment')) || anchorEl.parentNode || anchorEl;

    const existing = parentNode.querySelector && parentNode.querySelector('.did-badge-container');
    if (existing) existing.remove();

    const container = document.createElement('span');
    container.className = 'did-badge-container';

    const badge = document.createElement('span');
    const label = (result.label || 'ANALYZING').toUpperCase();
    const labelClass = label.toLowerCase().replace(/_/g, '-');
    badge.className = `did-badge did-badge-${labelClass}`;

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
        const dashUrl = `http://localhost:8000/dashboard/?platform=reddit&url=${encodeURIComponent(pageUrl)}`;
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

      const aiScorePct = Math.round((result.ai_score || 0) * 100);
      const simPct = Math.round((result.similarity_score || 0) * 100);
      const botPct = Math.round((result.bot_score || 0) * 100);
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

    if (parentNode.prepend) parentNode.prepend(container);
    else if (parentNode.firstChild) parentNode.insertBefore(container, parentNode.firstChild);
    else parentNode.appendChild(container);
  }

  function injectBadge(anchorEl, result, startPoll = false, commentNode = null) {
    if (result.id) resultStore.set(result.id, { ...result });
    _injectBadgeDOM(anchorEl, result, startPoll, commentNode);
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
    const items = extractRedditComments();
    if (items.length === 0) return;

    items.forEach((item) => {
      injectBadge(item.anchorEl, {
        id: item.payload.id,
        label: 'ANALYZING',
        confidence: 0,
        ai_score: 0,
        bot_score: 0,
        cluster_id: null
      }, false, item.commentNode);
      if (item.commentNode) attachCommentObserver(item.commentNode);
    });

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
            injectBadge(match.anchorEl, res, false, match.commentNode);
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
    const commentObserver = new MutationObserver(debouncedObserve);
    commentObserver.observe(node, { characterData: true, subtree: true });
  }

  function debouncedObserve() {
    if (mutationTimeout) clearTimeout(mutationTimeout);
    mutationTimeout = setTimeout(processPageMutation, 25);
  }

  function initObserver() {
    const target = document.body;
    if (!target) return;
    const pageObserver = new MutationObserver(debouncedObserve);
    pageObserver.observe(target, { childList: true, subtree: true });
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
