"""GovernedDesk API: ingestion and cited answers (week 2)."""

from fastapi import FastAPI

app = FastAPI(title="GovernedDesk API")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
