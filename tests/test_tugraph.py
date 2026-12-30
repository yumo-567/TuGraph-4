"""Tests for TuGraph client and movie cypher templates."""
import pytest
from kg.import_to_tugraph import TuGraphClient
from kg.cypher_templates import ALL_TEMPLATES


class TestTuGraphClient:
    def test_client_initialization(self):
        from config import Config
        client = TuGraphClient()
        assert client.host == Config.TUGRAPH_HOST
        assert client.port == Config.TUGRAPH_PORT

    def test_client_custom_config(self):
        client = TuGraphClient(host="127.0.0.1", port=9090, user="test", password="pwd")
        assert client.host == "127.0.0.1"
        assert client.port == 9090


class TestCypherTemplates:
    def test_at_least_12_templates(self):
        assert len(ALL_TEMPLATES) >= 12

    def test_each_template_returns_tuple(self):
        for name, template_fn in ALL_TEMPLATES:
            result = template_fn()
            assert isinstance(result, tuple)
            assert len(result) == 2
            assert isinstance(result[0], str)
            assert isinstance(result[1], str)

    def test_all_cypher_queries_have_return(self):
        for name, template_fn in ALL_TEMPLATES:
            _, cypher = template_fn()
            assert "RETURN" in cypher.upper(), f"{name} missing RETURN"

    def test_movie_query_template(self):
        _, cypher = ALL_TEMPLATES[0][1]()
        assert "Movie" in cypher
        assert "$" in cypher