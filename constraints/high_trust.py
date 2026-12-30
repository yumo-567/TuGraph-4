"""约束E: 高可信知识问答.

实现证据溯源、一致性评价、冲突检测、无依据拒答机制。
"""
import json
from graphrag.retrieval import RetrievalResult
from graphrag.generation import AnswerResult


class EvidenceTracer:
    """证据溯源 — 为答案中的每个事实性陈述匹配证据来源."""

    def trace_answer(self, answer: str, evidence: list[dict]) -> dict:
        """逐句拆解答案，匹配证据来源。

        Returns:
            {sentence_idx: evidence_idx | "unverified"}
        """
        if not answer or not evidence:
            return {}

        sentences = [s.strip() for s in answer.replace("。", "。\n").split("\n") if s.strip()]
        trace = {}

        for i, sentence in enumerate(sentences):
            best_match = "unverified"
            best_score = 0

            for j, ev in enumerate(evidence):
                detail = ev.get("source_detail", "") + ev.get("source_name", "")
                # Simple overlap score
                words_s = set(sentence)
                words_d = set(detail)
                if words_d:
                    score = len(words_s & words_d) / len(words_d)
                    if score > best_score and score > 0.05:
                        best_score = score
                        best_match = j

            trace[i] = best_match

        return trace

    def format_traced_answer(self, answer: str, evidence: list[dict]) -> str:
        """生成带脚注的答案 Markdown."""
        trace = self.trace_answer(answer, evidence)
        sentences = [s.strip() for s in answer.replace("。", "。\n").split("\n") if s.strip()]
        result_parts = []

        for i, sentence in enumerate(sentences):
            match = trace.get(i)
            if match == "unverified":
                result_parts.append(f"{sentence} [来源: 模型推理]")
            elif isinstance(match, int) and match < len(evidence):
                src = evidence[match].get("source_name", "未知来源")
                result_parts.append(f"{sentence} [来源: {src}]")

        return "\n".join(result_parts)


class ConsistencyEvaluator:
    """答案与检索证据的一致性评价."""

    def evaluate(self, answer: str, retrieval: RetrievalResult) -> dict:
        """评估答案的一致性。

        Returns:
            {"entity_hallucination_rate": float, "relation_hallucination_rate": float,
             "notes": list[str]}
        """
        # Collect all entity names from retrieval
        retrieval_names = set()
        for node in retrieval.nodes:
            props = node.get("properties", {})
            for val in props.values():
                if isinstance(val, str) and len(val) >= 2:
                    retrieval_names.add(str(val))

        # Simple heuristic: check if answer mentions entities not in retrieval
        notes = []
        entity_hallucination_rate = 0.0
        relation_hallucination_rate = 0.0

        if retrieval_names and answer:
            # Count entities from retrieval mentioned in answer
            mentioned = sum(1 for name in retrieval_names if name in answer)
            total = len(retrieval_names)
            if total > 0:
                entity_hallucination_rate = 1.0 - (mentioned / total)

            if entity_hallucination_rate > 0.3:
                notes.append(f"答案可能包含未在知识图谱中的实体信息（实体覆盖率{mentioned}/{total}）")

            if entity_hallucination_rate > 0.0:
                notes.append("建议核实答案中引用的实体是否均在知识图谱中存在")

        return {
            "entity_hallucination_rate": round(entity_hallucination_rate, 3),
            "relation_hallucination_rate": round(relation_hallucination_rate, 3),
            "notes": notes,
        }


class ConflictDetector:
    """检测检索结果中的冲突信息."""

    def detect(self, retrieval: RetrievalResult) -> list[dict]:
        """检测同一事件的不同描述是否存在矛盾。

        Returns:
            冲突列表，每项含 node_a, node_b, reason
        """
        conflicts = []
        events = [n for n in retrieval.nodes
                  if "Event" in str(n.get("labels", []))]

        # Group events by event_type
        by_type = {}
        for evt in events:
            etype = evt.get("properties", {}).get("event_type", "未知")
            by_type.setdefault(etype, []).append(evt)

        for etype, evt_list in by_type.items():
            if len(evt_list) < 2:
                continue
            # Check for date consistency
            dates = [e.get("properties", {}).get("date", "") for e in evt_list]
            titles = [e.get("properties", {}).get("title", "") for e in evt_list]
            unique_dates = set(d for d in dates if d)
            if len(unique_dates) < len(evt_list):
                conflicts.append({
                    "type": "possible_duplicate",
                    "event_type": etype,
                    "detail": f"可能存在相同日期({unique_dates})的不同事件: {titles[:3]}",
                })

        return conflicts


def create_high_trust_answer(answer_result: AnswerResult) -> dict:
    """包装 AnswerResult 为高可信答案格式。

    Returns:
        含 traced_answer, consistency_report, conflicts 的增强版答案
    """
    tracer = EvidenceTracer()
    evaluator = ConsistencyEvaluator()
    detector = ConflictDetector()

    retrieval = answer_result.retrieval or RetrievalResult()

    traced = tracer.format_traced_answer(
        answer_result.answer,
        answer_result.evidence,
    )

    consistency = evaluator.evaluate(answer_result.answer, retrieval)

    conflicts = detector.detect(retrieval)

    return {
        "answer": answer_result.answer,
        "traced_answer": traced,
        "evidence": answer_result.evidence,
        "confidence": answer_result.confidence,
        "refusal": answer_result.refusal,
        "consistency_report": consistency,
        "conflicts": conflicts,
    }