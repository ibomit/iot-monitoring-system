from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserCreateRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=8, max_length=128)

class UserResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
    )
    id: int
    username: str
    email: EmailStr
    role: str
    created_at: datetime

class TokenResponse(BaseModel):
    access_token: str
    token_type: str