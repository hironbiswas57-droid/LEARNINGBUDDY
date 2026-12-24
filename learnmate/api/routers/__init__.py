"""One router for each part of the product."""

from . import accounts, career, communities, curiosity, documents, events, feedback, learning, library, live_sessions, moderation, service, study, tutor

ROUTERS = tuple(module.router for module in (accounts, learning, tutor, library, documents, study, communities, live_sessions, curiosity, career, moderation, feedback, events, service))
