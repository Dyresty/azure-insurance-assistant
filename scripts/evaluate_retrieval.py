"""Retrieval evaluation on labelled questions (eval/questions.json).

Reports Hit@k and MRR for the configured search backend (Azure AI Search if
AZURE_SEARCH_ENDPOINT is set, local keyword search otherwise). With --faithfulness
an LLM answers each question from the retrieved clauses only and a second call
judges whether every statement is supported by those clauses.

    python -m scripts.evaluate_retrieval
    python -m scripts.evaluate_retrieval --k 3 --faithfulness
"""

import argparse
import json
from pathlib import Path

from app.search import search_policy_terms

QUESTIONS = Path(__file__).resolve().parent.parent / "eval" / "questions.json"


def evaluate(questions: list[dict], k: int = 3, search=search_policy_terms) -> dict:
    hits, reciprocal_ranks, misses = 0, 0.0, []
    for item in questions:
        ids = [c["id"] for c in search(item["question"], k)]
        rank = next((i for i, cid in enumerate(ids, 1) if cid in item["expected"]), None)
        if rank:
            hits += 1
            reciprocal_ranks += 1 / rank
        else:
            misses.append({"question": item["question"], "expected": item["expected"], "got": ids})
    n = len(questions)
    return {"n": n, "k": k, "hit_at_k": hits / n, "mrr": reciprocal_ranks / n, "misses": misses}


def faithfulness(questions: list[dict], k: int = 3) -> float:
    from langchain_core.messages import HumanMessage, SystemMessage

    from app.agent import build_llm

    llm = build_llm()
    supported = 0
    for item in questions:
        clauses = search_policy_terms(item["question"], k)
        context = "\n\n".join(f"({c['document']}, Abschnitt {c['section']})\n{c['content']}" for c in clauses)
        answer = llm.invoke(
            [
                SystemMessage("Beantworte die Frage nur mit den folgenden Klauseln, in zwei Sätzen. Sage, wenn sie die Frage nicht regeln.\n\n" + context),
                HumanMessage(item["question"]),
            ]
        ).content
        verdict = llm.invoke(
            [
                SystemMessage("Prüfe, ob jede Aussage der Antwort durch die Klauseln belegt ist. Antworte nur mit JA oder NEIN."),
                HumanMessage(f"Klauseln:\n{context}\n\nAntwort:\n{answer}"),
            ]
        ).content
        supported += verdict.strip().upper().startswith("JA")
    return supported / len(questions)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--k", type=int, default=3)
    parser.add_argument("--faithfulness", action="store_true")
    args = parser.parse_args()

    questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    result = evaluate(questions, args.k)
    print(f"questions: {result['n']}  Hit@{args.k}: {result['hit_at_k']:.3f}  MRR: {result['mrr']:.3f}")
    for miss in result["misses"]:
        print(f"  miss: {miss['question']}  expected {miss['expected']}  got {miss['got']}")
    if args.faithfulness:
        print(f"faithfulness: {faithfulness(questions, args.k):.3f}")


if __name__ == "__main__":
    main()
