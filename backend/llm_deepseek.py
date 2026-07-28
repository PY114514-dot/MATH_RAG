"""
DeepSeek LLM 客户端
- 兼容 OpenAI Chat Completions 协议（DeepSeek 官方支持）
- 失败时降级为"直接返回检索结果"
"""
from __future__ import annotations
import json
import sys
from typing import List, Dict, Optional

import httpx

from .config import DEEPSEEK_API_KEY, DEEPSEEK_BASE, DEEPSEEK_MODEL, LLM_TIMEOUT


def _log(msg: str) -> None:
    sys.stderr.write(f"[llm] {msg}\n")
    sys.stderr.flush()


def is_configured() -> bool:
    return bool(DEEPSEEK_API_KEY)


def chat(messages: List[Dict[str, str]],
         temperature: float = 0.3,
         max_tokens: int = 2048,
         timeout: int = LLM_TIMEOUT) -> str:
    """调用 DeepSeek Chat Completions

    messages: [{"role": "system"/"user"/"assistant", "content": "..."}]
    """
    if not is_configured():
        raise RuntimeError("DEEPSEEK_API_KEY 未配置（请设置环境变量）")

    url = f"{DEEPSEEK_BASE}/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": DEEPSEEK_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }

    with httpx.Client(timeout=timeout) as client:
        resp = client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        data = resp.json()

    return data["choices"][0]["message"]["content"].strip()


def build_rag_prompt(query: str, evidence: str,
                     system_role: str = "math") -> List[Dict[str, str]]:
    """构造 RAG 提示词（数学知识助手风格）"""
    if system_role == "math":
        system = (
            "你是一个数学知识助手。请基于【检索结果】回答用户问题：\n"
            "1) 优先引用【检索结果】中的原文，使用明确的出处标注（如「参见 Theorem 2.1」）\n"
            "2) 如果【检索结果】不足以完整回答，请如实说明「检索结果未覆盖」\n"
            "3) 对数学公式保持 LaTeX 格式（用 $...$ 包裹）\n"
            "4) 回答要简洁、准确、可追溯"
        )
    else:
        system = "你是一个知识助手，请基于【检索结果】回答用户问题。"

    user = f"【检索结果】\n{evidence}\n\n【用户问题】\n{query}\n\n请用中文回答。"
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


def quick_health() -> Dict[str, str]:
    """检查 DeepSeek 是否可连通（不消耗 token）"""
    if not is_configured():
        return {"status": "no_key", "model": DEEPSEEK_MODEL}
    try:
        url = f"{DEEPSEEK_BASE}/v1/models"
        headers = {"Authorization": f"Bearer {DEEPSEEK_API_KEY}"}
        with httpx.Client(timeout=10) as client:
            r = client.get(url, headers=headers)
            r.raise_for_status()
        return {"status": "ok", "model": DEEPSEEK_MODEL}
    except Exception as e:
        return {"status": f"error: {e}", "model": DEEPSEEK_MODEL}
