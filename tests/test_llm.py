from inbox_triage.llm import llm_settings, complete


def test_defaults_when_env_is_unset(monkeypatch):
    for key in ("LLM_BASE_URL", "LLM_MODEL", "LLM_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    settings = llm_settings()
    assert settings.base_url == "http://localhost:11434/v1"
    assert settings.model == "llama3.2:3b"
    assert settings.api_key == "ollama"


def test_complete_requests_json_from_the_configured_model():
    captured = {}

    class Completions:
        def create(self, **kwargs):
            captured.update(kwargs)
            message = type("M", (), {"content": '{"category":"bug"}'})()
            choice = type("C", (), {"message": message})()
            return type("R", (), {"choices": [choice]})()

    client = type("Client", (), {"chat": type("Chat", (), {"completions": Completions()})()})()
    text = complete([{"role": "user", "content": "hi"}], client=client)
    assert text == '{"category":"bug"}'
    assert captured["model"] == llm_settings().model
    assert captured["temperature"] == 0
    assert captured["response_format"] == {"type": "json_object"}


def test_server_without_json_mode_gets_a_plain_request():
    import httpx
    from openai import BadRequestError

    seen = []

    class Completions:
        def create(self, **kwargs):
            seen.append(kwargs)
            if "response_format" in kwargs:
                response = httpx.Response(400, request=httpx.Request("POST", "http://llm.test/v1/chat/completions"))
                raise BadRequestError("response_format not supported", response=response, body=None)
            message = type("M", (), {"content": '{"category":"bug"}'})()
            return type("R", (), {"choices": [type("C", (), {"message": message})()]})()

    client = type("Client", (), {"chat": type("Chat", (), {"completions": Completions()})()})()
    assert complete([{"role": "user", "content": "hi"}], client=client) == '{"category":"bug"}'
    assert len(seen) == 2 and "response_format" not in seen[1]
