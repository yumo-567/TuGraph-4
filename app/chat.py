"""对话面板 — 多轮对话与消息渲染."""
import streamlit as st
from graphrag.generation import graphrag_pipeline, AnswerResult


def init_chat_state():
    """初始化聊天状态."""
    if "messages" not in st.session_state:
        st.session_state.messages = []
    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []
    if "last_retrieval" not in st.session_state:
        st.session_state.last_retrieval = None
    if "last_answer_result" not in st.session_state:
        st.session_state.last_answer_result = None


def render_chat_panel():
    """渲染对话面板."""
    init_chat_state()

    st.subheader("💬 智能问答")

    # Display chat history
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("evidence"):
                with st.expander("📋 证据溯源", expanded=False):
                    for ev in msg["evidence"]:
                        st.markdown(
                            f"**来源**: {ev.get('source_name', '未知')} "
                            f"({ev.get('source_type', '')})"
                        )
                        st.caption(ev.get("source_detail", "")[:300])
            if msg.get("confidence") is not None:
                conf = msg["confidence"]
                color = "green" if conf > 0.7 else "orange" if conf > 0.4 else "red"
                st.caption(f"置信度: :{color}[{conf:.0%}]")
            if msg.get("refusal"):
                st.warning("⚠️ 当前知识库中未找到相关信息，请检查查询内容或尝试其他问题。")

    # Input area
    if prompt := st.chat_input("请输入您的问题，例如：盗梦空间的导演是谁？"):
        # Add user message
        st.session_state.messages.append({"role": "user", "content": prompt})

        with st.chat_message("user"):
            st.markdown(prompt)

        # Get response
        with st.chat_message("assistant"):
            with st.spinner("正在分析..."):
                try:
                    result = graphrag_pipeline(
                        prompt,
                        history=st.session_state.chat_history,
                    )
                    st.markdown(result.answer)

                    # Evidence expander
                    if result.evidence:
                        with st.expander("📋 证据溯源", expanded=True):
                            for ev in result.evidence:
                                st.markdown(
                                    f"**{ev.get('source_name', '来源')}** "
                                    f"({ev.get('source_type', '未知')})"
                                )
                                st.caption(ev.get("source_detail", "")[:300])

                    # Confidence display
                    conf = result.confidence
                    color = "green" if conf > 0.7 else "orange" if conf > 0.4 else "red"
                    st.caption(f"置信度: :{color}[{conf:.0%}]")

                    # Refusal
                    if result.refusal:
                        st.warning("⚠️ 当前知识库中未找到相关信息，请检查电影/人名是否正确或尝试其他问题。")

                    # Store last result for evidence panel
                    st.session_state.last_retrieval = result.retrieval
                    st.session_state.last_answer_result = result

                    # Store in history
                    assist_msg = {
                        "role": "assistant",
                        "content": result.answer,
                        "evidence": result.evidence,
                        "confidence": result.confidence,
                        "refusal": result.refusal,
                    }
                    st.session_state.messages.append(assist_msg)
                    st.session_state.chat_history.append(
                        {"role": "user", "content": prompt}
                    )
                    st.session_state.chat_history.append(
                        {"role": "assistant", "content": result.answer}
                    )

                except Exception as e:
                    st.error(f"处理查询时出错: {str(e)[:300]}")
                    st.info("请检查 TuGraph 和百炼 API 是否正常运行。")


def clear_chat():
    """清空对话历史."""
    st.session_state.messages = []
    st.session_state.chat_history = []
    st.session_state.last_retrieval = None
    st.session_state.last_answer_result = None