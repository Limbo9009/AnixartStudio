"""Small google-genai-compatible surface implemented with requests.

This avoids pydantic/native extensions which cannot be built by Chaquopy.
Only the Client.models.generate_content call used by Anixart Studio is exposed.
"""
import requests



def _json_value(value):
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, dict):
        return {key: _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    if hasattr(value, "__dict__"):
        return {key: _json_value(item) for key, item in value.__dict__.items() if not key.startswith("_")}
    return str(value)



class APIError(RuntimeError):
    def __init__(self, message, code=None, response=None):
        super().__init__(message)
        self.code = code
        self.response = response

class ClientError(APIError):
    pass

class ServerError(APIError):
    pass

class GenerateContentConfig:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)

class SafetySetting:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)

class _Types:
    GenerateContentConfig = GenerateContentConfig
    SafetySetting = SafetySetting

class _Errors:
    APIError = APIError
    ClientError = ClientError
    ServerError = ServerError

types = _Types()
errors = _Errors()

class _Response:
    def __init__(self, payload):
        self._payload = payload
        self.text = self._extract_text(payload)

    @staticmethod
    def _extract_text(payload):
        candidates = payload.get("candidates") or []
        if not candidates:
            feedback = payload.get("promptFeedback") or {}
            reason = feedback.get("blockReason") or "No candidates returned"
            raise RuntimeError("Gemini returned no content: " + str(reason))
        parts = ((candidates[0].get("content") or {}).get("parts") or [])
        text = "".join(str(part.get("text", "")) for part in parts if isinstance(part, dict))
        if not text.strip():
            raise RuntimeError("Gemini response contained no text")
        return text


class _Models:
    def __init__(self, api_key):
        self.api_key = api_key

    def generate_content(self, *, model, contents, config=None, **kwargs):
        if not self.api_key:
            raise RuntimeError("Gemini API key is not configured")
        body = {"contents": []}
        if isinstance(contents, str):
            body["contents"] = [{"role": "user", "parts": [{"text": contents}]}]
        elif isinstance(contents, list):
            body["contents"] = contents
        else:
            body["contents"] = [{"role": "user", "parts": [{"text": str(contents)}]}]
        if config is not None:
            cfg = config if isinstance(config, dict) else getattr(config, "__dict__", {})
            mapping = {
                "temperature": "temperature",
                "top_p": "topP",
                "top_k": "topK",
                "max_output_tokens": "maxOutputTokens",
                "response_mime_type": "responseMimeType",
            }
            generation = {}
            for source, target in mapping.items():
                value = cfg.get(source) if isinstance(cfg, dict) else None
                if value is not None:
                    generation[target] = _json_value(value)
            if generation:
                body["generationConfig"] = generation
            for source, target in (("system_instruction", "systemInstruction"), ("safety_settings", "safetySettings")):
                value = cfg.get(source) if isinstance(cfg, dict) else None
                if value is not None:
                    body[target] = _json_value(value)
        url = "https://generativelanguage.googleapis.com/v1beta/models/{0}:generateContent".format(model)
        try:
            response = requests.post(
                url,
                params={"key": self.api_key},
                json=body,
                timeout=20,
            )
        except requests.RequestException as exc:
            # Не передаём наружу URL с API-ключом из текста requests exception.
            raise RuntimeError("Gemini: сетевая ошибка " + type(exc).__name__) from None
        if response.status_code >= 400:
            detail = response.text[:500]
            raise (errors.ClientError if response.status_code < 500 else errors.ServerError)("Gemini HTTP {0}: {1}".format(response.status_code, detail), code=response.status_code, response=response)
        return _Response(response.json())


class Client:
    def __init__(self, *, api_key=None, **kwargs):
        self.models = _Models(api_key or "")
