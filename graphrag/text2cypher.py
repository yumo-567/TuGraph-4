"""Text2Cypher — 自然语言问题转 Cypher 查询（影视领域）."""
import re
from graphrag.llm_client import LLMClient
from graphrag.question_understanding import classify_intent

GENRE_ZH_EN = {
    "科幻": "Sci-Fi", "动作": "Action", "冒险": "Adventure", "动画": "Animation",
    "喜剧": "Comedy", "犯罪": "Crime", "纪录片": "Documentary", "剧情": "Drama",
    "家庭": "Family", "奇幻": "Fantasy", "历史": "History", "恐怖": "Horror",
    "音乐": "Music", "悬疑": "Mystery", "爱情": "Romance", "战争": "War",
    "西部": "Western", "惊悚": "Thriller", "运动": "Sport", "传记": "Biography",
    "黑色电影": "Film-Noir", "歌舞": "Musical", "真人秀": "Reality-TV",
}

# 意图到模板的映射
INTENT_TO_TEMPLATE = {
    "电影信息查询": "MATCH (m:Movie {title: $title}) RETURN m",
    "人物查询": (
        "MATCH (p:Person {name: $name})-[r]->(m:Movie) "
        "RETURN type(r), m.title, m.year ORDER BY m.year DESC LIMIT 30"
    ),
    "类型查询": (
        "MATCH (m:Movie)-[:has_genre]->(g:Genre {name: $genre}) "
        "RETURN m.title, m.rating, m.year ORDER BY m.rating DESC LIMIT 20"
    ),
    "合作查询": (
        "MATCH (a:Person {name: $name})-[:acted_in]->(m:Movie)"
        "<-[:acted_in]-(b:Person) WHERE b.name <> a.name "
        "RETURN b.name, count(m) AS cnt ORDER BY cnt DESC LIMIT 10"
    ),
    "关联路径": (
        "MATCH (a:Person {name: $name1}), (b:Person {name: $name2}) "
        "CALL algo.shortestPath(a, b, {maxHops: 6}) "
        "YIELD nodeCount, totalCost, path RETURN nodeCount, totalCost, path"
    ),
    "统计查询": (
        "MATCH (m:Movie)-[:has_genre]->(g:Genre) "
        "RETURN g.name, count(m) AS cnt ORDER BY cnt DESC"
    ),
    "推荐查询": (
        "MATCH (m:Movie) WHERE m.rating >= 7.5 "
        "RETURN m.title, m.rating, m.votes ORDER BY m.rating DESC LIMIT 20"
    ),
}

TEXT2CYPHER_PROMPT = """你是一个Cypher查询生成助手。根据用户问题、已知实体和图Schema，生成正确的Cypher查询。

## 图Schema
节点类型: Movie(id, tconst, title, year, runtime, rating, votes, genres), Person(id, nconst, name, birth_year, death_year, profession), Genre(id, name), Profession(id, name), Character(id, name, movie_tconst)

关系类型: acted_in(Person→Movie, 属性 character,billing_order), directed(Person→Movie), wrote(Person→Movie), has_genre(Movie→Genre), has_profession(Person→Profession), portrays(Person→Character), appears_in(Character→Movie)

## 已知实体
{entities}

## 要求
- 使用参数占位符 $param_name 代替具体值
- 必须包含 RETURN 子句
- 只返回Cypher查询语句，不要其他文本
- 不要使用 DELETE, DROP, DETACH 等修改语句"""


def _match_template(intent: str) -> str:
    return INTENT_TO_TEMPLATE.get(intent, "")


def _validate_cypher(cypher: str) -> bool:
    if not cypher or not cypher.strip():
        return False

    upper = cypher.upper().strip()

    if "RETURN" not in upper:
        return False

    dangerous = ["DROP ", "DETACH DELETE", "DELETE ", "REMOVE "]
    for kw in dangerous:
        if kw in upper:
            return False

    return True


def _esc(v: str) -> str:
    return str(v).replace("\\", "\\\\").replace("'", "\\'")


def _fill_template_params(cypher: str, entities: list[dict]) -> str:
    """用识别的实体值填充模板参数.

    注意替换顺序: 先长占位符（$name2/$name1），最后才是 $name，
    否则 $name 会误替换 $name1 的前缀。
    """
    result = cypher

    movies = [e["entity_text"] for e in entities if e.get("entity_type") == "Movie"]
    persons = [e["entity_text"] for e in entities if e.get("entity_type") == "Person"]
    genres = [e["entity_text"] for e in entities if e.get("entity_type") == "Genre"]

    if movies:
        result = result.replace("$movie_title", f"'{_esc(movies[0])}'")
        result = result.replace("$title", f"'{_esc(movies[0])}'")
    if persons:
        if len(persons) > 1:
            result = result.replace("$name2", f"'{_esc(persons[1])}'")
        result = result.replace("$name1", f"'{_esc(persons[0])}'")
        result = result.replace("$name", f"'{_esc(persons[0])}'")
    if genres:
        g = GENRE_ZH_EN.get(genres[0], genres[0])
        result = result.replace("$genre", f"'{_esc(g)}'")

    return result


