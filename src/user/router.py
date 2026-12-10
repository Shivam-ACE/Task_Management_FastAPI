from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response, status
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy.orm import Session

from src.user import controller, google, password_reset
from src.user.dtos import (
    GoogleLinkDTO, GoogleSetPasswordDTO, GoogleSignInDTO, GoogleSignInResponse, LoginSchema,
    PasswordResetConfirmDTO, PasswordResetRequestDTO, SessionUserDTO, UserDTO, UserResponseDTO,
)
from src.user.models import UserModel
from src.utils.db import get_db
from src.utils.helpers import clear_browser_session, is_authenticated, require_browser_request, set_browser_session
from src.utils.settings import settings


user_routes = APIRouter(prefix="/users", tags=["Accounts"])
limiter = Limiter(
    key_func=get_remote_address,
    storage_uri=settings.REDIS_URL or "memory://",
    in_memory_fallback_enabled=bool(settings.REDIS_URL),
)
limit_password_attempts = limiter.shared_limit("8/minute", scope="password-login")
browser_only = [Depends(require_browser_request)]


@user_routes.post("/register", response_model=UserResponseDTO, status_code=status.HTTP_201_CREATED)
@limiter.limit("5/minute")
def register(request: Request, body: UserDTO, bg_task: BackgroundTasks, db: Session = Depends(get_db)):
    return controller.register(body, bg_task, db)


@user_routes.post("/login")
@limit_password_attempts
def login_user(request: Request, body: LoginSchema, db: Session = Depends(get_db)):
    return controller.login_user(body, db)


@user_routes.get("/is_auth", response_model=UserResponseDTO)
def profile(user: UserModel = Depends(is_authenticated)):
    return user


@user_routes.get("/session", response_model=SessionUserDTO)
def get_session(response: Response, user: UserModel = Depends(is_authenticated)):
    response.headers["Cache-Control"] = "no-store"
    return user


@user_routes.post("/session", response_model=SessionUserDTO, dependencies=browser_only)
@limit_password_attempts
def login_browser(request: Request, response: Response, body: LoginSchema, db: Session = Depends(get_db)):
    user = controller.authenticate_password(body, db)
    set_browser_session(request, response, user, db)
    return user


@user_routes.delete("/session", status_code=status.HTTP_204_NO_CONTENT, dependencies=browser_only)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    clear_browser_session(request, response, db)


@user_routes.post("/password-reset/request", status_code=status.HTTP_202_ACCEPTED, dependencies=browser_only)
@limiter.limit("5/hour")
def request_password_reset(
    request: Request, body: PasswordResetRequestDTO, bg_task: BackgroundTasks, db: Session = Depends(get_db),
):
    return password_reset.request_reset(body.email, bg_task, db)


@user_routes.post("/password-reset/confirm", status_code=status.HTTP_204_NO_CONTENT, dependencies=browser_only)
@limiter.limit("10/minute")
def confirm_password_reset(request: Request, body: PasswordResetConfirmDTO, db: Session = Depends(get_db)):
    password_reset.reset_password(body.token, body.password, db)


@user_routes.get("/google/config", dependencies=browser_only)
def google_config(response: Response):
    return google.config(response)


@user_routes.post("/google", response_model=GoogleSignInResponse, dependencies=browser_only)
@limiter.limit("15/minute")
def google_login(request: Request, response: Response, body: GoogleSignInDTO, db: Session = Depends(get_db)):
    claims = google.verify_credential(body.credential, request)
    user = google.sign_in(claims, body.username, db)
    if user is None:
        return {"needs_username": True}
    set_browser_session(request, response, user, db)
    google.clear_nonce(response)
    return {"needs_username": False, "user": user}


@user_routes.post("/google/link", response_model=SessionUserDTO, dependencies=browser_only)
@limiter.limit("8/minute")
def link_google(
    request: Request, response: Response, body: GoogleLinkDTO,
    user: UserModel = Depends(is_authenticated), db: Session = Depends(get_db),
):
    claims = google.verify_credential(body.credential, request)
    linked = google.link_account(user, body.password, claims, db)
    google.clear_nonce(response)
    return linked


@user_routes.post("/google/password", response_model=SessionUserDTO, dependencies=browser_only)
@limiter.limit("8/minute")
def set_google_password(
    request: Request, response: Response, body: GoogleSetPasswordDTO,
    user: UserModel = Depends(is_authenticated), db: Session = Depends(get_db),
):
    claims = google.verify_credential(body.credential, request)
    account = google.set_password(user, body.password, claims, db)
    google.clear_nonce(response)
    return account
