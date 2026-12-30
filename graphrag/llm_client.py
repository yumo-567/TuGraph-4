"""大模型客户端 — 封装 OpenAI SDK 调用阿里云百炼."""
import time
from openai import OpenAI
from config import Config


class LLMClient:
    """阿里云百炼 LLM 客户端。

    使用 OpenAI 兼容接口调用 Qwen Plus 模型。
    """

    def __init__(self):
        self.api_key = Config.BAILIAN_API_KEY
        self.base_url = Config.BAILIAN_BASE_URL
        self.model = Config.LLM_MODEL
        self._client = None

    @property
    def client(self) -> OpenAI:
        if self._client is None:
            self._client = OpenAI(
                api_key=self.api_key,
                base_url=self.base_url,
            )
        return self._client

    def chat(
        self,
        messages: list[dict],
        temperature: float = 0.3,
        max_retries: int = 3,
    ) -> str:
        """发送聊天请求，内建重试逻辑。

        Args:
            messages: 消息列表，每项含 role 和 content
            temperature: 温度参数
            max_retries: 最大重试次数

        Returns:
            模型返回的文本内容
        """
        if not messages:
            return ""

        last_error = None
        for attempt in range(max_retries):
            try:
                resp = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    temperature=temperature,
                    timeout=30,
                )
                return resp.choices[0].message.content or ""

            except Exception as e:
                last_error = e
                if attempt < max_retries - 1:
                    delay = 2 ** attempt  # 2s, 4s, 8s
                    time.sleep(delay)
                else:
                    raise RuntimeError(
                        f"LLM call failed after {max_retries} retries: {last_error}"
                    ) from last_error

        return ""