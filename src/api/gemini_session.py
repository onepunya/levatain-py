"""Compatibility re-export for the MD src/api/gemini-session.js module.
The implementation lives in src.ai.gemini_session and is shared by the chat client.
"""
from src.ai.gemini_session import generate, get_session, parse_stream, _invalidate

gemini_generate = generate
getSession = get_session
parseStream = parse_stream
invalidateSession = _invalidate
