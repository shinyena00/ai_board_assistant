"""검색 평가: 질문마다 검색만 돌려서(답변 생성 없음) 정답 글을 찾아오는지 채점한다.

python -m eval.run_eval                  기본 임계값(.env RAG_SCORE_THRESHOLD, 기본 0.55)
python -m eval.run_eval --threshold 0.6  임계값을 바꿔서 비교

채점 기준
- 정답 글이 있는 질문: 정답 글 중 하나라도 상위 K개 안에 있으면 맞음 (Hit@K)
  MRR: 처음 나온 정답 글 순위의 역수 평균 (1등=1, 2등=0.5, 3등=0.33 ...)
- 정답이 "없음"인 질문: 임계값을 넘는 글이 하나도 없으면 맞음
"""
import argparse
import json
import time
from pathlib import Path

from rag import store

K = 5


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--threshold", type=float, default=store.SCORE_THRESHOLD)
    ap.add_argument("--file", default=str(Path(__file__).parent / "questions.json"))
    args = ap.parse_args()

    questions = json.loads(Path(args.file).read_text(encoding="utf-8"))
    hits = rr_sum = n_pos = none_ok = n_none = 0
    misses = []
    print(f"임계값 {args.threshold}, 상위 {K}개 기준\n")
    for i, item in enumerate(questions):
        if i and i % 50 == 0:
            time.sleep(61)  # 무료 구간 분당 한도
        results = store.search(item["q"], max_posts=K, threshold=args.threshold)
        got = [h["post_id"] for h in results]
        expected = item["answer_posts"]
        shown = ", ".join(f"{h['post_id']}({h['score']:.2f})" for h in results) or "-"
        if expected:
            n_pos += 1
            ranks = [got.index(p) + 1 for p in expected if p in got]
            ok = bool(ranks)
            hits += ok
            rr_sum += 1 / min(ranks) if ranks else 0
        else:
            n_none += 1
            ok = not got
            none_ok += ok
        print(f"{'O' if ok else 'X'} {item['q']}\n    정답 {expected or '없음'} / 결과 {shown}")
        if not ok:
            misses.append(item["q"])

    print("\n=== 결과 ===")
    if n_pos:
        print(f"Hit@{K}: {hits}/{n_pos} = {hits / n_pos:.2f}")
        print(f"MRR:   {rr_sum / n_pos:.2f}")
    if n_none:
        print(f"'관련 글 없음' 정답: {none_ok}/{n_none}")
    print(f"전체: {hits + none_ok}/{len(questions)}")


if __name__ == "__main__":
    main()
