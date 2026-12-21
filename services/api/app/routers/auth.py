from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas.auth import (
    AuthCodeIn,
    AuthDisable2faIn,
    AuthLoginIn,
    AuthPasswordIn,
    AuthSetupIn,
    AuthStatusOut,
    AuthTotpEnableOut,
    AuthTotpSetupOut,
    AuthTotpStatusOut,
)
from app.schemas.common import error_dict
from app.services.teams import role_for
from app.services.auth import (
    CHALLENGE_COOKIE,
    CHALLENGE_MINUTES,
    COOKIE_NAME,
    SESSION_DAYS,
    AuthError,
    authenticate,
    cancel_totp_setup,
    change_password,
    complete_challenge,
    create_challenge,
    create_session,
    disable_totp,
    enable_totp,
    owner_user,
    revoke_challenge,
    revoke_token,
    setup_owner_password,
    setup_required,
    start_totp_setup,
    two_factor_status,
    user_for_challenge,
    user_for_token,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE_NAME,
        token,
        httponly=True,
        samesite="lax",
        secure=False,
        max_age=SESSION_DAYS * 24 * 60 * 60,
        path="/",
    )


def _clear_session_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE_NAME, path="/")


def _set_challenge_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        CHALLENGE_COOKIE,
        token,
        httponly=True,
        samesite="lax",
        secure=False,
        max_age=CHALLENGE_MINUTES * 60,
        path="/",
    )


def _clear_challenge_cookie(response: Response) -> None:
    response.delete_cookie(CHALLENGE_COOKIE, path="/")


def _status(db: Session, user=None, two_factor_required: bool = False) -> AuthStatusOut:
    owner = owner_user(db)
    return AuthStatusOut(
        setup_required=not owner.password_hash,
        authenticated=user is not None,
        owner_email=owner.email,
        email=user.email if user else None,
        display_name=user.display_name if user else None,
        two_factor_required=two_factor_required,
        two_factor_enabled=bool(user.totp_enabled) if user else False,
        role=role_for(db, user) if user else None,
    )


def _session_user(request: Request, db: Session):
    user = user_for_token(db, request.cookies.get(COOKIE_NAME))
    if user is None:
        raise HTTPException(status_code=401, detail=error_dict("unauthenticated", "Sign in required"))
    return user


@router.get("/status", response_model=AuthStatusOut)
def auth_status(request: Request, db: Session = Depends(get_db)) -> AuthStatusOut:
    user = user_for_token(db, request.cookies.get(COOKIE_NAME))
    pending = None if user else user_for_challenge(db, request.cookies.get(CHALLENGE_COOKIE))
    db.commit()
    return _status(db, user, two_factor_required=pending is not None)


@router.post("/setup", response_model=AuthStatusOut)
def auth_setup(body: AuthSetupIn, response: Response, db: Session = Depends(get_db)) -> AuthStatusOut:
    try:
        user = setup_owner_password(db, body.password)
        token = create_session(db, user)
        db.commit()
    except AuthError as exc:
        db.rollback()
        status = 409 if exc.code == "already_setup" else 422
        raise HTTPException(status_code=status, detail=error_dict(exc.code, exc.message)) from exc
    _set_session_cookie(response, token)
    return _status(db, user)


@router.post("/login", response_model=AuthStatusOut)
def auth_login(body: AuthLoginIn, response: Response, db: Session = Depends(get_db)) -> AuthStatusOut:
    if setup_required(db):
        raise HTTPException(
            status_code=409,
            detail=error_dict("setup_required", "Set the owner password before signing in"),
        )
    try:
        user = authenticate(db, body.email, body.password)
        if user.totp_enabled:
            challenge = create_challenge(db, user)
            db.commit()
            _set_challenge_cookie(response, challenge)
            return _status(db, None, two_factor_required=True)
        token = create_session(db, user)
        db.commit()
    except AuthError as exc:
        db.rollback()
        raise HTTPException(status_code=401, detail=error_dict(exc.code, exc.message)) from exc
    _set_session_cookie(response, token)
    return _status(db, user)


