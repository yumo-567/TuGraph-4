"""Tests for movie KG schema and extraction."""
import pytest
import pandas as pd
from kg.schema import SCHEMA, EntityType, RelationType
from kg.extraction import (
    extract_movie_entities,
    extract_genre_entities,
    extract_person_entities,
    extract_profession_entities,
    extract_character_entities,
    extract_basic_relations,
)


class TestSchema:
    def test_has_required_entities(self):
        required = {"Movie", "Person", "Genre", "Profession", "Character"}
        assert required <= set(SCHEMA["entities"].keys())

    def test_has_required_relations(self):
        required = {"acted_in", "directed", "wrote", "has_genre",
                    "has_profession", "portrays", "appears_in"}
        assert required <= set(SCHEMA["relations"].keys())

    def test_each_entity_has_id(self):
        for etype, props in SCHEMA["entities"].items():
            assert "id" in props, f"{etype} missing id"


class TestMovieEntities:
    def test_count_and_fields(self):
        df = pd.DataFrame({
            "tconst": ["tt0000001", "tt0000002"],
            "primaryTitle": ["Inception", "Interstellar"],
            "startYear": [2010, 2014],
            "runtimeMinutes": [148, 169],
            "genres": ["Action,Sci-Fi", "Adventure,Drama,Sci-Fi"],
            "averageRating": [8.8, 8.7],
            "numVotes": [2400000, 1900000],
        })
        ents = extract_movie_entities(df)
        assert len(ents) == 2
        assert ents[0]["id"] == "movie_tt0000001"
        assert ents[0]["title"] == "Inception"
        assert ents[0]["year"] == 2010
        assert ents[0]["rating"] == 8.8


class TestGenreEntities:
    def test_dedup(self):
        df = pd.DataFrame({"genres": ["Action,Sci-Fi", "Action,Drama", "Sci-Fi"]})
        ents = extract_genre_entities(df)
        names = sorted(e["name"] for e in ents)
        assert names == ["Action", "Drama", "Sci-Fi"]
        assert all(e["id"].startswith("genre_") for e in ents)


class TestPersonEntities:
    def test_union_principals_and_crew(self):
        principals = pd.DataFrame({"nconst": ["nm1", "nm2"]})
        crew = pd.DataFrame({
            "directors": ["nm2,nm3"],
            "writers": ["nm1"],
        })
        names = pd.DataFrame({
            "nconst": ["nm1", "nm2", "nm3"],
            "primaryName": ["A", "B", "C"],
            "birthYear": [1970, 1980, 1965],
            "deathYear": [None, None, None],
            "primaryProfession": ["actor", "actor,director", "director,writer"],
        })
        ents = extract_person_entities(names, principals, crew)
        assert len(ents) == 3
        ids = {e["nconst"] for e in ents}
        assert ids == {"nm1", "nm2", "nm3"}


class TestProfessionEntities:
    def test_split_and_dedup(self):
        names = pd.DataFrame({
            "primaryProfession": ["actor,producer", "director,writer", "actor"],
        })
        ents = extract_profession_entities(names)
        names_set = {e["name"] for e in ents}
        assert names_set == {"actor", "producer", "director", "writer"}


class TestCharacterEntities:
    def test_skip_self_and_empty(self):
        df = pd.DataFrame({
            "tconst": ["tt1", "tt1", "tt2", "tt2"],
            "nconst": ["nm1", "nm2", "nm3", "nm4"],
            "characters": ['["Himself"]', '["Tony Stark"]', '["Narrator"]', "\\N"],
        })
        ents, parsed = extract_character_entities(df)
        char_names = {e["name"] for e in ents}
        assert "Tony Stark" in char_names
        assert "Himself" not in char_names
        assert len(parsed) == 1  # only Tony Stark; Self/Narrator filtered


class TestRelations:
    def test_basic_relations_generated(self):
        entities = {
            "Movie": [{"id": "movie_tt1", "tconst": "tt1", "title": "X",
                       "genres": "Action,Drama", "rating": 8.0}],
            "Genre": [{"id": "genre_Action", "name": "Action"},
                      {"id": "genre_Drama", "name": "Drama"}],
            "Person": [{"id": "person_nm1", "nconst": "nm1", "name": "P",
                        "profession": "actor"}],
            "Profession": [{"id": "profession_actor", "name": "actor"}],
            "Character": [{"id": "character_abc", "name": "Hero", "movie_tconst": "tt1"}],
        }
        movies_df = pd.DataFrame({"tconst": ["tt1"]})
        principals_df = pd.DataFrame({
            "tconst": ["tt1"], "nconst": ["nm1"], "category": ["actor"],
            "characters": ['["Hero"]'], "ordering": [1],
        })
        crew_df = pd.DataFrame({
            "tconst": ["tt1"], "directors": ["nm2"], "writers": ["nm3"],
        })
        parsed = [("tt1", "nm1", "Hero", "character_abc")]

        rels = extract_basic_relations(entities, movies_df, principals_df, crew_df, parsed)
        assert len(rels["has_genre"]) == 2
        assert len(rels["has_profession"]) == 1
        assert len(rels["acted_in"]) == 1
        assert len(rels["directed"]) == 1
        assert len(rels["wrote"]) == 1
        assert len(rels["portrays"]) == 1
        assert len(rels["appears_in"]) == 1