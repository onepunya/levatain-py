import re
from time import monotonic

from neonize.utils import JIDToNonAD, build_jid

USER_SERVER = "s.whatsapp.net"
GROUP_SERVER = "g.us"
BROADCAST_SERVER = "broadcast"
LID_SERVER = "lid"


def jid_user(jid) -> str:
    return getattr(jid, "User", "") or ""


def jid_server(jid) -> str:
    return getattr(jid, "Server", "") or ""


def jid_is_group(jid) -> bool:
    return jid_server(jid) == GROUP_SERVER


def jid_is_user(jid) -> bool:
    return jid_server(jid) == USER_SERVER


def jid_is_broadcast(jid) -> bool:
    return jid_server(jid) == BROADCAST_SERVER


def parse_jid(value):
    if hasattr(value, "User"):
        return value
    text = str(value or "")
    if not text:
        return build_jid("", USER_SERVER)
    if "@" in text:
        user, server = text.split("@", 1)
    else:
        user, server = text, USER_SERVER
    return build_jid(user.split(":")[0], server)


def jid_number(value) -> str:
    if hasattr(value, "User"):
        return value.User or ""
    text = str(value or "")
    if text.startswith("User:"):
        match = re.search(r'User:\s*"([^"]*)"', text)
        return match.group(1) if match else ""
    return text.split("@")[0].split(":")[0]


def jid_tag(value) -> str:
    return f"@{jid_number(value)}"


def jid_to_string(jid) -> str:
    if hasattr(jid, "User"):
        user = jid_user(jid)
        server = jid_server(jid)
        return f"{user}@{server}" if server else user
    text = str(jid or "")
    if text.startswith("User:"):
        user_match = re.search(r'User:\s*"([^"]*)"', text)
        server_match = re.search(r'Server:\s*"([^"]*)"', text)
        user = user_match.group(1) if user_match else ""
        server = server_match.group(1) if server_match else ""
        return f"{user}@{server}" if server else user
    return text


def normalize_jid(raw) -> str | None:
    if not raw:
        return None
    text = jid_to_string(raw)
    if not text:
        return None
    user, _, server = text.partition("@")
    base = user.split(":")[0]
    if server and base:
        return f"{base}@{USER_SERVER if server == 'c.us' else server}"
    digits = re.sub(r"\D", "", base)
    return f"{digits}@{USER_SERVER}" if digits else None


def to_jid(raw):
    text = normalize_jid(raw)
    if not text:
        return None
    user, server = text.split("@", 1)
    return build_jid(user, server)


def jid_to_non_ad(jid):
    return JIDToNonAD(parse_jid(jid))


def digits(value) -> str:
    return re.sub(r"\D", "", str(value or ""))


def phone_jid(value):
    return build_jid(digits(value), USER_SERVER)


def phone_number(jid) -> str:
    return jid_user(jid) if jid_is_user(jid) else ""


def find_participant(participants, value):
    number = digits(jid_number(value))
    if not number:
        return None
    for participant in participants or []:
        for field in ("JID", "LID", "PhoneNumber", "jid", "lid", "phoneNumber"):
            candidate = participant.get(field) if isinstance(participant, dict) else getattr(participant, field, None)
            if candidate and digits(jid_number(candidate)) == number:
                return participant
    return None


def participant_ids(participant) -> set[str]:
    ids: set[str] = set()
    if isinstance(participant, dict):
        values = participant.values()
    else:
        values = (
            getattr(participant, "JID", None),
            getattr(participant, "LID", None),
            getattr(participant, "PhoneNumber", None),
        )
    for value in values:
        if value is None:
            continue
        number = jid_number(value)
        if number:
            ids.add(number)
    return ids


class TTLCache:
    def __init__(self, ttl: float, maxsize: int = 2000) -> None:
        self.ttl = ttl
        self.maxsize = maxsize
        self._store: dict = {}

    def get(self, key):
        entry = self._store.get(key)
        if not entry:
            return None
        value, stamp = entry
        if monotonic() - stamp > self.ttl:
            self._store.pop(key, None)
            return None
        return value

    def set(self, key, value) -> None:
        self._store.pop(key, None)
        self._store[key] = (value, monotonic())
        while len(self._store) > self.maxsize:
            self._store.pop(next(iter(self._store)))

    def delete(self, key) -> None:
        self._store.pop(key, None)

    def clear(self) -> None:
        self._store.clear()
