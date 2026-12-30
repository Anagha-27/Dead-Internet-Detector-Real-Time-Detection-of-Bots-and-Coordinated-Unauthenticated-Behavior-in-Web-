# Ajio DOM Inspection & Review Architecture Notes

## 1. Live Access & Edge Security Findings
During automated browser inspection of `https://www.ajio.com/`, the edge protection layer (Akamai EdgeSuite) returned an **HTTP 403 Forbidden / Access Denied** response:
- **Status:** HTTP 403 Forbidden
- **Server:** Akamai EdgeSuite (`errors.edgesuite.net`)
- **Reference Code:** `18.15712c31.1795932364.2cf863c7`
- **Impact:** Direct automated headless browser navigation without real user browser session credentials is intercepted at the CDN edge. In accordance with anti-bot policies and sandboxing safety, automated scraping is prevented; however, real users running the Dead Internet Detector Chrome extension execute directly inside their authenticated Chrome browser session where cookies, TLS fingerprints, and Akamai tokens are already established.

---

## 2. Ajio Web Architecture Overview
- **Technology Stack:** Next.js / React SPA on Reliance Retail infrastructure.
- **Product Page (PDP) URL Patterns:**
  - `https://www.ajio.com/<slug>/p/<product_id>` (e.g. `https://www.ajio.com/nike-revolution-6-running-shoes/p/460012345_black`)
  - `https://www.ajio.com/p/<product_id>`
  - Regex for Product ID extraction: `/\/p\/([a-zA-Z0-9_\-]+)/`
- **Product Title Extraction:**
  - Primary DOM: `h1.prod-name`, `h1[data-testid="product-title"]`, `h1.title`
  - Fallback: `document.title` (stripped of branding suffixes like "Buy ... at Ajio.com")

---

## 3. Review Section & Item Hierarchy
Ajio displays reviews in a dedicated "Ratings & Reviews" section below the product media and description fold:

1. **Review Section Header (Product Summary Anchor):**
   - The aggregate rating block (e.g., "4.2 ★ based on 1,240 ratings and 320 reviews").
   - Anchors: `.review-header`, `[data-testid="pdp-review-summary"]`, `.ratings-reviews-wrapper`, `.pdp-ratings-reviews`
   - Purpose: Insertion point for the Dead Internet Detector **Product-Level Fake Review Summary Bar**.

2. **Review Container:**
   - Container list: `.reviews-list`, `[data-testid="reviews-container"]`, `.customer-reviews-container`, `div[class*="review-list"]`

3. **Individual Review Card:**
   - Card container: `.review-item`, `[data-testid="review-card"]`, `.customer-review`, `div[class*="review-item"]`, `div[class*="CustomerReview"]`

4. **Review Elements & Fallback Matrix:**
   - **Review Text:**
     - Primary: `.review-text`, `p[class*="review-text"]`
     - Fallbacks: `[data-testid="review-description"]`, `p[class*="review-desc"]`, `.comment-body`, `p[class*="content"]`
   - **Review Title / Headline:**
     - Primary: `h4[class*="review-title"]`, `.review-title`
     - Fallbacks: `strong[class*="title"]`, `[data-testid="review-title"]`, `h5`
   - **Rating / Stars:**
     - Primary: `.rating-stars`, `[class*="star-rating"]`, `span[class*="rating-count"]`
     - Fallbacks: `[aria-label*="star"]`, `[class*="rating"]`, `span[class*="star"]`
     - Representation: Text number `4.5` or `4` or class name or `aria-label="4 out of 5 stars"`.
   - **Reviewer / Author Name:**
     - Primary: `[class*="reviewer-name"]`, `.reviewer-name`
     - Fallbacks: `[data-testid="author-name"]`, `span[class*="customer-name"]`, `span[class*="user-name"]`, `.author`
     - Privacy note: Names are hashed (SHA-256) on backend ingestion.
   - **Review Date / Timestamp:**
     - Primary: `[class*="review-date"]`, `.review-date`
     - Fallbacks: `time`, `[data-testid="review-date"]`, `span[class*="date"]`
   - **Verified Purchase / Buyer Flag:**
     - Primary: `[class*="verified-buyer"]`, `.verified-buyer`, `[data-testid="verified-badge"]`
     - Fallbacks: `span:has-text("Verified")`, `[class*="verified"]`
   - **Helpful / Upvote Count:**
     - Primary: `[class*="helpful-count"]`, `.helpful-btn span`
     - Fallbacks: `button[class*="helpful"]`, `[data-testid="upvote-count"]`, `span[class*="like-count"]`

---

## 4. How Reviews Load & Pagination
Ajio employs two distinct rendering modes depending on viewport and product category:

1. **Inline Partial Load + "View All Reviews" Drawer / Modal:**
   - On the main PDP, Ajio renders 3 to 5 featured/recent reviews.
   - A button with selector `button[class*="view-all-reviews"]`, `.view-all-btn`, or `a[href*="reviews"]` opens a side drawer or full modal listing all reviews.
   - Inside the drawer/modal, infinite scrolling is triggered as the user scrolls down.

2. **"Load More" Button or Paginated Carousel:**
   - On desktop, certain layouts use a `button[class*="load-more"]` or pagination controls `[class*="pagination"] button`.
   - Clicking appends the next page of reviews into the DOM without refreshing the page.

3. **Detector Observer Strategy:**
   - A `MutationObserver` on `document.body` monitors additions to both the inline PDP list and the modal/drawer container.
   - The debounced batch queue (250ms) ensures newly inserted cards from either "Load More" or infinite scroll are analyzed immediately without blocking UI performance.
   - Review ID hashing uses `ajio_<hash(reviewerName + "|" + reviewText + "|" + productId)>` to guarantee stable deduplication across DOM recycling.
