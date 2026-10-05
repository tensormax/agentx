"""Task submission and polling routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile, status

from app.api.schemas import TaskRequest, TaskResponse, TaskStatus
from app.core.security import get_limiter, rate_limit, verify_auth
from app.ingestion.pdf import extract_pdf_text
from app.services.task_runner import TaskRunner

router = APIRouter(prefix="/tasks", tags=["tasks"], dependencies=[Depends(verify_auth)])


def _document_info(payload: TaskRequest) -> dict | None:
    """Return document metadata for the response, including pasted text."""

    info = dict(payload.document_info)
    if payload.document_text and not info:
        info = {
            "filename": "pasted text",
            "source": "paste",
            "char_count": len(payload.document_text),
        }
    return info or None


@router.post("", response_model=TaskResponse, status_code=status.HTTP_202_ACCEPTED)
@get_limiter().limit(rate_limit)
async def submit_task(payload: TaskRequest, request: Request) -> TaskResponse:
    runner: TaskRunner = request.app.state.task_runner
    task_id = await runner.submit(payload)
    return TaskResponse(
        task_id=task_id,
        status=TaskStatus.RECEIVED,
        conversation_id=payload.history_conversation_id,
        document=_document_info(payload),
    )


@router.post("/upload", response_model=TaskResponse, status_code=status.HTTP_202_ACCEPTED)
@get_limiter().limit(rate_limit)
async def submit_pdf_task(
    request: Request,
    file: UploadFile = File(...),
    query: str = Form(""),
    document_text: str = Form(""),
    task_id: str | None = Form(None),
    conversation_id: str | None = Form(None),
) -> TaskResponse:
    """Ingest a PDF in memory, optionally appended with pasted legal text."""

    content = await file.read()
    await file.close()
    document = extract_pdf_text(content, filename=file.filename or "document.pdf")
    pasted = document_text.strip()

    # Keep one document_text field so routing, agents and synthesis all see the
    # same combined context whether it came from a PDF, pasted text, or both.
    if pasted:
        combined_text = f"{document.text}\n\nPASTED DOCUMENT TEXT:\n{pasted}"
    else:
        combined_text = document.text

    question = query.strip()
    if not question:
        if pasted:
            question = (
                f"Review the attached document '{document.filename}' and the "
                "pasted text for legal risks."
            )
        else:
            question = f"Review the attached document '{document.filename}' for legal risks."

    info = document.to_dict()
    info["sources"] = ["pdf", "paste"] if pasted else ["pdf"]
    if pasted:
        info["pasted_text_chars"] = len(pasted)
        info["char_count"] = len(combined_text)

    task_request = TaskRequest(
        task_id=task_id,
        conversation_id=conversation_id,
        input_data={
            "query": question,
            "document_text": combined_text,
            "document": info,
        },
        metadata={
            "source_type": "pdf+paste" if pasted else "pdf",
            "filename": document.filename,
        },
    )
    new_id = await request.app.state.task_runner.submit(task_request)
    return TaskResponse(
        task_id=new_id,
        status=TaskStatus.RECEIVED,
        conversation_id=conversation_id,
        document=info,
    )


@router.get("/{task_id}", response_model=TaskResponse)
async def get_task(task_id: str, request: Request) -> TaskResponse:
    runner: TaskRunner = request.app.state.task_runner
    return runner.get_status(task_id)
