from datetime import UTC, datetime
from typing import Annotated, Generic, Literal, TypeVar

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StringConstraints, model_validator

T = TypeVar("T")
ResourceId = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$")]
DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Password = Annotated[str, StringConstraints(min_length=8, max_length=128)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
KBName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
KBDescription = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]
UtcDate = Annotated[datetime, AfterValidator(lambda value: value.replace(tzinfo=UTC))]
ChatMode = Literal["general", "rag"]
ModelName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=180)]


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
    knowledge_base_id: ResourceId | None = None
    title: Title = "新对话"
    mode: ChatMode = "rag"
    model: ModelName | None = None

    @model_validator(mode="after")
    def mode_and_knowledge_base(self):
        if (self.mode == "rag") != (self.knowledge_base_id is not None):
            raise ValueError("知识库问答需要一个知识库，普通对话不使用知识库")
        return self


class ConversationUpdate(Input):
    title: Title


class ConversationView(Output):
    id: ResourceId
    knowledge_base_id: ResourceId | None
    title: str
    mode: ChatMode
    model: str | None
    created_at: UtcDate
    updated_at: UtcDate


class GenerationOptions(Input):
    thinking: bool = False


class Question(GenerationOptions):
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
    model: str | None
    thinking: str | None
    thinking_enabled: bool | None
    metrics: "GenerationMetrics | None"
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
    instance: str


class GenerationMetrics(BaseModel):
    model: str | None = None
    prompt_tokens: int | None = None
    output_tokens: int | None = None
    tokens_per_second: float | None = None
    load_ms: float | None = None
    model_ms: float | None = None
    first_answer_ms: float | None = None
    retrieval_ms: float | None = None
    elapsed_ms: float | None = None


class LocalModel(BaseModel):
    name: str
    parameter_size: str | None
    size_bytes: int | None
    chat: bool
    embedding: bool
    thinking: Literal["toggle", "required", "unsupported", "unknown"]


class LocalModelList(BaseModel):
    connected: bool
    default_model: str
    preferred_model: str | None = None
    models: list[LocalModel] = Field(default_factory=list)
    error: str | None = None


class RunningModel(BaseModel):
    name: str
    memory_bytes: int | None
    vram_bytes: int | None
    context_tokens: int | None


class LocalModelStatus(LocalModelList):
    version: str | None
    running: list[RunningModel] | None
    last_generation: GenerationMetrics | None
    last_generated_at: UtcDate | None


class ModelPreference(Input):
    model: ModelName
