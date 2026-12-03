"""Offline translations shared by the application and installer."""
import json
from dataclasses import dataclass, field
from pathlib import Path

LANGUAGES = {
    "en": "Inglês (English)", "pt_BR": "Português — Brasil", "pt_PT": "Português — Portugal",
    "de": "Alemão (Deutsch)", "es": "Espanhol (Español)", "fr": "Francês (Français)",
    "zh_CN": "Chinês (中文)", "ja": "Japonês (日本語)", "it": "Italiano",
}
_language = "en"
_catalogs = {}


def set_language(language):
    global _language
    if language not in LANGUAGES:
        raise ValueError("Unknown language")
    _language = language


def get_language():
    return _language


def catalog(language):
    if language not in _catalogs:
        path = Path(__file__).with_name("locales") / (language+".json")
        _catalogs[language] = json.loads(path.read_text(encoding="utf-8"))
    return _catalogs[language]


def tr(key, language=None, **parameters):
    text = catalog(language or _language)[key]
    return text.format(**parameters)


@dataclass(frozen=True)
class Message:
    key: str
    parameters: dict = field(default_factory=dict)

    def render(self, language=None):
        return tr(self.key, language, **self.parameters)

    def __str__(self):
        return self.render()


class UserError(ValueError):
    def __init__(self, key, **parameters):
        self.message = Message(key, parameters)
        super().__init__(key)

    def __str__(self):
        return str(self.message)
