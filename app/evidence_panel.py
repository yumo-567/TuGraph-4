"""证据溯源面板 — 展示检索结果和一致性报告."""
import streamlit as st
import pandas as pd


def render_evidence_panel(retrieval_result=None, answer_result=None):
    """渲染证据溯源面板。

    Args:
        retrieval_result: RetrievalResult from graphrag
        answer_result: AnswerResult from graphrag
    """
    st.subheader("🔍 证据溯源")

    if retrieval_result is None:
        st.info("进行一次问答后，此处将展示检索到的证据和实体关系。")
        return

    # Retrieval summary
    node_count = len(retrieval_result.nodes) if retrieval_result.nodes else 0
    edge_count = len(retrieval_result.edges) if retrieval_result.edges else 0

    col1, col2, col3 = st.columns(3)
    col1.metric("检索节点", node_count)
    col2.metric("检索关系", edge_count)
    col3.metric("查询成功", "✅" if retrieval_result.success else "❌")

    if retrieval_result.error_message:
        st.error(f"检索错误: {retrieval_result.error_message}")

    # Node list
    if retrieval_result.nodes:
        with st.expander(f"📦 实体节点 ({node_count})", expanded=False):
            node_data = []
            for node in retrieval_result.nodes[:50]:
                labels = node.get("labels", [])
                if isinstance(labels, str):
                    labels = [labels]
                props = node.get("properties", {})
                node_data.append({
                    "ID": node.get("id", "?")[:20],
                    "类型": ", ".join(labels),
                    "属性": str(props)[:100],
                })
            if node_data:
                st.dataframe(pd.DataFrame(node_data), use_container_width=True)

    # Edge list
    if retrieval_result.edges:
        with st.expander(f"🔗 关系边 ({edge_count})", expanded=False):
            edge_data = []
            for edge in retrieval_result.edges[:50]:
                edge_data.append({
                    "源": edge.get("from", "?")[:20],
                    "关系": edge.get("type", "?"),
                    "目标": edge.get("to", "?")[:20],
                })
            if edge_data:
                st.dataframe(pd.DataFrame(edge_data), use_container_width=True)

    # Cached Cypher
    if retrieval_result.cypher_executed:
        with st.expander("📝 执行的 Cypher 查询", expanded=False):
            st.code(retrieval_result.cypher_executed, language="cypher")

    # Subgraph visualization (only for real entity nodes, not ResultRow)
    real_nodes = [
        n for n in (retrieval_result.nodes or [])
        if "ResultRow" not in (n.get("labels") or [])
    ]
    if real_nodes:
        from app.visualization import render_graph_visualization
        with st.expander("🕸️ 图谱可视化", expanded=False):
            render_graph_visualization(real_nodes, retrieval_result.edges or [], height=350)

    # Consistency report placeholder
    if answer_result and answer_result.evidence:
        with st.expander("📊 一致性评价", expanded=False):
            st.markdown(f"**置信度**: {answer_result.confidence:.0%}")
            st.markdown(f"**证据数量**: {len(answer_result.evidence)}")
            for ev in answer_result.evidence:
                st.markdown(f"- [{ev.get('source_type', '')}] {ev.get('source_name', '')}")


def render_security_report():
    """渲染数据安全审计报告."""
    from constraints.data_security import generate_security_report

    with st.expander("🛡️ 数据安全审计", expanded=False):
        report = generate_security_report()
        st.markdown("### 数据流向")
        st.info(report.get("data_flow", ""))

        st.markdown("### API 调用审计")
        for call in report.get("api_calls", []):
            status = "✅" if call.get("approved") else "❌"
            st.markdown(
                f"{status} **{call.get('name')}**: {call.get('mitigation')}"
            )

        st.markdown("### 隐私保护措施")
        for m in report.get("privacy_measures", []):
            st.markdown(f"- {m}")