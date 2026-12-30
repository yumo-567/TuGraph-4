"""约束F: 复杂关联分析 — 影视知识图谱分析（合作网络/中心性/社区发现）."""
import networkx as nx
from graphrag.llm_client import LLMClient
from kg.import_to_tugraph import TuGraphClient


class GraphAnalyzer:
    """图分析器 — 演员合作网络、中心性、社区发现."""

    def __init__(self, client: TuGraphClient | None = None):
        self.client = client or TuGraphClient()

    def shortest_path(self, name1: str, name2: str, max_depth: int = 6) -> dict:
        """两位影人之间的合作最短路径 (TuGraph algo.shortestPath)."""
        cypher = (
            f"MATCH (a:Person {{name: '{name1}'}}), (b:Person {{name: '{name2}'}}) "
            f"CALL algo.shortestPath(a, b, {{maxHops: {max_depth}}}) "
            f"YIELD nodeCount, totalCost, path "
            f"RETURN nodeCount, totalCost, path"
        )
        try:
            result = self.client.execute_cypher(cypher)
            return {"path": result, "success": True}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def multi_hop_traverse(
        self, start_name: str, max_depth: int = 3, limit: int = 100
    ) -> dict:
        """从某影人出发的多跳合作遍历."""
        cypher = (
            f"MATCH path = (a:Person {{name: '{start_name}'}})"
            f"-[:acted_in*1..{max_depth}]-(b:Person) "
            f"RETURN path LIMIT {limit}"
        )
        try:
            raw = self.client.execute_cypher(cypher)
            return {"raw": raw, "max_depth": max_depth, "success": True}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def _fetch_costar_edges(self, limit: int = 20000) -> list[tuple]:
        """获取演员-演员合作边（共同电影数）."""
        cypher = (
            "MATCH (a:Person)-[:acted_in]->(m:Movie)<-[:acted_in]-(b:Person) "
            "WHERE a.nconst < b.nconst "
            f"RETURN a.name, b.name, count(m) AS cnt ORDER BY cnt DESC LIMIT {limit}"
        )
        try:
            raw = self.client.execute_cypher(cypher)
            # Parse TuGraph result rows flexibly
            rows = raw.get("result", [])
            edges = []
            for row in rows:
                if isinstance(row, dict):
                    vals = list(row.values())
                    if len(vals) >= 3:
                        edges.append((str(vals[0]), str(vals[1]), int(vals[2] or 0)))
                elif isinstance(row, list) and len(row) >= 3:
                    edges.append((str(row[0]), str(row[1]), int(row[2] or 0)))
            return edges
        except Exception:
            return []

    def centrality_analysis(self, top_n: int = 20) -> list[dict]:
        """合作网络中心性分析（度中心性 + 介数中心性）."""
        edges = self._fetch_costar_edges()
        if not edges:
            return []
        G = nx.Graph()
        for a, b, w in edges:
            G.add_edge(a, b, weight=w)
        deg = nx.degree_centrality(G)
        try:
            betw = nx.betweenness_centrality(G, k=min(500, len(G)))
        except Exception:
            betw = {n: 0.0 for n in G.nodes()}
        results = [
            {
                "name": n,
                "degree_centrality": round(deg.get(n, 0), 4),
                "betweenness_centrality": round(betw.get(n, 0), 4),
            }
            for n in G.nodes()
        ]
        results.sort(key=lambda x: x["degree_centrality"], reverse=True)
        return results[:top_n]

    def community_detection(self) -> list[dict]:
        """合作网络社区发现（Louvain）."""
        edges = self._fetch_costar_edges()
        if not edges:
            return []
        G = nx.Graph()
        for a, b, w in edges:
            G.add_edge(a, b, weight=w)
        try:
            communities = list(nx.community.louvain_communities(G, weight="weight"))
        except Exception:
            return []
        out = []
        for i, comm in enumerate(communities):
            members = sorted(comm)
            out.append({
                "community_id": i,
                "size": len(members),
                "members": members[:20],
            })
        out.sort(key=lambda x: x["size"], reverse=True)
        return out[:20]


class MovieAnalyzer:
    """影视分析器 — 合作排行、影人画像、解释."""

    def __init__(self, client: TuGraphClient | None = None):
        self.client = client or TuGraphClient()
        self.graph = GraphAnalyzer(self.client)

    def collaboration_ranking(self, person_name: str) -> list[dict]:
        """某演员合作最多的搭档."""
        cypher = (
            f"MATCH (a:Person {{name: '{person_name}'}})-[:acted_in]->(m:Movie)"
            f"<-[:acted_in]-(b:Person) WHERE b.name <> a.name "
            f"RETURN b.name, count(m) AS cnt ORDER BY cnt DESC LIMIT 15"
        )
        try:
            raw = self.client.execute_cypher(cypher)
            rows = raw.get("result", [])
            out = []
            for row in rows:
                if isinstance(row, dict):
                    vals = list(row.values())
                    if len(vals) >= 2:
                        out.append({"name": str(vals[0]), "count": int(vals[1] or 0)})
                elif isinstance(row, list) and len(row) >= 2:
                    out.append({"name": str(row[0]), "count": int(row[1] or 0)})
            return out
        except Exception:
            return []

    def explain_analysis(self, analysis_result, analysis_type: str) -> str:
        """用 LLM 将图分析结果转为自然语言解释."""
        prompt = f"""你是一个影视数据分析助手。请根据以下{analysis_type}分析结果，
用中文解释其含义和业务价值。保持专业、简洁。

分析结果:
{analysis_result}

请给出2-3句话的解释:"""
        try:
            llm = LLMClient()
            return llm.chat([{"role": "user", "content": prompt}], temperature=0.3)
        except Exception:
            return fallback_explain(analysis_result, analysis_type)


def fallback_explain(analysis_result, analysis_type: str) -> str:
    """LLM 不可用时的后备解释."""
    if analysis_type == "centrality":
        top = analysis_result[:3] if isinstance(analysis_result, list) else []
        names = [n.get("name", n.get("node_id", "")) for n in top if isinstance(n, dict)]
        return f"中心性分析显示，{', '.join(names)} 在演员合作网络中处于核心位置，合作连接最广。"

    if analysis_type == "community":
        communities = analysis_result if isinstance(analysis_result, list) else []
        return f"社区检测发现 {len(communities)} 个演员合作聚类，反映了影人之间的紧密合作关系群。"

    if analysis_type == "collaboration":
        top = analysis_result[:3] if isinstance(analysis_result, list) else []
        names = [n.get("name", "") for n in top if isinstance(n, dict)]
        return f"合作次数最多的搭档是：{', '.join(names)}。"

    if analysis_type == "shortest_path":
        return "最短路径分析展示了两影人之间最紧凑的合作链条，路径越短关联越紧密。"

    return f"分析结果: {analysis_result}"