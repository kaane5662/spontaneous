from __future__ import annotations

from celery import Celery

from app.core.config import get_env_settings

env = get_env_settings()

celery_app = Celery(
    "spontaneous",
    broker=env.celery_broker_url,
    backend=env.celery_result_backend,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_routes={
        "app.workers.tasks.discover_h3_cell_task": {"queue": "discovery"},
        "app.workers.tasks.classify_place_task": {"queue": "classification"},
    },
)