@router.post("/2fa/verify", response_model=AuthStatusOut)
def auth_verify_2fa(body: AuthCodeIn, request: Request, response: Response, db: Session = Depends(get_db)) -> AuthStatusOut:
    user = user_for_challenge(db, request.cookies.get(CHALLENGE_COOKIE))
    if user is None:
        raise HTTPException(
            status_code=401,
            detail=error_dict("challenge_required", "Sign in with your password first"),
        )
    try:
        complete_challenge(db, user, body.code)
        token = create_session(db, user)
        revoke_challenge(db, request.cookies.get(CHALLENGE_COOKIE))
        db.commit()
    except AuthError as exc:
        db.rollback()
        raise HTTPException(status_code=401, detail=error_dict(exc.code, exc.message)) from exc
    _clear_challenge_cookie(response)
    _set_session_cookie(response, token)
    return _status(db, user)


@router.post("/logout", response_model=AuthStatusOut)
def auth_logout(request: Request, response: Response, db: Session = Depends(get_db)) -> AuthStatusOut:
    revoke_token(db, request.cookies.get(COOKIE_NAME))
    revoke_challenge(db, request.cookies.get(CHALLENGE_COOKIE))
    db.commit()
    _clear_session_cookie(response)
    _clear_challenge_cookie(response)
    return _status(db, None)


@router.post("/password", response_model=AuthStatusOut)
def auth_password(body: AuthPasswordIn, request: Request, db: Session = Depends(get_db)) -> AuthStatusOut:
    user = _session_user(request, db)
    try:
        change_password(db, user, body.current_password, body.new_password)
        db.commit()
    except AuthError as exc:
        db.rollback()
        status = 401 if exc.code == "invalid_credentials" else 422
        raise HTTPException(status_code=status, detail=error_dict(exc.code, exc.message)) from exc
    return _status(db, user)


@router.get("/2fa", response_model=AuthTotpStatusOut)
def auth_2fa_status(request: Request, db: Session = Depends(get_db)) -> AuthTotpStatusOut:
    user = _session_user(request, db)
    return AuthTotpStatusOut(**two_factor_status(user))


@router.post("/2fa/setup", response_model=AuthTotpSetupOut)
def auth_2fa_setup(request: Request, db: Session = Depends(get_db)) -> AuthTotpSetupOut:
    user = _session_user(request, db)
    if user.totp_enabled:
        raise HTTPException(
            status_code=409,
            detail=error_dict("already_enabled", "Two-factor authentication is already enabled"),
        )
    payload = start_totp_setup(db, user)
    db.commit()
    return AuthTotpSetupOut(**payload)


@router.post("/2fa/cancel", response_model=AuthTotpStatusOut)
def auth_2fa_cancel(request: Request, db: Session = Depends(get_db)) -> AuthTotpStatusOut:
    user = _session_user(request, db)
    cancel_totp_setup(db, user)
    db.commit()
    return AuthTotpStatusOut(**two_factor_status(user))


@router.post("/2fa/enable", response_model=AuthTotpEnableOut)
def auth_2fa_enable(body: AuthCodeIn, request: Request, db: Session = Depends(get_db)) -> AuthTotpEnableOut:
    user = _session_user(request, db)
    try:
        codes = enable_totp(db, user, body.code)
        db.commit()
    except AuthError as exc:
        db.rollback()
        status = 409 if exc.code == "setup_required" else 401
        raise HTTPException(status_code=status, detail=error_dict(exc.code, exc.message)) from exc
    return AuthTotpEnableOut(enabled=True, recovery_codes=codes)


@router.post("/2fa/disable", response_model=AuthTotpStatusOut)
def auth_2fa_disable(body: AuthDisable2faIn, request: Request, db: Session = Depends(get_db)) -> AuthTotpStatusOut:
    user = _session_user(request, db)
    try:
        disable_totp(db, user, body.password, body.code)
        db.commit()
    except AuthError as exc:
        db.rollback()
        status = 409 if exc.code == "not_enabled" else 401
        raise HTTPException(status_code=status, detail=error_dict(exc.code, exc.message)) from exc
    return AuthTotpStatusOut(**two_factor_status(user))
