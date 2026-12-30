"""知识图谱 Schema 定义 — IMDb 影视知识图谱."""
from enum import Enum


class EntityType(str, Enum):
    Movie = "Movie"
    Person = "Person"
    Genre = "Genre"
    Profession = "Profession"
    Character = "Character"


class RelationType(str, Enum):
    acted_in = "acted_in"
    directed = "directed"
    wrote = "wrote"
    has_genre = "has_genre"
    has_profession = "has_profession"
    portrays = "portrays"
    appears_in = "appears_in"


SCHEMA = {
    "entities": {
        "Movie": {
            "id": {"type": "str", "required": True},
            "tconst": {"type": "str", "required": True},
            "title": {"type": "str", "required": True},
            "year": {"type": "int", "required": False},
            "runtime": {"type": "int", "required": False},
            "rating": {"type": "float", "required": False},
            "votes": {"type": "int", "required": False},
            "genres": {"type": "str", "required": False},
        },
        "Person": {
            "id": {"type": "str", "required": True},
            "nconst": {"type": "str", "required": True},
            "name": {"type": "str", "required": True},
            "birth_year": {"type": "int", "required": False},
            "death_year": {"type": "int", "required": False},
            "profession": {"type": "str", "required": False},
        },
        "Genre": {
            "id": {"type": "str", "required": True},
            "name": {"type": "str", "required": True},
        },
        "Profession": {
            "id": {"type": "str", "required": True},
            "name": {"type": "str", "required": True},
        },
        "Character": {
            "id": {"type": "str", "required": True},
            "name": {"type": "str", "required": True},
            "movie_tconst": {"type": "str", "required": False},
        },
    },
    "relations": {
        "acted_in": {
            "from": "Person",
            "to": "Movie",
            "properties": {
                "character": {"type": "str", "required": False},
                "billing_order": {"type": "int", "required": False},
            },
        },
        "directed": {
            "from": "Person",
            "to": "Movie",
            "properties": {},
        },
        "wrote": {
            "from": "Person",
            "to": "Movie",
            "properties": {},
        },
        "has_genre": {
            "from": "Movie",
            "to": "Genre",
            "properties": {},
        },
        "has_profession": {
            "from": "Person",
            "to": "Profession",
            "properties": {},
        },
        "portrays": {
            "from": "Person",
            "to": "Character",
            "properties": {},
        },
        "appears_in": {
            "from": "Character",
            "to": "Movie",
            "properties": {},
        },
    },
}