from pathlib import Path


def test_readme_covers_the_runner_contract():
    text = Path("README.md").read_text(encoding="utf-8")
    for heading in ("Install", "Environment", "Run", "Eval", "Error analysis", "Decisions"):
        assert heading in text
    assert "LLM_BASE_URL" in text
    assert "LLM_MODEL" in text
    assert "LLM_API_KEY" in text
    assert "make run" in text
    assert "make eval" in text
    assert "eval/results.json" in text
