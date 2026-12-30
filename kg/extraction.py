"""IMDb 影视知识图谱 — 实体与关系抽取."""
import json
import hashlib
import pandas as pd
from config import Config

# 非真人角色名，过滤掉
_SKIP_CHARACTERS = {"", "himself", "herself", "self", "narrator", "unknown"}


# ── Entity Extraction ──────────────────────────────────────────

def extract_movie_entities(df: pd.DataFrame) -> list[dict]:
    """从 movies.csv 抽取 Movie 实体."""
    entities = []
    for _, row in df.iterrows():
        tconst = str(row.get("tconst", ""))
        entities.append({
            "id": f"movie_{tconst}",
            "tconst": tconst,
            "title": str(row.get("primaryTitle", "")),
            "year": _safe_int(row.get("startYear")),
            "runtime": _safe_int(row.get("runtimeMinutes")),
            "rating": _safe_float(row.get("averageRating")),
            "votes": _safe_int(row.get("numVotes")),
            "genres": str(row.get("genres", "")),
        })
    return entities


def extract_genre_entities(movies_df: pd.DataFrame) -> list[dict]:
    """从电影的 genres 字段抽取去重 Genre 实体."""
    genres = set()
    for g in movies_df.get("genres", pd.Series(dtype=str)).dropna():
        for name in str(g).split(","):
            name = name.strip()
            if name and name != "\\N":
                genres.add(name)
    return [
        {"id": f"genre_{_slug(g)}", "name": g}
        for g in sorted(genres)
    ]


def extract_person_entities(
    names_df: pd.DataFrame,
    principals_df: pd.DataFrame,
    crew_df: pd.DataFrame,
) -> list[dict]:
    """从演员表 + 剧组名单抽取 Person 实体（去重）."""
    # Collect all nconsts referenced
    referenced = set()
    if principals_df is not None and len(principals_df) > 0:
        referenced.update(principals_df["nconst"].dropna().astype(str))
    if crew_df is not None and len(crew_df) > 0:
        for col in ("directors", "writers"):
            for v in crew_df[col].dropna():
                for n in str(v).split(","):
                    n = n.strip()
                    if n and n != "\\N":
                        referenced.add(n)

    # Name info lookup
    name_info = {}
    if names_df is not None and len(names_df) > 0:
        for _, row in names_df.iterrows():
            name_info[str(row["nconst"])] = row

    entities = []
    for nconst in sorted(referenced):
        info = name_info.get(nconst)
        if info is not None:
            entities.append({
                "id": f"person_{nconst}",
                "nconst": nconst,
                "name": str(info.get("primaryName", "")),
                "birth_year": _safe_int(info.get("birthYear")),
                "death_year": _safe_int(info.get("deathYear")),
                "profession": str(info.get("primaryProfession", "")),
            })
        else:
            entities.append({
                "id": f"person_{nconst}",
                "nconst": nconst,
                "name": "",
                "birth_year": None,
                "death_year": None,
                "profession": "",
            })
    return entities


def extract_profession_entities(names_df: pd.DataFrame) -> list[dict]:
    """从 primaryProfession 字段抽取去重 Profession 实体."""
    profs = set()
    if names_df is not None and len(names_df) > 0:
        for v in names_df["primaryProfession"].dropna():
            for p in str(v).split(","):
                p = p.strip()
                if p and p != "\\N":
                    profs.add(p)
    return [
        {"id": f"profession_{_slug(p)}", "name": p}
        for p in sorted(profs)
    ]


def extract_character_entities(principals_df: pd.DataFrame) -> tuple[list[dict], list[tuple]]:
    """从 actors 的 characters 字段抽取 Character 实体.

    Returns:
        (character_entities, parsed_list)
        parsed_list: [(tconst, nconst, character_name), ...]
    """
    entities = []
    seen = set()
    parsed = []

    if principals_df is None or len(principals_df) == 0:
        return entities, parsed

    for _, row in principals_df.iterrows():
        tconst = str(row.get("tconst", ""))
        nconst = str(row.get("nconst", ""))
        raw = str(row.get("characters", ""))
        if not raw or raw == "\\N":
            continue

        # characters field is a JSON array string like '["Tony Stark"]'
        names = _parse_characters(raw)
        if not names:
            continue
        name = names[0].strip()
        if name.lower() in _SKIP_CHARACTERS:
            continue

        cid = "character_" + hashlib.md5(f"{tconst}|{name}".encode()).hexdigest()[:10]
        if cid not in seen:
            seen.add(cid)
            entities.append({
                "id": cid,
                "name": name,
                "movie_tconst": tconst,
            })
        parsed.append((tconst, nconst, name, cid))

    return entities, parsed


# ── Relations ─────────────────────────────────────────────────

