"""TuGraph 图数据库客户端与数据导入.

TuGraph 4.5.2 特性:
- /login 获取 JWT, 之后 Authorization: Bearer <jwt> 访问 /cypher
- 强 schema: 先 CALL db.createVertexLabelByJson / createEdgeLabelByJson 建标签
- 批量写入: CALL db.upsertVertex('Label', [{...}, ...])
           CALL db.upsertEdge('rel', {type:'From', key:'src'}, {type:'To', key:'dst'}, [{src:..., dst:..., ...}])
"""
import time
import json
import requests
from config import Config


# ── Schema 定义（TuGraph JSON 格式） ──────────────────────────

VERTEX_LABELS = {
    "Movie": {
        "label": "Movie",
        "primary": "id",
        "type": "VERTEX",
        "detach_property": True,
        "properties": [
            {"name": "id", "type": "STRING", "optional": False},
            {"name": "tconst", "type": "STRING", "optional": True},
            {"name": "title", "type": "STRING", "optional": True},
            {"name": "year", "type": "INT32", "optional": True},
            {"name": "runtime", "type": "INT32", "optional": True},
            {"name": "rating", "type": "FLOAT", "optional": True},
            {"name": "votes", "type": "INT32", "optional": True},
            {"name": "genres", "type": "STRING", "optional": True},
        ],
    },
    "Person": {
        "label": "Person",
        "primary": "id",
        "type": "VERTEX",
        "detach_property": True,
        "properties": [
            {"name": "id", "type": "STRING", "optional": False},
            {"name": "nconst", "type": "STRING", "optional": True},
            {"name": "name", "type": "STRING", "optional": True},
            {"name": "birth_year", "type": "INT32", "optional": True},
            {"name": "death_year", "type": "INT32", "optional": True},
            {"name": "profession", "type": "STRING", "optional": True},
        ],
    },
    "Genre": {
        "label": "Genre",
        "primary": "id",
        "type": "VERTEX",
        "detach_property": True,
        "properties": [
            {"name": "id", "type": "STRING", "optional": False},
            {"name": "name", "type": "STRING", "optional": True},
        ],
    },
    "Profession": {
        "label": "Profession",
        "primary": "id",
        "type": "VERTEX",
        "detach_property": True,
        "properties": [
            {"name": "id", "type": "STRING", "optional": False},
            {"name": "name", "type": "STRING", "optional": True},
        ],
    },
    "Character": {
        "label": "Character",
        "primary": "id",
        "type": "VERTEX",
        "detach_property": True,
        "properties": [
            {"name": "id", "type": "STRING", "optional": False},
            {"name": "name", "type": "STRING", "optional": True},
            {"name": "movie_tconst", "type": "STRING", "optional": True},
        ],
    },
}

EDGE_LABELS = {
    "acted_in": {
        "label": "acted_in",
        "type": "EDGE",
        "detach_property": True,
        "constraints": [["Person", "Movie"]],
        "properties": [
            {"name": "character", "type": "STRING", "optional": True},
            {"name": "billing_order", "type": "INT32", "optional": True},
        ],
    },
    "directed": {
        "label": "directed",
        "type": "EDGE",
        "detach_property": True,
        "constraints": [["Person", "Movie"]],
        "properties": [],
    },
    "wrote": {
        "label": "wrote",
        "type": "EDGE",
        "detach_property": True,
        "constraints": [["Person", "Movie"]],
        "properties": [],
    },
    "has_genre": {
        "label": "has_genre",
        "type": "EDGE",
        "detach_property": True,
        "constraints": [["Movie", "Genre"]],
        "properties": [],
    },
    "has_profession": {
        "label": "has_profession",
        "type": "EDGE",
        "detach_property": True,
        "constraints": [["Person", "Profession"]],
        "properties": [],
    },
    "portrays": {
        "label": "portrays",
        "type": "EDGE",
        "detach_property": True,
        "constraints": [["Person", "Character"]],
        "properties": [],
    },
    "appears_in": {
        "label": "appears_in",
        "type": "EDGE",
        "detach_property": True,
        "constraints": [["Character", "Movie"]],
        "properties": [],
    },
}


# ── Cypher 字面量工具 ────────────────────────────────────────

def _lit(v) -> str:
    """把 Python 值转为 Cypher 字面量."""
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    s = str(v).replace("\\", "\\\\").replace("'", "\\'")
    s = s.replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")
    return f"'{s}'"


def _map_literal(d: dict) -> str:
    """把 dict 转成 Cypher map 字面量 {k: v, ...}."""
    return "{" + ", ".join(f"{k}: {_lit(v)}" for k, v in d.items()) + "}"


# ── Client ─────────────────────────────────────────────────

