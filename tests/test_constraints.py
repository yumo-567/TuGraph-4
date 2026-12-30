"""Tests for high-trust QA and complex analysis (movie domain)."""
import pytest
from graphrag.retrieval import RetrievalResult
from graphrag.generation import AnswerResult
from constraints.high_trust import (
    EvidenceTracer,
    ConsistencyEvaluator,
    ConflictDetector,
    create_high_trust_answer,
)
from analysis.movie_analysis import GraphAnalyzer, MovieAnalyzer, fallback_explain


class TestEvidenceTracer:
    def test_trace_verified_sentence(self):
        tracer = EvidenceTracer()
        answer = "Inception 的评分是 8.8。导演是 Christopher Nolan。"
        evidence = [
            {"source_name": "IMDb", "source_detail": "Inception rating 8.8", "relevance": 0.9},
        ]
        trace = tracer.trace_answer(answer, evidence)
        assert len(trace) > 0

    def test_trace_empty(self):
        tracer = EvidenceTracer()
        assert tracer.trace_answer("", []) == {}


class TestConsistencyEvaluator:
    def test_evaluate_returns_metrics(self):
        evaluator = ConsistencyEvaluator()
        retrieval = RetrievalResult(
            nodes=[{"id": "movie_tt1", "labels": ["Movie"],
                    "properties": {"title": "Inception"}}],
            edges=[],
        )
        result = evaluator.evaluate("Inception 的评分很高。", retrieval)
        assert "entity_hallucination_rate" in result

    def test_empty_retrieval(self):
        evaluator = ConsistencyEvaluator()
        result = evaluator.evaluate("测试", RetrievalResult())
        assert result["entity_hallucination_rate"] == 0.0


class TestConflictDetector:
    def test_no_conflict_when_empty(self):
        detector = ConflictDetector()
        assert detector.detect(RetrievalResult()) == []


class TestHighTrustAnswer:
    def test_create_returns_all_fields(self):
        ar = AnswerResult(
            answer="Inception 评分为 8.8。",
            evidence=[{"source_name": "IMDb",
                       "source_detail": "rating 8.8",
                       "source_type": "IMDb", "relevance": 0.9}],
            confidence=0.9,
            refusal=False,
            retrieval=RetrievalResult(
                nodes=[{"id": "movie_tt1", "labels": ["Movie"],
                        "properties": {"title": "Inception"}}],
                edges=[],
            ),
        )
        result = create_high_trust_answer(ar)
        assert "traced_answer" in result
        assert "consistency_report" in result
        assert "conflicts" in result


class TestMovieAnalysis:
    def test_fallback_explain_centrality(self):
        analysis = [{"name": "Leonardo DiCaprio", "degree_centrality": 0.9}]
        text = fallback_explain(analysis, "centrality")
        assert "核心" in text or "中心" in text

    def test_fallback_explain_community(self):
        analysis = [{"community_id": 0, "members": []}]
        text = fallback_explain(analysis, "community")
        assert "社区" in text or "聚类" in text

    def test_fallback_explain_collaboration(self):
        analysis = [{"name": "Tom Hanks", "count": 5}]
        text = fallback_explain(analysis, "collaboration")
        assert "合作" in text or "搭档" in text
