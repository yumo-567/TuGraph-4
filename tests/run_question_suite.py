"""跑 50 题测试集 — 记录 GraphRAG pipeline 的响应统计.

用法: python -m tests.run_question_suite
输出: data/eval_results.json + data/eval_report.md
"""
import json
import time
from pathlib import Path
from graphrag.generation import graphrag_pipeline


def main():
    root = Path(__file__).resolve().parent.parent
    q_path = root / "data" / "test_questions.json"
    data = json.load(open(q_path, encoding="utf-8"))
    questions = data["questions"]

    results = []
    t_all = time.time()

    for i, item in enumerate(questions):
        q = item["question"]
        cat = item["category"]
        print(f"[{i+1}/{len(questions)}] ({cat}) {q[:60]}", flush=True)
        t0 = time.time()
        try:
            r = graphrag_pipeline(q)
            rec = {
                "idx": i + 1,
                "category": cat,
                "question": q,
                "answer": r.answer,
                "confidence": r.confidence,
                "refusal": r.refusal,
                "cypher": r.retrieval.cypher_executed if r.retrieval else "",
                "nodes": len(r.retrieval.nodes) if r.retrieval else 0,
                "edges": len(r.retrieval.edges) if r.retrieval else 0,
                "evidence_count": len(r.evidence or []),
                "elapsed": round(time.time() - t0, 2),
                "error": None,
            }
        except Exception as e:
            rec = {
                "idx": i + 1,
                "category": cat,
                "question": q,
                "answer": "",
                "confidence": 0.0,
                "refusal": True,
                "cypher": "",
                "nodes": 0,
                "edges": 0,
                "evidence_count": 0,
                "elapsed": round(time.time() - t0, 2),
                "error": str(e)[:300],
            }
        results.append(rec)
        print(f"   -> conf={rec['confidence']} refusal={rec['refusal']} "
              f"nodes={rec['nodes']} {rec['elapsed']}s", flush=True)

    out_json = root / "data" / "eval_results.json"
    json.dump(results, open(out_json, "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)

    # Summary
    answered = [r for r in results if not r["refusal"]]
    refused = [r for r in results if r["refusal"]]
    by_cat = {}
    for r in results:
        c = by_cat.setdefault(r["category"], {"total": 0, "answered": 0})
        c["total"] += 1
        if not r["refusal"]:
            c["answered"] += 1

    lines = ["# 测试集评测报告", ""]
    lines.append(f"- 总题数: {len(results)}")
    lines.append(f"- 已回答: {len(answered)} ({len(answered)/len(results)*100:.0f}%)")
    lines.append(f"- 拒答: {len(refused)}")
    lines.append(f"- 平均耗时: {sum(r['elapsed'] for r in results)/len(results):.1f}s")
    lines.append(f"- 总耗时: {time.time()-t_all:.0f}s")
    lines.append("")
    lines.append("| 类别 | 总数 | 已回答 | 通过率 |")
    lines.append("|------|------|--------|--------|")
    for cat, st in by_cat.items():
        lines.append(f"| {cat} | {st['total']} | {st['answered']} | {st['answered']/st['total']*100:.0f}% |")
    lines.append("")
    lines.append("## 全部题目结果")
    lines.append("")
    lines.append("| # | 类别 | 问题 | 置信度 | 拒答 | 节点数 | 耗时s |")
    lines.append("|---|------|------|--------|------|--------|-------|")
    for r in results:
        lines.append(
            f"| {r['idx']} | {r['category']} | {r['question'][:40]} | "
            f"{r['confidence']} | {'是' if r['refusal'] else '否'} | {r['nodes']} | {r['elapsed']} |"
        )

    out_md = root / "data" / "eval_report.md"
    out_md.write_text("\n".join(lines), encoding="utf-8")
    print("\nSaved:", out_json, out_md, flush=True)
    print(f"Answered {len(answered)}/{len(results)}", flush=True)


if __name__ == "__main__":
    main()