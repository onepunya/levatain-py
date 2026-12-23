FEATURE_MAP = {
    "setwelcome": {"key": "welcome", "label": "Welcome message"},
    "setantilink": {"key": "antilink", "label": "Anti-link"},
    "setmute": {"key": "mute", "label": "Mute group"},
    "setcaptcha": {"key": "captcha", "label": "Captcha join"},
    "setautodl": {"key": "autodl", "label": "Auto download"},
    "setantispam": {"key": "antispam", "label": "Anti-spam (flood)"},
    "setantitagsw": {"key": "antitagsw", "label": "Anti tag-all"},
    "setantitoxic": {"key": "antitoxic", "label": "Anti-toxic words"},
    "setantidelete": {"key": "antidelete", "label": "Anti-delete"},
    "setanticall": {"key": "anticall", "label": "Anti-call"},
    "setantiforward": {"key": "antiforward", "label": "Anti-forward"},
    "setantimedia": {"key": "antimedia", "label": "Anti-media (admins only)"},
}


def active_features(group: dict | None) -> list[str]:
    return [item["label"] for item in FEATURE_MAP.values() if group and group.get(item["key"])]
