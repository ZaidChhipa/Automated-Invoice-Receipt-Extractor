from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth_dependencies import get_current_user
from app.database import get_db
from app.models import User
from app.schemas import ReceiptAnswer, ReceiptQuestion
from app.services.receipt_planner import PlannerError
from app.services.receipt_questions import answer_receipt_question


router = APIRouter()


@router.post("/ask", response_model=ReceiptAnswer)
def ask_receipts(
    payload: ReceiptQuestion,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        return answer_receipt_question(
            db, user.id, payload.question, datetime.now(timezone.utc).date(), payload.history
        )
    except PlannerError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