def generate_cypher(
    question: str,
    entities: list[dict],
    schema_desc: str = "",
) -> str:
    """双阶段策略生成 Cypher 查询（影视领域）."""
    movies = [e["entity_text"] for e in entities if e.get("entity_type") == "Movie"]
    persons = [e["entity_text"] for e in entities if e.get("entity_type") == "Person"]
    genres = [e["entity_text"] for e in entities if e.get("entity_type") == "Genre"]

    # ── Stage 1a: 电影属性细粒度模板 ────────────────────────
    if movies:
        title = _esc(movies[0])
        if any(k in question for k in ["导演", "执导", "谁导演"]):
            return (f"MATCH (p:Person)-[:directed]->(m:Movie {{title: '{title}'}}) "
                    f"RETURN p.name")
        if any(k in question for k in ["主演", "谁演", "演员", "出演", "演员表", "谁主演"]):
            return (f"MATCH (p:Person)-[r:acted_in]->(m:Movie {{title: '{title}'}}) "
                    f"RETURN p.name, r.character ORDER BY r.billing_order LIMIT 15")
        if any(k in question for k in ["类型", "题材"]):
            return (f"MATCH (m:Movie {{title: '{title}'}})-[:has_genre]->(g:Genre) "
                    f"RETURN g.name")

    # ── Stage 1b: 带类型实体的查询（类型/推荐类问题） ────────
    if genres:
        valid_genre = None
        for g0 in genres:
            gg = GENRE_ZH_EN.get(g0, g0)
            if gg in set(GENRE_ZH_EN.values()):
                valid_genre = gg
                break
        if valid_genre:
            g = _esc(valid_genre)
            return (f"MATCH (m:Movie)-[:has_genre]->(g:Genre {{name: '{g}'}}) "
                    f"RETURN m.title, m.rating, m.year ORDER BY m.rating DESC LIMIT 20")

    # ── Stage 1c: 影人属性（出生年等） ─────────────────────
    if persons and any(k in question for k in ["出生", "生日", "生于"]):
        name = _esc(persons[0])
        return (f"MATCH (p:Person {{name: '{name}'}}) "
                f"RETURN p.name, p.birth_year, p.death_year")

    # ── Stage 1d: 年份过滤电影查询 ─────────────────────────
    year_match = re.search(r"(20\d{2})", question)
    if year_match and any(k in question for k in ["电影", "片"]):
        yr = int(year_match.group(1))
        if any(k in question for k in ["高", "评分", "好看"]):
            return (f"MATCH (m:Movie) WHERE m.year = {yr} AND m.rating >= 7.5 "
                    f"RETURN m.title, m.rating, m.year ORDER BY m.rating DESC LIMIT 20")
        return (f"MATCH (m:Movie) WHERE m.year = {yr} "
                f"RETURN m.title, m.rating, m.year ORDER BY m.rating DESC LIMIT 20")

    intent = classify_intent(question)

    # ── Stage 1e: 统计查询细分路由 ─────────────────────────
    if intent == "统计查询":
        if any(k in question for k in ["年", "年份"]):
            return "MATCH (m:Movie) RETURN m.year, count(m) AS cnt ORDER BY m.year"
        if any(k in question for k in ["演员", "影人"]):
            return ("MATCH (p:Person)-[:acted_in]->(m:Movie) "
                    "RETURN p.name, count(m) AS cnt ORDER BY cnt DESC LIMIT 10")

    # ── Stage 1f: 两位影人合作（演员-演员 / 导演-演员皆可） ──
    if intent == "合作查询" and len(persons) >= 2:
        a, b = _esc(persons[0]), _esc(persons[1])
        return (
            f"MATCH (a:Person {{name: '{a}'}})-[r1]->(m:Movie)<-[r2]-(b:Person {{name: '{b}'}}) "
            f"RETURN DISTINCT m.title, m.year"
        )

    template = _match_template(intent)
    if template:
        filled = _fill_template_params(template, entities)
        if "$" in filled:   # 仍有未填充占位符 → 无有效实体，放弃查询
            return ""
        return filled

    # ── Stage 2: LLM 生成 ────────────────────────────────
    try:
        entity_desc = "\n".join(
            f"- {e['entity_type']}: {e['entity_text']} (confidence: {e.get('confidence', '?')})"
            for e in entities
        ) if entities else "无已知实体"

        prompt = TEXT2CYPHER_PROMPT.format(entities=entity_desc)
        if schema_desc:
            prompt += f"\n\n## 额外说明\n{schema_desc}"

        client = LLMClient()
        cypher = client.chat([
            {"role": "system", "content": prompt},
            {"role": "user", "content": question},
        ], temperature=0.1)

        cypher = cypher.strip()
        if cypher.startswith("```"):
            lines = cypher.split("\n")
            cypher = "\n".join(lines[1:-1])
        cypher = cypher.replace("```cypher", "").replace("```", "").strip()

        if _validate_cypher(cypher):
            return _fill_template_params(cypher, entities)

    except Exception:
        pass

    # Last resort: simple movie query
    movie_names = [e["entity_text"] for e in entities if e.get("entity_type") == "Movie"]
    if movie_names:
        return (
            f"MATCH (m:Movie {{title: '{_esc(movie_names[0])}'}})-[r]-(n) "
            "RETURN m, r, n LIMIT 30"
        )

    return ""