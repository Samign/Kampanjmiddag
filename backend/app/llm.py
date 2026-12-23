"""Small client for Ollama. Answers are forced into a JSON schema and always checked by the caller."""

import json
import logging

import httpx
from json_repair import repair_json

from .config import settings

log = logging.getLogger(__name__)


class LLM:
    def __init__(self, http: httpx.AsyncClient | None = None):
        cfg = settings()
        self.model = cfg.ollama_model
        self.url = cfg.ollama_url.rstrip("/")
        self._http = http or httpx.AsyncClient(timeout=cfg.llm_timeout_s)
        self._up: bool | None = None

    async def close(self):
        await self._http.aclose()

    async def available(self) -> bool:
        """Checked once per run. False means: carry on with the built-in rules."""
        if self._up is None:
            self._up = False
            if self.url:
                try:
                    tags = (await self._http.get(f"{self.url}/api/tags", timeout=5)).raise_for_status().json()
                    self._up = any(m.get("name") == self.model for m in tags.get("models", []))
                    if not self._up:
                        log.warning("Ollama is running but lacks %s. Run: ollama pull %s", self.model, self.model)
                except (httpx.HTTPError, ValueError) as e:
                    log.warning("LLM not reachable (%s), using the built-in rules", type(e).__name__)
        return self._up

    async def json(self, prompt: str, schema: dict, max_tokens: int = 1500):
        response = await self._http.post(f"{self.url}/api/generate", json={
            "model": self.model, "prompt": prompt, "stream": False, "format": schema,
            "options": {"temperature": 0, "num_predict": max_tokens, "num_ctx": settings().ollama_num_ctx},
        })
        response.raise_for_status()
        text = response.json()["response"]
        try:
            return json.loads(text)
        except json.JSONDecodeError:                    # cut off at max_tokens
            return json.loads(repair_json(text))
