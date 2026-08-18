from __future__ import annotations

import threading
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any, Callable


class JobManager:
    def __init__(self, max_workers: int = 2) -> None:
        self._executor = ThreadPoolExecutor(max_workers=max_workers)
        self._jobs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def create(self, kind: str, message: str = "Queued") -> str:
        job_id = uuid.uuid4().hex
        now = datetime.now().isoformat()
        with self._lock:
            self._jobs[job_id] = {
                "id": job_id,
                "kind": kind,
                "status": "queued",
                "message": message,
                "current": 0,
                "total": 0,
                "result": None,
                "error": "",
                "error_details": "",
                "cancel_requested": False,
                "created_at": now,
                "updated_at": now,
            }
        return job_id

    def update(self, job_id: str, **changes: Any) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return
            job.update(changes)
            job["updated_at"] = datetime.now().isoformat()

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return dict(job) if job else None

    def request_cancel(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return False
            if job.get("status") in {"done", "error", "cancelled"}:
                return False
            job["cancel_requested"] = True
            if job.get("status") == "queued":
                job["message"] = "Cancellation requested before start"
            job["updated_at"] = datetime.now().isoformat()
            return True

    def is_cancel_requested(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            return bool(job and job.get("cancel_requested"))

    def submit(self, job_id: str, fn: Callable[[], Any]) -> None:
        def wrapped() -> None:
            if self.is_cancel_requested(job_id):
                self.update(job_id, status="cancelled", message="Cancelled before start")
                return
            self.update(job_id, status="running")
            try:
                result = fn()
                if self.is_cancel_requested(job_id):
                    self.update(job_id, status="cancelled", message="Cancelled", result=result)
                else:
                    self.update(job_id, status="done", message="Complete", result=result)
            except Exception as exc:
                self.update(
                    job_id,
                    status="error",
                    message="Failed",
                    error=f"{type(exc).__name__}: {exc}",
                    error_details=traceback.format_exc(),
                )

        self._executor.submit(wrapped)


JOB_MANAGER = JobManager(max_workers=2)
