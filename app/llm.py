"""依 LLM_BACKEND 建立 LLM（介面一致：.with_structured_output(...).invoke(...)）。

支援後端：
- claude_cli / codex_cli：本機 CLI 訂閱（免 API key、不吃額度）——使用者可在 UI 切換（主要）。
- anthropic：API key（雲端/部署用，可選）。
"""
from app import settings, task_control
from app.llm_errors import ensure_structured_result, normalize_structured_exception
from app.settings import get_model


def _record_api_message_usage(raw_msg) -> None:
    """從 LangChain AIMessage 的 usage_metadata / response_metadata 擷取真實 input/output tokens。"""
    if raw_msg is None:
        return
    try:
        from app import telemetry
        meta = getattr(raw_msg, "usage_metadata", None) or {}
        if not isinstance(meta, dict):
            meta = {}
        resp_meta = getattr(raw_msg, "response_metadata", None) or {}
        tok_usage = (
            (resp_meta.get("token_usage") or resp_meta.get("usage") or {})
            if isinstance(resp_meta, dict)
            else {}
        )
        in_tok = int(
            meta.get("input_tokens")
            or tok_usage.get("prompt_tokens")
            or tok_usage.get("input_tokens")
            or 0
        )
        out_tok = int(
            meta.get("output_tokens")
            or tok_usage.get("completion_tokens")
            or tok_usage.get("output_tokens")
            or 0
        )
        in_details = meta.get("input_token_details") if isinstance(meta.get("input_token_details"), dict) else {}
        out_details = meta.get("output_token_details") if isinstance(meta.get("output_token_details"), dict) else {}
        c_read = int(in_details.get("cache_read") or 0)
        c_create = int(in_details.get("cache_creation") or 0)
        thinking = int(out_details.get("reasoning") or 0)
        if in_tok or out_tok:
            telemetry.record_llm(
                input_tokens=in_tok,
                output_tokens=out_tok,
                cost_usd=0.0,
                uncached_input_tokens=max(0, in_tok - c_read - c_create),
                cache_read_tokens=c_read,
                cache_creation_tokens=c_create,
                thinking_tokens=thinking,
            )
    except Exception:
        pass


class _FriendlyStructured:
    def __init__(self, inner, schema, backend_label: str, *, include_raw: bool = False):
        self._inner = inner
        self._schema = schema
        self._backend_label = backend_label
        self._include_raw = include_raw

    def invoke(self, messages):
        task_control.check_cancelled()
        try:
            result = self._inner.invoke(messages)
        except task_control.TaskCancelled:
            raise
        except Exception as exc:
            normalized = normalize_structured_exception(self._backend_label, exc)
            raise normalized from exc
        task_control.check_cancelled()
        if self._include_raw and isinstance(result, dict) and ("raw" in result or "parsed" in result):
            _record_api_message_usage(result.get("raw"))
            if result.get("parsing_error") is not None and result.get("parsed") is None:
                err = result["parsing_error"]
                raise normalize_structured_exception(self._backend_label, err) from err
            result = result.get("parsed")
        else:
            _record_api_message_usage(result)
        return ensure_structured_result(
            self._schema,
            result,
            backend_label=self._backend_label,
        )


class _FriendlyStructuredChat:
    """Wrap API-key chat models so structured-output failures are actionable."""

    def __init__(self, inner, backend_label: str):
        self._inner = inner
        self._backend_label = backend_label

    def with_structured_output(self, schema):
        return _FriendlyStructured(
            self._inner.with_structured_output(schema),
            schema,
            self._backend_label,
        )

    def invoke(self, messages):
        task_control.check_cancelled()
        result = self._inner.invoke(messages)
        task_control.check_cancelled()
        _record_api_message_usage(result)
        return result

    def __getattr__(self, name):
        return getattr(self._inner, name)


def _with_friendly_structured_errors(chat, backend_label: str):
    original = chat.with_structured_output

    def with_structured_output(schema, *args, **kwargs):
        if "include_raw" not in kwargs:
            try:
                inner = original(schema, *args, include_raw=True, **kwargs)
                return _FriendlyStructured(
                    inner,
                    schema,
                    backend_label,
                    include_raw=True,
                )
            except TypeError:
                pass
        return _FriendlyStructured(
            original(schema, *args, **kwargs),
            schema,
            backend_label,
        )

    object.__setattr__(chat, "with_structured_output", with_structured_output)
    return chat


