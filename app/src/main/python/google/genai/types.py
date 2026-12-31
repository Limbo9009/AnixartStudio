"""Minimal google.genai.types compatibility for the Anixart Studio bot.

The bot uses GenerateContentConfig keyword fields; this class intentionally
stores them without importing pydantic or native extensions.
"""
class GenerateContentConfig:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


class SafetySetting:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)
