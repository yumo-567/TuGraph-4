"""图谱可视化 — ECharts 力导向图."""
import json
import streamlit as st


# Color mapping for entity types
ENTITY_COLORS = {
    "Movie": "#5470c6",
    "Person": "#91cc75",
    "Genre": "#fac858",
    "Profession": "#ee6666",
    "Character": "#73c0de",
}

RELATION_COLORS = {
    "acted_in": "#91cc75",
    "directed": "#fac858",
    "wrote": "#73c0de",
    "has_genre": "#ee6666",
    "has_profession": "#5470c6",
    "portrays": "#fc8452",
    "appears_in": "#3ba272",
}


def render_graph_visualization(nodes: list[dict], edges: list[dict], height: int = 500):
    """用 ECharts 渲染力导向图。

    Args:
        nodes: 节点列表
        edges: 边列表
        height: 图表高度
    """
    if not nodes:
        st.info("暂无图谱数据可展示。请先进行问答查询。")
        return

    # Build ECharts data
    chart_nodes = []
    chart_links = []
    node_ids = set()

    for node in nodes:
        nid = node.get("id", "")
        if not nid or nid in node_ids:
            continue
        node_ids.add(nid)

        labels = node.get("labels", [])
        if isinstance(labels, str):
            labels = [labels]
        label = labels[0] if labels else "Unknown"
        props = node.get("properties", {})
        name = str(props.get("name") or props.get("title") or nid)[:15]

        chart_nodes.append({
            "id": nid,
            "name": name,
            "category": label,
            "symbolSize": _get_node_size(node, label),
            "itemStyle": {"color": ENTITY_COLORS.get(label, "#999")},
        })

    for edge in edges:
        efrom = edge.get("from", "")
        eto = edge.get("to", "")
        etype = edge.get("type", "")
        chart_links.append({
            "source": efrom,
            "target": eto,
            "label": {"show": False, "formatter": etype},
            "lineStyle": {"color": RELATION_COLORS.get(etype, "#ccc")},
        })

    # ECharts option
    categories = [
        {"name": name, "itemStyle": {"color": color}}
        for name, color in ENTITY_COLORS.items()
    ]

    option = {
        "tooltip": {
            "trigger": "item",
            "formatter": "{b}",
        },
        "legend": {
            "data": [c["name"] for c in categories],
            "orient": "vertical",
            "right": 10,
            "top": 20,
        },
        "series": [{
            "type": "graph",
            "layout": "force",
            "data": chart_nodes,
            "links": chart_links,
            "categories": categories,
            "roam": True,
            "force": {
                "repulsion": 300,
                "edgeLength": [100, 200],
            },
            "label": {
                "show": True,
                "position": "right",
                "fontSize": 10,
            },
            "lineStyle": {
                "curveness": 0.2,
                "opacity": 0.6,
            },
            "emphasis": {
                "focus": "adjacency",
            },
        }],
    }

    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <script src="https://cdnjs.cloudflare.com/ajax/libs/echarts/5.5.0/echarts.min.js"></script>
    </head>
    <body>
        <div id="graph" style="width:100%;height:{height}px;"></div>
        <script>
            var chart = echarts.init(document.getElementById('graph'));
            var option = {json.dumps(option, ensure_ascii=False)};
            chart.setOption(option);
            window.addEventListener('resize', function() {{ chart.resize(); }});
        </script>
    </body>
    </html>
    """

    st.components.v1.html(html, height=height + 40, scrolling=False)


def render_graph_browser():
    """图谱浏览面板 — 用于手动查看图谱中的实体和关系."""
    st.subheader("🗺️ 图谱浏览")

    entity_type = st.selectbox(
        "选择实体类型",
        ["Movie", "Person", "Genre", "Profession", "Character"],
    )

    limit = st.slider("展示数量", 10, 200, 50)

    if st.button("查询"):
        from kg.import_to_tugraph import TuGraphClient
        try:
            client = TuGraphClient()
            raw = client.execute_cypher(
                f"MATCH (n:{entity_type}) RETURN n LIMIT {limit}"
            )
            st.json(raw)
        except Exception as e:
            st.error(f"TuGraph 连接失败: {e}")


def _get_node_size(node: dict, label: str) -> int:
    """根据节点类型和属性决定显示大小."""
    if label == "Movie":
        return 30
    elif label == "Person":
        return 24
    elif label == "Genre":
        return 25
    elif label == "Character":
        return 18
    else:
        return 16

def render_subgraph_demo():
    """示例子图可视化 — 某电影的一跳邻居（ECharts 力导向图）."""
    st.markdown("#### 🕸️ 子图可视化（ECharts 力导向图）")
    title = st.text_input("输入电影英文名", "Inception", key="viz_title")
    if st.button("生成示例子图", key="viz_btn"):
        from kg.import_to_tugraph import TuGraphClient
        from graphrag.retrieval import _parse_tugraph
        try:
            client = TuGraphClient()
            esc = title.replace("'", "\\'")
            raw = client.execute_cypher(
                f"MATCH (m:Movie {{title: '{esc}'}})-[r]-(n) RETURN m, r, n LIMIT 40"
            )
            nodes, edges = _parse_tugraph(raw)
            if nodes:
                render_graph_visualization(nodes, edges, height=450)
            else:
                st.info("未找到该电影的邻居节点")
        except Exception as e:
            st.error(f"查询失败: {e}")
