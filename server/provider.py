"""Optional OpenAI-compatible transport shared by search and routing."""

import json
import math
import os

import httpx


class ProviderError(Exception):
    pass


class Provider:
    def __init__(self):
        self.key = os.getenv("OPENAI_API_KEY")
        self.base = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        self.chat_model = os.getenv("CAMPUS_CHAT_MODEL") if self.key else None
        self.embedding_model = os.getenv("CAMPUS_EMBEDDING_MODEL") if self.key else None

    def post(self, endpoint, body):
        try:
            response = httpx.post(
                f"{self.base}/{endpoint}",
                headers={"Authorization": f"Bearer {self.key}"},
                json=body,
                timeout=5,
            )
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderError("model transport unavailable") from exc

    def embed(self, values):
        response = self.post("embeddings", {"model": self.embedding_model, "input": values})
        try:
            data = sorted(response["data"], key=lambda entry: entry["index"])
            if [entry["index"] for entry in data] != list(range(len(values))):
                raise ValueError("invalid embedding indices")
            vectors = []
            for entry in data:
                vector = [float(value) for value in entry["embedding"]]
                norm = math.hypot(*vector)
                if not norm or not math.isfinite(norm):
                    raise ValueError("invalid vector norm")
                vectors.append([value / norm for value in vector])
            if len({len(vector) for vector in vectors}) != 1:
                raise ValueError("inconsistent dimensions")
            return vectors
        except (TypeError, KeyError, ValueError, OverflowError) as exc:
            raise ProviderError("invalid embeddings") from exc

    def select_tool(self, message, schemas):
        response = self.post("chat/completions", {
            "model": self.chat_model,
            "messages": [
                {"role": "system", "content": "Select at most one read-only campus tool. "
                 "Never invent dates or identifiers. For policies, preserve the question."},
                {"role": "user", "content": message},
            ],
            "tools": schemas,
            "tool_choice": "auto",
            "parallel_tool_calls": False,
        })
        try:
            calls = response["choices"][0]["message"].get("tool_calls") or []
            if len(calls) != 1:
                return None
            function = calls[0]["function"]
            args = json.loads(function["arguments"])
            if not isinstance(args, dict):
                raise ValueError("expected argument object")
            return function["name"], args
        except (AttributeError, IndexError, KeyError, TypeError, ValueError) as exc:
            raise ProviderError("invalid model tool response") from exc
