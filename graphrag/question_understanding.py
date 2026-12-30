"""问句理解 — 实体识别与意图分类（影视领域）."""
import json
from graphrag.llm_client import LLMClient

INTENT_TYPES = [
    "电影信息查询",
    "人物查询",
    "类型查询",
    "合作查询",
    "关联路径",
    "统计查询",
    "推荐查询",
]

ENTITY_EXTRACTION_PROMPT = """你是一个影视领域实体识别助手。从用户问题中识别实体，返回JSON数组。

实体类型包括: Movie(电影名), Person(演员/导演名), Genre(电影类型), Profession(职业)
注意：知识库中的电影名和影人均为 IMDb 官方英文名。entity_text 必须统一为英文规范名：
- 盗梦空间 → Inception；星际穿越 → Interstellar；诺兰 → Christopher Nolan
- 小李子 → Leonardo DiCaprio；黑客帝国 → The Matrix
- Genre 用英文：科幻 → Sci-Fi；动作 → Action；剧情 → Drama；悬疑 → Mystery；恐怖 → Horror；动画 → Animation；喜剧 → Comedy

对于每个实体，返回:
- entity_text: 英文规范名
- entity_type: 实体类型
- confidence: 置信度(0-1)

只返回JSON数组，不要其他文本。

示例:
问题: "诺兰导演的盗梦空间谁主演"
输出: [{"entity_text": "Christopher Nolan", "entity_type": "Person", "confidence": 0.9}, {"entity_text": "Inception", "entity_type": "Movie", "confidence": 0.95}]"""

INTENT_CLASSIFICATION_PROMPT = """你是影视问答意图分类助手。将用户问题分类到以下类别之一:

- 电影信息查询: 查询电影基本信息、评分、上映年份、时长等
- 人物查询: 查询某演员/导演的个人信息、作品列表
- 类型查询: 查询某类型（科幻/动作等）的电影
- 合作查询: 查询演员之间的合作、共同参演的电影
- 关联路径: 查询两位影人之间的合作路径/几度分隔
- 统计查询: 数量统计、排行、分布
- 推荐查询: 推荐高分电影、好片

只返回类别名称，不要其他文本。"""

_GENRE_WORDS = [
    "动作", "冒险", "动画", "传记", "喜剧", "犯罪", "纪录片", "剧情",
    "家庭", "奇幻", "历史", "恐怖", "音乐", "悬疑", "爱情", "科幻",
    "战争", "西部", "惊悚", "运动", "黑色电影", "歌舞", "真人秀",
]


def extract_entities_from_question(question: str) -> list[dict]:
    """从用户问题中识别影视领域实体."""
    if not question.strip():
        return []

    try:
        client = LLMClient()
        response = client.chat([
            {"role": "system", "content": ENTITY_EXTRACTION_PROMPT},
            {"role": "user", "content": question},
        ], temperature=0.1)

        response = response.strip()
        if response.startswith("```"):
            lines = response.split("\n")
            response = "\n".join(lines[1:-1])
        return json.loads(response)

    except Exception:
        return _fallback_entity_extraction(question)


def classify_intent(question: str) -> str:
    """将用户问题分类为预定义的意图类别."""
    if not question.strip():
        return "电影信息查询"

    try:
        client = LLMClient()
        response = client.chat([
            {"role": "system", "content": INTENT_CLASSIFICATION_PROMPT},
            {"role": "user", "content": question},
        ], temperature=0.1)

        response = response.strip()
        for intent in INTENT_TYPES:
            if intent in response:
                return intent

        return response if response in INTENT_TYPES else _fallback_intent(question)

    except Exception:
        return _fallback_intent(question)


def _fallback_entity_extraction(question: str) -> list[dict]:
    """基于规则的实体提取后备方案."""
    results = []
    for g in _GENRE_WORDS:
        if g in question:
            results.append({
                "entity_text": g,
                "entity_type": "Genre",
                "confidence": 0.75,
            })
    return results


def _fallback_intent(question: str) -> str:
    """基于关键词的意图分类后备方案."""
    if any(kw in question for kw in ["几度", "几步", "路径", "分隔", "怎么联系", "什么关系"]):
        return "关联路径"
    if any(kw in question for kw in ["合作", "共同参演", "一起演", "搭档", "合演"]):
        return "合作查询"
    if any(kw in question for kw in ["推荐", "高分", "好看的", "口碑", "必看"]):
        return "推荐查询"
    if any(kw in question for kw in ["多少", "几个", "统计", "数量", "排行", "排名", "最多", "分布"]):
        return "统计查询"
    if any(kw in question for kw in ["类型", "题材", "科幻", "动作", "喜剧", "恐怖", "悬疑"]):
        return "类型查询"
    if any(kw in question for kw in ["导演", "执导", "演员", "主演", "出生于", "是谁", "演过"]):
        return "人物查询"
    return "电影信息查询"