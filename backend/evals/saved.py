"""An LLM for measuring: it remembers its answers, and stops before it uses too many tokens."""
import hashlib
import json
from pathlib import Path

from app.llm import Llm, LlmFailed, LlmUsage, Recorder

ANSWERS = Path(__file__).parent / ".answers"


class SavingLlm(Llm):
    """The same question is asked once, so only what has changed is paid for again."""

    def __init__(self, base_url: str, key: str, most_tokens: int):
        super().__init__(base_url, key)
        self._left = most_tokens
        self.tokens = self.calls = self.saved = 0
        ANSWERS.mkdir(exist_ok=True)

    async def ask_json(self, model: str, purpose: str, system: str, user: str, record: Recorder, images: tuple[bytes, ...] = (), max_tokens: int = 700) -> dict:
        file = ANSWERS / f"{hashlib.sha256(repr((model, system, user, images)).encode()).hexdigest()[:24]}.json"
        if file.exists():
            self.saved += 1
            return json.loads(file.read_text(encoding="utf-8"))
        if self._left <= 0:
            raise LlmFailed(f"{purpose}: the token limit of this measurement is reached")

        async def count(usage: LlmUsage) -> None:
            self.calls += 1
            self.tokens += usage.input_tokens + usage.output_tokens
            self._left -= usage.input_tokens + usage.output_tokens
            await record(usage)

        answer = await super().ask_json(model, purpose, system, user, count, images, max_tokens)
        file.write_text(json.dumps(answer, ensure_ascii=False), encoding="utf-8")
        return answer
