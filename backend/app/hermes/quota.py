"""Providers that just ran out of quota, per user profile.

A provider answering 429 RESOURCE_EXHAUSTED keeps doing so for a while, and every new attempt
costs the user minutes of waiting (agy alone retries a 429 for ~150 s before giving up). After
one such failure Finder answers at once for a cool-down period: it moves the chat to another
connected provider, or says plainly that the quota is used up.
"""

import threading
import time

COOLDOWN_SECONDS = 15 * 60
_MARKERS = ("RESOURCE_EXHAUSTED", "Billing or credits exhausted", "quota exceeded", "Individual quota reached")

_lock = threading.Lock()
_until: dict[tuple[str, str], float] = {}


def is_quota_failure(text: str) -> bool:
    return any(m in text for m in _MARKERS)


def mark(profile: str, provider: str) -> None:
    if provider:
        with _lock:
            _until[(profile, provider)] = time.monotonic() + COOLDOWN_SECONDS


def exhausted(profile: str, provider: str) -> bool:
    with _lock:
        until = _until.get((profile, provider))
        if until is None:
            return False
        if time.monotonic() >= until:
            del _until[(profile, provider)]
            return False
        return True


def exhausted_providers(profile: str) -> list[str]:
    with _lock:
        keys = [p for (prof, p) in _until if prof == profile]
    return [p for p in keys if exhausted(profile, p)]


def clear(profile: str, provider: str | None = None) -> None:
    """Credentials changed (new account, new key): give the provider a fresh chance."""
    with _lock:
        for key in [k for k in _until if k[0] == profile and (provider is None or k[1] == provider)]:
            del _until[key]


MESSAGES = {
    "uk": ("Квоту провайдера «{name}» вичерпано: Google відповідає 429 RESOURCE_EXHAUSTED на всі моделі "
           "цього акаунта. Запит не надсилався, щоб ви не чекали кілька хвилин. Підключіть інший провайдер "
           "на сторінці «Акаунти» (наприклад, ключ Google AI Studio, OpenRouter або токен Hugging Face) "
           "або спробуйте знову приблизно через {minutes} хв."),
    "en": ("The quota of “{name}” is used up: Google answers 429 RESOURCE_EXHAUSTED for every model on this "
           "account. The request was not sent, so you do not wait several minutes for the same error. Connect "
           "another provider on the Accounts page (for example a Google AI Studio key, OpenRouter or a Hugging "
           "Face token) or try again in about {minutes} min."),
    "de": ("Das Kontingent von „{name}“ ist aufgebraucht: Google antwortet für jedes Modell dieses Kontos mit "
           "429 RESOURCE_EXHAUSTED. Die Anfrage wurde nicht gesendet, damit Sie nicht minutenlang auf denselben "
           "Fehler warten. Verbinden Sie auf der Seite „Konten“ einen anderen Anbieter (z. B. einen Google-AI-"
           "Studio-Schlüssel, OpenRouter oder ein Hugging-Face-Token) oder versuchen Sie es in etwa {minutes} Min."),
}
SWITCHED = {
    "uk": "Квоту «{old}» вичерпано, тому цю відповідь дає {new}.",
    "en": "The quota of “{old}” is used up, so {new} answers this time.",
    "de": "Das Kontingent von „{old}“ ist aufgebraucht, daher antwortet diesmal {new}.",
}


def minutes_left(profile: str, provider: str) -> int:
    with _lock:
        until = _until.get((profile, provider), 0.0)
    return max(1, round((until - time.monotonic()) / 60))
