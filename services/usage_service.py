"""Limits on AI provider calls. Built-in answers and safety messages are never limited."""

import time

from database import attempts_db
from database.db import DatabaseError
from services import ai_service
from utils.config import is_cloud, positive_int

MINUTE, DAY = 60, 24 * 60 * 60


def _reserve(user_id: int) -> None:
    limits = (
        (f"ai:minute:{user_id}", positive_int("AI_LIMIT_PER_MINUTE", 5), MINUTE, "Please wait a minute."),
        (f"ai:day:{user_id}", positive_int("AI_LIMIT_PER_DAY", 30), DAY, "Your daily AI limit is used up."),
        ("ai:global", positive_int("AI_LIMIT_GLOBAL_PER_DAY", 200), DAY, "The demo's daily AI limit is used up."),
    )
    reserved = []
    for key, limit, window, message in limits:
        attempt_id = attempts_db.reserve(key, limit, window, time.time())
        if attempt_id is None:
            for earlier in reserved:
                attempts_db.release(earlier)
            raise ai_service.ProviderError(message)
        reserved.append(attempt_id)


class LimitedProvider(ai_service.AIProvider):
    """Wraps a provider, counting each call. A refusal falls back to built-in content."""

    def __init__(self, inner: ai_service.AIProvider, user_id: int):
        self.inner = inner
        self.user_id = user_id

    name = property(lambda self: self.inner.name)
    is_remote = property(lambda self: self.inner.is_remote)
    privacy_note = property(lambda self: self.inner.privacy_note)
    label = property(lambda self: self.inner.label)

    def configuration_problem(self):
        problem = self.inner.configuration_problem()
        if problem and is_cloud():
            return "The online AI provider is unavailable."  # no settings details for visitors
        return problem

    def generate(self, question: str, history: list[dict]) -> str:
        if self.configuration_problem():
            raise ai_service.ProviderError(self.configuration_problem())
        try:
            _reserve(self.user_id)
        except DatabaseError as error:
            raise ai_service.ProviderError("The usage limit could not be checked.") from error
        try:
            return self.inner.generate(question, history)
        except ai_service.ProviderError as error:
            if is_cloud():
                raise ai_service.ProviderError("The service is unavailable right now.") from error
            raise


def limited_setup(user_id: int) -> ai_service.ProviderSetup:
    """The configured provider with limits applied."""
    setup = ai_service.load_provider_setup()
    problem = setup.problem
    if problem and is_cloud():
        problem = "The AI provider is unavailable. Built-in content is being used."
    provider = LimitedProvider(setup.provider, user_id) if setup.provider else None
    return ai_service.ProviderSetup(provider, problem)
