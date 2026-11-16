from pydantic import BaseModel, ConfigDict, Field, field_validator


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    username: str = Field(min_length=3, max_length=64, pattern=r'^[a-zA-Z0-9_.-]+$')
    password: str = Field(min_length=1, max_length=128)

    @field_validator('username', mode='before')
    @classmethod
    def normalized(cls, value):
        return value.strip().lower() if isinstance(value, str) else value


class RegisterRequest(LoginRequest):
    full_name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=10, max_length=128)

    @field_validator('full_name')
    @classmethod
    def nonempty_name(cls, value):
        if not value.strip():
            raise ValueError('Cần nhập họ tên')
        return value.strip()


class PasswordRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)
