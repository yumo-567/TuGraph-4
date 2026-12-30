"""Tests for GraphRAG retrieval and answer generation."""
import os
import pytest
from graphrag.retrieval import RetrievalResult, retrieve_subgraph
from graphrag.generation import AnswerResult, generate_answer, graphrag_pipeline

has_api_key = bool(os.getenv("BAILIAN_API_KEY"))
requires_llm = pytest.mark.skipif(not has_api_key, reason="BAILIAN_API_KEY not set")


class TestRetrievalResult:
    def test_empty_result(self):
        result = RetrievalResult()
        assert result.nodes == []
        assert result.edges == []
        assert result.success is True

    def test_result_with_data(self):
        result = RetrievalResult(
            nodes=[{"id": "c1", "name": "A"}],
            edges=[{"from": "c1", "to": "c2"}],
            cypher_executed="MATCH (n) RETURN n",
        )
        assert len(result.nodes) == 1
        assert len(result.edges) == 1
        assert result.success is True

    def test_failed_result(self):
        result = RetrievalResult(
            success=False,
            error_message="Connection refused",
        )
        assert result.success is False
        assert result.error_message == "Connection refused"


class TestAnswerResult:
    def test_refusal_answer(self):
        result = AnswerResult(
            answer="抱歉，当前知识库中未找到相关信息。",
            refusal=True,
            confidence=0.0,
        )
        assert result.refusal is True
        assert "未找到" in result.answer

    def test_answer_with_evidence(self):
        result = AnswerResult(
            answer="平安银行有3条违规记录。",
            evidence=[
                {"source_type": "巨潮公告", "source_name": "平安银行违规处罚公告",
                 "source_detail": "因信息披露违规被处罚", "relevance": 0.9},
            ],
            confidence=0.85,
            refusal=False,
        )
        assert len(result.evidence) == 1
        assert result.confidence == 0.85
        assert not result.refusal


class TestGenerateAnswer:
    def test_refuse_when_no_data(self):
        """Empty retrieval should trigger refusal."""
        retrieval = RetrievalResult(nodes=[], edges=[])
        result = generate_answer("测试问题", retrieval)
        assert result.refusal is True
        assert "未找到" in result.answer or "无" in result.answer

    @requires_llm
    def test_generate_answer_with_data(self):
        """Should generate answer with evidence when data exists."""
        retrieval = RetrievalResult(
            nodes=[
                {"id": "movie_tt1", "labels": ["Movie"], "properties": {"title": "测试电影"}},
                {"id": "person_nm1", "labels": ["Person"], "properties": {
                    "name": "测试演员", "profession": "actor"}},
            ],
            edges=[],
            cypher_executed="MATCH (n) RETURN n",
        )
        result = generate_answer("测试电影有哪些演员", retrieval)
        assert len(result.answer) > 0
        assert not result.refusal

    @requires_llm
    def test_pipeline_with_fallback(self):
        """Pipeline should handle failures gracefully."""
        result = graphrag_pipeline("查询不存在的电影XYZ123")
        # Should not throw, may refuse due to empty results
        assert isinstance(result, AnswerResult)
        assert result.answer  # Should have some response