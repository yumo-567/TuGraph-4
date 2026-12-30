"""预定义 Cypher 查询模板 — 影视知识图谱（≥12 种）.

每个模板函数返回 (描述说明, Cypher语句) 元组。
"""


def q01_movie_info() -> tuple[str, str]:
    return (
        "查询电影基本信息",
        "MATCH (m:Movie {title: $title}) RETURN m",
    )


def q02_movie_cast() -> tuple[str, str]:
    return (
        "查询电影演员表（含角色）",
        "MATCH (p:Person)-[r:acted_in]->(m:Movie {title: $title}) "
        "RETURN p.name, r.character ORDER BY r.billing_order",
    )


def q03_movie_genres() -> tuple[str, str]:
    return (
        "查询电影类型",
        "MATCH (m:Movie {title: $title})-[:has_genre]->(g:Genre) RETURN g.name",
    )


def q04_director_films() -> tuple[str, str]:
    return (
        "查询导演执导的电影",
        "MATCH (p:Person {name: $name})-[:directed]->(m:Movie) "
        "RETURN m.title, m.year, m.rating ORDER BY m.year DESC",
    )


def q05_actor_films() -> tuple[str, str]:
    return (
        "查询演员参演的电影",
        "MATCH (p:Person {name: $name})-[:acted_in]->(m:Movie) "
        "RETURN m.title, m.year, m.rating ORDER BY m.year DESC",
    )


def q06_high_rated_by_genre() -> tuple[str, str]:
    return (
        "某类型的高分电影",
        "MATCH (m:Movie)-[:has_genre]->(g:Genre {name: $genre}) "
        "WHERE m.rating >= $min_rating "
        "RETURN m.title, m.rating, m.year ORDER BY m.rating DESC LIMIT 20",
    )


def q07_shared_movies() -> tuple[str, str]:
    return (
        "两位演员共同参演的电影",
        "MATCH (a:Person {name: $name1})-[:acted_in]->(m:Movie)"
        "<-[:acted_in]-(b:Person {name: $name2}) "
        "RETURN m.title, m.year",
    )


def q08_collaboration_ranking() -> tuple[str, str]:
    return (
        "演员合作次数排行",
        "MATCH (a:Person {name: $name})-[:acted_in]->(m:Movie)"
        "<-[:acted_in]-(b:Person) WHERE b.name <> a.name "
        "RETURN b.name, count(m) AS cnt ORDER BY cnt DESC LIMIT 10",
    )


def q09_shortest_path() -> tuple[str, str]:
    return (
        "两位影人之间的合作最短路径",
        "MATCH (a:Person {name: $name1}), (b:Person {name: $name2}) "
        "CALL algo.shortestPath(a, b, {maxHops: 6}) "
        "YIELD nodeCount, totalCost, path "
        "RETURN nodeCount, totalCost, path",
    )


def q10_director_actor_pairs() -> tuple[str, str]:
    return (
        "某导演合作最多的演员",
        "MATCH (d:Person {name: $name})-[:directed]->(m:Movie)"
        "<-[:acted_in]-(p:Person) "
        "RETURN p.name, count(m) AS cnt ORDER BY cnt DESC LIMIT 10",
    )


def q11_genre_stats() -> tuple[str, str]:
    return (
        "各类型电影数量统计",
        "MATCH (m:Movie)-[:has_genre]->(g:Genre) "
        "RETURN g.name, count(m) AS cnt ORDER BY cnt DESC",
    )


def q12_year_stats() -> tuple[str, str]:
    return (
        "各年份电影数量统计",
        "MATCH (m:Movie) RETURN m.year, count(m) AS cnt ORDER BY m.year",
    )


def q13_top_rated() -> tuple[str, str]:
    return (
        "评分最高的电影",
        "MATCH (m:Movie) WHERE m.rating >= $min_rating "
        "RETURN m.title, m.rating, m.votes ORDER BY m.rating DESC LIMIT 20",
    )


def q14_actor_director() -> tuple[str, str]:
    return (
        "自导自演的电影",
        "MATCH (p:Person)-[:directed]->(m:Movie), (p)-[:acted_in]->(m) "
        "RETURN p.name, m.title",
    )


def q15_genre_cooccurrence() -> tuple[str, str]:
    return (
        "类型共现统计（什么类型常一起出现）",
        "MATCH (g1:Genre)<-[:has_genre]-(m:Movie)-[:has_genre]->(g2:Genre) "
        "WHERE g1.name < g2.name "
        "RETURN g1.name, g2.name, count(m) AS cnt ORDER BY cnt DESC LIMIT 20",
    )


def q16_movie_characters() -> tuple[str, str]:
    return (
        "电影中出现的主要角色",
        "MATCH (c:Character)-[:appears_in]->(m:Movie {title: $title}) "
        "RETURN c.name",
    )


ALL_TEMPLATES = [
    ("q01_movie_info", q01_movie_info),
    ("q02_movie_cast", q02_movie_cast),
    ("q03_movie_genres", q03_movie_genres),
    ("q04_director_films", q04_director_films),
    ("q05_actor_films", q05_actor_films),
    ("q06_high_rated_by_genre", q06_high_rated_by_genre),
    ("q07_shared_movies", q07_shared_movies),
    ("q08_collaboration_ranking", q08_collaboration_ranking),
    ("q09_shortest_path", q09_shortest_path),
    ("q10_director_actor_pairs", q10_director_actor_pairs),
    ("q11_genre_stats", q11_genre_stats),
    ("q12_year_stats", q12_year_stats),
    ("q13_top_rated", q13_top_rated),
    ("q14_actor_director", q14_actor_director),
    ("q15_genre_cooccurrence", q15_genre_cooccurrence),
    ("q16_movie_characters", q16_movie_characters),
]