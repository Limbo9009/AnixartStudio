"""Minimal exception hierarchy compatible with the bot's Gemini retry handling."""
class APIError(RuntimeError):
    def __init__(self, message, code=None, response=None):
        super().__init__(message)
        self.code = code
        self.response = response


class ClientError(APIError):
    pass


class ServerError(APIError):
    pass
