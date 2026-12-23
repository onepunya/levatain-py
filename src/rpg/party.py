import secrets
import time

from src.rpg.names import display_name

MAX_PARTY = 4


def ensure_parties(db: dict) -> None:
    if not isinstance(db.get("parties"), dict):
        db["parties"] = {}


def get_party(db: dict, char: dict):
    ensure_parties(db)
    party_id = char.get("partyId")
    if not party_id:
        return None
    return db["parties"].get(party_id)


def create_party(db: dict, leader_id: str, leader_char: dict) -> dict:
    ensure_parties(db)
    if leader_char.get("partyId") and db["parties"].get(leader_char["partyId"]):
        return {"ok": False, "reason": "IN_PARTY"}
    party_id = "p_" + secrets.token_hex(4)
    db["parties"][party_id] = {
        "id": party_id,
        "leader": leader_id,
        "members": [leader_id],
        "invites": {},
        "createdAt": int(time.time() * 1000),
    }
    leader_char["partyId"] = party_id
    return {"ok": True, "party": db["parties"][party_id]}


def invite_to_party(db: dict, party: dict, from_id: str, target_id: str) -> dict:
    if party.get("leader") != from_id:
        return {"ok": False, "reason": "NOT_LEADER"}
    if target_id in (party.get("members") or []):
        return {"ok": False, "reason": "ALREADY_MEMBER"}
    if len(party.get("members") or []) >= MAX_PARTY:
        return {"ok": False, "reason": "FULL"}
    party.setdefault("invites", {})[target_id] = int(time.time() * 1000)
    return {"ok": True}


def accept_invite(db: dict, target_id: str, target_char: dict) -> dict:
    ensure_parties(db)
    if target_char.get("partyId") and db["parties"].get(target_char["partyId"]):
        return {"ok": False, "reason": "IN_PARTY"}
    found = None
    for party in db["parties"].values():
        if (party.get("invites") or {}).get(target_id):
            found = party
            break
    if not found:
        return {"ok": False, "reason": "NO_INVITE"}
    if len(found.get("members") or []) >= MAX_PARTY:
        return {"ok": False, "reason": "FULL"}
    found["invites"].pop(target_id, None)
    found["members"].append(target_id)
    target_char["partyId"] = found["id"]
    return {"ok": True, "party": found}


def leave_party(db: dict, user_id: str, char: dict) -> dict:
    ensure_parties(db)
    party = get_party(db, char)
    if not party:
        return {"ok": False, "reason": "NO_PARTY"}
    party["members"] = [member for member in party.get("members", []) if member != user_id]
    (party.get("invites") or {}).pop(user_id, None)
    char["partyId"] = None
    if not party["members"]:
        db["parties"].pop(party["id"], None)
        return {"ok": True, "disbanded": True}
    if party.get("leader") == user_id:
        party["leader"] = party["members"][0]
    return {"ok": True, "disbanded": False, "party": party}


def party_exp_bonus(member_count: int) -> float:
    if member_count >= 4:
        return 0.2
    if member_count >= 3:
        return 0.12
    if member_count >= 2:
        return 0.08
    return 0


def build_party_text(db: dict, party, lang: str = "id") -> str:
    if not party:
        if lang == "en":
            return "_Not in a party_\n*.party create* to start"
        return "_Tidak dalam party_\n*.party create* untuk membuat"
    leader_name = display_name(db, party.get("leader"), "Player")
    lines = []
    for index, member_id in enumerate(party.get("members") or []):
        name = display_name(db, member_id, "Player")
        tag = " 👑" if member_id == party.get("leader") else ""
        lines.append(f"  {index + 1}. *{name}*{tag}")
    return "\n".join(
        [
            f"👥 *Party* ({len(party.get('members') or [])}/{MAX_PARTY})",
            f"Leader: *{leader_name}*",
            "",
            "*Members*" if lang == "en" else "*Anggota*",
            *lines,
            "",
            f"Bonus EXP: +{round(party_exp_bonus(len(party.get('members') or [])) * 100)}%",
        ]
    )
