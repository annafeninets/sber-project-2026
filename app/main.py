from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse

from app.opencode_runner import (
    OpenCodeError,
    OpenCodeTimeoutError,
    run_opencode_news_summary,
)
from app.schemas import SummarizeNewsRequest


app = FastAPI(title="News Agent Service")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/summarize-news", response_class=PlainTextResponse)
def summarize_news(payload: SummarizeNewsRequest) -> PlainTextResponse:
    if not payload.articles:
        raise HTTPException(status_code=400, detail="articles must not be empty")

    try:
        summary = run_opencode_news_summary(payload)
    except OpenCodeTimeoutError as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except OpenCodeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return PlainTextResponse(summary, media_type="text/plain; charset=utf-8")
