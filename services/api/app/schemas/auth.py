from pydantic import BaseModel, Field


class AuthSetupIn(BaseModel):
    password: str = Field(min_length=10, max_length=200)


class AuthLoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=200)


class AuthPasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=10, max_length=200)


class AuthCodeIn(BaseModel):
    code: str = Field(min_length=6, max_length=32)


class AuthDisable2faIn(BaseModel):
    password: str = Field(min_length=1, max_length=200)
    code: str = Field(min_length=6, max_length=32)


class AuthStatusOut(BaseModel):
    setup_required: bool
    authenticated: bool
    owner_email: str
    email: str | None = None
    display_name: str | None = None
    two_factor_required: bool = False
    two_factor_enabled: bool = False
    role: str | None = None


class AuthTotpSetupOut(BaseModel):
    secret: str
    otpauth_uri: str


class AuthTotpEnableOut(BaseModel):
    enabled: bool
    recovery_codes: list[str]


class AuthTotpStatusOut(BaseModel):
    enabled: bool
    pending: bool
