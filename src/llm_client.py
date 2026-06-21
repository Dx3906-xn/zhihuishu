"""
LM Studio API 客户端 - 调用本地多模态大模型识别题目
"""

import base64
import io
import json
import time
from pathlib import Path
from typing import Optional

import requests
from PIL import Image

from src.config import Config


class LLMClient:
    """封装对 LM Studio（OpenAI 兼容 API）的调用，支持多模态图片输入"""

    def __init__(self, config: Config):
        self.config = config
        self.api_url = config.LM_STUDIO_URL.rstrip("/") + "/chat/completions"
        self.api_key = config.LM_API_KEY or "not-needed"
        self.model_name = config.LM_MODEL_NAME

    # ── 系统提示词 ──
    _SYSTEM_PROMPT = """你是一个专业的考试答题助手。我会给你发送题目的截图，请：

1. 仔细阅读题目和所有选项
2. 判断题目类型（单选题/多选题/判断题/填空题）
3. 给出正确答案

请严格按照以下 JSON 格式回复（不要包含其他内容）：

选择题/判断题格式：
{
  "type": "choice",
  "question": "题目的简短摘要",
  "answer": "A" 或 "A,B,C"（多选用逗号分隔）,
  "explanation": "简要解释为什么选这个答案"
}

如果无法确定答案，请回复：
{
  "type": "unknown",
  "question": "题目的简短摘要",
  "answer": null,
  "explanation": "无法确定答案的原因"
}"""

    def _encode_image(self, image: Image.Image) -> str:
        """将 PIL Image 转为 base64 字符串"""
        buffer = io.BytesIO()
        # 压缩图片以减少传输量
        if image.mode == "RGBA":
            image = image.convert("RGB")
        image.save(buffer, format="JPEG", quality=85)
        return base64.b64encode(buffer.getvalue()).decode("utf-8")

    def ask_multimodal(
        self,
        image: Image.Image,
        question_prompt: Optional[str] = None,
        max_retries: int = 2,
    ) -> dict:
        """
        发送截图给多模态模型，返回解析后的 JSON

        Args:
            image: 截图 PIL Image
            question_prompt: 额外的题目提示（可选）
            max_retries: 失败重试次数

        Returns:
            {"type": "choice"/"unknown", "question": ..., "answer": ..., "explanation": ...}
        """
        base64_image = self._encode_image(image)

        user_content = question_prompt or "请分析这张截图中的题目，给出正确答案。"

        messages = [
            {"role": "system", "content": self._SYSTEM_PROMPT},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_content},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{base64_image}",
                            "detail": "high",  # high detail for better accuracy
                        },
                    },
                ],
            },
        ]

        payload = {
            "model": self.model_name,
            "messages": messages,
            "temperature": 0.1,  # 低温度以提高确定性
            "max_tokens": 512,
        }

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        for attempt in range(max_retries + 1):
            try:
                resp = requests.post(
                    self.api_url,
                    headers=headers,
                    json=payload,
                    timeout=60,
                )
                resp.raise_for_status()
                data = resp.json()

                content = data["choices"][0]["message"]["content"].strip()

                # 尝试从回复中提取 JSON
                return self._parse_response(content)

            except requests.exceptions.ConnectionError:
                print(f"  ⚠️  无法连接到 LM Studio ({self.api_url})")
                print(f"     请确保 LM Studio 已启动并加载了多模态模型")
                if attempt < max_retries:
                    print(f"     将在 3 秒后重试... ({attempt+1}/{max_retries})")
                    time.sleep(3)
                else:
                    return {
                        "type": "unknown",
                        "question": "",
                        "answer": None,
                        "explanation": f"无法连接到 LM Studio: {self.api_url}",
                    }

            except Exception as e:
                print(f"  ⚠️  API 调用异常: {e}")
                if attempt < max_retries:
                    print(f"     将在 2 秒后重试... ({attempt+1}/{max_retries})")
                    time.sleep(2)
                else:
                    return {
                        "type": "unknown",
                        "question": "",
                        "answer": None,
                        "explanation": f"API 异常: {str(e)}",
                    }

        # 所有重试都失败
        return {
            "type": "unknown",
            "question": "",
            "answer": None,
            "explanation": "所有重试均失败",
        }

    def _parse_response(self, content: str) -> dict:
        """从 LLM 回复中提取 JSON"""
        # 尝试直接解析
        content_stripped = content.strip()
        if content_stripped.startswith("{"):
            try:
                return json.loads(content_stripped)
            except json.JSONDecodeError:
                pass

        # 尝试提取 ```json ... ``` 代码块
        import re

        json_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", content, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group(1))
            except json.JSONDecodeError:
                pass

        # 尝试从纯文本中提取第一个 {} 块
        brace_match = re.search(r"\{[^{}]*\}", content, re.DOTALL)
        if brace_match:
            try:
                return json.loads(brace_match.group(0))
            except json.JSONDecodeError:
                pass

        # 最后的 fallback
        return {
            "type": "unknown",
            "question": content[:100],
            "answer": None,
            "explanation": f"无法解析模型回复: {content[:200]}",
        }

    def check_connection(self) -> bool:
        """检查 LM Studio 是否可连接"""
        base_url = self.config.LM_STUDIO_URL.rstrip("/v1").rstrip("/")
        try:
            resp = requests.get(f"{base_url}/v1/models", timeout=5)
            resp.raise_for_status()
            models = resp.json().get("data", [])
            if models:
                print(f"  ✅ LM Studio 已连接，可用模型: {[m['id'] for m in models]}")
                # 如果没有指定模型名，自动使用第一个
                if not self.model_name and models:
                    self.model_name = models[0]["id"]
                    print(f"  ℹ️  自动选择模型: {self.model_name}")
            else:
                print("  ⚠️  LM Studio 已连接但未加载模型")
                return False
            return True
        except Exception as e:
            print(f"  ❌ 无法连接到 LM Studio: {e}")
            return False


def test_llm_connection(config: Config) -> bool:
    """便捷函数：测试 LM Studio 连接"""
    client = LLMClient(config)
    return client.check_connection()