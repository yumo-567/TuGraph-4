"""Tests for GraphRAG core — movie domain."""
import os
import pytest
from graphrag.llm_client import LLMClient
from graphrag.question_understanding import (
    extract_entities_from_question,
    classify_intent,
    INTENT_TYPES,
)
from graphrag.text2cypher import generate_cypher, _match_template, _validate_cypher

has_api_key = bool(os.getenv("BAILIAN_API_KEY"))
requires_llm = pytest.mark.skipif(not has_api_key, reason="BAILIAN_API_KEY not set")


class TestLLMClient:
    def test_client_initialization(self):
        client = LLMClient()
        assert client.model is not None
        assert client.base_url is not None

    @requires_llm
    def test_llm_client_responds(self):
        client = LLMClient()
        response = client.chat([{"role": "user", "content": "回复OK，只回复这两个字母"}])
        assert "OK" in response.upper()

    def test_retry_on_failure(self):
        client = LLMClient()
        try:
            client.chat([], temperature=0.0)
        except Exception:
            pass


class TestEntityExtraction:
    def test_extraction_structure(self):
        result = extract_entities_from_question("测试问题")
        assert isinstance(result, list)

    def test_fallback_genre_extraction(self):
        """Without LLM, genre words should still be extracted by fallback rules."""
        result = extract_entities_from_question("推荐几部好看的科幻电影")
        genres = [e for e in result if e.get("entity_type") == "Genre"]
        assert any(g.get("entity_text", "") in ("科幻", "Sci-Fi") for g in genres)

    @requires_llm
    def test_extract_person_from_question(self):
        result = extract_entities_from_question("Leonardo DiCaprio 演过哪些电影")
        persons = [e for e in result if e.get("entity_type") == "Person"]
        assert len(persons) > 0


class TestIntentClassification:
    def test_fallback_intent_returns_known(self):
        result = classify_intent("推荐几部科幻电影")
        assert result in INTENT_TYPES

    def test_fallback_collaboration(self):
        assert classify_intent("小李子都和谁合作过") == "合作查询"

    def test_fallback_path(self):
        assert classify_intent("两人之间是几度分隔") == "关联路径"


class TestText2Cypher:
    def test_match_template_returns_cypher(self):
        cypher = _match_template("类型查询")
        assert "Genre" in cypher
        assert "RETURN" in cypher.upper()

    def test_validate_cypher_rejects_no_return(self):
        assert not _validate_cypher("MATCH (n) WHERE n.title = 'x'")
        assert _validate_cypher("MATCH (n) RETURN n")

    def test_validate_cypher_rejects_dangerous(self):
        assert not _validate_cypher("MATCH (n) DETACH DELETE n")
        assert not _validate_cypher("DROP INDEX idx")

    def test_generate_cypher_fills_genre(self):
        entities = [{"entity_text": "科幻", "entity_type": "Genre", "confidence": 0.9}]
        cypher = generate_cypher("有什么科幻电影", entities)
        assert "Genre" in cypher
        assert "Sci-Fi" in cypher  # 中文类型名映射为 IMDb 英文类型名
        assert "RETURN" in cypher.upper()

    def test_generate_cypher_always_has_return(self):
        entities = [{"entity_text": "Inception", "entity_type": "Movie", "confidence": 0.9}]
        cypher = generate_cypher("查询Inception", entities)
        if cypher:
            assert "RETURN" in cypher.upper()

class TestRegressionFixes:
    """Regression tests for eval-suite failures (fixed 2026-12-30)."""

    def test_fill_template_name_order(self):
        """$name must not corrupt $name1/$name2 placeholders."""
        from graphrag.text2cypher import _fill_template_params
        tpl = "MATCH (a {name: $name1}), (b {name: $name2}) RETURN a, b"
        ent = [{"entity_text": "Leonardo DiCaprio", "entity_type": "Person"},
               {"entity_text": "Meryl Streep", "entity_type": "Person"}]
        out = _fill_template_params(tpl, ent)
        assert "'Leonardo DiCaprio'1" not in out
        assert "Leonardo DiCaprio" in out and "Meryl Streep" in out

    def test_shortest_path_template_uses_algo(self):
        from graphrag.text2cypher import _match_template
        tpl = _match_template("关联路径")
        assert "algo.shortestPath" in tpl

    def test_birth_year_template(self):
        from graphrag.text2cypher import generate_cypher
        ent = [{"entity_text": "Tom Hanks", "entity_type": "Person"}]
        c = generate_cypher("Tom Hanks 出生于哪一年？", ent)
        assert "birth_year" in c

    def test_genre_priority_over_intent(self):
        from graphrag.text2cypher import generate_cypher
        ent = [{"entity_text": "Comedy", "entity_type": "Genre"}]
        c = generate_cypher("高分喜剧电影有哪些？", ent)
        assert "Genre {name: 'Comedy'}" in c

    def test_year_filter_template(self):
        from graphrag.text2cypher import generate_cypher
        c = generate_cypher("2023年有哪些高分电影？", [])
        assert "m.year = 2023" in c

    def test_actor_count_routing(self):
        from graphrag.text2cypher import generate_cypher
        c = generate_cypher("哪个演员参演电影最多？", [])
        assert "acted_in" in c and "count" in c.lower()


class TestPathAndGenreFixes:
    def test_path_ids_expand_to_nodes(self):
        from graphrag.retrieval import retrieve_subgraph

        class FakeClient:
            def execute_cypher(self, cypher, graph="default"):
                if "id(n) IN" in cypher:
                    return {"result": [[
                        '{"identity":1,"label":"Movie","properties":{"id":"movie_tt1","title":"X"}}'
                    ]], "header": [{"name": "n"}]}
                return {"result": [["[V[1],E[1_2_0_0_0],V[2]]"]],
                        "header": [{"name": "path"}]}

        res = retrieve_subgraph(FakeClient(), "MATCH ... RETURN path", expand_neighbors=False)
        ids = [n["id"] for n in res.nodes]
        assert "movie_tt1" in ids

    def test_invalid_genre_entity_ignored(self):
        from graphrag.text2cypher import generate_cypher
        ent = [{"entity_text": "Genre", "entity_type": "Genre"}]
        c = generate_cypher("各类型电影数量分布如何？", ent)
        assert "name: 'Genre'" not in c
