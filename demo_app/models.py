"""The two models the app can use. Both take chat messages and return text."""

import os
from collections.abc import Callable

LOCAL_URL = "http://127.0.0.1:8080/v1"
Messages = list[dict[str, str]]


class FakeModel:
    """Fixed replies for tests: a string, or a function of the messages. Remembers what it was sent."""

    def __init__(self, reply: str | Callable[[Messages], str]) -> None:
        self.reply, self.seen = reply, []

    def __call__(self, messages: Messages) -> str:
        self.seen.append(messages)
        return self.reply(messages) if callable(self.reply) else self.reply


class LocalModel:
    """Any OpenAI-compatible server. The default is llama.cpp on this computer. KIT_* variables point it elsewhere."""

    def __init__(self, temperature: float = 0, seed: int = 7) -> None:
        from openai import OpenAI

        self.temperature, self.seed = temperature, seed
        self.url = os.environ.get("KIT_BASE_URL", LOCAL_URL)
        self.name = os.environ.get("KIT_MODEL", "local")
        self.client = OpenAI(base_url=self.url, api_key=os.environ.get("KIT_API_KEY", "not-needed"), timeout=180, max_retries=1)

    def __call__(self, messages: Messages) -> str:
        # Qwen3 thinks out loud unless told not to. Only llama.cpp knows this setting, so it is not sent elsewhere.
        extra = {"chat_template_kwargs": {"enable_thinking": False}} if self.url == LOCAL_URL else None
        if self.temperature:
            self.seed += 1  # otherwise the same request would give the same text every time
        reply = self.client.chat.completions.create(
            model=self.name, messages=messages, temperature=self.temperature, seed=self.seed, max_tokens=300, extra_body=extra
        )
        return reply.choices[0].message.content or ""
