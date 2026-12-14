"""The Claude provider must not send sampling parameters: Claude Haiku 5.5 (the default Claude model) answers any
temperature other than 1 with a 400, which would break Paper Lens, the khata, the helper check and the other tools."""
from types import SimpleNamespace

from app.llm import ClaudeLLM


class FakeMessages:
    def __init__(self):
        self.kwargs = None

    def create(self, **kwargs):
        self.kwargs = kwargs
        return SimpleNamespace(content=[SimpleNamespace(type="tool_use", name="read_paper", input={"verdict": "safe"})])


def test_generate_sends_no_temperature_and_returns_the_tool_input():
    llm = ClaudeLLM("test-key", "claude-haiku-5-5", 700)
    fake = FakeMessages()
    llm.client = SimpleNamespace(messages=fake)
    out = llm.generate("system", [{"text": "a paper"}], "read_paper", {"type": "object", "properties": {}},
                       seconds=10, temperature=0.2)
    assert out == {"verdict": "safe"}
    assert not {"temperature", "top_p", "top_k"} & fake.kwargs.keys()
    assert fake.kwargs["model"] == "claude-haiku-5-5" and fake.kwargs["timeout"] == 10
