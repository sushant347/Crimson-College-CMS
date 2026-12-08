"""Transactional domain event queue. Only approved terminal actions consume jobs."""
import asyncio
import logging
from datetime import timedelta

import httpx
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.core.clock import now
from app.core.config import settings
from app.database import SessionLocal
from app.models import AutomationJob, Notice, UserRole
from app.services.campus_config import latest

log = logging.getLogger(__name__)
PER_MINUTE = 20


def emit(db, event, entity_id, value):
    release = latest(db, published=True)
    if not release:
        return
    for rule in release.document["rules"]:
        if rule["event"] == event and (rule["equals"] is None or rule["equals"] == value):
            db.add(AutomationJob(
                revision_id=release.id, event=event, entity_id=entity_id, rule_name=rule["name"],
                action=rule["action"], message=rule["message"],
            ))


def perform_one(db):
    minute = now().replace(second=0, microsecond=0)
    job = db.scalar(select(AutomationJob).where(AutomationJob.status == "queued")
                    .order_by(AutomationJob.id).limit(1).with_for_update())
    if not job:
        return False
    last = db.scalar(select(func.max(AutomationJob.slot)).where(AutomationJob.minute == minute))
    slot = (last or 0) + 1
    if slot > PER_MINUTE:
        return False
    status = {"admin_notice": "done", "review_task": "open", "webhook": "sending"}[job.action]
    try:
        claimed = db.execute(update(AutomationJob).where(
            AutomationJob.id == job.id, AutomationJob.status == "queued",
        ).values(minute=minute, slot=slot, status=status))
        if not claimed.rowcount:
            db.rollback()
            return False
        if job.action == "admin_notice":
            db.add(Notice(title=job.rule_name, body=job.message, target_role=UserRole.ADMIN))
        db.commit()
    except IntegrityError:
        db.rollback()
        return False
    if job.action == "webhook":
        # Operators configure the HTTPS receiver. Rules cannot supply a URL or secrets.
        try:
            response = httpx.post(str(settings.CMS_WEBHOOK_URL), timeout=4, follow_redirects=False,
                                  headers={"Idempotency-Key": f"campus-job-{job.id}"},
                                  json={"job_id": job.id, "event": job.event, "entity_id": job.entity_id,
                                        "message": job.message})
            response.raise_for_status()
            job.status = "done"
        except (httpx.HTTPError, ValueError):
            job.status = "failed"
        db.commit()
    return True


def drain():
    with SessionLocal() as db:
        # A crash between external delivery and its acknowledgement is ambiguous.
        db.execute(update(AutomationJob).where(
            AutomationJob.status == "sending", AutomationJob.minute < now() - timedelta(minutes=5)
        ).values(status="uncertain"))
        db.commit()
        for _ in range(PER_MINUTE):
            if not perform_one(db):
                break


async def run_worker():
    while True:
        await asyncio.sleep(5)
        try:
            await asyncio.to_thread(drain)
        except Exception:
            log.exception("Campus automation worker could not drain the queue")
