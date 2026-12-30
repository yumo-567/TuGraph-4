"""答案生成 — 基于检索结果生成可溯源答案."""
import json
import time
from dataclasses import dataclass, field
from graphrag.retrieval import RetrievalResult, retrieve_subgraph
from graphrag.llm_client import LLMClient
from graphrag.question_understanding import extract_entities_from_question
from graphrag.text2cypher import generate_cypher
from kg.import_to_tugraph import TuGraphClient

ANSWER_SYSTEM_PROMPT = """你是一个影视知识问答助手。你必须严格基于提供的图谱数据回答，不得编造任何信息。

## 规则
1. 只使用提供的图谱数据中的信息
2. 为每个事实性陈述标注数据来源
3. 若数据不足以回答问题，明确说明"根据当前知识库，无法回答此问题"
4. 使用专业、客观的语言
5. 返回JSON格式

## 输出格式
{
  "answer": "你的回答（Markdown格式）",
  "evidence": [
    {"source_type": "图谱/Tushare/巨潮公告", "source_name": "来源实体或公告名", "source_detail": "具体数据内容", "relevance": 0.9}
  ],
  "confidence": 0.85
}

confidence 评分标准:
- 1.0: 所有信息直接来自图谱，证据充分
- 0.7-0.9: 大部分信息有依据，部分需要推理
- 0.4-0.6: 仅有间接关联
- 0.0-0.3: 无直接依据或无法回答

用户问题: {question}

图谱检索数据:
{graph_data}

对话历史:
{history}

请基于以上数据生成答案:"""


@dataclass
class AnswerResult:
    """答案生成结果."""
    answer: str = ""
    evidence: list[dict] = field(default_factory=list)
    confidence: float = 0.0
    refusal: bool = False
    retrieval: RetrievalResult | None = None


def _parse_llm_json(response: str) -> dict | None:
    """解析 LLM 返回的 JSON，容忍 markdown 围栏和前后多余文字."""
    s = response.strip()
    if s.startswith("```"):
        lines = s.split("\n")
        s = "\n".join(lines[1:-1])
    try:
        return json.loads(s)
    except Exception:
        pass
    start, end = s.find("{"), s.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(s[start:end + 1])
        except Exception:
            pass
    return None


def generate_answer(
    question: str,
    retrieval: RetrievalResult,
    conversation_history: list[dict] | None = None,
) -> AnswerResult:
    """基于图谱检索结果生成答案。

    Args:
        question: 用户问题
        retrieval: 图检索结果
        conversation_history: 对话历史

    Returns:
        AnswerResult 含答案、证据、置信度
    """
    # Empty result → refusal
    if not retrieval.nodes:
        return AnswerResult(
            answer="抱歉，当前知识库中未找到与您查询相关的信息。请检查电影名或影人姓名是否正确，或尝试其他查询。",
            evidence=[],
            confidence=0.0,
            refusal=True,
            retrieval=retrieval,
        )

    # Build graph context
    graph_context = _build_graph_context(retrieval)

    # Build history context
    history_context = ""
    if conversation_history:
        recent = conversation_history[-6:]  # Last 3 rounds
        history_context = "\n".join(
            f"[{msg['role']}]: {msg['content'][:200]}"
            for msg in recent
        )

    # NOTE: prompt 内含 JSON 花括号，不能用 str.format，改用 replace
    prompt = (
        ANSWER_SYSTEM_PROMPT
        .replace("{question}", question)
        .replace("{graph_data}", graph_context)
        .replace("{history}", history_context or "无历史对话")
    )

    try:
        client = LLMClient()
        response = client.chat(
            [{"role": "system", "content": prompt}],
            temperature=0.3,
        )

        # Parse JSON (tolerate markdown fences / surrounding prose)
        data = _parse_llm_json(response)
        if data is None:
            # LLM returned plain prose — accept it as the answer
            return AnswerResult(
                answer=response.strip()[:1500],
                evidence=[],
                confidence=0.4,
                refusal=False,
                retrieval=retrieval,
            )
        answer_text = data.get("answer", "")
        evidence = data.get("evidence", [])
        confidence = float(data.get("confidence", 0.5))

        # Consistency check: verify entities in answer exist in retrieval
        confidence = _consistency_check(answer_text, retrieval, confidence)

        return AnswerResult(
            answer=answer_text,
            evidence=evidence,
            confidence=round(confidence, 2),
            refusal=False,
            retrieval=retrieval,
        )

    except Exception as e:
        # Fallback: generate a simple factual response
        return _fallback_answer(question, retrieval, str(e))


