from datetime import datetime
from uuid import uuid4

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.core.database import utcnow

LargeText = Text().with_variant(LONGTEXT(), "mysql")


def new_id() -> str:
    return str(uuid4())


class Base(DeclarativeBase):
    pass


class Identified:
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)


class Created:
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Updated(Created):
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class User(Identified, Updated, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(254), unique=True)
    display_name: Mapped[str] = mapped_column(String(80))
    password_hash: Mapped[str] = mapped_column(String(255))
    knowledge_revision: Mapped[int] = mapped_column(Integer, default=0)
    preferred_model: Mapped[str | None] = mapped_column(String(180))

    knowledge_bases: Mapped[list["KnowledgeBase"]] = relationship(
        back_populates="owner", cascade="all, delete-orphan", passive_deletes=True
    )
    conversations: Mapped[list["Conversation"]] = relationship(
        back_populates="owner", cascade="all, delete-orphan", passive_deletes=True,
        foreign_keys="Conversation.user_id",
    )
    sessions: Mapped[list["LoginSession"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )


class LoginSession(Identified, Created, Base):
    __tablename__ = "login_sessions"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)


class KnowledgeBase(Identified, Updated, Base):
    __tablename__ = "knowledge_bases"
    __table_args__ = (Index("ix_kb_owner_updated", "user_id", "updated_at", "id"),)

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(1000), default="")

    owner: Mapped[User] = relationship(back_populates="knowledge_bases")
    documents: Mapped[list["Document"]] = relationship(
        back_populates="knowledge_base", cascade="all, delete-orphan", passive_deletes=True
    )
    conversations: Mapped[list["Conversation"]] = relationship(
        back_populates="knowledge_base", passive_deletes=True
    )


class Document(Identified, Updated, Base):
    __tablename__ = "documents"
    __table_args__ = (
        Index("ix_documents_kb_created", "knowledge_base_id", "created_at", "id"),
        Index("ix_documents_queue", "status", "lease_until", "created_at"),
        UniqueConstraint("storage_name", name="uq_document_storage_name"),
    )

    knowledge_base_id: Mapped[str] = mapped_column(ForeignKey("knowledge_bases.id", ondelete="CASCADE"))
    filename: Mapped[str] = mapped_column(String(255))
    storage_name: Mapped[str] = mapped_column(String(45))
    extension: Mapped[str] = mapped_column(String(8))
    size_bytes: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    error_message: Mapped[str | None] = mapped_column(String(500))
    extracted_text: Mapped[str | None] = mapped_column(LargeText)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    attempt: Mapped[str | None] = mapped_column(String(36))
    lease_until: Mapped[datetime | None] = mapped_column(DateTime)
    summary: Mapped[str | None] = mapped_column(LargeText)
    summarized_at: Mapped[datetime | None] = mapped_column(DateTime)

    knowledge_base: Mapped[KnowledgeBase] = relationship(back_populates="documents")
    chunks: Mapped[list["DocumentChunk"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", passive_deletes=True
    )


class DocumentChunk(Identified, Created, Base):
    __tablename__ = "document_chunks"
    __table_args__ = (UniqueConstraint("document_id", "chunk_index", name="uq_document_chunk_index"),)

    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    chunk_index: Mapped[int] = mapped_column(Integer)
    page_number: Mapped[int | None] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text)
    document: Mapped[Document] = relationship(back_populates="chunks")


class Conversation(Identified, Updated, Base):
    __tablename__ = "conversations"
    __table_args__ = (Index("ix_conversations_owner_updated", "user_id", "updated_at", "id"),)

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    knowledge_base_id: Mapped[str | None] = mapped_column(
        ForeignKey("knowledge_bases.id", ondelete="SET NULL"), index=True
    )
    title: Mapped[str] = mapped_column(String(120), default="新对话")
    mode: Mapped[str] = mapped_column(String(12), default="rag", server_default="rag")
    model: Mapped[str | None] = mapped_column(String(180))
    next_sequence: Mapped[int] = mapped_column(Integer, default=0)

    owner: Mapped[User] = relationship(back_populates="conversations", foreign_keys=[user_id])
    knowledge_base: Mapped[KnowledgeBase | None] = relationship(back_populates="conversations")
    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", passive_deletes=True
    )


class Message(Identified, Updated, Base):
    __tablename__ = "messages"
    __table_args__ = (
        UniqueConstraint("conversation_id", "sequence", name="uq_message_sequence"),
        Index("ix_messages_generation", "status", "lease_until"),
    )

    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"))
    sequence: Mapped[int] = mapped_column(Integer)
    role: Mapped[str] = mapped_column(String(12))
    status: Mapped[str] = mapped_column(String(20), default="completed")
    content: Mapped[str] = mapped_column(LargeText, default="")
    citations: Mapped[list] = mapped_column(JSON, default=list)
    error_message: Mapped[str | None] = mapped_column(String(500))
    generation_id: Mapped[str | None] = mapped_column(String(36))
    lease_until: Mapped[datetime | None] = mapped_column(DateTime)
    model: Mapped[str | None] = mapped_column(String(180))
    thinking: Mapped[str | None] = mapped_column(LargeText)
    thinking_enabled: Mapped[bool | None]
    metrics: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))

    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class CleanupJob(Identified, Created, Base):
    __tablename__ = "cleanup_jobs"
    __table_args__ = (Index("ix_cleanup_queue", "available_at", "created_at"),)

    user_id: Mapped[str] = mapped_column(String(36))
    knowledge_base_id: Mapped[str] = mapped_column(String(36))
    document_id: Mapped[str | None] = mapped_column(String(36))
    storage_names: Mapped[list] = mapped_column(JSON)
    available_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
