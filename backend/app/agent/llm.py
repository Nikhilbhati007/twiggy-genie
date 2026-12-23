from dataclasses import dataclass, field
import json
from typing import Any
import httpx
from app.config import settings

# List price USD per 1M tokens (input, output)
MODEL_PRICING_PER_M: dict[str, tuple[float, float]] = {
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.0-flash": (0.10, 0.40),
    "llama-3.3-70b-versatile": (0.59, 0.79),
    "llama-3.1-8b-instant": (0.05, 0.08),
    "mock": (0.0, 0.0),
}


@dataclass
class ToolCallSpec:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class LLMUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


@dataclass
class LLMResponse:
    text: str
    tool_calls: list[ToolCallSpec] = field(default_factory=list)
    usage: LLMUsage = field(default_factory=LLMUsage)


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    in_rate, out_rate = MODEL_PRICING_PER_M.get(model, (0.15, 0.60))
    return round((input_tokens / 1_000_000) * in_rate + (output_tokens / 1_000_000) * out_rate, 6)


def _strip_additional_properties(schema: Any) -> Any:
    if isinstance(schema, dict):
        cleaned = {}
        for k, v in schema.items():
            if k in ("additionalProperties", "$schema", "title"):
                continue
            cleaned[k] = _strip_additional_properties(v)
        return cleaned
    if isinstance(schema, list):
        return [_strip_additional_properties(x) for x in schema]
    return schema


class LLMClient:
    async def generate(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> LLMResponse:
        raise NotImplementedError


class GeminiLLMClient(LLMClient):
    def __init__(self, api_key: str, model: str):
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is not configured")
        self.api_key = api_key
        self.model = model

    async def generate(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> LLMResponse:
        contents: list[dict[str, Any]] = []
        for msg in messages:
            role = msg["role"]
            if role == "user":
                contents.append({"role": "user", "parts": [{"text": msg["content"]}]})
            elif role == "assistant":
                parts: list[dict[str, Any]] = []
                if msg.get("content"):
                    parts.append({"text": msg["content"]})
                for tc in msg.get("tool_calls", []):
                    parts.append({"functionCall": {"name": tc["name"], "args": tc["arguments"]}})
                if parts:
                    contents.append({"role": "model", "parts": parts})
            elif role == "tool":
                contents.append(
                    {
                        "role": "user",
                        "parts": [
                            {
                                "functionResponse": {
                                    "name": msg["name"],
                                    "response": {"result": msg["result"]},
                                }
                            }
                        ],
                    }
                )

        declarations = [
            {
                "name": t["name"],
                "description": t.get("description", ""),
                "parameters": _strip_additional_properties(t.get("inputSchema", {"type": "object", "properties": {}})),
            }
            for t in tools
        ]

        body: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
            "generationConfig": {"temperature": 0.1},
        }
        if declarations:
            body["tools"] = [{"functionDeclarations": declarations}]

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(url, params={"key": self.api_key}, json=body)
            resp.raise_for_status()
            data = resp.json()

        candidates = data.get("candidates") or []
        parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
        texts: list[str] = []
        tool_calls: list[ToolCallSpec] = []
        for idx, part in enumerate(parts):
            if "text" in part and part["text"]:
                texts.append(part["text"])
            if "functionCall" in part:
                fc = part["functionCall"]
                tool_calls.append(
                    ToolCallSpec(
                        id=f"gem_{idx}_{fc['name']}",
                        name=fc["name"],
                        arguments=dict(fc.get("args") or {}),
                    )
                )

        usage_meta = data.get("usageMetadata") or {}
        in_tok = int(usage_meta.get("promptTokenCount") or 0)
        out_tok = int(usage_meta.get("candidatesTokenCount") or 0)
        return LLMResponse(
            text="\n".join(texts).strip(),
            tool_calls=tool_calls,
            usage=LLMUsage(
                input_tokens=in_tok,
                output_tokens=out_tok,
                cost_usd=estimate_cost_usd(self.model, in_tok, out_tok),
            ),
        )


class GroqLLMClient(LLMClient):
    def __init__(self, api_key: str, model: str):
        if not api_key:
            raise RuntimeError("GROQ_API_KEY is not configured")
        self.api_key = api_key
        self.model = model

    async def generate(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> LLMResponse:
        oai_messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
        for msg in messages:
            role = msg["role"]
            if role == "user":
                oai_messages.append({"role": "user", "content": msg["content"]})
            elif role == "assistant":
                entry: dict[str, Any] = {"role": "assistant", "content": msg.get("content") or ""}
                if msg.get("tool_calls"):
                    entry["tool_calls"] = [
                        {
                            "id": tc["id"],
                            "type": "function",
                            "function": {
                                "name": tc["name"],
                                "arguments": json.dumps(tc["arguments"]),
                            },
                        }
                        for tc in msg["tool_calls"]
                    ]
                oai_messages.append(entry)
            elif role == "tool":
                oai_messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": msg["tool_call_id"],
                        "name": msg["name"],
                        "content": json.dumps(msg["result"]),
                    }
                )

        oai_tools = [
            {
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t.get("description", ""),
                    "parameters": t.get("inputSchema", {"type": "object", "properties": {}}),
                },
            }
            for t in tools
        ]

        body: dict[str, Any] = {
            "model": self.model,
            "messages": oai_messages,
            "temperature": 0.1,
        }
        if oai_tools:
            body["tools"] = oai_tools
            body["tool_choice"] = "auto"

        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json=body,
            )
            resp.raise_for_status()
            data = resp.json()

        choice = data["choices"][0]["message"]
        tool_calls: list[ToolCallSpec] = []
        for tc in choice.get("tool_calls") or []:
            raw_args = tc["function"].get("arguments") or "{}"
            try:
                parsed_args = json.loads(raw_args)
            except json.JSONDecodeError:
                parsed_args = {}
            tool_calls.append(
                ToolCallSpec(
                    id=tc["id"],
                    name=tc["function"]["name"],
                    arguments=parsed_args,
                )
            )

        usage_meta = data.get("usage") or {}
        in_tok = int(usage_meta.get("prompt_tokens") or 0)
        out_tok = int(usage_meta.get("completion_tokens") or 0)
        return LLMResponse(
            text=(choice.get("content") or "").strip(),
            tool_calls=tool_calls,
            usage=LLMUsage(
                input_tokens=in_tok,
                output_tokens=out_tok,
                cost_usd=estimate_cost_usd(self.model, in_tok, out_tok),
            ),
        )


def get_llm_client(provider_override: str | None = None) -> LLMClient:
    provider = (provider_override or settings.llm_provider).strip().lower()
    if provider == "gemini":
        return GeminiLLMClient(settings.gemini_api_key, settings.gemini_model)
    if provider == "groq":
        return GroqLLMClient(settings.groq_api_key, settings.groq_model)
    raise ValueError(f"Unsupported LLM_PROVIDER '{provider}'. Expected 'gemini' or 'groq'.")
