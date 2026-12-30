"""Tests for KG validation and deduplication (movie domain)."""
import pytest
from kg.validation import (
    ValidationReport,
    validate_entities,
    validate_relations,
    deduplicate_entities,
)


class TestValidationReport:
    def test_empty_report(self):
        report = ValidationReport()
        assert report.errors == []
        assert report.warnings == []
        assert report.stats == {}

    def test_report_with_errors(self):
        report = ValidationReport()
        report.add_error("e")
        report.add_warning("w")
        report.add_stat("entities", 10)
        assert len(report.errors) == 1
        assert len(report.warnings) == 1
        assert report.stats["entities"] == 10


class TestValidateEntities:
    def test_missing_required_field(self):
        entities = {"Movie": [{"id": "movie_tt1"}]}  # missing tconst, title
        report = validate_entities(entities)
        assert len(report.errors) > 0

    def test_duplicate_ids(self):
        entities = {"Movie": [
            {"id": "movie_tt1", "tconst": "tt1", "title": "A"},
            {"id": "movie_tt1", "tconst": "tt2", "title": "B"},
        ]}
        report = validate_entities(entities)
        assert len(report.errors) > 0

    def test_valid_entities_pass(self):
        entities = {"Movie": [
            {"id": "movie_tt1", "tconst": "tt1", "title": "A"},
            {"id": "movie_tt2", "tconst": "tt2", "title": "B"},
        ]}
        report = validate_entities(entities)
        assert len(report.errors) == 0


class TestValidateRelations:
    def test_orphan_relation(self):
        entities = {"Movie": [{"id": "movie_tt1", "tconst": "tt1", "title": "A"}]}
        relations = {"acted_in": [
            {"from_id": "person_nm1", "to_id": "movie_tt1", "type": "acted_in"},
        ]}
        report = validate_relations(relations, entities)
        assert len(report.errors) > 0

    def test_invalid_relation_type(self):
        entities = {"Movie": [{"id": "movie_tt1", "tconst": "tt1", "title": "A"}]}
        relations = {"fake_relation": [
            {"from_id": "movie_tt1", "to_id": "movie_tt1", "type": "fake_relation"},
        ]}
        report = validate_relations(relations, entities)
        assert len(report.warnings) > 0 or len(report.errors) > 0


class TestDeduplicate:
    def test_merges_duplicates(self):
        entities = {"Person": [
            {"id": "p1", "name": "同名演员", "nconst": "nm1"},
            {"id": "p2", "name": "同名演员", "nconst": "nm1", "birth_year": 1970},
        ]}
        result = deduplicate_entities(entities)
        assert len(result["Person"]) == 1
        assert result["Person"][0].get("birth_year") == 1970

    def test_no_false_dedup(self):
        entities = {"Person": [
            {"id": "p1", "name": "演员A", "nconst": "nm1"},
            {"id": "p2", "name": "演员B", "nconst": "nm2"},
        ]}
        result = deduplicate_entities(entities)
        assert len(result["Person"]) == 2