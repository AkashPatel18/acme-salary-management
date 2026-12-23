from typing import Annotated

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, StringConstraints

from app.routes.dependencies import CurrentUser, Db, Now, SessionToken
from app.services import auth

public_router = APIRouter(prefix="/auth")
router = APIRouter(prefix="/auth")


class Credentials(BaseModel):
    # PostgreSQL text cannot hold a null byte. No real email is longer than 254.
    email: Annotated[str, StringConstraints(max_length=254, pattern=r"^[^\x00]*$")]
    password: str


class SignedInUser(BaseModel):
    email: str


@public_router.post("/login")
def login(
    credentials: Credentials, request: Request, response: Response, db: Db, now: Now
) -> SignedInUser:
    try:
        user, token = auth.log_in(
            db,
            request.app.state.login_limiter,
            credentials.email,
            credentials.password,
            now,
        )
    except auth.WrongCredentials:
        raise HTTPException(401, "Email or password is incorrect") from None
    except auth.TooManyAttempts as error:
        raise HTTPException(
            429, "Too many attempts", {"Retry-After": str(error.retry_after)}
        ) from None
    response.set_cookie(
        "session",
        token,
        max_age=int(auth.SESSION_LIFETIME.total_seconds()),
        httponly=True,
        secure=True,
        samesite="strict",
    )
    return SignedInUser(email=user.email)


@router.get("/me")
def me(user: CurrentUser) -> SignedInUser:
    return SignedInUser(email=user.email)


@router.post("/logout", status_code=204)
def logout(response: Response, db: Db, token: SessionToken = None) -> None:
    if token:  # always true here, because the router requires a session
        auth.log_out(db, token)
    response.delete_cookie("session", httponly=True, secure=True, samesite="strict")
