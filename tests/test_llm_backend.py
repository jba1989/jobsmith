import importlib
from pathlib import Path

import pytest

import app.llm as llm_mod
import app.settings as settings_mod
from app.llm_errors import LLMResponseFormatError
from tests.test_llm_cli import Toy


def _reload(monkeypatch, backend):
    monkeypatch.setenv("LLM_BACKEND", backend)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    importlib.reload(settings_mod)
    importlib.reload(llm_mod)
    return llm_mod


def test_anthropic_backend_selected(monkeypatch):
    m = _reload(monkeypatch, "anthropic")
    llm = m.get_llm("standard")
    assert llm.model == "claude-sonnet-4-6"


def test_unknown_backend_raises(monkeypatch):
    m = _reload(monkeypatch, "nonsense")
    import pytest
    with pytest.raises(ValueError):
        m.get_llm("standard")


def test_set_backend_switches_at_runtime(monkeypatch):
    _reload(monkeypatch, "claude_cli")
    assert settings_mod.current_backend() == "claude_cli"
    settings_mod.set_backend("codex_cli")
    assert settings_mod.current_backend() == "codex_cli"
    from app.llm_cli import CodexCLIChat
    assert isinstance(llm_mod.get_llm("standard"), CodexCLIChat)


def test_backend_snapshot_is_stable_while_global_selection_changes(monkeypatch):
    _reload(monkeypatch, "claude_cli")
    snapshot = settings_mod.capture_backend_snapshot()

    settings_mod.set_backend("codex_cli")

    with settings_mod.backend_context(snapshot):
        assert settings_mod.current_backend() == "claude_cli"
    assert settings_mod.current_backend() == "codex_cli"


def test_set_backend_rejects_unsupported(monkeypatch):
    import pytest
    _reload(monkeypatch, "claude_cli")
    with pytest.raises(ValueError):
        settings_mod.set_backend("qianfan")


def test_claude_cli_backend_selected(monkeypatch):
    m = _reload(monkeypatch, "claude_cli")
    from app.llm_cli import ClaudeCLIChat
    llm = m.get_llm("deep")
    assert isinstance(llm, ClaudeCLIChat)
    assert llm.model == "opus"


def test_codex_cli_backend_selected(monkeypatch):
    m = _reload(monkeypatch, "codex_cli")
    from app.llm_cli import CodexCLIChat
    llm = m.get_llm("standard")
    assert isinstance(llm, CodexCLIChat)


def test_agy_cli_backend_selected(monkeypatch):
    m = _reload(monkeypatch, "agy_cli")
    from app.llm_cli import AgyCLIChat
    llm = m.get_llm("cheap")
    assert isinstance(llm, AgyCLIChat)
    assert llm.model is None
    assert llm._effort() == "low"
    assert m.get_llm("deep")._effort() == "high"


def test_openai_backend_selected(monkeypatch):
    monkeypatch.setenv("LLM_BACKEND", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_MODEL", "deepseek-chat")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.deepseek.com/v1")
    importlib.reload(settings_mod)
    importlib.reload(llm_mod)
    from langchain_openai import ChatOpenAI
    llm = llm_mod.get_llm("standard")
    assert isinstance(llm, ChatOpenAI)
    assert getattr(llm, "model_name", getattr(llm, "model", None)) == "deepseek-chat"


def test_ollama_backend_uses_local_model_config(monkeypatch):
    monkeypatch.setenv("LLM_BACKEND", "ollama")
    monkeypatch.setenv("LOCAL_MODEL_PROVIDER", "ollama")
    monkeypatch.setenv("LOCAL_MODEL_BASE_URL", "http://127.0.0.1:11434/v1")
    monkeypatch.setenv("LOCAL_MODEL_MODEL", "qwen3:8b")
    monkeypatch.delenv("LOCAL_MODEL_API_KEY", raising=False)
    importlib.reload(settings_mod)
    importlib.reload(llm_mod)

    from langchain_openai import ChatOpenAI
    llm = llm_mod.get_llm("standard")

    assert isinstance(llm, ChatOpenAI)
    assert getattr(llm, "model_name", getattr(llm, "model", None)) == "qwen3:8b"
    assert str(getattr(llm, "openai_api_base", "")) == "http://127.0.0.1:11434/v1"


def test_claude_cli_model_selection(monkeypatch):
    m = _reload(monkeypatch, "claude_cli")
    settings_mod.set_cli_model("claude_cli", "auto")
    assert m.get_llm("deep").model == "opus"         # auto 使用 Jobsmith 分層預設
    settings_mod.set_cli_model("claude_cli", "sonnet")
    assert m.get_llm("deep").model == "sonnet"
    with pytest.raises(ValueError):
        settings_mod.set_cli_model("claude_cli", "unknown-model")