class TuGraphClient:
    """TuGraph REST API 客户端."""

    def __init__(
        self,
        host: str | None = None,
        port: int | None = None,
        user: str | None = None,
        password: str | None = None,
    ):
        self.host = host or Config.TUGRAPH_HOST
        self.port = port or Config.TUGRAPH_PORT
        self.user = user or Config.TUGRAPH_USER
        self.password = password or Config.TUGRAPH_PASS
        self.base_url = f"http://{self.host}:{self.port}"
        self._token = None

    def _login(self):
        r = requests.post(
            f"{self.base_url}/login",
            json={"user": self.user, "password": self.password},
            timeout=15,
        )
        r.raise_for_status()
        self._token = r.json()["jwt"]

    def _headers(self) -> dict:
        if not self._token:
            self._login()
        return {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
        }

    def execute_cypher(self, cypher: str, graph: str = "default") -> dict:
        """执行一条 Cypher 查询，返回 JSON 结果."""
        url = f"{self.base_url}/cypher"
        payload = {"graph": graph, "script": cypher}
        resp = requests.post(url, json=payload, headers=self._headers(), timeout=120)
        if resp.status_code == 401:
            self._token = None
            resp = requests.post(url, json=payload, headers=self._headers(), timeout=120)
        if resp.status_code != 200:
            raise RuntimeError(f"TuGraph error {resp.status_code}: {resp.text[:300]}")
        return resp.json()

    # ── Schema ─────────────────────────────────────────────

    def create_schema(self):
        """创建顶点/边标签（幂等：已存在则跳过）."""
        for name, spec in VERTEX_LABELS.items():
            try:
                self.execute_cypher(f"CALL db.getVertexSchema('{name}')")
                print(f"  [schema] vertex {name} exists")
            except Exception:
                js = json.dumps(spec, ensure_ascii=False).replace("'", "\\'")
                self.execute_cypher(f"CALL db.createVertexLabelByJson('{js}')")
                print(f"  [schema] vertex {name} created")

        for name, spec in EDGE_LABELS.items():
            try:
                self.execute_cypher(f"CALL db.getEdgeSchema('{name}')")
                print(f"  [schema] edge {name} exists")
            except Exception:
                js = json.dumps(spec, ensure_ascii=False).replace("'", "\\'")
                self.execute_cypher(f"CALL db.createEdgeLabelByJson('{js}')")
                print(f"  [schema] edge {name} created")

    def clear_all(self):
        """清空图中所有节点和关系."""
        try:
            self.execute_cypher("MATCH (n) DETACH DELETE n")
            print("Cleared all nodes and relationships.")
        except Exception as e:
            print(f"Clear failed: {e}")

    # ── Data Import ────────────────────────────────────────

    def import_entities(self, entities: dict[str, list[dict]], batch_size: int = 200):
        """批量导入顶点（upsertVertex）."""
        for etype, entity_list in entities.items():
            if not entity_list or etype not in VERTEX_LABELS:
                continue
            print(f"Importing {len(entity_list)} {etype} vertices...")
            ok, errors = 0, 0
            for i in range(0, len(entity_list), batch_size):
                batch = entity_list[i:i + batch_size]
                rows = []
                for e in batch:
                    row = {k: v for k, v in e.items() if v is not None}
                    rows.append(_map_literal(row))
                script = f"CALL db.upsertVertex('{etype}', [{', '.join(rows)}])"
                try:
                    res = self.execute_cypher(script)
                    r0 = res.get("result", [[0, 0, 0, 0, 0]])[0]
                    errors += int(r0[1]) if len(r0) > 1 else 0
                    ok += len(batch)
                except Exception as e:
                    print(f"  batch {i//batch_size} failed: {str(e)[:200]}")
                    errors += len(batch)
            print(f"  {etype}: imported {ok - errors}/{len(entity_list)} (errors={errors})")

    def import_relations(self, relations: dict[str, list[dict]], batch_size: int = 200):
        """批量导入边（upsertEdge）."""
        for rel_type, rel_list in relations.items():
            if not rel_list or rel_type not in EDGE_LABELS:
                continue
            constraints = EDGE_LABELS[rel_type]["constraints"][0]
            src_type, dst_type = constraints[0], constraints[1]
            print(f"Importing {len(rel_list)} {rel_type} edges ({src_type}->{dst_type})...")
            ok, errors = 0, 0
            for i in range(0, len(rel_list), batch_size):
                batch = rel_list[i:i + batch_size]
                rows = []
                for r in batch:
                    row = {"src": r["from_id"], "dst": r["to_id"]}
                    for k, v in (r.get("properties") or {}).items():
                        if v is not None and v != "":
                            row[k] = v
                    rows.append(_map_literal(row))
                script = (
                    f"CALL db.upsertEdge('{rel_type}', "
                    f"{{type: '{src_type}', key: 'src'}}, "
                    f"{{type: '{dst_type}', key: 'dst'}}, "
                    f"[{', '.join(rows)}])"
                )
                try:
                    res = self.execute_cypher(script)
                    r0 = res.get("result", [[0, 0, 0, 0, 0]])[0]
                    errors += int(r0[1]) if len(r0) > 1 else 0
                    ok += len(batch)
                except Exception as e:
                    print(f"  batch {i//batch_size} failed: {str(e)[:200]}")
                    errors += len(batch)
            print(f"  {rel_type}: imported {ok - errors}/{len(rel_list)} (errors={errors})")

    def count_nodes(self) -> int:
        res = self.execute_cypher("MATCH (n) RETURN count(n)")
        try:
            return int(res["result"][0][0])
        except Exception:
            return -1


def import_all() -> bool:
    """主函数：创建 schema → 清空 → 导入实体和关系."""
    processed = Config.PROCESSED_DIR
    entities_path = processed / "entities.json"
    relations_path = processed / "relations.json"

    if not entities_path.exists() or not relations_path.exists():
        print("ERROR: processed entities/relations not found. Run extraction first.")
        return False

    with open(entities_path, "r", encoding="utf-8") as f:
        entities = json.load(f)
    with open(relations_path, "r", encoding="utf-8") as f:
        relations = json.load(f)

    print(f"Loaded {sum(len(v) for v in entities.values())} entities, "
          f"{sum(len(v) for v in relations.values())} relations")

    client = TuGraphClient()
    start = time.time()
    try:
        client.create_schema()
        client.clear_all()
        client.import_entities(entities)
        client.import_relations(relations)
        print(f"Import done in {time.time()-start:.1f}s, nodes now: {client.count_nodes()}")
        return True
    except Exception as e:
        print(f"Import failed: {e}")
        return False