from fastapi import APIRouter, Depends, Query, HTTPException
from typing import List, Optional, Dict, Any
from datetime import datetime
from app.db import crud
from app.models.schemas import ClusterResponse, ClusterMemberResponse, FeedbackCreate

router = APIRouter()

@router.get("/clusters/explorer", response_model=List[ClusterResponse])
async def list_clusters(
    platform: Optional[str] = Query(None, description="Filter by platform (e.g., ajio, youtube)"),
    min_size: Optional[int] = Query(None, ge=1, description="Minimum cluster size"),
    max_size: Optional[int] = Query(None, ge=1, description="Maximum cluster size"),
    risk_tier: Optional[str] = Query(None, description="Risk tier filter (low, medium, high)"),
    start_date: Optional[datetime] = Query(None, description="Earliest timestamp in cluster"),
    end_date: Optional[datetime] = Query(None, description="Latest timestamp in cluster"),
    search: Optional[str] = Query(None, description="Free text search on cluster IDs or product IDs"),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0)
):
    """Return a filtered list of clusters for the Cluster Explorer UI.
    The underlying `crud.get_clusters` helper must accept the same filter arguments.
    """
    try:
        clusters = await crud.get_clusters(
            platform=platform,
            min_size=min_size,
            max_size=max_size,
            risk_tier=risk_tier,
            start_date=start_date,
            end_date=end_date,
            search=search,
            limit=limit,
            offset=offset,
        )
        return clusters
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/clusters/{cluster_id}/detail", response_model=Dict[str, Any])
async def cluster_detail(cluster_id: int):
    """Return detailed information for a specific cluster, including members, sample posts, timeline and explanation."""
    cluster = await crud.get_cluster_by_id(cluster_id)
    if not cluster:
        raise HTTPException(status_code=404, detail="Cluster not found")
    members = await crud.get_cluster_members(cluster_id)
    # Sample 10 posts/reviews per platform for the drawer
    samples = await crud.get_cluster_sample_posts(cluster_id, limit=10)
    # Timeline of coordinated bursts – simplified as counts per hour
    timeline = await crud.get_cluster_burst_timeline(cluster_id)
    # Explanation – placeholder text, real logic can be added later
    explanation = "The cluster was flagged because a high proportion of reviews share near‑identical wording, synchronized timestamps, and a coordinated rating pattern."
    return {
        "cluster": cluster,
        "members": members,
        "samples": samples,
        "timeline": timeline,
        "explanation": explanation,
    }

@router.post("/clusters/{cluster_id}/feedback")
async def submit_feedback(cluster_id: int, feedback: FeedbackCreate):
    """Record user feedback (confirm bot farm / false positive) for a cluster."""
    try:
        await crud.create_feedback(cluster_id=cluster_id, feedback=feedback)
        return {"status": "ok"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/clusters/{cluster_id}/export")
async def export_cluster(cluster_id: int, format: str = Query("json", enum=["json", "csv"])):
    """Export the full cluster data as JSON or CSV."""
    data = await crud.get_full_cluster_data(cluster_id)
    if format == "csv":
        # Convert list of dicts to CSV string
        import csv, io
        if not data:
            return ""
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=data[0].keys())
        writer.writeheader()
        writer.writerows(data)
        return output.getvalue()
    return data
