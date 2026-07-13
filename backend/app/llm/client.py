from google import genai
from google.genai import types

from app.config import settings

REQUEST_TIMEOUT_MS = 20_000  # gemini-flash-latest has higher/more variable latency than gemini-2.5-flash did

client = genai.Client(
    api_key=settings.gemini_api_key,
    http_options=types.HttpOptions(timeout=REQUEST_TIMEOUT_MS),
)
