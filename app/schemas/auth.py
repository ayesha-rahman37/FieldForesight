from typing import Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=50)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    region: Optional[str] = None


class LoginRequest(BaseModel):
    username: str
    password: str


class GoogleOAuthRequest(BaseModel):
    credential: SecretStr


class GoogleLinkRequest(GoogleOAuthRequest):
    password: SecretStr


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: EmailStr
    role_id: int
    role: str = "farmer"
    is_active: bool
    google_linked: bool = False


class TokenResponse(BaseModel):
    # Cookie-only auth: the session token is never returned in a JSON body.
    token_type: str = "cookie"
