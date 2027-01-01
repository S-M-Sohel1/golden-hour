"""Downloads the bank documents once and saves their text in app/data/documents.json.

The library is the same on both servers, so this runs while building, never in a run.
Usage: python -m tools.prepare_documents
"""
import asyncio
import json
from pathlib import Path

import httpx

from app.config import get_settings
from app.llm import Llm, LlmUsage
from app.pdf import read_pdf

OUTPUT = Path(__file__).parents[1] / "app" / "data" / "documents.json"
KEPT = ("id", "issuer", "title", "issued", "effective", "replaces")


async def main() -> None:
    settings = get_settings()
    llm = Llm(settings.llm_base_url, settings.llm_api_key)
    headers = {"Authorization": f"Bearer {settings.city_key}"}
    async with httpx.AsyncClient(base_url=settings.city_url, headers=headers, timeout=20) as city:
        documents, path = [], "/v1/documents?limit=50"
        while path:
            page = (await city.get(path)).raise_for_status().json()
            documents += page["documents"]
            path = page["next"]
        prepared = []
        for document in documents:
            body = document["body"] or await read_attachment(city, llm, settings.llm_model_strong, document)
            prepared.append({**{key: document[key] for key in KEPT}, "body": body})
    await llm.aclose()
    OUTPUT.write_text(json.dumps(prepared, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(prepared)} documents saved")


async def read_attachment(city: httpx.AsyncClient, llm: Llm, model: str, document: dict) -> str:
    await asyncio.sleep(0.15)  # The city allows 10 document requests a second.
    content = read_pdf((await city.get(document["attachment"]["url"])).raise_for_status().content)
    if content.text:
        return content.text
    print(f"{document['id']} is a scan, reading it with {model}")
    answer = await llm.ask_json(
        model, "read-document", 'Copy the full text of this scanned document as {"text": "..."}.',
        document["title"], print_usage, images=content.images, max_tokens=2000,
    )
    return answer["text"]


async def print_usage(usage: LlmUsage) -> None:
    print(f"  {usage.input_tokens}+{usage.output_tokens} tokens, ${usage.cost_usd:.5f}")


if __name__ == "__main__":
    asyncio.run(main())