def get_llm(
    tier: str,
    *,
    temperature: float = 0,
    max_tokens: int = 2000,
    timeout: int | None = None,
    structured_retries: int | None = None,
    prefer_cheapest: bool = False,
):
    """依分層與『當前後端』回傳設定好的 chat model（含重試）。

    prefer_cheapest=True 時（如面試前的 JD 雜訊清洗），強制優先選用該廠商最便宜輕量的模型與 low effort。
    """
    backend = settings.current_backend()
    if backend == "claude_cli":
        from app.llm_cli import CLAUDE_TIER_MODELS, ClaudeCLIChat

        choice = settings.cli_model("claude_cli")
        model = "haiku" if prefer_cheapest else (CLAUDE_TIER_MODELS[tier] if choice == "auto" else choice)
        return ClaudeCLIChat(
            model,
            max_tokens=max_tokens,
            timeout=timeout or 300,
            structured_retries=structured_retries or 3,
        )
    if backend == "codex_cli":
        from app.llm_cli import CodexCLIChat
        choice = settings.cli_model("codex_cli")
        effort = "low" if (prefer_cheapest or tier == "cheap") else settings.cli_effort("codex_cli")
        return CodexCLIChat(tier, max_tokens=max_tokens,
                            model=None if choice == "auto" else choice,
                            effort=None if effort == "auto" else effort,
                            timeout=timeout or 300,
                            structured_retries=structured_retries or 3)
    if backend == "agy_cli":
        from app.llm_cli import AgyCLIChat
        choice = settings.cli_model("agy_cli")
        effort = "low" if (prefer_cheapest or tier == "cheap") else settings.cli_effort("agy_cli")
        if prefer_cheapest:
            choices = settings.cli_model_choices("agy_cli")
            cheapest_agy = "gemini-4-neon" if "gemini-4-neon" in choices else (None if choice == "auto" else choice)
        else:
            cheapest_agy = None if choice == "auto" else choice
        return AgyCLIChat(
            tier,
            max_tokens=max_tokens,
            model=cheapest_agy,
            effort=None if effort == "auto" else effort,
            timeout=timeout or 300,
            structured_retries=structured_retries or 3,
        )
    if backend == "openai":
        # BYOK：OpenAI 相容端點（OpenAI / DeepSeek / Gemini / Ollama / vLLM…）。
        from langchain_openai import ChatOpenAI
        kwargs = dict(model=settings.byok_model() or "gpt-4o-mini",
                      temperature=temperature, max_tokens=max_tokens, max_retries=4)
        if timeout is not None:
            kwargs["timeout"] = timeout
        if settings.byok_base_url():
            kwargs["base_url"] = settings.byok_base_url()
        if settings.byok_api_key():
            kwargs["api_key"] = settings.byok_api_key()
        return _with_friendly_structured_errors(ChatOpenAI(**kwargs), "API key 後端")
    if backend == "ollama":
        # 本機模型：Ollama 預設；llama.cpp 可用自訂 OpenAI 相容端點。
        from langchain_openai import ChatOpenAI
        kwargs = dict(
            model=settings.local_model_model() or "qwen3:8b",
            temperature=temperature,
            max_tokens=max_tokens,
            max_retries=2,
            base_url=settings.local_model_base_url(),
            api_key=settings.local_model_api_key(),
        )
        if timeout is not None:
            kwargs["timeout"] = timeout
        return _with_friendly_structured_errors(ChatOpenAI(**kwargs), "本機模型")
    if backend == "anthropic":
        from langchain_anthropic import ChatAnthropic
        kwargs = dict(
            model=get_model(tier),
            temperature=temperature,
            max_tokens=max_tokens,
            max_retries=4,
        )
        if timeout is not None:
            kwargs["timeout"] = timeout
        return _with_friendly_structured_errors(ChatAnthropic(**kwargs), "Anthropic API")
    raise ValueError(f"unknown LLM_BACKEND: {backend!r}")


def research_structured(schema, messages, tier: str = "standard"):
    """若當前後端為 CLI 後端（claude_cli / codex_cli / agy_cli），透過 CLI 收集資料並回傳驗證後的模型；
    非 CLI 後端（anthropic / openai / ollama）無內建上網工具，回 None 由呼叫端降級（如 Tavily / 一般知識）。"""
    backend = settings.current_backend()
    if backend == "claude_cli":
        from app.llm_cli import CLAUDE_TIER_MODELS, run_claude_structured_research

        return run_claude_structured_research(schema, messages, CLAUDE_TIER_MODELS[tier])
    if backend == "codex_cli":
        from app.llm_cli import _RESEARCH_TIMEOUT, CodexCLIChat

        choice = settings.cli_model("codex_cli")
        effort = "low" if tier == "cheap" else settings.cli_effort("codex_cli")
        return CodexCLIChat(
            tier,
            model=None if choice == "auto" else choice,
            effort=None if effort == "auto" else effort,
            timeout=_RESEARCH_TIMEOUT,
            isolated=True,
        ).with_structured_output(schema).invoke(messages)
    if backend == "agy_cli":
        from app.llm_cli import _RESEARCH_TIMEOUT, AgyCLIChat

        choice = settings.cli_model("agy_cli")
        effort = "low" if tier == "cheap" else settings.cli_effort("agy_cli")
        return AgyCLIChat(
            tier,
            model=None if choice == "auto" else choice,
            effort=None if effort == "auto" else effort,
            timeout=_RESEARCH_TIMEOUT,
            isolated=True,
        ).with_structured_output(schema).invoke(messages)
    return None
