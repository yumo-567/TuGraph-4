"""图谱检索 — 执行 Cypher 查询并提取子图 (TuGraph 版).

TuGraph /cypher 返回格式:
- 节点变量 → JSON 字符串 {"identity":..,"label":"..","properties":{..}}
- 关系变量 → JSON 字符串 {"src":..,"dst":..,"label":"..","properties":{..}}
- 普通列 → 原始值 (str/int/float)
"""
import json
import re
from dataclasses import dataclass, field
from kg.import_to_tugraph import TuGraphClient


@dataclass
class RetrievalResult:
    """图检索结果."""
    nodes: list[dict] = field(default_factory=list)
    edges: list[dict] = field(default_factory=list)
    cypher_executed: str = ""
    raw_response: dict = field(default_factory=dict)
    success: bool = True
    error_message: str | None = None


def retrieve_subgraph(
    client: TuGraphClient,
    cypher: str,
    expand_neighbors: bool = True,
) -> RetrievalResult:
    """执行 Cypher 查询并收集子图.

    若查询返回的是普通表格行（如 RETURN p.name, m.title），
    则把每一行包装成 ResultRow 伪节点，供答案生成使用。
    """
    result = RetrievalResult(cypher_executed=cypher)

    if not cypher.strip():
        # 没有可执行的查询（如未能识别出实体）→ 正常返回空结果，由答案生成层拒答
        return result

    try:
        raw = client.execute_cypher(cypher)
        result.raw_response = raw

        nodes, edges = _parse_tugraph(raw)
        if not nodes and not edges:
            nodes = _rows_to_record_nodes(raw)

        # Enrich TuGraph path strings (V[123],E[...]) with real node details
        path_ids = set()
        for n in nodes:
            for v in (n.get("properties") or {}).values():
                if isinstance(v, str) and "V[" in v:
                    path_ids.update(re.findall(r"V\[(\d+)\]", v))
        if path_ids:
            try:
                q = f"MATCH (n) WHERE id(n) IN [{','.join(sorted(path_ids))}] RETURN n"
                raw2 = client.execute_cypher(q)
                pn, _ = _parse_tugraph(raw2)
                seen = {n.get("id") for n in nodes}
                for n2 in pn:
                    if n2.get("id") not in seen:
                        nodes.append(n2)
                        seen.add(n2.get("id"))
            except Exception:
                pass

        if expand_neighbors and nodes:
            real_nodes = [
                n for n in nodes
                if "ResultRow" not in (n.get("labels") or [])
            ][:10]
            if real_nodes:
                nnodes, nedges = _expand_neighbors(client, real_nodes)
                seen_nids = {n.get("id") for n in nodes}
                for nn in nnodes:
                    if nn.get("id") not in seen_nids:
                        nodes.append(nn)
                        seen_nids.add(nn.get("id"))
                seen_eids = {(e.get("from"), e.get("to"), e.get("type")) for e in edges}
                for ne in nedges:
                    key = (ne.get("from"), ne.get("to"), ne.get("type"))
                    if key not in seen_eids:
                        edges.append(ne)
                        seen_eids.add(key)

        result.nodes = nodes
        result.edges = edges
        return result

    except Exception as e:
        result.success = False
        result.error_message = str(e)
        return result


def _parse_tugraph(raw: dict) -> tuple[list[dict], list[dict]]:
    """解析 TuGraph 返回的节点/关系 JSON 字符串."""
    nodes, edges = [], []
    id_by_identity = {}

    data = raw.get("result", []) or []
    for row in data:
        items = row if isinstance(row, list) else [row]
        for item in items:
            if not isinstance(item, str) or not item.startswith("{"):
                continue
            try:
                obj = json.loads(item)
            except Exception:
                continue

            if "src" in obj and "dst" in obj:
                edges.append({
                    "from": str(obj.get("src", "")),
                    "to": str(obj.get("dst", "")),
                    "type": obj.get("label", ""),
                    "properties": obj.get("properties") or {},
                })
            elif "identity" in obj and "label" in obj:
                props = obj.get("properties") or {}
                nid = str(props.get("id", obj.get("identity", "")))
                nodes.append({
                    "id": nid,
                    "labels": [obj.get("label", "")],
                    "properties": props,
                })
                id_by_identity[str(obj.get("identity", ""))] = nid

    # Map edge src/dst identity → node id where possible
    for e in edges:
        e["from"] = id_by_identity.get(e["from"], e["from"])
        e["to"] = id_by_identity.get(e["to"], e["to"])

    # dedupe nodes by id
    seen = set()
    unique_nodes = []
    for n in nodes:
        if n["id"] not in seen:
            seen.add(n["id"])
            unique_nodes.append(n)

    return unique_nodes, edges


def _rows_to_record_nodes(raw: dict) -> list[dict]:
    """把表格结果行包装为 ResultRow 伪节点."""
    header = raw.get("header") or []
    cols = [h.get("name", f"col{i}") for i, h in enumerate(header)]
    nodes = []
    for i, row in enumerate(raw.get("result", []) or []):
        if not isinstance(row, list):
            row = [row]
        props = {}
        for c, v in zip(cols, row):
            if isinstance(v, (int, float, str)):
                props[c] = v
            else:
                props[c] = str(v)
        nodes.append({
            "id": f"row_{i}",
            "labels": ["ResultRow"],
            "properties": props,
        })
    return nodes


def _expand_neighbors(
    client: TuGraphClient, nodes: list[dict], max_neighbors: int = 20
) -> tuple[list[dict], list[dict]]:
    """对每个节点查询直接邻居."""
    all_nodes = []
    all_edges = []
    for node in nodes[:10]:
        nid = node.get("id", "")
        if not nid:
            continue
        try:
            cypher = (
                f"MATCH (n {{id: '{nid}'}})-[r]-(m) "
                f"RETURN n, r, m LIMIT {max_neighbors}"
            )
            raw = client.execute_cypher(cypher)
            n2, e2 = _parse_tugraph(raw)
            all_nodes.extend(n2)
            all_edges.extend(e2)
        except Exception:
            pass
    return all_nodes, all_edges