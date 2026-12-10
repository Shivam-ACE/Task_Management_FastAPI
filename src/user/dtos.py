from typing import Annotated

from pydantic import BaseModel, EmailStr, StringConstraints, model_validator


Username = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Password = Annotated[str, StringConstraints(min_length=8, max_length=128)]
GoogleCredential = Annotated[str, StringConstraints(min_length=1, max_length=8192)]


class UserDTO(BaseModel):
    name: DisplayName
    username: Username
    password: Password
    email: EmailStr


class UserResponseDTO(BaseModel):
    id: int
    name: str
    username: str
    email: str | None


class SessionUserDTO(UserResponseDTO):
    google_linked: bool
    has_password: bool


class LoginSchema(BaseModel):
    identifier: str | None = None
    username: str | None = None
    email: str | None = None
    password: str

    @model_validator(mode="after")
    def require_one_identifier(self):
        if sum(value is not None for value in (self.identifier, self.username, self.email)) != 1:
            raise ValueError("Provide one of identifier, username, or email.")
        return self


class PasswordResetRequestDTO(BaseModel):
    email: EmailStr


class PasswordResetConfirmDTO(BaseModel):
    token: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{43}$")]
    password: Password


class GoogleSignInDTO(BaseModel):
    credential: GoogleCredential
    username: Username | None = None


class GoogleSignInResponse(BaseModel):
    needs_username: bool
    user: SessionUserDTO | None = None


class GoogleLinkDTO(BaseModel):
    credential: GoogleCredential
    password: str


class GoogleSetPasswordDTO(BaseModel):
    credential: GoogleCredential
    password: Password
