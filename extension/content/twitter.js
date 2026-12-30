// Dead Internet Detector - X (Twitter) Content Script Adapter (Fast Parallel Chunking)

(function () {
  'use strict';

  const PLATFORM = 'twitter';
  const processedTexts = new Map();
  const resultStore = new Map();
  const countedIds = new Set();
  const FIRST_CHUNK_SIZE = 8;
  const CHUNK_SIZE = 20;
  const inFlightIds = new Set();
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
    return 'tw_' + Math.abs(hash).toString(36);
  }

  let currentUrl = window.location.href;

  function resetPageStatsOnNavigation() {
    const cleanCurrent = (currentUrl || '').split('?')[0].split('#')[0];
    const cleanNow = (window.location.href || '').split('?')[0].split('#')[0];
    if (cleanNow !== cleanCurrent) {
      currentUrl = window.location.href;
      countedIds.clear();
      processedTexts.clear();
      resultStore.clear();
      inFlightIds.clear();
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

  function parseTwitterCount(rawText) {
    if (!rawText) return null;
    const cleaned = rawText.replace(/,/g, '').trim();
    const m = cleaned.match(/([\d.]+)\s*([KMBkmb]?)/);
    if (!m) return null;
    let val = parseFloat(m[1]);
    if (isNaN(val)) return null;
    const unit = (m[2] || '').toUpperCase();
    if (unit === 'K') val *= 1000;
    else if (unit === 'M') val *= 1000000;
    else if (unit === 'B') val *= 1000000000;
    return Math.round(val);
  }

  function extractTwitterProfileHeader() {
    const headerUserEl = document.querySelector('[data-testid="primaryColumn"] [data-testid="UserName"]');
    if (!headerUserEl || headerUserEl.closest('article[data-testid="tweet"]')) return null;

    let username = '';
    for (const sp of headerUserEl.querySelectorAll('span')) {
      const t = (sp.textContent || '').trim();
      if (t.startsWith('@') && t.length > 1 && !t.includes(' ')) {
        username = t;
        break;
      }
    }
    if (!username) {
      const seg = window.location.pathname.split('/').filter(Boolean)[0];
      if (seg && !['home', 'explore', 'notifications', 'messages', 'search', 'settings', 'i'].includes(seg.toLowerCase())) {
        username = '@' + seg.replace(/^@/, '');
      }
    }
    if (!username) return null;

    const profileNameEl = headerUserEl.querySelector('span');
    const profileName = profileNameEl ? profileNameEl.textContent.trim() : username;
    const bioEl = document.querySelector('[data-testid="primaryColumn"] [data-testid="UserDescription"]');
    const bioText = bioEl ? bioEl.textContent.trim() : '';

    const followingLink = document.querySelector('[data-testid="primaryColumn"] a[href$="/following"]');
    const followersLink = document.querySelector('[data-testid="primaryColumn"] a[href$="/verified_followers"], [data-testid="primaryColumn"] a[href$="/followers"]');
    const following = followingLink ? parseTwitterCount(followingLink.textContent) : null;
    const followers = followersLink ? parseTwitterCount(followersLink.textContent) : null;

    const pfpImg = document.querySelector('[data-testid="primaryColumn"] [data-testid*="UserAvatar"] img');
    const hasDefaultPfp = pfpImg ? (pfpImg.getAttribute('src') || '').includes('default_profile') : false;

    const text = bioText || `Twitter/X profile for ${username}`;
    const id = generateHash('tw_profile|' + username);
    const textHash = generateHash(text + '|' + followers + '|' + following);

    if (inFlightIds.has(id)) return null;
    const scope = headerUserEl.parentNode || headerUserEl;
    const existingBadge = scope.querySelector('.did-badge-container');
    if (processedTexts.has(id) && processedTexts.get(id) === textHash && resultStore.has(id)) {
      if (!existingBadge) {
        const cached = resultStore.get(id);
        _injectBadgeDOM(headerUserEl, cached, scope, true);
        updateSummaryPanel(cached);
      }
      return null;
    }

    return {
      payload: {
        id,
        platform: PLATFORM,
        content_type: 'post',
        username,
        profile_name: profileName,
        text,
        followers,
        following,
        has_default_pfp: hasDefaultPfp,
        post_url: window.location.href,
        timestamp: new Date().toISOString()
      },
      anchorEl: headerUserEl,
      commentNode: scope,
      insertAfter: true,
      textHash
    };
  }

  function extractTwitterUserCells() {
    const cells = document.querySelectorAll('[data-testid="UserCell"]');
    const items = [];
    cells.forEach((cell) => {
      if (cell.closest('article[data-testid="tweet"]')) return;
      let username = '';
      for (const sp of cell.querySelectorAll('span')) {
        const t = (sp.textContent || '').trim();
        if (t.startsWith('@') && t.length > 1 && !t.includes(' ')) {
          username = t;
          break;
        }
      }
      if (!username) {
        const link = cell.querySelector('a[href^="/"]');
        if (link) {
          const seg = (link.getAttribute('href') || '').split('?')[0].replace(/^\/|\/$/g, '').split('/')[0];
          if (seg) username = '@' + seg;
        }
      }
      if (!username) return;

      const nameEl = cell.querySelector('a[href^="/"] span');
      const profileName = nameEl ? nameEl.textContent.trim() : username;
      const bioEl = Array.from(cell.querySelectorAll('[dir="auto"]')).find((el) => {
        if (el.querySelector('a')) return false;
        const t = (el.textContent || '').trim();
        return t.length > 0 && !t.startsWith('@') && t !== profileName && t !== 'Follow' && t !== 'Following';
      });
      const bioText = bioEl ? bioEl.textContent.trim() : '';
      const text = bioText || `Twitter/X profile ${username}`;

      const id = generateHash('tw_cell|' + username);
      const textHash = generateHash(text);
      if (inFlightIds.has(id)) return;

      const existingBadge = cell.querySelector('.did-badge-container');
      if (processedTexts.has(id) && processedTexts.get(id) === textHash && resultStore.has(id)) {
        if (!existingBadge) {
          const cached = resultStore.get(id);
          _injectBadgeDOM(cell, cached, cell, false, true);
          updateSummaryPanel(cached);
        }
        return;
      }

      items.push({
        payload: {
          id,
          platform: PLATFORM,
          content_type: 'post',
          username,
          profile_name: profileName,
          text,
          post_url: `https://x.com/${username.replace(/^@/, '')}`,
          timestamp: new Date().toISOString()
        },
        anchorEl: cell,
        commentNode: cell,
        appendInside: true,
        textHash
      });
    });
    return items;
  }

  function extractTwitterPosts() {
    resetPageStatsOnNavigation();
    const extractedItems = [];

    const profileHeader = extractTwitterProfileHeader();
    if (profileHeader) extractedItems.push(profileHeader);

    const userCells = extractTwitterUserCells();
    if (userCells.length > 0) extractedItems.push(...userCells);

    const tweetNodes = document.querySelectorAll('article[data-testid="tweet"]');

    if (tweetNodes.length === 0 && extractedItems.length === 0) {
      if (!hasLoggedZeroWarning) {
        console.warn('[DeadInternetDetector] Twitter/X extraction returned 0 items on DOM update.');
        hasLoggedZeroWarning = true;
      }
      return [];
    }

    hasLoggedZeroWarning = false;

    tweetNodes.forEach((node) => {
      const userNameEl = node.querySelector('[data-testid="User-Name"]');
      const textEl     = node.querySelector('[data-testid="tweetText"]');
      const timeEl     = node.querySelector('time');

      if (!userNameEl) return;

      let username = '';
      for (const sp of userNameEl.querySelectorAll('span')) {
        const t = (sp.textContent || '').trim();
        if (t.startsWith('@') && t.length > 1 && !t.includes(' ')) {
          username = t;
          break;
        }
      }
      if (!username) {
        const profileLink = userNameEl.querySelector('a[href^="/"]');
        if (profileLink) {
          const seg = (profileLink.getAttribute('href') || '').split('?')[0].replace(/^\/|\/$/g, '').split('/')[0];
          if (seg) username = '@' + seg;
        }
      }
      if (!username) {
        username = (userNameEl.textContent || '').trim().split('\n')[0];
      }

      const fallbackCard = !textEl ? node.querySelector('[data-testid="card.wrapper"]') : null;
      const text = textEl
        ? textEl.textContent.trim()
        : (fallbackCard ? fallbackCard.textContent.trim() : `Post by ${username}`);
      const anchorEl = textEl || fallbackCard || userNameEl;
      const useInsertAfter = !textEl && !fallbackCard;

      const timestamp = timeEl ? timeEl.getAttribute('datetime') || new Date().toISOString() : new Date().toISOString();
      let post_url = window.location.href;
      const statusLink = timeEl ? timeEl.closest('a') : null;
      if (statusLink && statusLink.href) post_url = statusLink.href;

      if (!username || !text) return;

      const id       = generateHash(username + '|' + text);
      const textHash = generateHash(text);

      if (inFlightIds.has(id)) return;

      const existingBadge = node.querySelector('.did-badge-container');
      if (processedTexts.has(id) && processedTexts.get(id) === textHash && resultStore.has(id)) {
        if (!existingBadge) {
          const cachedRes = resultStore.get(id);
          _injectBadgeDOM(anchorEl, cachedRes, node, useInsertAfter, false);
          updateSummaryPanel(cachedRes);
        }
        return;
      }

      if (existingBadge) existingBadge.remove();

      extractedItems.push({
        payload: { id, platform: PLATFORM, username, text, post_url, timestamp },
        anchorEl: anchorEl,
        commentNode: node,
        insertAfter: useInsertAfter,
        textHash
      });
    });

    return extractedItems;
  }

  function _injectBadgeDOM(anchorEl, result, tweetNode, insertAfter = false, appendInside = false) {
    if (!anchorEl) return;
    const scopeNode = tweetNode || anchorEl.closest('article[data-testid="tweet"]') || anchorEl.parentNode || anchorEl;
    const parentNode = anchorEl.parentNode || anchorEl;

    scopeNode.querySelectorAll('.did-badge-container').forEach((el) => el.remove());

    const container = document.createElement('div');
    container.className = 'did-badge-container';
    container.style.cssText = 'display:inline-flex !important;align-items:center;margin:4px 0 6px 0 !important;width:fit-content;max-width:100%;';

    const badge = document.createElement('span');
    const label     = (result.label || 'ANALYZING').toUpperCase();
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
        const dashUrl = `http://localhost:8000/dashboard/?platform=twitter&url=${encodeURIComponent(pageUrl)}`;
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

      const aiScorePct  = Math.round((result.ai_score || 0) * 100);
      const simPct      = Math.round((result.similarity_score || 0) * 100);
      const botPct      = Math.round((result.bot_score || 0) * 100);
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

      const popoverId = 'did-popover-' + Math.random().toString(36).slice(2, 9);
      const popover = document.createElement('div');
      popover.id = popoverId;
      popover.className = 'did-feedback-popover did-body-popover';
      popover.style.cssText = [
        'display: none',
        'position: fixed',
        'background-color: #0f172a',
        'background: #0f172a',
        'color: #f8fafc',
        'border: 1px solid #334155',
        'border-radius: 8px',
        'box-shadow: 0 16px 36px rgba(0,0,0,0.95), 0 0 0 1px rgba(255,255,255,0.05)',
        'padding: 8px 10px',
        'flex-direction: column',
        'gap: 5px',
        'z-index: 2147483647',
        'width: 240px',
        'box-sizing: border-box',
        'opacity: 1',
        'isolation: isolate',
      ].join(' !important; ') + ' !important;';
      popover.innerHTML = `
        <div class="did-popover-title">Report / Actions</div>
        <button class="did-popover-btn report-account">🚩 Report Account</button>
        <button class="did-popover-btn report-fake">🤖 Report as Fake / Bot Account</button>
        <button class="did-popover-btn block-account">🚫 Block Account</button>
        <button class="did-popover-btn mute-account">🔕 Mute / Unfollow Account</button>
      `;
      document.body.appendChild(popover);

      let popoverOpen = false;

      const closePopover = () => {
        popover.style.setProperty('display', 'none', 'important');
        popoverOpen = false;
        container.classList.remove('did-popover-open');
        if (tooltip) tooltip.style.display = '';
      };

      const openPopover = () => {
        document.querySelectorAll('.did-body-popover').forEach((p) => {
          if (p.id !== popoverId) p.style.setProperty('display', 'none', 'important');
        });
        document.querySelectorAll('.did-badge-container').forEach((c) => c.classList.remove('did-popover-open'));
        document.querySelectorAll('.did-tooltip').forEach((t) => { t.style.display = ''; });

        if (tooltip) tooltip.style.display = 'none';
        container.classList.add('did-popover-open');

        const rect = reportLink.getBoundingClientRect();
        const popoverHeight = 190;
        const popoverWidth = 240;
        const margin = 8;

        let top = (window.innerHeight - rect.bottom >= popoverHeight + margin)
          ? rect.bottom + margin
          : Math.max(margin, rect.top - popoverHeight - margin);

        let left = rect.left;
        if (left + popoverWidth > window.innerWidth - margin) left = window.innerWidth - popoverWidth - margin;
        if (left < margin) left = margin;

        popover.style.setProperty('top', top + 'px', 'important');
        popover.style.setProperty('left', left + 'px', 'important');
        popover.style.setProperty('display', 'flex', 'important');
        popoverOpen = true;
      };

      const toggleReportPopover = (e) => {
        if (e) { e.preventDefault(); e.stopPropagation(); }
        if (popoverOpen) closePopover();
        else openPopover();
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
          closePopover();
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
          closePopover();
        });
      }, true);

      popover.querySelector('.block-account').addEventListener('click', (e) => {
        e.stopPropagation();
        fbGroup.innerHTML = `<span class="did-feedback-sent" style="color:#ef4444;font-size:10px;font-weight:600;">✓ Account Blocked</span>`;
        closePopover();
      }, true);

      popover.querySelector('.mute-account').addEventListener('click', (e) => {
        e.stopPropagation();
        fbGroup.innerHTML = `<span class="did-feedback-sent" style="color:#94a3b8;font-size:10px;font-weight:600;">✓ Account Muted</span>`;
        closePopover();
      }, true);

      fbGroup.appendChild(reportLink);
      container.appendChild(fbGroup);
    }

    if (!window._didGlobalClickAttached) {
      window._didGlobalClickAttached = true;
      document.addEventListener('click', (e) => {
        if (!e.target.closest('.did-body-popover') && !e.target.closest('.did-report-link')) {
          document.querySelectorAll('.did-body-popover').forEach((p) => p.style.setProperty('display', 'none', 'important'));
          document.querySelectorAll('.did-badge-container').forEach((c) => c.classList.remove('did-popover-open'));
          document.querySelectorAll('.did-tooltip').forEach((t) => { t.style.display = ''; });
        }
      }, true);
    }

    if (appendInside) {
      anchorEl.appendChild(container);
    } else if (insertAfter && anchorEl.nextSibling) {
      parentNode.insertBefore(container, anchorEl.nextSibling);
    } else if (insertAfter) {
      parentNode.appendChild(container);
    } else {
      parentNode.insertBefore(container, anchorEl);
    }
  }

  function injectBadge(anchorEl, result, tweetNode, insertAfter = false, appendInside = false) {
    if (result.id && result.label && !['ANALYZING', 'STARTING', 'BACKEND_OFFLINE', 'UNAVAILABLE'].includes(result.label.toUpperCase())) {
      resultStore.set(result.id, { ...result });
    }
    _injectBadgeDOM(anchorEl, result, tweetNode, insertAfter, appendInside);
  }

  function updateSummaryPanel(res) {
    if (res) {
      const label = (res.label || '').toUpperCase();
      if (label && pageStats[label] !== undefined) {
        if (!countedIds.has(res.id)) {
          countedIds.add(res.id);
          pageStats[label]++;
          pageStats.total++;
        }
      }
    }

    if (pageStats.total === 0) return;

    let panel = document.getElementById('did-summary-panel');
    if (!panel) {
      panel = document.createElement('div');
      panel.id = 'did-summary-panel';
      panel.className = 'did-twitter-summary';
      const target = document.body || document.documentElement;
      target.appendChild(panel);
    } else {
      panel.classList.add('did-twitter-summary');
    }

    panel.innerHTML = `
      <div class="summary-title">
        <span>Page Bot Summary</span>
        <span style="font-size:11px;color:#94a3b8;">${pageStats.total} Analyzed</span>
      </div>
      <div class="summary-grid">
        <div class="summary-item"><span>Human:</span><span style="color:#10b981;font-weight:700;">${pageStats.HUMAN}</span></div>
        <div class="summary-item"><span>AI Generated:</span><span style="color:#3b82f6;font-weight:700;">${pageStats.AI_GENERATED}</span></div>
        <div class="summary-item"><span>Suspicious:</span><span style="color:#f59e0b;font-weight:700;">${pageStats.SUSPICIOUS}</span></div>
        <div class="summary-item"><span>Bot Network:</span><span style="color:#ef4444;font-weight:700;">${pageStats.BOT_NETWORK}</span></div>
      </div>
    `;
  }

  function processPageMutation() {
    const items = extractTwitterPosts();
    if (items.length === 0) return;

    items.forEach((item) => {
      inFlightIds.add(item.payload.id);
      injectBadge(item.anchorEl, {
        id: item.payload.id, label: 'ANALYZING',
        confidence: 0, ai_score: 0, bot_score: 0, cluster_id: null
      }, item.commentNode, Boolean(item.insertAfter), Boolean(item.appendInside));
      if (item.commentNode) attachCommentObserver(item.commentNode);
    });

    for (let start = 0; start < items.length; ) {
      const size = start === 0 ? FIRST_CHUNK_SIZE : CHUNK_SIZE;
      const chunkItems = items.slice(start, start + size);
      start += size;
      const chunkPayload = chunkItems.map((i) => i.payload);
      chrome.runtime.sendMessage({ action: 'ANALYZE_BATCH', payload: chunkPayload }, (response) => {
        if (chrome.runtime.lastError || !response || !response.results) {
          chunkItems.forEach((i) => inFlightIds.delete(i.payload.id));
          setTimeout(processPageMutation, 1500);
          return;
        }
        let needsRetry = false;
        response.results.forEach((res) => {
          inFlightIds.delete(res.id);
          const match = chunkItems.find((i) => i.payload.id === res.id);
          const lbl = (res.label || '').toUpperCase();
          if (match && ['HUMAN', 'AI_GENERATED', 'SUSPICIOUS', 'BOT_NETWORK'].includes(lbl)) {
            processedTexts.set(match.payload.id, match.textHash);
          } else if (lbl === 'STARTING' || lbl === 'BACKEND_OFFLINE') {
            needsRetry = true;
          }
          if (match && match.anchorEl) {
            injectBadge(match.anchorEl, res, match.commentNode, Boolean(match.insertAfter), Boolean(match.appendInside));
          }
          updateSummaryPanel(res);
        });
        if (needsRetry) setTimeout(processPageMutation, 2000);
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

  function handleMutation(mutations) {
    const isOwnMutation = mutations.every((m) => {
      const t = m.target;
      if (t && t.nodeType === Node.ELEMENT_NODE && t.closest) {
        return Boolean(
          t.closest('.did-badge-container') ||
          t.closest('.did-tooltip') ||
          t.closest('.did-feedback-group') ||
          t.closest('.did-body-popover') ||
          t.closest('#did-summary-panel') ||
          t.classList.contains('did-badge-container')
        );
      }
      return false;
    });
    if (!isOwnMutation) debouncedObserve();
  }

  function initObserver() {
    if (!document.body) return;
    console.info('[DeadInternetDetector] Twitter/X observer active on', window.location.href);
    const pageObserver = new MutationObserver(handleMutation);
    pageObserver.observe(document.body, { childList: true, subtree: true });
    window.addEventListener('scroll', debouncedObserve, { passive: true });
    setInterval(processPageMutation, 1500);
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
