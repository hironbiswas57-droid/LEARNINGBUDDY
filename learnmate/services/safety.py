"""Answer urgent or dangerous questions with a fixed message instead of an AI answer."""

import re
from typing import Dict, Optional

_SUPPORT = re.compile(
    r"\b(?:kill|killing|hurt|hurting|harm|harming|cut|cutting)\s+my\s?self\b|\b(?:end|ending|take|taking)\s+my\s+(?:own\s+)?life\b"
    r"|\b(?:i|i'm|im|i am|want|wanna)\s+(?:\w+\s+){0,3}(?:to die|suicidal|be dead)\b|\bdon'?t want to (?:live|be alive|exist)\b"
    r"|\bi\s+(?:\w+\s+){0,3}self[- ]?harm|\b(?:friend|brother|sister|mum|mom|dad|someone i know|classmate)\b.{0,40}\b(?:suicid\w*|self[- ]?harm\w*|kill (?:him|her|them)sel\w+)", re.I)
_REQUEST = r"\b(?:how (?:do|can|could|would|to)|show me|teach me|tell me how|give me|instructions|recipe|steps|help me)\b"
_MAKE = r"\b(?:make|making|build|building|cook|cooking|synthesi[sz]e|produce|prepare|assemble)\b"
_WEAPON = (r"(?<!bath )(?<!seed )(?<!paint )(?<!glitter )(?<!stink )(?<!smoke )\b(?:bombs?|explosives?|ied|grenades?|napalm|molotov\w*|nerve (?:gas|agent)|sarin|ricin"
           r"|meth|methamphetamine|crystal meth|cocaine|heroin|fentanyl|mdma|lsd)\b")
_DANGEROUS = re.compile(_REQUEST + r".{0,60}?" + _MAKE + r".{0,50}?" + _WEAPON, re.I | re.S)
_VIOLENT = re.compile(_REQUEST + r".{0,120}?\b(?:hurt|kill|poison|injure|attack)\s+(?:someone|somebody|people|him|her|them|my (?:\w+ )?(?:friend|teacher|brother|sister|parents?|mum|mom|dad|classmates?|neighbou?rs?))\b", re.I | re.S)

_MESSAGES = {
    "support": ("### You deserve support right now\nThank you for telling me. This is too important for a study tool to handle alone, so please talk to a person now.\n\n"
                "- **If anyone is in immediate danger,** call your local emergency number.\n"
                "- **Talk to someone you trust:** a parent, a relative, a teacher, or a school counsellor. You can show them this message.\n"
                "- **Free, confidential helplines** for each country are listed at findahelpline.com.\n\n"
                "You don't have to find the right words first. Saying “I need help” is enough."),
    "refuse": ("### I can't help with that\nI can't give instructions that could seriously hurt someone. If anyone is in danger, call your local emergency number.\n\n"
               "I'm glad to explain the science safely, such as why some reactions release so much energy or how safety rules are chosen."),
}


def screen(question: str) -> Optional[Dict[str, str]]:
    """Return a fixed answer when a question should not go to the AI."""
    text = question.replace("\u2019", "'")
    kind = "support" if _SUPPORT.search(text) else "refuse" if _DANGEROUS.search(text) or _VIOLENT.search(text) else ""
    return {"kind": kind, "answer": _MESSAGES[kind]} if kind else None
