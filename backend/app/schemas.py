from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator


Author = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Body = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20000)]
Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]


class PostCreate(BaseModel):
    title: Title
    body: Body
    author: Author
    tags: list[Tag] = Field(default_factory=list, max_length=10)

    @field_validator("tags")
    @classmethod
    def unique_tags(cls, tags: list[str]) -> list[str]:
        return list(dict.fromkeys(tags))


class CommentCreate(BaseModel):
    author: Author
    body: Body


class CommentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    post_id: int
    author: str
    body: str
    created_at: datetime


class EvidenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    project: str
    evidence_status: str
    sources: list[str]
    cautions: list[str]
    verified_for_draft: bool


class PostSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    body: str
    author: str
    tags: list[str]
    created_at: datetime
    comment_count: int
    evidence: EvidenceRead | None = None


class PostDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    body: str
    author: str
    tags: list[str]
    created_at: datetime
    comments: list[CommentRead]
    evidence: EvidenceRead | None = None


class PostPage(BaseModel):
    items: list[PostSummary]
    total: int
    page: int
    page_size: int


class BoardStats(BaseModel):
    posts: int
    comments: int


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8000)]


class ChatRequest(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    history: list[ChatMessage] = Field(default_factory=list, max_length=20)
    purpose: Literal["qa", "draft"] = "qa"
    company_info: Annotated[str, StringConstraints(strip_whitespace=True, max_length=10000)] = ""
    job_role: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""

    @model_validator(mode="after")
    def validate_history(self) -> "ChatRequest":
        # 완성된 질문·답변 쌍만 받고 클라이언트가 system 역할을 직접 전달하지 못하게 합니다.
        if len(self.history) % 2:
            raise ValueError("대화 기록은 질문과 답변의 쌍이어야 합니다.")
        for index, message in enumerate(self.history):
            expected_role = "user" if index % 2 == 0 else "assistant"
            if message.role != expected_role:
                raise ValueError("대화 기록은 user, assistant 순서여야 합니다.")
        if len(self.question) + sum(len(message.content) for message in self.history) > 40000:
            raise ValueError("대화가 너무 깁니다. 새 대화를 시작하세요.")
        return self


class RagReference(BaseModel):
    post_id: int
    title: str
    project: str
    excerpt: str
    score: float
    evidence_status: str
    sources: list[str]
    cautions: list[str]


class ChatResponse(BaseModel):
    answer: str
    model: str
    mode: Literal["rag"] = "rag"
    references: list[RagReference] = Field(default_factory=list)
    insufficient_evidence: bool = False
    follow_up_questions: list[str] = Field(default_factory=list)
