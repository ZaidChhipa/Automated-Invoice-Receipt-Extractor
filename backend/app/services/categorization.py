from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import VendorCategoryPreference


def vendor_key(name: str | None) -> str:
    return " ".join((name or "").casefold().split())


def suggest_category(db: Session, owner_id: str | None, vendor: str | None, extracted: str | None) -> str | None:
    key = vendor_key(vendor)
    if owner_id and key:
        preference = db.scalar(
            select(VendorCategoryPreference).where(
                VendorCategoryPreference.owner_id == owner_id,
                VendorCategoryPreference.vendor_key == key,
            )
        )
        if preference:
            return preference.category
    return extracted


def remember_category(db: Session, owner_id: str, vendor: str | None, category: str | None) -> None:
    key = vendor_key(vendor)
    category = (category or "").strip()
    if not key or not category:
        return
    preference = db.scalar(
        select(VendorCategoryPreference).where(
            VendorCategoryPreference.owner_id == owner_id,
            VendorCategoryPreference.vendor_key == key,
        )
    )
    if preference:
        preference.category = category
    else:
        db.add(VendorCategoryPreference(owner_id=owner_id, vendor_key=key, category=category))
