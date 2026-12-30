// Flipkart DOM selectors – loaded as a plain content script (no ES module export).
// flipkart.js reads window.FlipkartSelectors.
// Selector objects use { primary, fallbacks } shape consumed by flipkart.js.
// PRIMARY approach: heuristic walk from "Certified Buyer" / star-rating / "Read more"
// markers up to the repeating review container.  CSS selectors are HINTS only.

(function () {
  'use strict';

  // ── Heuristic review-card finder ──────────────────────────────────────────
  // Walk up from a known landmark (star SVG, "Certified Buyer" text, "more" link)
  // to the smallest ancestor that contains all review fields.
  function _walkUpToCard(el, maxDepth) {
    if (!el) return null;
    for (let i = 0; i < maxDepth; i++) {
      el = el.parentElement;
      if (!el) return null;
      // A review card reliably has at least one of these inside it
      const hasRating  = !!el.querySelector('[aria-label*="star"], [aria-label*="Star"]');
      const hasText    = el.textContent && el.textContent.trim().length > 20;
      const hasAuthor  = !!el.querySelector('[class*="css-1"][dir="auto"]');
      if (hasRating && hasText && hasAuthor) return el;
    }
    return null;
  }

  // ── Rating extractor (called per card) ───────────────────────────────────
  function extractRating(card) {
    // Try aria-label first: "4 Stars", "4.5 Stars"
    const ratingEl = card.querySelector('[aria-label*="star"], [aria-label*="Star"]');
    if (ratingEl) {
      const m = (ratingEl.getAttribute('aria-label') || '').match(/(\d+(\.\d+)?)/);
      if (m) return parseFloat(m[1]);
    }
    // Fall back: look for a coloured number (green for positive ratings)
    const colorEl = card.querySelector('[style*="rgb(14, 119, 45)"], [style*="rgb(0, 128, 0)"]');
    if (colorEl) {
      const v = parseFloat(colorEl.textContent);
      if (!isNaN(v)) return v;
    }
    return null;
  }

  // ── isCertifiedBuyer ─────────────────────────────────────────────────────
  function isCertifiedBuyer(card) {
    return card.textContent.includes('Certified Buyer') ||
           card.textContent.includes('Verified Purchase');
  }

  // ── Selector object ───────────────────────────────────────────────────────
  // Each key uses { primary, fallbacks } that flipkart.js iterates.
  // For the review container we also expose a HEURISTIC finder.
  window.FlipkartSelectors = {

    // Review card container
    reviewContainer: {
      primary: '[data-item-key$="-REVIEWS"]',
      fallbacks: [
        'div.yiQOTv',       // legacy class sometimes present
        'div._27M-vq'       // older Flipkart layout
      ]
    },

    // Review body text
    text: {
      primary: 'div.css-146c3p1[dir="auto"][style*="padding-bottom: 16px"]',
      fallbacks: [
        'div[class*="css-"][dir="auto"][style*="padding-top: 8px"]',
        'span[dir="auto"]'
      ]
    },

    // Reviewer display name
    reviewerName: {
      primary: 'div[style*="height: 20px"] div.css-146c3p1[dir="auto"][style*="flex-shrink: 1"]',
      fallbacks: [
        'div[style*="height: 20px"] div[dir="auto"]:first-child',
        'span[class*="css-"][dir="auto"]'
      ]
    },

    // "Read more" / "more" expansion link
    readMoreTrigger: {
      primary: 'div[style*="cursor: pointer"] > div.css-146c3p1 > span.css-1jxf684[style*="rgb(42, 85, 229)"]',
      fallbacks: [
        'span[style*="rgb(42, 85, 229)"]',
        'span[style*="color: rgb(42, 85, 229)"]'
      ]
    },

    // Review date
    date: {
      primary: 'div[style*="height: 10px"] > div > div.css-146c3p1[dir="auto"]:last-child',
      fallbacks: [
        'div[style*="height: 10px"] div[dir="auto"]:last-child'
      ]
    },

    // Helpful vote count
    helpfulCount: {
      primary: 'div[style*="border-radius: 15px"][style*="margin-right: 12px"] div.css-146c3p1[dir="auto"]',
      fallbacks: []
    },

    // Unhelpful vote count
    unhelpfulCount: {
      primary: 'div[style*="border-radius: 15px"][style*="margin-right: 2px"] div.css-146c3p1[dir="auto"]',
      fallbacks: []
    },

    // Product ID (from canonical / meta)
    productId: [
      'link[rel="canonical"]',
      'meta[name="al:android:url"]'
    ],

    // Product name
    productName: [
      'meta[property="og:title"]',
      'meta[name="og:title"]',
      'title',
      'h1'
    ],

    // Pagination / load-more trigger
    pagination: {
      primary: 'a[href*="page="]',
      fallbacks: ['nav a', '[data-item-key$="-REVIEWS"] ~ div']
    },

    // Section header above reviews (anchor for summary bar)
    sectionHeader: {
      primary: '[data-item-key$="-REVIEW_HEADER"]',
      fallbacks: [
        'div[class*="css-"][style*="font-weight: 700"][style*="font-size: 24px"]',
        'h2'
      ]
    },

    // Helpers called per-card (functions, not selectors)
    extractRating,
    isCertifiedBuyer
  };

  console.log('[DID-Flipkart] FlipkartSelectors loaded (heuristic mode).');
})();
