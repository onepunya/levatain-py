"""Level-up celebration card SVG (port of MD levelup-svg.js)."""
from __future__ import annotations

import html


def escape_xml(value) -> str:
    return html.escape(str(value or ""), quote=True)


def build_levelup_svg(
    name: str,
    class_name: str,
    emoji: str,
    old_level: int,
    new_level: int,
    extra: str = "",
) -> str:
    name = escape_xml(name)
    class_name = escape_xml(class_name)
    emoji = escape_xml(emoji)
    extra = escape_xml(extra)
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="800" height="450" viewBox="0 0 800 450">
  <defs>
    <linearGradient id="bg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" style="stop-color:#0f0c29"/>
      <stop offset="50%" style="stop-color:#302b63"/>
      <stop offset="100%" style="stop-color:#24243e"/>
    </linearGradient>
    <linearGradient id="gold" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" style="stop-color:#f6d365"/>
      <stop offset="100%" style="stop-color:#fda085"/>
    </linearGradient>
    <filter id="glow">
      <feGaussianBlur stdDeviation="4" result="coloredBlur"/>
      <feMerge>
        <feMergeNode in="coloredBlur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
  </defs>
  <rect width="800" height="450" fill="url(#bg)"/>
  <rect x="20" y="20" width="760" height="410" rx="16" fill="none"
        stroke="url(#gold)" stroke-width="2" opacity="0.7"/>
  <rect x="30" y="30" width="740" height="390" rx="12" fill="none"
        stroke="#ffffff" stroke-width="0.5" opacity="0.15"/>
  <text x="400" y="90" text-anchor="middle" font-family="Georgia, serif"
        font-size="42" font-weight="bold" fill="url(#gold)" filter="url(#glow)">
    LEVEL UP!
  </text>
  <text x="400" y="145" text-anchor="middle" font-family="Arial, sans-serif"
        font-size="26" fill="#e0e0ff">{name}</text>
  <text x="400" y="185" text-anchor="middle" font-family="Arial, sans-serif"
        font-size="20" fill="#a0a0c0">{emoji} {class_name}</text>
  <text x="400" y="270" text-anchor="middle" font-family="Georgia, serif"
        font-size="64" font-weight="bold" fill="#ffffff" filter="url(#glow)">
    {old_level}  →  {new_level}
  </text>
  <text x="400" y="340" text-anchor="middle" font-family="Arial, sans-serif"
        font-size="18" fill="#c0c0e0">{extra}</text>
</svg>
'''


def levelup_svg_bytes(**kwargs) -> bytes:
    return build_levelup_svg(**kwargs).encode("utf-8")
