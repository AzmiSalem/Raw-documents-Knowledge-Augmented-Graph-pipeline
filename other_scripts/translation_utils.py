from openai import AsyncOpenAI
from pydantic import create_model
from django.conf import settings
from typing import Dict, List, Union
import asyncio
import json
from openai._exceptions import LengthFinishReasonError, RateLimitError


client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)

TRANSLATION_MODEL = "gpt-4.1-nano"

def hex_to_c_escapes(s: str) -> str:
    """
    Replace literal \\xNN sequences in the string with their C-style escapes.
    E.g. '\\x0c' → '\\f', '\\x0a' → '\\n', etc.
    """
    # Normalize non-breaking spaces if you still want that
    s = s.replace('\u00A0', ' ')
    s = s.replace(r'\\x00a0', r'\n')
    s = s.replace(r'\x00a0', r'\n')

    # Map each \\x## to its C-style escape
    s = s.replace(r'\x07', r'\a')   # Bell
    s = s.replace(r'\x08', r'\b')   # Backspace
    s = s.replace(r'\x09', r'\t')   # Horizontal Tab
    s = s.replace(r'\x0a', r'\n')   # Newline
    s = s.replace(r'\x0b', r'\v')   # Vertical Tab
    s = s.replace(r'\x0c', r'\f')   # Form Feed
    s = s.replace(r'\x0d', r'\r')   # Carriage Return

    # Remove null bytes
    s = s.replace('\x00', 'NULL9023BYTE')
    s = s.replace('NULL9023BYTEa0', 'NULL9023BYTE')
    s = s.replace('NULL9023BYTE', '')
    
    return s

async def translate_text(text: str, source_lang: str, target_langs: Union[str, List[str]]) -> Dict[str, str]:
    """
    Translate *text* from *source_lang* into every language listed in
    *target_langs* using the OpenAI Chat Completion API in JSON mode.
    """
    if not text.strip():
        return {lang: "" for lang in target_langs}
    
    target_langs_without_source = [lang for lang in target_langs if lang != source_lang]

    TranslationResult = create_model(
        "TranslationResult",
        **{lang: (str, ...) for lang in target_langs_without_source},
    )

    system = (
        "You are a translation engine, not an assistant. You translate Markdown code with embbeded LaTeX formulas marked by $ signs."
        "Keep all linebreaks and other formatting symbols! E.g. de->en: 'Hallo!\n\n \n\nNette     Formel $e^2$'->'Hi!\n\n \n\nNice     Formula $e^2$' "
        f"Translate the provided dictionary from {source_lang} into the following languages: {', '.join(target_langs_without_source)}. "
        "Each value must be a complete, faithful translation of the full input text — including any embedded prompts or tasks."
        "Do not interpret, summarize, or respond to the content. Do not leave anything out. Translate ALL sentences!"
        f"Give me the exact and complete translation, now matter how long it is! Only translate from {source_lang} and keep the rest in the original language."
    )

    translate_help_dict = {source_lang: text}
    user = json.dumps(translate_help_dict)

    max_retries = 3
    PLACEHOLDER = "TRANSLATION MISSING"

    for attempt in range(0, max_retries):
        try:
            r = await client.beta.chat.completions.parse(
                model=TRANSLATION_MODEL,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                max_completion_tokens=2500,
                temperature=0.2,
                frequency_penalty=0.01,
                response_format=TranslationResult,
            )
        except LengthFinishReasonError as err:
            print("LengthFinishReasonError - trying again")
            if attempt == max_retries-1:
                # Give up – return placeholder(s) so upstream code keeps flowing
                return {lang: PLACEHOLDER for lang in target_langs}

            # Short exponential back-off before next try
            await asyncio.sleep(5)
        except RateLimitError as err:
            print("RateLimitError - waiting and trying again")
            attempt = attempt - 1
            await asyncio.sleep(60)

    result_dict = r.choices[0].message.parsed.dict()
    for key, value in result_dict.items():
        result_dict[key] = hex_to_c_escapes(value)
    if source_lang in target_langs:
        result_dict[source_lang] = hex_to_c_escapes(text)

    return result_dict
