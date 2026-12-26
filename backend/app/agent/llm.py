from dataclasses import dataclass, field
import json
from typing import Any
import httpx
from app.config import settings

# List price USD per 1M tokens (input, output)
MODEL_PRICING_PER_M: dict[str, tuple[float, float]] = {
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.5-flash-lite": (0.10, 0.40),
    "gemini-3.5-flash-lite": (0.10, 0.40),
    "gemini-2.0-flash": (0.10, 0.40),
    "openai/gpt-oss-120b": (0.15, 0.60),
    "openai/gpt-oss-20b": (0.075, 0.30),
    "mock": (0.0, 0.0),
}


class LLMProviderError(RuntimeError):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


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
    raw_parts: list[dict[str, Any]] | None = None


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


def _sanitize_provider_error(provider: str, exc: httpx.HTTPStatusError) -> LLMProviderError:
    upstream_status = exc.response.status_code
    detail = ""
    try:
        body = exc.response.json()
        err = body.get("error") if isinstance(body, dict) else None
        if isinstance(err, dict):
            detail = str(err.get("message") or "")[:240]
        elif isinstance(err, str):
            detail = err[:240]
    except Exception:
        detail = exc.response.text[:240]

    mapped_status = 429 if upstream_status == 429 else 502
    return LLMProviderError(
        f"{provider} request failed (HTTP {upstream_status}): {detail or 'upstream error'}",
        status_code=mapped_status,
    )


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
    def __init__(
        self,
        api_key: str,
        model: str,
        http_client: httpx.AsyncClient | None = None,
    ):
        if not api_key:
            raise LLMProviderError("GEMINI_API_KEY is not configured", status_code=503)
        self.api_key = api_key
        self.model = model
        self._http_client = http_client

    async def generate(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> LLMResponse:
        contents: list[dict[str, Any]] = []
        i = 0
        while i < len(messages):
            msg = messages[i]
            role = msg["role"]
            if role == "user":
                contents.append({"role": "user", "parts": [{"text": msg["content"]}]})
                i += 1
            elif role == "assistant":
                # Preserve exact raw parts (including thoughtSignature & thought blocks for Gemini 3+)
                if msg.get("raw_parts"):
                    contents.append({"role": "model", "parts": msg["raw_parts"]})
                else:
                    parts: list[dict[str, Any]] = []
                    if msg.get("content"):
                        parts.append({"text": msg["content"]})
                    for tc in msg.get("tool_calls", []):
                        part: dict[str, Any] = {
                            "functionCall": {"name": tc["name"], "args": tc["arguments"]}
                        }
                        if tc.get("thought_signature"):
                            part["thoughtSignature"] = tc["thought_signature"]
                        parts.append(part)
                    if parts:
                        contents.append({"role": "model", "parts": parts})
                i += 1
            elif role == "tool":
                # Group consecutive tool responses into a single function turn for Gemini
                func_parts: list[dict[str, Any]] = []
                while i < len(messages) and messages[i]["role"] == "tool":
                    tmsg = messages[i]
                    func_parts.append(
                        {
                            "functionResponse": {
                                "name": tmsg["name"],
                                "response": {"result": tmsg["result"]},
                            }
                        }
                    )
                    i += 1
                contents.append({"role": "user", "parts": func_parts})
            else:
                i += 1

        declarations = [
            {
                "name": t["name"],
                "description": t.get("description", ""),
                "parameters": _strip_additional_properties(
                    t.get("inputSchema", {"type": "object", "properties": {}})
                ),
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
        try:
            if self._http_client is not None:
                resp = await self._http_client.post(url, headers={"x-goog-api-key": self.api_key}, json=body)
            else:
                async with httpx.AsyncClient(timeout=45.0) as client:
                    resp = await client.post(url, headers={"x-goog-api-key": self.api_key}, json=body)
            resp.raise_for_status()
            data = resp.json()
        except httpx.TimeoutException as exc:
            raise LLMProviderError("Gemini request timed out", status_code=504) from exc
        except httpx.HTTPStatusError as exc:
            raise _sanitize_provider_error("Gemini", exc) from exc
        except httpx.RequestError as exc:
            raise LLMProviderError(f"Gemini network error: {exc}", status_code=502) from exc
        except ValueError as exc:
            raise LLMProviderError("Gemini returned invalid JSON", status_code=502) from exc

        candidates = data.get("candidates") or []
        parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
        texts: list[str] = []
        tool_calls: list[ToolCallSpec] = []
        for idx, part in enumerate(parts):
            if "text" in part and part["text"] and not part.get("thought"):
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
            raw_parts=list(parts) if parts else None,
        )


class GroqLLMClient(LLMClient):
    def __init__(
        self,
        api_key: str,
        model: str,
        http_client: httpx.AsyncClient | None = None,
    ):
        if not api_key:
            raise LLMProviderError("GROQ_API_KEY is not configured", status_code=503)
        self.api_key = api_key
        self.model = model
        self._http_client = http_client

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

        url = "https://api.groq.com/openai/v1/chat/completions"
        headers = {"Authorization": f"Bearer {self.api_key}"}
        try:
            if self._http_client is not None:
                resp = await self._http_client.post(url, headers=headers, json=body)
            else:
                async with httpx.AsyncClient(timeout=45.0) as client:
                    resp = await client.post(url, headers=headers, json=body)
            resp.raise_for_status()
            data = resp.json()
        except httpx.TimeoutException as exc:
            raise LLMProviderError("Groq request timed out", status_code=504) from exc
        except httpx.HTTPStatusError as exc:
            raise _sanitize_provider_error("Groq", exc) from exc
        except httpx.RequestError as exc:
            raise LLMProviderError(f"Groq network error: {exc}", status_code=502) from exc
        except ValueError as exc:
            raise LLMProviderError("Groq returned invalid JSON", status_code=502) from exc

        choices = data.get("choices") or []
        if not choices:
            raise LLMProviderError("Groq returned empty choices", status_code=502)
        choice = choices[0]["message"]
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


class FailoverLLMClient(LLMClient):
    """Wrap a primary and secondary provider, failing over cleanly on 429/503/504."""

    def __init__(self, primary: LLMClient, secondary: LLMClient):
        self.primary = primary
        self.secondary = secondary
        self.model = str(getattr(primary, "model", "unknown"))
        self.provider_name = type(primary).__name__.replace("LLMClient", "").lower() or "unknown"
        self.last_used_provider = self.provider_name
        self.last_used_model = self.model
        self.failover_used = False

    async def generate(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> LLMResponse:
        self.failover_used = False
        try:
            resp = await self.primary.generate(
                system_prompt=system_prompt,
                messages=messages,
                tools=tools,
            )
            self.last_used_provider = type(self.primary).__name__.replace("LLMClient", "").lower()
            self.last_used_model = str(getattr(self.primary, "model", "unknown"))
            return resp
        except LLMProviderError as exc:
            if exc.status_code not in (429, 502, 503, 504):
                raise
            resp = await self.secondary.generate(
                system_prompt=system_prompt,
                messages=messages,
                tools=tools,
            )
            self.failover_used = True
            self.last_used_provider = type(self.secondary).__name__.replace("LLMClient", "").lower()
            self.last_used_model = str(getattr(self.secondary, "model", "unknown"))
            return resp


def get_llm_client(provider_override: str | None = None, *, allow_failover: bool = True) -> LLMClient:
    provider = (provider_override or settings.llm_provider).strip().lower()
    if provider == "gemini":
        primary: LLMClient = GeminiLLMClient(settings.gemini_api_key, settings.gemini_model)
        has_secondary = bool(settings.groq_api_key)
        secondary_factory = lambda: GroqLLMClient(settings.groq_api_key, settings.groq_model)
    elif provider == "groq":
        primary = GroqLLMClient(settings.groq_api_key, settings.groq_model)
        has_secondary = bool(settings.gemini_api_key)
        secondary_factory = lambda: GeminiLLMClient(settings.gemini_api_key, settings.gemini_model)
    else:
        raise LLMProviderError(
            f"Unsupported LLM_PROVIDER '{provider}'. Expected 'gemini' or 'groq'.",
            status_code=500,
        )

    # Disable failover when explicitly benchmarking a single provider override.
    if allow_failover and provider_override is None and has_secondary:
        return FailoverLLMClient(primary, secondary_factory())
    return primary
