from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.exceptions import bad_request, forbidden, not_found
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.db.session import get_db
from app.models.models import PasswordResetToken, RefreshToken, User, UserProfile
from app.schemas.schemas import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    SessionOut,
    TokenResponse,
    UserOut,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _issue_session_tokens(db: Session, user: User, request: Request) -> TokenResponse:
    # Create refresh token row first with placeholder hash
    temp_token = generate_opaque_token()
    session_row = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(temp_token),
        device_info=(request.headers.get("user-agent") or "Unknown device")[:240],
        ip_address=request.client.host if request.client else None,
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(session_row)
    db.flush()

    refresh_token, refresh_exp = create_refresh_token(str(user.id), session_row.id)
    session_row.token_hash = hash_token(refresh_token)
    session_row.expires_at = refresh_exp
    db.commit()
    db.refresh(session_row)

    access_token = create_access_token(str(user.id), {"role": user.role, "email": user.email})
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserOut.model_validate(user),
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    if db.query(User).filter(User.email == email).first():
        raise bad_request("An account with this email already exists")

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        currency=payload.currency.upper(),
        role="user",
    )
    db.add(user)
    db.flush()
    db.add(UserProfile(user_id=user.id))
    db.commit()
    db.refresh(user)
    return _issue_session_tokens(db, user, request)


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise bad_request("Invalid email or password")
    if not user.is_active:
        raise forbidden("This account has been deactivated")
    return _issue_session_tokens(db, user, request)


@router.post("/refresh", response_model=TokenResponse)
def refresh_tokens(payload: RefreshRequest, request: Request, db: Session = Depends(get_db)):
    try:
        decoded = decode_token(payload.refresh_token, expected_type="refresh")
        user_id = int(decoded["sub"])
        sid = int(decoded["sid"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise bad_request("Invalid or expired refresh token")

    token_hash = hash_token(payload.refresh_token)
    row = (
        db.query(RefreshToken)
        .filter(
            RefreshToken.id == sid,
            RefreshToken.user_id == user_id,
            RefreshToken.token_hash == token_hash,
            RefreshToken.revoked.is_(False),
        )
        .first()
    )
    if not row:
        raise bad_request("Refresh session is invalid or has been revoked")

    exp = row.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc):
        row.revoked = True
        db.commit()
        raise bad_request("Refresh session has expired")

    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise forbidden("User account not available")

    # Rotate refresh token
    row.revoked = True
    db.commit()
    return _issue_session_tokens(db, user, request)


@router.post("/logout")
def logout(payload: RefreshRequest, db: Session = Depends(get_db)):
    token_hash = hash_token(payload.refresh_token)
    row = db.query(RefreshToken).filter(RefreshToken.token_hash == token_hash).first()
    if row:
        row.revoked = True
        db.commit()
    return {"message": "Logged out successfully"}


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == email).first()
    response = {
        "message": "If an account exists for that email, password reset instructions have been prepared."
    }
    if user:
        raw_token = generate_opaque_token()
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hash_token(raw_token),
                expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            )
        )
        db.commit()
        # In development mode without SMTP configured, expose reset link only when DEBUG=true
        if settings.APP_ENV == "development" and settings.DEBUG:
            response["dev_reset_token"] = raw_token
            response["dev_reset_url"] = f"{settings.FRONTEND_URL}/reset-password?token={raw_token}"
    return response


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    t_hash = hash_token(payload.token)
    row = (
        db.query(PasswordResetToken)
        .filter(PasswordResetToken.token_hash == t_hash, PasswordResetToken.used.is_(False))
        .first()
    )
    if not row:
        raise bad_request("Invalid or already used password reset token")
    exp = row.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc):
        raise bad_request("Password reset token has expired")

    user = db.get(User, row.user_id)
    if not user:
        raise not_found("User")

    user.password_hash = hash_password(payload.new_password)
    row.used = True
    # Revoke all existing sessions on password reset
    db.query(RefreshToken).filter(RefreshToken.user_id == user.id).update({"revoked": True})
    db.commit()
    return {"message": "Password has been reset. Please log in with your new password."}


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, current_user.password_hash):
        raise bad_request("Current password is incorrect")
    current_user.password_hash = hash_password(payload.new_password)
    db.commit()
    return {"message": "Password updated successfully"}


@router.get("/sessions", response_model=list[SessionOut])
def list_sessions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return (
        db.query(RefreshToken)
        .filter(RefreshToken.user_id == current_user.id)
        .order_by(RefreshToken.created_at.desc())
        .limit(20)
        .all()
    )


@router.delete("/sessions/{session_id}")
def revoke_session(
    session_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(RefreshToken)
        .filter(RefreshToken.id == session_id, RefreshToken.user_id == current_user.id)
        .first()
    )
    if not row:
        raise not_found("Session")
    row.revoked = True
    db.commit()
    return {"message": "Session revoked"}