def test_codex_cli_model_and_effort_selection(monkeypatch):
    m = _reload(monkeypatch, "codex_cli")
    settings_mod.set_cli_model("codex_cli", "auto")
    settings_mod.set_cli_effort("codex_cli", "auto")
    llm = m.get_llm("standard")
    assert llm.model is None
    assert llm._extra() == [
        "-c",
        'model_reasoning_effort="low"',
    ]
    settings_mod.set_cli_model("codex_cli", "gpt-5-codex")
    settings_mod.set_cli_effort("codex_cli", "high")
    llm2 = m.get_llm("standard")
    assert llm2.model == "gpt-5-codex"
    assert llm2._extra() == [
        "-c",
        'model_reasoning_effort="high"',
        "-c",
        'model="gpt-5-codex"',
    ]
    with pytest.raises(ValueError):
        settings_mod.set_cli_model("codex_cli", "unknown-codex")
    with pytest.raises(ValueError):
        settings_mod.set_cli_effort("codex_cli", "xhigh")


def test_agy_cli_model_and_effort_selection(monkeypatch):
    m = _reload(monkeypatch, "agy_cli")
    settings_mod.set_cli_model("agy_cli", "auto")
    settings_mod.set_cli_effort("agy_cli", "auto")
    llm = m.get_llm("standard")
    assert llm.model is None
    assert llm._effort() is None
    assert m.get_llm("cheap")._effort() == "low"
    assert m.get_llm("deep")._effort() == "high"

    settings_mod.set_cli_model("agy_cli", "gemini-4-hydrogen")
    settings_mod.set_cli_effort("agy_cli", "xhigh")
    llm2 = m.get_llm("standard")
    assert llm2.model == "gemini-4-hydrogen"
    assert llm2._effort() == "xhigh"
    with pytest.raises(ValueError):
        settings_mod.set_cli_effort("agy_cli", "turbo")


def test_set_cli_model_rejects_non_cli(monkeypatch):
    import pytest
    _reload(monkeypatch, "claude_cli")
    with pytest.raises(ValueError):
        settings_mod.set_cli_model("anthropic", "x")


def test_set_byok_persists_to_env(monkeypatch):
    # 用 CWD 本地暫存檔（本機 AppData\Temp 受限，tmp_path fixture 在此會 PermissionError）
    env = Path("_byok_settings_test.env")
    env.unlink(missing_ok=True)
    monkeypatch.setenv("COPILOT_ENV_FILE", str(env))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    importlib.reload(settings_mod)
    try:
        settings_mod.set_byok("https://api.x.com/v1", "sk-secret", "gpt-4o-mini")
        txt = env.read_text(encoding="utf-8")
        assert "OPENAI_BASE_URL=https://api.x.com/v1" in txt
        assert "OPENAI_API_KEY=sk-secret" in txt
        assert "OPENAI_MODEL=gpt-4o-mini" in txt
        pub = settings_mod.byok_public()
        assert pub["has_key"] is True and "api_key" not in pub   # 不外洩金鑰
        # 空 api_key 不清掉既有金鑰
        settings_mod.set_byok("https://api.x.com/v1", "", "gpt-4o")
        assert settings_mod.byok_api_key() == "sk-secret"
        assert settings_mod.byok_model() == "gpt-4o"
    finally:
        env.unlink(missing_ok=True)


def test_set_local_model_persists_to_env(monkeypatch):
    env = Path("_local_model_settings_test.env")
    env.unlink(missing_ok=True)
    monkeypatch.setenv("COPILOT_ENV_FILE", str(env))
    monkeypatch.delenv("LOCAL_MODEL_PROVIDER", raising=False)
    monkeypatch.delenv("LOCAL_MODEL_BASE_URL", raising=False)
    monkeypatch.delenv("LOCAL_MODEL_API_KEY", raising=False)
    monkeypatch.delenv("LOCAL_MODEL_MODEL", raising=False)
    importlib.reload(settings_mod)
    try:
        settings_mod.set_local_model(
            provider="llama_cpp",
            base_url="http://127.0.0.1:8080/v1",
            api_key="",
            model="local-model",
        )

        txt = env.read_text(encoding="utf-8")
        assert "LOCAL_MODEL_PROVIDER=llama_cpp" in txt
        assert "LOCAL_MODEL_BASE_URL=http://127.0.0.1:8080/v1" in txt
        assert "LOCAL_MODEL_MODEL=local-model" in txt
        pub = settings_mod.local_model_public()
        assert pub["provider"] == "llama_cpp"
        assert pub["model"] == "local-model"
        assert pub["has_key"] is False
        assert "api_key" not in pub
    finally:
        env.unlink(missing_ok=True)


