// Dead Internet Detector - Flipkart Content Script Adapter (Fast Parallel Queue)

(function () {
  'use strict';

  const PLATFORM = 'flipkart';
  const selectors = window.FlipkartSelectors;
  const common = window.DIDCommon;

  if (!selectors || !common) {
    console.error('[DID] flipkart.js: Missing FlipkartSelectors or DIDCommon module.');
    return;
  }

  const dedupe = new common.Deduplicator();
  let currentUrl = window.location.href;

  const pageStats = {
    HUMAN: 0,
    AI_GENERATED: 0,
    SUSPICIOUS: 0,
    BOT_NETWORK: 0,
    UNAVAILABLE: 0,
    total: 0
  };

  function resetOnNavigation() {
    if (window.location.href !== currentUrl) {
      currentUrl = window.location.href;
      dedupe.reset();
      pageStats.HUMAN = pageStats.AI_GENERATED = pageStats.SUSPICIOUS = pageStats.BOT_NETWORK = pageStats.UNAVAILABLE = pageStats.total = 0;
      const oldBanner = document.getElementById('did-product-summary-host');
      if (oldBanner) oldBanner.remove();
    }
  }

  window.addEventListener('popstate', resetOnNavigation);
  window.addEventListener('pushstate', resetOnNavigation);
  window.addEventListener('replaceState', resetOnNavigation);

  const batchQueue = new common.BatchQueue({
    platform: PLATFORM,
    debounceMs: 30,
    batchSize: 10,
    onResults: (results, sentItems) => {
      results.forEach(res => {
        const item = sentItems.find(i => i.payload.id === res.id);
        if (item) {
          dedupe.markProcessed(res.id, item.payload.text, res);
          common.ShadowBadgeRenderer.renderBadge(item.anchorEl, res);
          if (!dedupe.countedIds?.has(res.id)) {
            dedupe.countedIds.add(res.id);
            const label = (res.label || res.tier || '').toUpperCase();
            if (label === 'HUMAN') pageStats.HUMAN++;
            else if (label === 'AI_GENERATED') pageStats.AI_GENERATED++;
            else if (label === 'SUSPICIOUS') pageStats.SUSPICIOUS++;
            else if (label === 'BOT_NETWORK') pageStats.BOT_NETWORK++;
            else if (label === 'UNAVAILABLE' || label === 'BACKEND_OFFLINE') pageStats.UNAVAILABLE++;
            pageStats.total++;
          }
        }
      });
      updateProductSummaryBanner();
    },
    onError: (err, sentItems) => {
      console.warn('[DID-Flipkart] Error analyzing batch:', err);
      sentItems.forEach(item => {
        common.ShadowBadgeRenderer.renderBadge(item.anchorEl, {
          id: item.payload.id,
          tier: 'UNAVAILABLE',
          final_risk: 0,
          explanations: ['Backend analysis unavailable or timed out']
        });
      });
    }
  });

  function updateProductSummaryBanner() {
    const headerEl = document.querySelector(selectors.sectionHeader?.primary) ||
      (selectors.sectionHeader?.fallbacks?.reduce((found, sel) => found || document.querySelector(sel), null));
    if (headerEl && pageStats.total > 0) {
      common.ProductSummaryRenderer.renderSummaryBar(headerEl, {
        human: pageStats.HUMAN,
        ai: pageStats.AI_GENERATED,
        suspicious: pageStats.SUSPICIOUS,
        bot: pageStats.BOT_NETWORK,
        total: pageStats.total
      });
    }
  }

  function extractReviews() {
    resetOnNavigation();
    let reviewCards = Array.from(document.querySelectorAll(selectors.reviewContainer?.primary || ''));
    if (reviewCards.length === 0 && selectors.reviewContainer?.fallbacks) {
      for (const fb of selectors.reviewContainer.fallbacks) {
        reviewCards = Array.from(document.querySelectorAll(fb));
        if (reviewCards.length > 0) break;
      }
    }
    if (reviewCards.length === 0) return;

    const productId = selectors.productId?.[0] ? (document.querySelector(selectors.productId[0])?.getAttribute('content') || '') : '';
    const productName = selectors.productName?.[0] ? (document.querySelector(selectors.productName[0])?.textContent.trim() || '') : '';

    reviewCards.forEach(card => {
      let textEl = card.querySelector(selectors.text?.primary || '');
      if (!textEl && selectors.text?.fallbacks) {
        for (const fb of selectors.text.fallbacks) {
          textEl = card.querySelector(fb);
          if (textEl) break;
        }
      }
      const text = textEl ? textEl.textContent.trim() : '';
      if (!text || text.length < 5) return;

      let authorEl = card.querySelector(selectors.reviewerName?.primary || '');
      if (!authorEl && selectors.reviewerName?.fallbacks) {
        for (const fb of selectors.reviewerName.fallbacks) {
          authorEl = card.querySelector(fb);
          if (authorEl) break;
        }
      }
      const author = authorEl ? authorEl.textContent.trim() : 'Anonymous Buyer';
      const ratingVal = selectors.extractRating ? selectors.extractRating(card) : null;
      const rating = (ratingVal !== '' && ratingVal !== null && !isNaN(Number(ratingVal))) ? Number(ratingVal) : null;

      let dateEl = card.querySelector(selectors.date?.primary || '');
      if (!dateEl && selectors.date?.fallbacks) {
        for (const fb of selectors.date.fallbacks) {
          dateEl = card.querySelector(fb);
          if (dateEl) break;
        }
      }
      const timestamp = dateEl ? dateEl.textContent.trim() : new Date().toISOString();
      const certified = selectors.isCertifiedBuyer ? selectors.isCertifiedBuyer(card) : false;

      let helpfulEl = card.querySelector(selectors.helpfulCount?.primary || '');
      if (!helpfulEl && selectors.helpfulCount?.fallbacks) {
        for (const fb of selectors.helpfulCount.fallbacks) {
          helpfulEl = card.querySelector(fb);
          if (helpfulEl) break;
        }
      }
      const helpful = helpfulEl ? parseInt(helpfulEl.textContent.replace(/\D/g, ''), 10) || 0 : 0;

      if (selectors.readMoreTrigger) {
        const triggers = [];
        if (selectors.readMoreTrigger.primary) triggers.push(...Array.from(card.querySelectorAll(selectors.readMoreTrigger.primary)));
        if (selectors.readMoreTrigger.fallbacks) {
          selectors.readMoreTrigger.fallbacks.forEach(fb => {
            triggers.push(...Array.from(card.querySelectorAll(fb)));
          });
        }
        triggers.forEach(el => { if (el && typeof el.click === 'function') el.click(); });
      }

      const reviewId = common.generateHash(`${productId}|${author}|${text}`, 'flipkart');

      if (dedupe.isProcessed(reviewId, text)) {
        const cached = dedupe.getResult(reviewId);
        if (cached && !card.querySelector('.did-shadow-host')) {
          const anchor = authorEl || textEl || card;
          common.ShadowBadgeRenderer.renderBadge(anchor, cached);
        }
        return;
      }
      dedupe.markProcessed(reviewId, text);

      const anchorEl = authorEl || textEl || card;

      common.ShadowBadgeRenderer.renderBadge(anchorEl, {
        id: reviewId,
        tier: 'ANALYZING',
        final_risk: 0,
        explanations: ['Evaluating review heuristics & SBERT similarity...']
      }, { stage1: true });

      const payload = {
        id: reviewId,
        platform: PLATFORM,
        content_type: 'review',
        text: text,
        author_handle: author,
        rating: rating,
        timestamp: timestamp,
        product_id: productId || null,
        product_name: productName || null,
        verified_purchase: certified,
        helpful_count: helpful,
        post_url: window.location.href
      };

      batchQueue.add({ payload, anchorEl, cardNode: card });
    });

    if (productId && pageStats.total === 0) {
      chrome.runtime.sendMessage({ action: 'GET_PRODUCT_SUMMARY', platform: PLATFORM, productId }, resp => {
        if (resp && resp.success && resp.summary) {
          const s = resp.summary;
          pageStats.HUMAN = s.human_count || 0;
          pageStats.AI_GENERATED = s.ai_generated_count || 0;
          pageStats.SUSPICIOUS = s.suspicious_count || 0;
          pageStats.BOT_NETWORK = s.bot_network_count || 0;
          pageStats.total = s.total_reviews || 0;
          updateProductSummaryBanner();
        }
      });
    }
  }

  const domObserver = new common.DOMObserver(extractReviews, 40);

  document.addEventListener('click', e => {
    const btn = e.target.closest(selectors.pagination?.primary || '') ||
      (selectors.pagination?.fallbacks?.reduce((found, sel) => found || e.target.closest(sel), null));
    if (btn) {
      setTimeout(extractReviews, 300);
      setTimeout(extractReviews, 1000);
    }
  }, true);

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => domObserver.start());
  } else {
    domObserver.start();
  }
})();