def extract_basic_relations(
    entities: dict[str, list[dict]],
    movies_df: pd.DataFrame,
    principals_df: pd.DataFrame,
    crew_df: pd.DataFrame,
    parsed_characters: list[tuple],
) -> dict[str, list[dict]]:
    """生成全部关系."""
    relations = {
        "acted_in": [],
        "directed": [],
        "wrote": [],
        "has_genre": [],
        "has_profession": [],
        "portrays": [],
        "appears_in": [],
    }

    # has_genre: Movie → Genre
    genre_id_by_name = {e["name"]: e["id"] for e in entities.get("Genre", [])}
    for m in entities.get("Movie", []):
        for g in str(m.get("genres", "")).split(","):
            g = g.strip()
            if g and g in genre_id_by_name:
                relations["has_genre"].append({
                    "from_id": m["id"], "from_type": "Movie",
                    "to_id": genre_id_by_name[g], "to_type": "Genre",
                    "type": "has_genre", "properties": {},
                })

    # has_profession: Person → Profession
    prof_id_by_name = {e["name"]: e["id"] for e in entities.get("Profession", [])}
    for p in entities.get("Person", []):
        for prof in str(p.get("profession", "")).split(","):
            prof = prof.strip()
            if prof and prof in prof_id_by_name:
                relations["has_profession"].append({
                    "from_id": p["id"], "from_type": "Person",
                    "to_id": prof_id_by_name[prof], "to_type": "Profession",
                    "type": "has_profession", "properties": {},
                })

    # acted_in: Person → Movie (with character + order)
    for _, row in principals_df.iterrows():
        tconst = str(row.get("tconst", ""))
        nconst = str(row.get("nconst", ""))
        char_name = _first_character(str(row.get("characters", "")))
        relations["acted_in"].append({
            "from_id": f"person_{nconst}", "from_type": "Person",
            "to_id": f"movie_{tconst}", "to_type": "Movie",
            "type": "acted_in",
            "properties": {
                "character": char_name,
                "billing_order": _safe_int(row.get("ordering")),
            },
        })

    # directed / wrote: Person → Movie
    for _, row in crew_df.iterrows():
        tconst = str(row.get("tconst", ""))
        for col, rel_type in (("directors", "directed"), ("writers", "wrote")):
            v = row.get(col)
            if v is None or str(v) == "\\N":
                continue
            for nconst in str(v).split(","):
                nconst = nconst.strip()
                if nconst:
                    relations[rel_type].append({
                        "from_id": f"person_{nconst}", "from_type": "Person",
                        "to_id": f"movie_{tconst}", "to_type": "Movie",
                        "type": rel_type, "properties": {},
                    })

    # portrays: Person → Character ; appears_in: Character → Movie
    for tconst, nconst, cname, cid in parsed_characters:
        relations["portrays"].append({
            "from_id": f"person_{nconst}", "from_type": "Person",
            "to_id": cid, "to_type": "Character",
            "type": "portrays", "properties": {},
        })
        relations["appears_in"].append({
            "from_id": cid, "from_type": "Character",
            "to_id": f"movie_{tconst}", "to_type": "Movie",
            "type": "appears_in", "properties": {},
        })

    return relations


# ── Main Pipeline ─────────────────────────────────────────────

def extract_all_entities_and_relations() -> tuple[dict, dict]:
    """主函数：从 raw CSV 读取，抽取实体和关系，写入 processed/."""
    raw = Config.RAW_DIR
    processed = Config.PROCESSED_DIR
    processed.mkdir(parents=True, exist_ok=True)

    movies_df = pd.read_csv(raw / "movies.csv")
    principals_df = pd.read_csv(raw / "principals_filtered.csv")
    names_df = pd.read_csv(raw / "names_filtered.csv")
    crew_df = pd.read_csv(raw / "crew_filtered.csv")

    characters, parsed_characters = extract_character_entities(principals_df)

    entities = {
        "Movie": extract_movie_entities(movies_df),
        "Person": extract_person_entities(names_df, principals_df, crew_df),
        "Genre": extract_genre_entities(movies_df),
        "Profession": extract_profession_entities(names_df),
        "Character": characters,
    }

    relations = extract_basic_relations(
        entities, movies_df, principals_df, crew_df, parsed_characters
    )

    with open(processed / "entities.json", "w", encoding="utf-8") as f:
        json.dump(entities, f, ensure_ascii=False, indent=2, default=str)
    with open(processed / "relations.json", "w", encoding="utf-8") as f:
        json.dump(relations, f, ensure_ascii=False, indent=2, default=str)

    print("Entities:", {k: len(v) for k, v in entities.items()})
    print("Relations:", {k: len(v) for k, v in relations.items()})
    return entities, relations


# ── Helpers ───────────────────────────────────────────────────

def _safe_int(val):
    try:
        if val is None or (isinstance(val, float) and pd.isna(val)):
            return None
        return int(float(val))
    except (ValueError, TypeError):
        return None


def _safe_float(val):
    try:
        if val is None or (isinstance(val, float) and pd.isna(val)):
            return None
        return float(val)
    except (ValueError, TypeError):
        return None


def _slug(text: str) -> str:
    return str(text).replace(" ", "_").replace("/", "_")


def _parse_characters(raw: str) -> list[str]:
    """解析 IMDb characters 字段 (JSON 数组字符串)."""
    raw = raw.strip()
    try:
        arr = json.loads(raw)
        if isinstance(arr, list):
            return [str(x) for x in arr if x]
    except Exception:
        pass
    # Fallback: strip brackets/quotes
    cleaned = raw.strip("[]").replace('"', "")
    return [x.strip() for x in cleaned.split(",") if x.strip()]


def _first_character(raw: str) -> str:
    names = _parse_characters(raw)
    if not names:
        return ""
    return names[0].strip()[:100]