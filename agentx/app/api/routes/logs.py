"""Retrieve the structured trace for a task."""

from fastapi import APIRouter, Depends, Request

from app.api.schemas import TaskLogResponse
from app.core.security import verify_auth
from app.services.task_runner import TaskRunner

router = APIRouter(prefix="/logs", tags=["logs"], dependencies=[Depends(verify_auth)])


@router.get("/{task_id}", response_model=TaskLogResponse)
def get_logs(task_id: str, request: Request) -> TaskLogResponse:
    runner: TaskRunner = request.app.state.task_runner
    return TaskLogResponse(task_id=task_id, logs=runner.get_logs(task_id))
