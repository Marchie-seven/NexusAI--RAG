from datetime import UTC, datetime
from typing import Annotated, Generic, Literal, TypeVar

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StringConstraints

T = TypeVar("T")
ResourceId = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$")]
DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Password = Annotated[str, StringConstraints(min_length=8, max_length=128)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
KBName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
KBDescription = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]
UtcDate = Annotated[datetime, AfterValidator(lambda value: value.replace(tzinfo=UTC))]


class Envelope(BaseModel, Generic[T]):
    success: bool = True
    data: T
    message: str = ""


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Output(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Register(Input):
    email: EmailStr
    display_name: DisplayName
    password: Password


class Login(Input):
    email: EmailStr
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]


class ProfileUpdate(Input):
    display_name: DisplayName


class PasswordUpdate(Input):
    current_password: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    new_password: Password


class UserView(Output):
    id: ResourceId
    email: str
    display_name: str
    created_at: UtcDate


class LoginView(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserView


class KnowledgeWrite(Input):
    name: KBName
    description: KBDescription = ""


class KnowledgeView(Output):
    id: ResourceId
    name: str
    description: str
    file_count: int
    completed_count: int
    created_at: UtcDate
    updated_at: UtcDate


class DocumentView(Output):
    id: ResourceId
    knowledge_base_id: ResourceId
    filename: str
    extension: Literal["pdf", "docx", "txt", "md"]
    size_bytes: int
    status: Literal["pending", "processing", "completed", "failed"]
    error_message: str | None
    chunk_count: int
    summarized_at: UtcDate | None
    created_at: UtcDate
    updated_at: UtcDate


class DocumentPreview(BaseModel):
    text: str
    offset: int
    total_characters: int


class DeleteView(BaseModel):
    cleanup_pending: bool


class SummaryView(BaseModel):
    content: str
    summarized_at: UtcDate | None


class Citation(BaseModel):
    number: int
    document_id: ResourceId
    filename: str
    chunk_id: ResourceId
    chunk_index: int
    page_number: int | None
    excerpt: str
    score: float


class ConversationCreate(Input):
    knowledge_base_id: ResourceId
    title: Title = "新对话"


class ConversationUpdate(Input):
    title: Title


class ConversationView(Output):
    id: ResourceId
    knowledge_base_id: ResourceId | None
    title: str
    created_at: UtcDate
    updated_at: UtcDate


class Question(Input):
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class MessageView(Output):
    id: ResourceId
    conversation_id: ResourceId
    sequence: int
    role: Literal["user", "assistant"]
    status: Literal["completed", "generating", "stopping", "cancelled", "failed"]
    content: str
    citations: list[Citation]
    error_message: str | None
    created_at: UtcDate
    updated_at: UtcDate


class ConfigView(BaseModel):
    llm_model: str
    embedding_model: str
    llm_configured: bool
    embedding_configured: bool
    max_upload_size_mb: int = Field(ge=1)


class HealthView(BaseModel):
    status: Literal["ok"]
