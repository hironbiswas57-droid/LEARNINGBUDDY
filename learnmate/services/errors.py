"""Errors that are safe to show to the person using the app."""


class ServiceError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


class AIUnavailable(ServiceError):
    def __init__(self, busy: bool = False) -> None:
        reason = "The study assistant is busy or has reached today's free limit." if busy else "The study assistant is unavailable right now."
        super().__init__("ai_unavailable", reason + " Your question was not saved, so you can safely try again later.", 503)
