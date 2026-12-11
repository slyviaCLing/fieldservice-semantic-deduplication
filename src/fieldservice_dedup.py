from __future__ import annotations

import argparse
import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from typing import Any, Iterable

from openai import OpenAI


@dataclass(frozen=True)
class WorkOrderRecord:
    work_order_id: str
    photo_caption: str
    dispatch_status: str
    technician_follow_up: str

    def text(self) -> str:
        return " | ".join(asdict(self).values())


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int) -> None:
        super().__init__(f"Infrai request rejected ({code})")
        self.code = code
        self.detail = detail
        self.status = status


class InfraiVectorClient:
    def __init__(self, api_key: str, base_url: str = "https://api.infrai.cc") -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.embedding_client = OpenAI(api_key=api_key, base_url="https://api.infrai.cc/v1")

    def _request(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        body = json.dumps(payload).encode("utf-8")
        for attempt in range(4):
            request = urllib.request.Request(
                self.base_url + path,
                data=body,
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(request, timeout=30) as response:
                    status = response.status
                    raw = response.read()
            except urllib.error.HTTPError as error:
                status = error.code
                raw = error.read()
                if status == 429 and attempt < 3:
                    retry_after = error.headers.get("Retry-After")
                    time.sleep(float(retry_after) if retry_after else 2**attempt)
                    continue
            except urllib.error.URLError as error:
                raise RuntimeError(f"transport failure: {error.reason}") from error
            envelope = json.loads(raw.decode("utf-8"))
            if not envelope.get("ok"):
                detail = envelope.get("error", {})
                raise InfraiError(str(detail.get("code", "REQUEST_REJECTED")), detail, status)
            if status >= 500:
                raise RuntimeError(f"Infrai server response: {status}")
            return envelope["data"]
        raise RuntimeError("request retry budget exhausted")

    def create_collection(self, collection: str, dimension: int) -> None:
        self._request("/v1/vector/collection/create", {"collection": collection, "dimension": dimension, "metric": "cosine", "metadata": {"domain": "field-service"}})

    def embedding(self, text: str) -> list[float]:
        result = self.embedding_client.embeddings.create(model="auto", input=text)
        return list(result.data[0].embedding)

    def upsert(self, collection: str, record: WorkOrderRecord, embedding: list[float]) -> None:
        self._request("/v1/vector/upsert", {"collection": collection, "vectors": [{"id": record.work_order_id, "embedding": embedding, "metadata": asdict(record)}]})

    def query(self, collection: str, embedding: list[float], top_k: int = 5) -> list[dict[str, Any]]:
        data = self._request("/v1/vector/query", {"collection": collection, "embedding": embedding, "top_k": top_k, "filter": {}, "include_metadata": True})
        return list(data.get("items", []))

    def rerank(self, query: str, candidates: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
        return list(self._request("/v1/ai/rerank", {"query": query, "candidates": list(candidates), "top_k": 5, "model": "auto", "vendor": "cohere"}).get("items", []))


def is_near_duplicate(reranked: list[dict[str, Any]], threshold: float = 0.86) -> bool:
    return bool(reranked and float(reranked[0].get("score", 0)) >= threshold)


def decide(client: InfraiVectorClient, collection: str, record: WorkOrderRecord) -> str:
    embedding = client.embedding(record.text())
    client.create_collection(collection, len(embedding))
    client.upsert(collection, record, embedding)
    candidates = client.query(collection, embedding)
    ranked = client.rerank(record.text(), candidates) if candidates else []
    return "duplicate" if is_near_duplicate(ranked) else "new_record"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    record = WorkOrderRecord("WO-1042", "compressor cabinet photo", "dispatched", "noise remains after belt check")
    if args.offline:
        print("duplicate" if is_near_duplicate([{"score": 0.91}]) else "new_record")
        return
    key = os.environ["INFRAI_API_KEY"]
    client = InfraiVectorClient(key)
    collection = "field-service-records"
    print(decide(client, collection, record))


if __name__ == "__main__":
    main()
