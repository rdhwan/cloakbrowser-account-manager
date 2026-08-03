from fastapi import APIRouter
from sqlmodel import SQLModel

router = APIRouter(tags=["health"])


class HealthResponse(SQLModel):
    status: str


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok")
