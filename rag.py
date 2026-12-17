"""RAG"""
import os
from pathlib import Path

from dotenv import load_dotenv
from chromadb.utils import embedding_functions
from openai import OpenAI

import chromadb


load_dotenv()
api_key = os.environ["OPENAI_API_KEY"]

# 실행한 폴더가 아니라 이 파일의 위치를 기준으로 한다.
# MCP 서버처럼 다른 폴더에서 실행돼도 같은 chroma_data를 보게 하기 위함.
CHROMA_PATH = Path(__file__).parent / "chroma_data"

client = chromadb.PersistentClient(path=str(CHROMA_PATH))
embed = embedding_functions.OpenAIEmbeddingFunction(
  api_key=api_key, model_name="text-embedding-3-small"
)
collection = client.get_or_create_collection(name="posts", embedding_function=embed)


# 코사인 거리 기준. 이보다 먼 청크는 질문과 관련 없는 것으로 보고 버린다.
MAX_DISTANCE = 0.70


def search(query, k=3):
  """Chroma에서 질문과 가까운 청크를 찾는다. 기준보다 먼 청크는 제외한다."""
  result = collection.query(query_texts=[query], n_results=k)
  chunks = [
    {
      "post_id": meta["post_id"],
      "title": meta["title"],
      "kind": meta["kind"],
      "text": doc,
      "distance": dist,
    }
    for doc, meta, dist in zip(
      result["documents"][0], result["metadatas"][0], result["distances"][0]
    )
  ]
  return [chunk for chunk in chunks if chunk["distance"] <= MAX_DISTANCE]


llm = OpenAI(api_key=api_key)
LLM_MODEL = "gpt-6-luna"

NOT_FOUND = "게시판에서 관련 내용을 찾지 못했습니다."

SYSTEM_PROMPT = f"""당신은 게시판 도우미입니다.
[게시판 자료]에 있는 내용만 근거로 한국어로 답하세요.
자료에 답이 없으면 "{NOT_FOUND}"라고만 답하세요.
근거로 쓴 자료는 문장 끝에 [1], [2]처럼 번호로 표시하세요."""


def build_context(chunks):
  """검색된 청크에 번호를 붙여 프롬프트에 넣을 글로 만든다."""
  lines = []
  for n, chunk in enumerate(chunks, start=1):
    kind = "게시글" if chunk["kind"] == "post" else "댓글"
    lines.append(f"[{n}] ({kind}) {chunk['text']}")
  return "\n\n".join(lines)


def collect_sources(chunks):
  """청크들이 속한 게시글을 중복 없이, 검색 순서대로 모은다."""
  sources = {}
  for chunk in chunks:
    sources.setdefault(chunk["post_id"], {"id": chunk["post_id"], "title": chunk["title"]})
  return list(sources.values())


def ask(question):
  """검색 → 프롬프트 구성 → LLM 호출까지 하고 결과를 돌려준다."""
  chunks = search(question)
  if not chunks:
    return {"answer": NOT_FOUND, "sources": []}
  response = llm.responses.create(
    model=LLM_MODEL,
    instructions=SYSTEM_PROMPT,
    input=f"[게시판 자료]\n{build_context(chunks)}\n\n[질문]\n{question}",
  )
  return {"answer": response.output_text, "sources": collect_sources(chunks)}