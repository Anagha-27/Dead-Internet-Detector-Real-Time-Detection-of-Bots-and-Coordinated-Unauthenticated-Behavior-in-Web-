from typing import Dict, Any, Optional
from adapters.base import PlatformAdapter
from app.models.schemas import InspectRequest, Platform, ContentType

class AjioAdapter(PlatformAdapter):
    """
    Adapter for Ajio shopping reviews.
    Normalizes product reviews into InspectRequest with rating, verified purchase status,
    and product identifiers, while leaving social follower fields as None.
    """
    platform_name: str = "ajio"

    def normalize(self, raw_data: Dict[str, Any]) -> InspectRequest:
        # Support combined review title + body if available
        review_title = raw_data.get("review_title") or raw_data.get("title") or ""
        review_body = (
            raw_data.get("text")
            or raw_data.get("review_text")
            or raw_data.get("review")
            or raw_data.get("comment")
            or ""
        )
        full_text = f"{review_title}: {review_body}".strip(": ") if review_title and review_title not in review_body else review_body

        author = (
            raw_data.get("author_handle")
            or raw_data.get("reviewer_name")
            or raw_data.get("username")
            or raw_data.get("reviewer")
            or "Ajio Customer"
        )

        item_id = str(
            raw_data.get("id")
            or raw_data.get("review_id")
            or self.generate_id("ajio_rev", full_text, raw_data.get("product_id"))
        )

        # Parse rating (e.g. 1 to 5)
        raw_rating = raw_data.get("rating") or raw_data.get("stars")
        rating: Optional[float] = None
        if raw_rating is not None:
            try:
                rating = float(raw_rating)
            except (ValueError, TypeError):
                rating = None

        # Parse verified purchase
        verified = raw_data.get("verified_purchase")
        if verified is None:
            verified = raw_data.get("is_verified_buyer")
        if verified is None:
            verified = raw_data.get("verified_buyer")
        if isinstance(verified, str):
            verified = verified.lower() in ("true", "1", "yes", "verified")

        product_id = str(raw_data.get("product_id") or raw_data.get("product_code") or raw_data.get("item_code") or "")
        product_name = raw_data.get("product_name") or raw_data.get("product_title")

        helpful = raw_data.get("helpful_count") or raw_data.get("upvotes") or raw_data.get("likes")

        extra = {
            "review_title": review_title,
            "product_url": raw_data.get("product_url") or raw_data.get("url"),
            "size_purchased": raw_data.get("size_purchased") or raw_data.get("size"),
            "color_purchased": raw_data.get("color_purchased") or raw_data.get("color"),
            **raw_data.get("extra", {})
        }

        return InspectRequest(
            id=item_id,
            platform=Platform.AJIO,
            content_type=ContentType.REVIEW,
            text=str(full_text).strip(),
            author_handle=str(author).strip(),
            rating=rating,
            timestamp=raw_data.get("timestamp") or raw_data.get("date") or raw_data.get("created_at"),
            product_id=product_id if product_id else None,
            product_name=str(product_name) if product_name else None,
            verified_purchase=bool(verified) if verified is not None else None,
            helpful_count=int(helpful) if helpful is not None and str(helpful).isdigit() else None,
            # Followers / following are explicitly None for shopping platforms
            followers=None,
            following=None,
            post_url=raw_data.get("post_url") or raw_data.get("review_url"),
            extra=extra
        )
