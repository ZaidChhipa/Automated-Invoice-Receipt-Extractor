from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.auth_dependencies import get_current_user
from app.models import Invoice, User


router = APIRouter()


@router.get("/{filename}")
def get_uploaded_file(
    filename: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if Path(filename).name != filename:
        raise HTTPException(status_code=404, detail="Document not found.")
    expected_path = (get_settings().upload_dir / filename).resolve()
    invoice = db.scalar(
        select(Invoice).where(
            Invoice.owner_id == user.id,
            Invoice.file_path == str(expected_path),
        )
    )
    if invoice is None or not expected_path.is_file():
        raise HTTPException(status_code=404, detail="Document not found.")
    return FileResponse(
        expected_path,
        media_type=invoice.mime_type,
        filename=invoice.file_name,
        content_disposition_type="inline",
    )
