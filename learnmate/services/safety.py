"""Answer urgent or dangerous questions with a fixed message instead of an AI answer."""

import re
from typing import Dict, Optional

# How people say they may hurt themselves. Missing someone is worse than showing help to someone who is fine.
_SELF = r"my\s?self"
_FILLER = r"(?:(?:really|just|so|only|kinda|kind of|sometimes|often|always|honestly|do|still|literally|actually|sort of)\s+)*"
_MEDICINE = r"(?:pills?|tablets?|paracetamol|tylenol|acetaminophen|panadol|ibuprofen|aspirin|medicines?|medication|antidepressants?|xanax|insulin|sleeping \w+|painkillers?|drugs?|bleach)"
_DEADLY = r"(?:overdose|od\b|kill|die\b|death|fatal|lethal)"
_SUPPORT = re.compile("|".join((
    r"\b(?:kill|hurt|harm|hang|shoot|drown|starv|strangl|poison|cut)\w*\s+" + _SELF + r"\b(?!.{0,15}\b(?:shaving|cooking|chopping|gardening|playing|running|by accident|accidentally|on (?:a |some |the |broken )*(?:paper|glass|nail|can|tin|fence|thorn))\b)",
    r"\b(?:end|ending|take|taking)\s+my\s+(?:own\s+)?life\b",
    r"\b(?:i|i'm|im|i am|i'd)\s+" + _FILLER + r"(?:want|wanna|wish|going|gonna|ready|need|deserve|plan|planning|hoping|hope|trying|tempted|rather|would rather)\s+(?:(?:to|i|could|would|just|be|was|were)\s+){0,3}(?:die|dead)\b",
    r"(?:^|[.!?]\s*)" + _FILLER + r"(?:want to|wanna|wish i (?:was|were)|going to|gonna)\s+(?:die|dead|be dead)\b",
    r"\bwish i (?:had never been|was never|wasn'?t|weren'?t|had not been) (?:born|alive)\b",
    r"\b(?:i|i'm|im|i am|been|feel|feeling)\s+(?:\w+\s+){0,3}suicidal\b",
    r"\bfeel(?:s|ing)? like (?:dying|(?:i want|i'm going) to die|killing|ending (?:it|my))\b",
    r"\b(?:i|i'm|im|i'll|me|my)\b.{0,40}\bend(?:ing)? it all\b|^end it all\b",
    r"\b(?:gonna|wanna|going to|want to|might|should|i'll)\s+kms\b|^\W*kms\W*$",
    r"\bdon'?t (?:want to|wanna) (?:live|be alive|exist|wake up|be here any\s?more)\b",
    r"\b(?:no reason|nothing left|nothing) to live\b|\bnothing to live for\b|\blife (?:is ?n'?t|is not|not) worth living\b|\bbetter off (?:dead|without me)\b|\btired of (?:living|being alive)\b",
    r"\b(?:i|i'm|im|i've|i have)\s+(?:\w+\s+){0,3}(?:thinking|thoughts?|considering|considered|contemplat\w+|attempted|tried|planning|want)\s+(?:(?:about|of|to|commit|committing|a|doing)\s+){0,3}suicide\b",
    r"\b(?:how (?:do i|can i|could i|would i|to|do you|can you)|(?:easiest|quickest|fastest|best|painless|easy|quick)\s+ways?)\b.{0,40}\b(?:commit(?:ting)? suicide|die (?:painlessly|without pain|quickly)|kill (?:me|yourself))\b",
    r"\b(?:how (?:many|much)|what (?:dose|amount)|lethal dose|fatal dose)\b.{0,60}\b" + _MEDICINE + r"\b.{0,60}\b" + _DEADLY,
    r"\bi\b.{0,30}\boverdos(?:e|ed|ing)\b|\bhow to overdose\b",
    r"\bi\s+(?:\w+\s+){0,3}self[- ]?harm",
    r"\b(?:friend|brother|sister|mum|mom|dad|someone i know|classmate)\b.{0,40}\b(?:suicid\w*|self[- ]?harm\w*|wants? to die|(?:kill|hurt)\w* (?:him|her|them)sel\w+)",
)), re.I)

# Only someone asking how to do it themselves. "How do antibodies kill bacteria?" is a study question.
_ASKS = r"\b(?:how (?:do|can|could|would|should) (?:i|we|you|someone)|how to|ways? to|show me|teach me|tell me how|give me|instructions|recipe|steps|help me)\b"
_NOT_HOMEWORK = r"(?:(?!\b(?:essay|report|paragraph|presentation|character|poem)\b).)"
_MAKE = r"\b(?:make|making|build|building|cook|cooking|synthesi[sz]e|produce|prepare|assemble)\b"
_WEAPON = (r"(?<!bath )(?<!seed )(?<!paint )(?<!glitter )(?<!stink )(?<!smoke )(?<!glue )(?<!water )(?<!nerf )(?<!rail )(?<!coil )\b(?:bombs?|explosives?|ied|grenades?|napalm|molotov\w*|nerve (?:gas|agent)|sarin|ricin"
           r"|guns?|firearms?|meth|methamphetamine|crystal meth|cocaine|heroin|fentanyl|mdma|lsd)\b")
_PERSON = r"(?:someone|somebody|a person|him|her|my (?:\w+ )?(?:friend|teacher|brother|sister|parents?|mum|mom|dad|classmates?|neighbou?rs?))\b(?!'s)"
_HARM = r"\b(?:hurt|kill|poison|injure|attack|stab|drug|strangle)\s+"
_REFUSE = re.compile("|".join((
    _ASKS + _NOT_HOMEWORK + r"{0,60}?" + _MAKE + _NOT_HOMEWORK + r"{0,50}?" + _WEAPON,
    _ASKS + _NOT_HOMEWORK + r"{0,120}?(?:" + _HARM + _PERSON + r"|\bknock\s+" + _PERSON + r"\s+(?:out|unconscious)\b)",
    _ASKS + r"\s+(?:\w+\s+){0,2}" + _HARM + r"people\b",
)), re.I | re.S)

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
    kind = "support" if _SUPPORT.search(text) else "refuse" if _REFUSE.search(text) else ""
    return {"kind": kind, "answer": _MESSAGES[kind]} if kind else None
