from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import Invoice, User, new_id
from app.schemas import AuthCredentials, SignupRequest, UserRead
from app.auth_dependencies import get_current_user
from app.security import (
    AUTH_COOKIE,
    SESSION_DURATION,
    create_session_token,
    decode_session_token,
    hash_password,
    verify_password,
)


router = APIRouter()


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=AUTH_COOKIE,
        value=token,
        httponly=True,
        secure=get_settings().auth_cookie_secure,
        samesite="lax",
        max_age=int(SESSION_DURATION.total_seconds()),
        path="/",
    )


@router.post("/signup", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def signup(
    payload: SignupRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    email = str(payload.email).strip().lower()
    user_id = new_id()
    try:
        token = create_session_token(user_id)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=503,
            detail="Authentication is not configured. Set AUTH_SECRET_KEY to a random value of at least 32 characters.",
        ) from exc

    user = User(
        id=user_id,
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
    )
    try:
        first_user = db.scalar(select(User.id).limit(1)) is None
        db.add(user)
        db.flush()
        if first_user:
            db.execute(update(Invoice).where(Invoice.owner_id.is_(None)).values(owner_id=user.id))
        db.commit()
        db.refresh(user)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with this email already exists.") from exc
    _set_session_cookie(response, token)
    return user


@router.post("/login", response_model=UserRead)
def login(
    payload: AuthCredentials,
    response: Response,
    db: Session = Depends(get_db),
):
    email = str(payload.email).strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")
    try:
        token = create_session_token(user.id)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=503,
            detail="Authentication is not configured. Set AUTH_SECRET_KEY to a random value of at least 32 characters.",
        ) from exc
    _set_session_cookie(response, token)
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response):
    response.delete_cookie(key=AUTH_COOKIE, path="/", httponly=True, samesite="lax")


@router.get("/me", response_model=UserRead | None)
def current_session(request: Request, db: Session = Depends(get_db)):
    token = request.cookies.get(AUTH_COOKIE)
    user_id = decode_session_token(token) if token else None
    return db.get(User, user_id) if user_id else None