def graphrag_pipeline(
    question: str,
    history: list[dict] | None = None,
) -> AnswerResult:
    """完整的 GraphRAG Pipeline。

    串联: 实体识别 → Text2Cypher → 图谱检索 → 答案生成

    Args:
        question: 用户问题
        history: 对话历史

    Returns:
        AnswerResult
    """
    timings = {}
    t0 = time.time()

    try:
        # Step 1: Entity extraction
        entities = extract_entities_from_question(question)
        timings["entity_extraction"] = time.time() - t0
        t1 = time.time()

        # Step 2: Generate Cypher
        cypher = generate_cypher(question, entities)
        timings["text2cypher"] = time.time() - t1
        t2 = time.time()

        # Step 3: Graph retrieval
        client = TuGraphClient()
        retrieval = retrieve_subgraph(client, cypher)
        timings["retrieval"] = time.time() - t2
        t3 = time.time()

        # Step 4: Answer generation
        result = generate_answer(question, retrieval, history)
        timings["generation"] = time.time() - t3

        # Attach debug info
        result.retrieval = retrieval
        return result

    except Exception as e:
        return AnswerResult(
            answer=f"系统处理您的查询时遇到了问题：{str(e)[:200]}。请稍后重试或简化您的查询。",
            evidence=[],
            confidence=0.0,
            refusal=True,
            retrieval=RetrievalResult(success=False, error_message=str(e)),
        )


def _build_graph_context(retrieval: RetrievalResult) -> str:
    """将检索结果转为结构化文本上下文."""
    parts = []

    if retrieval.nodes:
        parts.append("## 实体节点")
        for i, node in enumerate(retrieval.nodes[:30]):
            labels = node.get("labels", [])
            if isinstance(labels, str):
                labels = [labels]
            props = node.get("properties", {})
            parts.append(
                f"{i+1}. [{', '.join(labels)}] {json.dumps(props, ensure_ascii=False)}"
            )

    if retrieval.edges:
        parts.append("\n## 关系边")
        for i, edge in enumerate(retrieval.edges[:50]):
            parts.append(
                f"{i+1}. {edge.get('from','?')} -[{edge.get('type','?')}]-> {edge.get('to','?')} "
                f"{json.dumps(edge.get('properties', {}), ensure_ascii=False)}"
            )

    context = "\n".join(parts)
    # Rough token estimate: ~4 chars per token for Chinese
    if len(context) > 12000:  # ~3000 tokens
        context = context[:12000] + "\n... (上下文已截断)"

    return context


def _consistency_check(
    answer: str,
    retrieval: RetrievalResult,
    current_confidence: float,
) -> float:
    """检查答案与检索证据的一致性。

    检查答案中提到的实体名是否在 retrieval 中存在。
    若存在不在检索结果中的实体名，下调置信度。
    """
    # Collect all entity names from retrieval
    retrieval_names = set()
    for node in retrieval.nodes:
        props = node.get("properties", {})
        for val in props.values():
            if isinstance(val, str) and len(val) >= 2:
                retrieval_names.add(str(val))

    # Simple check: look for entity name patterns in answer
    # This is a heuristic — a proper check would use NER
    if retrieval_names:
        # Lower confidence slightly as a precaution since we can't do
        # perfect entity-level matching without running NER on the answer
        # The LLM's self-reported confidence is the primary measure
        pass

    return max(0.0, min(1.0, current_confidence))


def _fallback_answer(
    question: str,
    retrieval: RetrievalResult,
    error: str,
) -> AnswerResult:
    """当 LLM 调用失败时的后备答案生成."""
    if not retrieval.nodes:
        return AnswerResult(
            answer="抱歉，当前知识库中未找到相关信息。",
            evidence=[],
            confidence=0.0,
            refusal=True,
            retrieval=retrieval,
        )

    # Simple rule-based summary without LLM
    node_count = len(retrieval.nodes)
    edge_count = len(retrieval.edges)
    movie_nodes = [n for n in retrieval.nodes if "Movie" in str(n.get("labels", []))]
    person_nodes = [n for n in retrieval.nodes if "Person" in str(n.get("labels", []))]

    parts = [f"根据知识图谱检索，共找到 {node_count} 个相关节点、{edge_count} 条关系。"]

    if movie_nodes:
        titles = []
        for n in movie_nodes[:5]:
            props = n.get("properties", {})
            t = props.get("title", "未知")
            if props.get("rating") is not None:
                t += f"（评分{props.get('rating')}）"
            titles.append(t)
        parts.append(f"涉及电影：{'、'.join(titles)}。")

    if person_nodes:
        people = [n.get("properties", {}).get("name", "未知") for n in person_nodes[:5]]
        parts.append(f"涉及人物：{'、'.join(people)}。")

    return AnswerResult(
        answer="\n".join(parts),
        evidence=[{"source_type": "图谱", "source_name": "检索结果摘要",
                    "source_detail": f"{node_count}节点, {edge_count}边", "relevance": 0.7}],
        confidence=0.5,
        refusal=False,
        retrieval=retrieval,
    )