// Dead Internet Detector - Instagram Content Script Adapter (Fast Parallel Chunking + Modern IG DOM)

(function () {
  'use strict';

  const PLATFORM = 'instagram';
  const processedTexts = new Map();
  const resultStore = new Map();
  const countedIds = new Set();
  const inFlightIds = new Set();
  const FIRST_CHUNK_SIZE = 8;
  const CHUNK_SIZE = 20;
  let mutationTimeout = null;
  let lastUrl = window.location.href;
  let currentUrl = window.location.href;

  const pageStats = {
    HUMAN: 0,
    AI_GENERATED: 0,
    SUSPICIOUS: 0,
    BOT_NETWORK: 0,
    UNAVAILABLE: 0,
    total: 0
  };

  const IG_RESERVED_PATHS = new Set([
    'explore', 'reels', 'reel', 'stories', 'direct', 'accounts',
    'p', 'tv', 'audio', 'tags', 'locations', 'about', 'legal', 'privacy'
  ]);

  const IG_UI_NOISE_RE = /^(?:reply|like|likes|liked|see translation|view all \d+ replies|view replies|hide replies|edited|pinned|author|follow|following|requested|verified|\d+\s*[smhdw]|\d+\s+likes?)$/i;

  function generateHash(str) {
    let hash = 0;
    for (let i = 0; i < str.length; i++) {
      hash = (hash << 5) - hash + str.charCodeAt(i);
      hash |= 0;
    }
    return 'ig_' + Math.abs(hash).toString(36);
  }

  function parseCount(element) {
    if (!element) return null;
    const titleEl = element.getAttribute('title') ? element : element.querySelector('[title]');
    if (titleEl && titleEl.getAttribute('title')) {
      const rawTitle = titleEl.getAttribute('title').replace(/,/g, '').trim();
      const parsedTitle = parseInt(rawTitle, 10);
      if (!isNaN(parsedTitle)) return parsedTitle;
    }

    const text = (element.textContent || '').trim().replace(/,/g, '');
    const numMatch = text.match(/([\d.]+)\s*([kKmMbB]?)/);
    if (!numMatch) return null;

    let val = parseFloat(numMatch[1]);
    if (isNaN(val)) return null;

    const unit = numMatch[2].toUpperCase();
    if (unit === 'K') val *= 1000;
    else if (unit === 'M') val *= 1000000;
    else if (unit === 'B') val *= 1000000000;

    return Math.round(val);
  }

  function isOwnElement(el) {
    if (!el || !el.closest) return false;
    return Boolean(
      el.closest('.did-badge-container') ||
      el.closest('.did-feedback-group') ||
      el.closest('.did-fake-account-tag') ||
      el.closest('.did-tooltip') ||
      el.closest('#did-summary-panel') ||
      el.classList.contains('did-badge') ||
      el.classList.contains('did-fake-account-tag')
    );
  }

  function cleanInstagramText(rawText, username) {
    if (!rawText) return '';
    let txt = rawText.replace(/\s+/g, ' ').trim();
    if (username) {
      const escaped = username.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
      txt = txt.replace(new RegExp(`^@?${escaped}\\s*[:·•-]?\\s*`, 'i'), '');
    }
    txt = txt
      .replace(/\b(?:See translation|View all \d+ (?:replies|comments)|View \d+ replies|View replies|Hide replies|Add a comment\.{0,3}|Original audio)\b/gi, '')
      .replace(/\b\d+\s+likes?\b/gi, '')
      .replace(/\s+\bReply\b\s*$/i, '')
      .trim();
    if (/^(?:liked by\b|and \d+ others$|more$|less$)/i.test(txt)) return '';
    return IG_UI_NOISE_RE.test(txt) ? '' : txt;
  }

  function extractUsernameFromHref(href) {
    if (!href || !href.startsWith('/')) return '';
    const cleanHref = href.split('?')[0].split('#')[0];
    const parts = cleanHref.replace(/^\/|\/$/g, '').split('/').filter(Boolean);
    if (parts.length !== 1) return '';
    const candidate = parts[0].replace(/^@/, '');
    if (!candidate || IG_RESERVED_PATHS.has(candidate.toLowerCase())) return '';
    return candidate;
  }

  function resetPageStatsOnNavigation() {
    if (window.location.href !== currentUrl) {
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

  function extractInstagramProfile() {
    const pathParts = window.location.pathname.split('/').filter(Boolean);
    if (pathParts.length === 0) return null;

    const potentialUsername = pathParts[0];
    if (IG_RESERVED_PATHS.has(potentialUsername.toLowerCase())) return null;

    const header = document.querySelector('main header') || document.querySelector('header');
    if (!header) return null;

    const usernameEl = header.querySelector('h2, h1');
    const username = (usernameEl ? usernameEl.textContent.trim() : potentialUsername).replace(/^@/, '');
    if (!username) return null;

    const followerLink = header.querySelector('a[href*="/followers"]');
    const followingLink = header.querySelector('a[href*="/following"]');

    let postsCount = null;
    let followers = followerLink ? parseCount(followerLink) : null;
    let following = followingLink ? parseCount(followingLink) : null;

    header.querySelectorAll('ul li, section div[role="button"], section a').forEach((el) => {
      const t = (el.textContent || '').toLowerCase();
      if (t.includes('post') && postsCount === null) postsCount = parseCount(el);
      else if (t.includes('follower') && followers === null) followers = parseCount(el);
      else if (t.includes('following') && following === null) following = parseCount(el);
    });

    let profileName = '';
    const nameCandidates = header.querySelectorAll('section > div:last-child span, header section h1:not([role="link"]), header h2 + span, header span[dir="auto"]');
    for (const el of nameCandidates) {
      if (isOwnElement(el)) continue;
      const t = (el.textContent || '').trim();
      const lower = t.toLowerCase();
      if (
        t &&
        t !== username &&
        !lower.includes('follower') &&
        !lower.includes('following') &&
        !lower.includes('post') &&
        !lower.startsWith('followed by')
      ) {
        profileName = t;
        break;
      }
    }

    let hasDefaultPfp = false;
    const pfpImg = header.querySelector('img[alt*="profile picture" i], header img');
    if (pfpImg) {
      const src = (pfpImg.getAttribute('src') || '').toLowerCase();
      if (!src || src.includes('44884218_345707102884563') || src.includes('default') || src.includes('anonymous')) {
        hasDefaultPfp = true;
      }
    }

    const headerText = (header.textContent || '');
    const mainText = (document.querySelector('main')?.textContent || '');
    const isPrivate = headerText.includes('This account is private') ||
                      mainText.includes('This account is private') ||
                      header.querySelector('svg[aria-label*="Private" i]') !== null;

    let bioText = '';
    header.querySelectorAll('section > div > span, header h1 + span, header div[style*="line-height"], header span[dir="auto"]').forEach((b) => {
      if (isOwnElement(b)) return;
      if (b.closest('a[href*="/followers"], a[href*="/following"], ul')) return;
      const candidate = (b.textContent || '').trim();
      const lower = candidate.toLowerCase();
      if (
        !candidate ||
        candidate === username ||
        candidate === profileName ||
        lower.startsWith('followed by') ||
        /^\d[\d,.kmb]*\s*(posts?|followers?|following)$/i.test(candidate)
      ) {
        return;
      }
      if (candidate.length > bioText.length) bioText = candidate;
    });

    const payloadText = bioText || (isPrivate ? `Private Instagram profile for @${username}` : `Instagram profile for @${username}`);
    const id = 'ig_profile_' + username;
    const textHash = generateHash(payloadText + '|' + followers + '|' + following + '|' + postsCount);
    const anchorEl = usernameEl || header.querySelector('section > div:first-child') || header;

    if (inFlightIds.has(id)) return null;

    const hasBadge = anchorEl.parentNode && anchorEl.parentNode.querySelector('.did-badge-container');
    if (anchorEl.getAttribute('data-did-analyzed') === id && hasBadge && resultStore.has(id)) {
      return null;
    }

    return {
      payload: {
        id,
        platform: PLATFORM,
        username,
        text: payloadText,
        post_url: window.location.href,
        timestamp: new Date().toISOString(),
        followers: followers,
        following: following,
        posts_count: postsCount,
        profile_name: profileName,
        has_default_pfp: hasDefaultPfp
      },
      anchorEl: anchorEl,
      isProfile: true,
      textHash: textHash
    };
  }

  function extractBestCommentText(node, authorEl, username) {
    const isArticle = node.tagName === 'ARTICLE';
    const spans = Array.from(node.querySelectorAll('span[dir="auto"], h1, span'));
    const textCandidates = spans.filter((s) => {
      if (authorEl.contains(s) || isOwnElement(s)) return false;
      if (s.closest('time, button, a[href*="/liked_by"], a[href*="/comments"]')) return false;
      if (isArticle && s.closest('ul, li')) return false;
      const t = cleanInstagramText(s.textContent || '', username);
      return t.length > 0;
    });

    const bestSpan = textCandidates.reduce((best, s) => {
      const curLen = cleanInstagramText(s.textContent || '', username).length;
      const bestLen = best ? cleanInstagramText(best.textContent || '', username).length : 0;
      return curLen > bestLen ? s : best;
    }, null);

    if (bestSpan) {
      const cleaned = cleanInstagramText(bestSpan.textContent || '', username);
      if (cleaned) return cleaned;
    }

    if (isArticle) return '';

    const clone = node.cloneNode(true);
    clone.querySelectorAll('.did-badge-container, .did-feedback-group, .did-report-link, .did-fake-account-tag, .did-tooltip, time, button, svg').forEach((b) => b.remove());
    return cleanInstagramText(clone.textContent || '', username);
  }

  function findSingleCommentContainer(timeEl) {
    const direct = timeEl.closest('li, div[role="listitem"]');
    if (direct) return direct;
    let cur = timeEl.parentElement;
    let best = cur;
    for (let depth = 0; depth < 5 && cur && cur.tagName !== 'ARTICLE' && cur.tagName !== 'MAIN' && cur.tagName !== 'BODY'; depth++) {
      if (cur.querySelectorAll('time[datetime]').length > 1) break;
      best = cur;
      cur = cur.parentElement;
    }
    return best;
  }

  function extractInstagramPostsAndComments() {
    resetPageStatsOnNavigation();

    const candidateNodes = new Set();

    // 1. Legacy & list-based comments
    document.querySelectorAll('li, article div[role="button"]').forEach((node) => {
      if (!isOwnElement(node)) candidateNodes.add(node);
    });

    // 2. Modern div-based comments (dialog / post / reels comment drawers anchored by <time datetime>)
    document.querySelectorAll('time[datetime]').forEach((timeEl) => {
      const row = findSingleCommentContainer(timeEl);
      if (row && !isOwnElement(row)) candidateNodes.add(row);
    });

    // 3. Feed / Explore / Modal post captions (<article> blocks)
    document.querySelectorAll('article').forEach((article) => {
      if (!isOwnElement(article)) candidateNodes.add(article);
    });

    const extractedItems = [];
    const seenNodeIds = new Set();

    candidateNodes.forEach((node) => {
      if (isOwnElement(node)) return;

      const isArticle = node.tagName === 'ARTICLE';
      const authorLinks = Array.from(node.querySelectorAll('a[href^="/"]')).filter(
        (a) => !isOwnElement(a) && extractUsernameFromHref(a.getAttribute('href') || '') !== ''
      );
      if (authorLinks.length === 0) return;

      // Prefer the text username link (no <img>/<canvas>) over the avatar link so the badge sits next to the username
      const textAuthorEl = authorLinks.find((a) => !a.querySelector('img, canvas') && (a.textContent || '').trim().length > 0);
      const authorEl = textAuthorEl || authorLinks[0];

      const username = extractUsernameFromHref(authorEl.getAttribute('href') || '');
      if (!username) return;

      const timeEl = node.querySelector('time[datetime]');
      if (!isArticle && !timeEl && node.tagName !== 'LI') return;

      const timestamp = timeEl ? timeEl.getAttribute('datetime') : new Date().toISOString();
      const text = extractBestCommentText(node, authorEl, username);
      if (!text || text.length < 1) return;

      const post_url = window.location.href;
      const id = generateHash((isArticle ? 'post|' : 'cmt|') + username + '|' + text);
      if (seenNodeIds.has(id)) return;
      seenNodeIds.add(id);

      const textHash = generateHash(text);

      if (inFlightIds.has(id)) return;

      const hasBadge = node.querySelector('.did-badge-container');
      if (node.getAttribute('data-did-analyzed') === id && hasBadge && resultStore.has(id)) return;

      if (processedTexts.has(id) && processedTexts.get(id) === textHash && resultStore.has(id)) {
        if (!hasBadge) {
          _injectBadgeDOM(authorEl, resultStore.get(id), false, node);
        }
        return;
      }
      if (hasBadge) hasBadge.remove();

      extractedItems.push({
        payload: {
          id,
          platform: PLATFORM,
          content_type: isArticle ? 'post' : 'comment',
          username,
          text,
          post_url,
          timestamp,
          followers: null,
          following: null
        },
        anchorEl: authorEl,
        commentNode: node,
        isProfile: false,
        textHash: textHash
      });
    });

    // 4. Followers / Following / Suggested / Search Profile rows
    document.querySelectorAll('div[role="dialog"] a[href^="/"], main section a[href^="/"]').forEach((linkEl) => {
      if (isOwnElement(linkEl) || linkEl.querySelector('img, canvas')) return;
      const username = extractUsernameFromHref(linkEl.getAttribute('href') || '');
      if (!username) return;
      const row = linkEl.closest('div[role="listitem"], li') || linkEl.parentElement?.parentElement?.parentElement;
      if (!row || isOwnElement(row)) return;
      if (row.querySelector('time[datetime]') || row.closest('article') || row.closest('header')) return;

      const id = 'ig_profile_row_' + username;
      if (seenNodeIds.has(id) || inFlightIds.has(id)) return;
      seenNodeIds.add(id);

      const hasBadge = row.querySelector('.did-badge-container');
      const rowText = (row.textContent || '').replace(/\s+/g, ' ').trim();
      const cleanSub = cleanInstagramText(rowText.replace(new RegExp(`\\b${username}\\b`, 'i'), ''), username)
        .replace(/\b(?:Follow|Following|Requested|Remove)\b/gi, '')
        .trim();
      const payloadText = cleanSub || `Instagram profile for @${username}`;
      const textHash = generateHash(payloadText);

      if (processedTexts.has(id) && processedTexts.get(id) === textHash && resultStore.has(id)) {
        if (!hasBadge) _injectBadgeDOM(linkEl, resultStore.get(id), false, row);
        return;
      }
      if (hasBadge) hasBadge.remove();

      extractedItems.push({
        payload: {
          id,
          platform: PLATFORM,
          content_type: 'comment',
          username,
          profile_name: cleanSub || username,
          text: payloadText,
          post_url: window.location.href,
          timestamp: new Date().toISOString(),
          followers: null,
          following: null
        },
        anchorEl: linkEl,
        commentNode: row,
        isProfile: true,
        textHash
      });
    });

    return extractedItems;
  }

  function _injectBadgeDOM(anchorEl, result, startPoll, commentNode) {
    if (!anchorEl) return;

    const parentNode = commentNode || anchorEl.parentNode || anchorEl;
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
      displayText = `BOT NETWORK (${confPct}%)`;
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
        const dashUrl = `http://localhost:8000/dashboard/?platform=instagram&url=${encodeURIComponent(pageUrl)}`;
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
        <div class="did-tooltip-row"><span>Engine Pipeline:</span><span>Stg2:${stage2Method} | Stg3:${stage3Method}</span></div>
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

    if (anchorEl.parentNode) anchorEl.parentNode.insertBefore(container, anchorEl.nextSibling);
    else if (parentNode.prepend) parentNode.prepend(container);
    else parentNode.appendChild(container);

    if (label !== 'ANALYZING') {
      if (commentNode && commentNode.setAttribute) commentNode.setAttribute('data-did-analyzed', result.id);
      if (anchorEl && anchorEl.setAttribute) anchorEl.setAttribute('data-did-analyzed', result.id);
    }
  }

  function injectBadge(anchorEl, result, startPoll = false, commentNode = null) {
    const lbl = (result.label || '').toUpperCase();
    if (result.id && ['HUMAN', 'AI_GENERATED', 'SUSPICIOUS', 'BOT_NETWORK'].includes(lbl)) {
      resultStore.set(result.id, { ...result });
    }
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
    resetPageStatsOnNavigation();
    const itemsToAnalyze = [];

    const profileItem = extractInstagramProfile();
    if (profileItem) {
      const id = profileItem.payload.id;
      const hasBadge = profileItem.anchorEl.parentNode && profileItem.anchorEl.parentNode.querySelector('.did-badge-container');
      const isAlreadyAnalyzed = profileItem.anchorEl.getAttribute('data-did-analyzed') === id;

      if (!isAlreadyAnalyzed && (!processedTexts.has(id) || processedTexts.get(id) !== profileItem.textHash)) {
        processedTexts.set(id, profileItem.textHash);
        itemsToAnalyze.push(profileItem);
      } else if (!hasBadge && resultStore.has(id)) {
        _injectBadgeDOM(profileItem.anchorEl, resultStore.get(id), false);
      }
    }

    const commentItems = extractInstagramPostsAndComments();
    if (commentItems.length > 0) {
      commentItems.forEach((item) => itemsToAnalyze.push(item));
    }

    if (itemsToAnalyze.length === 0) return;

    itemsToAnalyze.forEach((item) => {
      inFlightIds.add(item.payload.id);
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

    for (let start = 0; start < itemsToAnalyze.length; ) {
      const size = start === 0 ? FIRST_CHUNK_SIZE : CHUNK_SIZE;
      const chunkItems = itemsToAnalyze.slice(start, start + size);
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
            injectBadge(match.anchorEl, res, false, match.commentNode);
            updateSummaryPanel(res);
          }
        });
        if (needsRetry) setTimeout(processPageMutation, 2000);
      });
    }
  }

  const watchedNodes = new WeakSet();

  function attachCommentObserver(node) {
    if (watchedNodes.has(node)) return;
    watchedNodes.add(node);
    const obs = new MutationObserver(handleMutation);
    obs.observe(node, { characterData: true, subtree: true });
  }

  function debouncedObserve() {
    if (window.location.href !== lastUrl) {
      lastUrl = window.location.href;
      resetPageStatsOnNavigation();
    }
    if (mutationTimeout) clearTimeout(mutationTimeout);
    mutationTimeout = setTimeout(processPageMutation, 25);
  }

  function handleMutation(mutations) {
    const isOurMutation = mutations.every((m) => {
      const target = m.target;
      if (target && target.nodeType === Node.ELEMENT_NODE) {
        return isOwnElement(target) || target.classList.contains('did-badge-container');
      }
      return false;
    });

    if (isOurMutation) return;
    debouncedObserve();
  }

  function initObserver() {
    if (!document.body) return;
    const pageObserver = new MutationObserver(handleMutation);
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
