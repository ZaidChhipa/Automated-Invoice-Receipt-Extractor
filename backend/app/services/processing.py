from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models import Invoice


def fail_interrupted_invoices(db: Session) -> int:
    result = db.execute(
        update(Invoice)
        .where(Invoice.status.in_(("pending", "processing")))
        .values(
            status="failed",
            validation_notes="Extraction was interrupted when the backend stopped. Retry extraction.",
        )
    )
    db.commit()
    return result.rowcount or 0
