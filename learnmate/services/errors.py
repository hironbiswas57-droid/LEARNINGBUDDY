"""Errors that are safe to show to the person using the app."""


class ServiceError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


class AIUnavailable(ServiceError):
    def __init__(self) -> None:
        super().__init__("ai_unavailable", "The study assistant is unavailable right now. Your question was not saved, so you can safely try again.", 503)