def test_set_byok_rejects_env_newline_in_values(monkeypatch):
    import pytest

    env = Path("_byok_settings_injection_test.env")
    env.unlink(missing_ok=True)
    monkeypatch.setenv("COPILOT_ENV_FILE", str(env))
    importlib.reload(settings_mod)
    try:
        with pytest.raises(ValueError):
            settings_mod.set_byok(
                "https://api.example/v1\nOPENAI_API_KEY=leaked",
                "sk-secret",
                "gpt-4o",
            )
        if env.exists():
            assert "OPENAI_API_KEY=leaked" not in env.read_text(encoding="utf-8")
    finally:
        env.unlink(missing_ok=True)


def test_research_structured_none_for_non_cli(monkeypatch):
    # 非 claude_cli 後端沒有內建上網工具 → research_structured 回 None（呼叫端自行降級）
    m = _reload(monkeypatch, "anthropic")
    assert m.research_structured(object, [("human", "x")]) is None


def test_research_structured_uses_claude_cli(monkeypatch):
    # claude_cli 後端 → 走 run_claude_structured_research（此處 mock 掉，不打真的 CLI）
    m = _reload(monkeypatch, "claude_cli")
    import app.llm_cli as cli
    calls = {}

    def fake(schema, messages, model):
        calls["model"] = model
        return "SENTINEL"
    monkeypatch.setattr(cli, "run_claude_structured_research", fake)
    out = m.research_structured(object, [("human", "x")], tier="standard")
    assert out == "SENTINEL"
    assert calls["model"] == "sonnet"


def test_research_structured_uses_agy_and_codex_with_low_effort_for_cheap(monkeypatch):
    import app.llm_cli as cli

    seen = {}

    class FakeStructured:
        def invoke(self, messages):
            return "CLI_RESEARCH_OK"

    class FakeAgy:
        def __init__(self, tier, **kwargs):
            seen["agy"] = (tier, kwargs)

        def with_structured_output(self, schema):
            return FakeStructured()

    class FakeCodex:
        def __init__(self, tier, **kwargs):
            seen["codex"] = (tier, kwargs)

        def with_structured_output(self, schema):
            return FakeStructured()

    monkeypatch.setattr(cli, "AgyCLIChat", FakeAgy)
    monkeypatch.setattr(cli, "CodexCLIChat", FakeCodex)

    m_agy = _reload(monkeypatch, "agy_cli")
    assert m_agy.research_structured(object, [("human", "x")], tier="cheap") == "CLI_RESEARCH_OK"
    assert seen["agy"][0] == "cheap"
    assert seen["agy"][1]["effort"] == "low"

    m_codex = _reload(monkeypatch, "codex_cli")
    assert m_codex.research_structured(object, [("human", "x")], tier="cheap") == "CLI_RESEARCH_OK"
    assert seen["codex"][0] == "cheap"
    assert seen["codex"][1]["effort"] == "low"


def test_api_structured_wrapper_reports_empty_response():
    class EmptyStructured:
        def invoke(self, messages):
            return None

    class FakeChat:
        def with_structured_output(self, schema):
            return EmptyStructured()

    wrapped = llm_mod._FriendlyStructuredChat(FakeChat(), "openai")
    with pytest.raises(LLMResponseFormatError) as ei:
        wrapped.with_structured_output(Toy).invoke([("human", "h")])
    assert "回覆空白" in str(ei.value)


def test_api_chat_wrapper_checks_cancellation_before_provider_call():
    from app import task_control

    class FailIfCalled:
        def invoke(self, messages):
            raise AssertionError("provider must not be called after cancellation")

    token = task_control.create_task("api-wrapper-cancel")
    token.cancel()
    wrapped = llm_mod._FriendlyStructuredChat(FailIfCalled(), "openai")
    try:
        with task_control.task_context(token), pytest.raises(task_control.TaskCancelled):
            wrapped.invoke([("human", "secret resume")])
    finally:
        task_control.finish_task(token.task_id)


def test_api_structured_wrapper_checks_cancellation_before_provider_call():
    from app import task_control

    class FailIfCalled:
        def invoke(self, messages):
            raise AssertionError("provider must not be called after cancellation")

    token = task_control.create_task("api-structured-cancel")
    token.cancel()
    wrapped = llm_mod._FriendlyStructured(FailIfCalled(), Toy, "openai")
    try:
        with task_control.task_context(token), pytest.raises(task_control.TaskCancelled):
            wrapped.invoke([("human", "secret resume")])
    finally:
        task_control.finish_task(token.task_id)
