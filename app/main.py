"""Streamlit 主应用 — 影视知识图谱智能问答系统."""
import sys
from pathlib import Path

# 确保项目根目录在 sys.path 中（streamlit run app/main.py 时）
_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

import streamlit as st

st.set_page_config(
    page_title="影视知识图谱智能问答系统",
    page_icon="🎬",
    layout="wide",
    initial_sidebar_state="expanded",
)

from app.chat import render_chat_panel, clear_chat
from app.visualization import render_graph_browser, render_subgraph_demo
from app.evidence_panel import render_evidence_panel, render_security_report


def main():
    st.title("🎬 影视知识图谱智能问答系统")
    st.caption("基于 GraphRAG 的影视知识问答平台 | 中央财经大学 信息学院")

    with st.sidebar:
        st.header("⚙️ 系统状态")
        _check_services()
        st.divider()
        st.header("📋 功能导航")
        mode = st.radio(
            "选择模式",
            ["💬 智能问答", "🗺️ 图谱浏览", "📊 关联分析", "🛡️ 安全审计"],
        )
        st.divider()
        if st.button("🗑️ 清空对话", use_container_width=True):
            clear_chat()
            st.rerun()
        st.caption("实验4 - 专业综合实践")

    if mode == "💬 智能问答":
        col_chat, col_evidence = st.columns([3, 2])
        with col_chat:
            render_chat_panel()
        with col_evidence:
            render_evidence_panel(
                st.session_state.get("last_retrieval"),
                st.session_state.get("last_answer_result"),
            )
            render_security_report()

    elif mode == "🗺️ 图谱浏览":
        st.subheader("🗺️ 知识图谱可视化")
        tab1, tab2 = st.tabs(["图谱浏览", "数据查询"])
        with tab1:
            render_graph_browser()
            st.divider()
            render_subgraph_demo()
        with tab2:
            _render_custom_query()

    elif mode == "📊 关联分析":
        _render_analysis_tools()

    elif mode == "🛡️ 安全审计":
        render_security_report()
        _render_data_flow()


def _check_services():
    try:
        from kg.import_to_tugraph import TuGraphClient
        client = TuGraphClient()
        client.execute_cypher("MATCH (n) RETURN count(n) LIMIT 1")
        st.success("✅ TuGraph 已连接")
    except Exception as e:
        st.error(f"❌ TuGraph 未连接: {str(e)[:80]}")

    try:
        from config import Config
        if Config.BAILIAN_API_KEY:
            st.success("✅ 百炼 API 已配置")
        else:
            st.warning("⚠️ 百炼 API Key 未配置")
    except Exception:
        st.warning("⚠️ 百炼 API 配置异常")


def _render_custom_query():
    st.subheader("🔧 自定义 Cypher 查询")
    cypher = st.text_area(
        "Cypher 查询语句",
        "MATCH (m:Movie) RETURN m.title, m.year, m.rating LIMIT 10",
        height=100,
    )
    if st.button("执行查询"):
        try:
            from kg.import_to_tugraph import TuGraphClient
            client = TuGraphClient()
            result = client.execute_cypher(cypher)
            st.json(result)
        except Exception as e:
            st.error(f"查询失败: {e}")


def _render_analysis_tools():
    st.subheader("📊 复杂关联分析")

    analysis_type = st.selectbox(
        "分析类型",
        ["演员合作排行", "中心性分析", "社区发现", "影人合作最短路径"],
    )

    if analysis_type == "演员合作排行":
        person = st.text_input("演员/导演姓名", "Leonardo DiCaprio")
        if st.button("开始分析"):
            with st.spinner("分析中..."):
                try:
                    from analysis.movie_analysis import MovieAnalyzer
                    analyzer = MovieAnalyzer()
                    result = analyzer.collaboration_ranking(person)
                    if result:
                        import pandas as pd
                        df = pd.DataFrame(result)
                        st.dataframe(df, use_container_width=True)
                        st.bar_chart(df.set_index("name")["count"])
                    else:
                        st.info("未找到该影人的合作记录")
                except Exception as e:
                    st.error(f"分析失败: {e}")

    elif analysis_type == "中心性分析":
        top_n = st.slider("Top N", 5, 50, 20)
        if st.button("计算中心性"):
            with st.spinner("计算中..."):
                try:
                    from analysis.movie_analysis import GraphAnalyzer
                    analyzer = GraphAnalyzer()
                    result = analyzer.centrality_analysis(top_n)
                    if result:
                        import pandas as pd
                        df = pd.DataFrame(result)
                        st.dataframe(df, use_container_width=True)
                    else:
                        st.info("暂无数据")
                except Exception as e:
                    st.error(f"分析失败: {e}")

    elif analysis_type == "社区发现":
        if st.button("运行社区检测"):
            with st.spinner("检测中..."):
                try:
                    from analysis.movie_analysis import GraphAnalyzer
                    analyzer = GraphAnalyzer()
                    result = analyzer.community_detection()
                    if result:
                        import pandas as pd
                        df = pd.DataFrame(result)
                        st.dataframe(df, use_container_width=True)
                        st.info(f"共发现 {len(result)} 个演员合作社区")
                    else:
                        st.info("暂无数据")
                except Exception as e:
                    st.error(f"分析失败: {e}")

    elif analysis_type == "影人合作最短路径":
        col1, col2 = st.columns(2)
        with col1:
            name1 = st.text_input("影人A", "Leonardo DiCaprio")
        with col2:
            name2 = st.text_input("影人B", "Meryl Streep")
        max_depth = st.slider("最大路径深度", 2, 8, 6)
        if st.button("查询合作路径"):
            with st.spinner("查询中..."):
                try:
                    from analysis.movie_analysis import GraphAnalyzer
                    analyzer = GraphAnalyzer()
                    result = analyzer.shortest_path(name1, name2, max_depth)
                    if result.get("success"):
                        st.json(result.get("path"))
                    else:
                        st.info("未找到合作路径")
                except Exception as e:
                    st.error(f"查询失败: {e}")


def _render_data_flow():
    st.subheader("📐 系统数据流向")
    st.markdown("""
    ```
    ┌──────────────────────────┐
    │ IMDb 官方数据集           │
    │ title.basics / ratings   │
    │ principals / names / crew│
    └───────────┬──────────────┘
                │ 裁子集（2010-2024 高分电影）
                ▼
    ┌──────────────────────────┐
    │ 知识图谱构建              │
    │ 实体/关系抽取 → 质量校验   │
    └───────────┬──────────────┘
                │
                ▼
    ┌──────────────────────────┐      ┌───────────────────────────┐
    │ TuGraph (WSL2 本机)       │◄─────│ GraphRAG 引擎              │
    │ 图存储 / Cypher / 图遍历   │      │ 实体识别 → Text2Cypher →   │
    └───────────┬──────────────┘      │ 图谱检索 → 答案生成        │
                │                     └───────────────┬───────────┘
                ▼                                     │
    ┌──────────────────────────┐      ┌───────────────▼───────────┐
    │ Streamlit 前端            │◄─────│ 业务约束实现 A/E/F          │
    │ 对话 / 可视化 / 关联分析   │      │ 数据安全 / 高可信 / 复杂分析 │
    └──────────────────────────┘      └───────────────────────────┘
    ```
    """)

    st.markdown("### 安全边界")
    st.info(
        "• 原始 IMDb 数据在本地进行结构化抽取，仅结构化标签上传云端\n"
        "• TuGraph 部署于本机 WSL2，图谱数据不离开本地\n"
        "• 云端 LLM 仅接收结构化问题+检索结果"
    )


if __name__ == "__main__":
    main()