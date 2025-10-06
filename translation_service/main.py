#!/usr/bin/env python
# coding: utf-8
"""
Translation-Service
===================

POST /translate
---------------
Request JSON:
    {
        "text": "<any markdown / plain text>",
        "source_lang": "de",
        "target_lang": "en"
    }

Response JSON:
    {
        "text": "<translated text>"
    }

The implementation:
    • splits the input on line-breaks (keeping them)
    • translates non-blank snippets concurrently with OpenAI Chat-Completions
    • rejoins everything so the visual structure is identical
"""

from __future__ import annotations

import asyncio
import json
import os
import re
from typing import Dict, List, Union

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, create_model
from openai import AsyncOpenAI
from openai._exceptions import LengthFinishReasonError, RateLimitError

# ─────────────────────────── FastAPI app ────────────────────────────
app = FastAPI(title="Translation-Service", version="0.1.0")

# ---------- OpenAI client (global, async-safe) ----------
client = AsyncOpenAI(
    api_key=os.getenv("OPENAI_API_KEY", "PLACEHOLDER"),
    base_url=os.getenv("OPENAI_BASE_URL", None),
)

TRANSLATION_MODEL = os.getenv("TRANSLATION_MODEL", "gpt-4.1-nano")

# ───────────────────── Helper functions ─────────────────────────────
def hex_to_c_escapes(s: str) -> str:
    """Convert literal \\xNN sequences into printable C-style escapes & clean nulls."""
    s = s.replace("\u00A0", " ")
    s = s.replace(r"\\x00a0", r"\n").replace(r"\x00a0", r"\n")
    mapping = {
        r"\x07": r"\a",
        r"\x08": r"\b",
        r"\x09": r"\t",
        r"\x0a": r"\n",
        r"\x0b": r"\v",
        r"\x0c": r"\f",
        r"\x0d": r"\r",
    }
    for k, v in mapping.items():
        s = s.replace(k, v)
    s = re.sub(r"\x00", "", s)  # strip real null bytes, if any
    return s


async def translate_text(
    text: str,
    source_lang: str,
    target_langs: Union[str, List[str]],
) -> Dict[str, str]:
    """
    Translate *text* from *source_lang* into every language in *target_langs*.
    Returns mapping {lang: translation}.
    """
    if isinstance(target_langs, str):
        target_langs = [target_langs]

    if not text.strip():  # preserve pure whitespace / blank lines
        return {lang: "" for lang in target_langs}

    target_langs_wo_src = [lang for lang in target_langs if lang != source_lang]

    # Dynamically build a strict pydantic model the Chat API will populate
    TranslationResult = create_model(
        "TranslationResult",
        **{lang: (str, ...) for lang in target_langs_wo_src},
    )

    system_prompt = (
        "You are a translation engine, not an assistant. "
        "Translate Markdown with embedded LaTeX marked by $...$. "
        "Keep ALL line-breaks, whitespace and formatting. "
        f"Input language: {source_lang}. Output languages: {', '.join(target_langs_wo_src)}. "
        "Return only the JSON translation."
    )

    user_prompt = json.dumps({source_lang: text})

    max_retries = 3
    placeholder = "TRANSLATION MISSING"

    for attempt in range(max_retries):
        try:
            res = await client.beta.chat.completions.parse(
                model=TRANSLATION_MODEL,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                max_completion_tokens=2500,
                temperature=0.2,
                frequency_penalty=0.01,
                response_format=TranslationResult,
            )
            break
        except LengthFinishReasonError:
            if attempt == max_retries - 1:
                return {lang: placeholder for lang in target_langs}
            await asyncio.sleep(5)
        except RateLimitError:
            await asyncio.sleep(60)
    else:  # should never reach here
        return {lang: placeholder for lang in target_langs}

    out: Dict[str, str] = res.choices[0].message.parsed.dict()
    # post-process escapes
    out = {k: hex_to_c_escapes(v) for k, v in out.items()}
    if source_lang in target_langs:
        out[source_lang] = hex_to_c_escapes(text)
    return out


async def translate_by_linebreaks(
    text: str, source_lang: str, target_lang: str
) -> str:
    """
    Preserve original layout: split on *every* line-break, translate
    non-blank snippets concurrently, then reassemble.
    """
    # Split and keep delimiters
    parts = re.split(r"(\r?\n)", text)

    async def _translate_part(part: str) -> str:
        if part in ("\n", "\r\n", ""):
            return part
        translated = await translate_text(part, source_lang, target_lang)
        return translated[target_lang]

    translated_parts = await asyncio.gather(*[_translate_part(p) for p in parts])
    return "".join(translated_parts)


# ────────────────────── Request / Response models ───────────────────
class TranslateRequest(BaseModel):
    text: str
    source_lang: str = "auto"
    target_lang: str = "en"


class TranslateResponse(BaseModel):
    text: str


# ───────────────────────────── Endpoints ────────────────────────────
@app.post("/translate", response_model=TranslateResponse)
async def translate(req: TranslateRequest):
    try:
        out = await translate_by_linebreaks(req.text, req.source_lang, req.target_lang)
    except Exception as exc:
        raise HTTPException(502, f"Translation failed: {exc}") from exc
    return TranslateResponse(text=out)


@app.get("/healthz")
async def health():
    return {"status": "ok"}


# ──────────────────────────── Local run ─────────────────────────────
if __name__ == "__main__":
    import uvicorn

    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("main:app", host=host, port=port, reload=False)

