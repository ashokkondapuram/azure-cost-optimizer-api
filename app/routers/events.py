"""Server-sent events — migrated from main.py."""
import json
from fastapi import APIRouter, Path, Request
from fastapi.responses import StreamingResponse
from app.database import SessionLocal
from app.models import AnalysisJob
from app.user_auth import require_authenticated_user
from app.validators import ensure_subscription_known, require_subscription_id

router = APIRouter(prefix="/events", tags=["Events"])

@router.get("/jobs/{subscription_id}", tags=["Events"],
         summary="SSE stream for batch analysis job progress")
async def job_events_stream(
    request: Request,
    subscription_id: str = Path(..., description="Azure subscription ID"),
):
    from app.validators import ensure_subscription_known, require_subscription_id
    from app.batch_analyzer import expire_stale_analysis_jobs, serialize_job
    from app.job_events import subscribe_job_events

    require_authenticated_user(request)
    # Short-lived session: a Depends(get_db) session would stay checked out for the whole stream and exhaust the pool.
    db = SessionLocal()
    try:
        sub = ensure_subscription_known(db, require_subscription_id(subscription_id))
        expire_stale_analysis_jobs(db, subscription_id=sub)
        active = (
            db.query(AnalysisJob)
            .filter(
                AnalysisJob.subscription_id == sub,
                AnalysisJob.status.in_(["queued", "running"]),
            )
            .order_by(AnalysisJob.created_at.desc())
            .all()
        )
        snapshots = [
            f"data: {json.dumps({'type': 'snapshot', 'job': serialize_job(job)}, default=str)}\n\n"
            for job in active
        ]
    finally:
        db.close()

    async def event_generator():
        for chunk in snapshots:
            yield chunk
        async for chunk in subscribe_job_events(sub):
            yield chunk

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
