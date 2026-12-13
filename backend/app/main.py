from contextlib import asynccontextmanager
import logging
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Path, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from . import models, services
from .ai import llm, rag, vector_store
from .config import settings
from .database import Base, engine, get_db
from .schemas import BoardStats, CommentCreate, CommentRead, PostCreate, PostDetail, PostPage
from .schemas import ChatRequest, ChatResponse


logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        # 기존 DB의 pgvector 확장을 확인한 후 새 테이블만 생성합니다.
        Base.metadata.create_all(bind=engine)
    except SQLAlchemyError:
        
        raise RuntimeError(
            "PostgreSQL 연결 실패: backend/.env, ai_board DB와 PostgreSQL 실행 상태를 확인하세요."
        ) from None
    yield
    engine.dispose()


app = FastAPI(title="경험 기반 커리어 도우미 API", version="0.2.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
DB = Annotated[Session, Depends(get_db)]
PostID = Annotated[int, Path(gt=0)]


@app.exception_handler(SQLAlchemyError)
async def database_error(request: Request, exc: SQLAlchemyError):
    logger.error("Database request failed (%s)", type(exc).__name__)
    return JSONResponse(
        status_code=503,
        content={"detail": "데이터베이스에 연결할 수 없습니다. 잠시 후 다시 시도해 주세요."},
    )


@app.get("/api/health", tags=["system"])
def health(db: DB):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}


@app.get("/api/rag/status", tags=["ai"])
def rag_status(db: DB):
    return vector_store.index_status(db)


@app.get("/api/stats", response_model=BoardStats, tags=["posts"])
def stats(db: DB):
    return services.get_stats(db)


@app.get("/api/posts", response_model=PostPage, tags=["posts"])
def posts(
    db: DB,
    q: Annotated[str, Query(max_length=200)] = "",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 9,
):
    return services.list_posts(db, q=q, page=page, page_size=page_size)


@app.get("/api/posts/{post_id}", response_model=PostDetail, tags=["posts"])
def post_detail(post_id: PostID, db: DB):
    post = services.get_post(db, post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="게시글을 찾을 수 없습니다.")
    return post


@app.post("/api/posts", response_model=PostDetail, status_code=201, tags=["posts"])
def post_create(payload: PostCreate, db: DB):
    return services.create_post(db, payload)


@app.post("/api/posts/{post_id}/comments", response_model=CommentRead, status_code=201, tags=["posts"])
def comment_create(post_id: PostID, payload: CommentCreate, db: DB):
    if services.get_post(db, post_id) is None:
        raise HTTPException(status_code=404, detail="게시글을 찾을 수 없습니다.")
    return services.create_comment(db, post_id, payload)


@app.post("/api/ai/chat", response_model=ChatResponse, tags=["ai"])
@app.post("/api/rag/ask", response_model=ChatResponse, tags=["ai"])
def chat(payload: ChatRequest, db: DB):
    # 동기 SDK 호출은 동기 경로 함수에서 실행합니다.
    try:
        return rag.answer_request(db, payload)
    except llm.AIError as error:
        raise HTTPException(status_code=503, detail=str(error)) from None
