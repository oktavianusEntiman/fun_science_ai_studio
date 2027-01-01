from __future__ import annotations

import re

VALID_MOODS = ("neutral", "curious", "excited", "skeptical")


def detect_host_mood(text: str, explicit_mood: str = "") -> str:
    """Auto-detect chibi host expression from explicit mood or scene text."""
    m = (explicit_mood or "").strip().lower()
    if m in ("curious", "question", "think"):
        return "curious"
    if m in ("excited", "reveal", "hook", "wow"):
        return "excited"
    if m in ("skeptical", "myth", "doubt"):
        return "skeptical"
    if m in ("neutral", "explain"):
        return "neutral"

    low = (text or "").lower()
    if any(k in low for k in ("?", "why", "how", "wonder", "mystery", "secret")):
        return "curious"
    if any(k in low for k in ("myth", "wrong", "actually", "but ", "looks simple")):
        return "skeptical"
    if any(k in low for k in ("!", "hidden", "amazing", "incredible", "billion", "every morning")):
        return "excited"
    return "neutral"


def detect_voice_gender(voice_name: str = "", explicit_gender: str = "") -> str:
    """Resolve male/female chibi host based on explicit metadata or TTS voice name."""
    g = (explicit_gender or "").strip().lower()
    if g in ("female", "f", "woman", "girl"):
        return "female"
    if g in ("male", "m", "man", "boy"):
        male_markers = ("am_", "bm_", "adam", "michael", "george", "lewis", "echo", "onyx", "male")
    if any(marker in v for marker in male_markers):
        return "male"
    return "female"

    v = (voice_name or "").lower()
    female_markers = ("af_", "bf_", "gadis", "jenny", "aria", "sarah", "emma", "bella", "nicole", "heart", "female")
    if any(marker in v for marker in female_markers):
        return "female"
    return "male"


def build_chibi_host_svg(gender: str = "male", mood: str = "neutral") -> str:
    """Return a modern 2D flat-vector Chibi SVG rig matching the dark glassmorphism cyan-purple palette."""
    gender = "female" if gender == "female" else "male"
    mood = mood if mood in VALID_MOODS else "neutral"

    # Hair paths by gender
    if gender == "female":
        hair_back = '<path d="M52 108 C42 152, 48 188, 66 202 C90 212, 150 212, 174 202 C192 188, 198 152, 188 108 Z" fill="#1e293b" stroke="#0f172a" stroke-width="4"/>'
        hair_front = (
            '<path d="M56 112 C56 58, 92 40, 120 40 C148 40, 184 58, 184 112 '
            'C168 88, 146 82, 120 86 C94 82, 72 88, 56 112 Z" fill="#334155" stroke="#0f172a" stroke-width="4"/>'
            '<path d="M162 66 C188 52, 206 72, 196 98" fill="none" stroke="#38bdf8" stroke-width="5" stroke-linecap="round"/>'
        )
        hoodie_main = "#4c1d95"
        hoodie_accent = "#38bdf8"
    else:
        hair_back = ""
        hair_front = (
            '<path d="M56 110 C54 56, 86 38, 120 38 C154 38, 186 56, 184 110 '
            'C172 84, 150 78, 126 84 C112 72, 92 78, 72 90 C65 95, 60 102, 56 110 Z" '
            'fill="#1e293b" stroke="#0f172a" stroke-width="4"/>'
            '<path d="M96 48 L112 64 M124 44 L136 62" stroke="#38bdf8" stroke-width="4" stroke-linecap="round"/>'
        )
        hoodie_main = "#0f172a"
        hoodie_accent = "#a855f7"

    # Eyebrows & mouth by mood
    if mood == "curious":
        brows = (
            '<path d="M84 108 Q96 100 106 106" stroke="#0f172a" stroke-width="4.5" fill="none" stroke-linecap="round"/>'
            '<path d="M134 102 Q146 94 156 104" stroke="#0f172a" stroke-width="4.5" fill="none" stroke-linecap="round"/>'
        )
        mouth = '<circle cx="120" cy="150" r="6" fill="none" stroke="#0f172a" stroke-width="4"/>'
        eye_r = "10.5"
        sparkle = '<circle cx="101" cy="120" r="2.8" fill="#38bdf8"/>'
    elif mood == "excited":
        brows = (
            '<path d="M84 100 Q96 92 108 100" stroke="#0f172a" stroke-width="4.5" fill="none" stroke-linecap="round"/>'
            '<path d="M132 100 Q144 92 156 100" stroke="#0f172a" stroke-width="4.5" fill="none" stroke-linecap="round"/>'
        )
        mouth = '<path d="M104 146 Q120 166 136 146 Z" fill="#fb7185" stroke="#0f172a" stroke-width="3.5" stroke-linejoin="round"/>'
        eye_r = "11"
        sparkle = '<path d="M102 117 l2 4 l4 2 l-4 2 l-2 4 l-2-4 l-4-2 l4-2z" fill="#f8fafc"/>'
    elif mood == "skeptical":
        brows = (
            '<path d="M84 105 L108 110" stroke="#0f172a" stroke-width="4.5" fill="none" stroke-linecap="round"/>'
            '<path d="M132 110 L156 101" stroke="#0f172a" stroke-width="4.5" fill="none" stroke-linecap="round"/>'
        )
        mouth = '<path d="M108 152 Q122 146 134 152" stroke="#0f172a" stroke-width="4" fill="none" stroke-linecap="round"/>'
        eye_r = "9"
        sparkle = ""
    else:
        brows = (
            '<path d="M84 106 Q96 100 106 106" stroke="#0f172a" stroke-width="4" fill="none" stroke-linecap="round"/>'
            '<path d="M134 106 Q144 100 156 106" stroke="#0f172a" stroke-width="4" fill="none" stroke-linecap="round"/>'
        )
        mouth = '<path d="M106 146 Q120 158 134 146" stroke="#0f172a" stroke-width="4" fill="none" stroke-linecap="round"/>'
        eye_r = "9.5"
        sparkle = ""

    return f'''<svg class="chibi-svg" viewBox="0 0 240 280" width="240" height="280" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <filter id="chibiGlow" x="-25%" y="-25%" width="150%" height="150%">
      <feDropShadow dx="0" dy="10" stdDeviation="10" flood-color="#38bdf8" flood-opacity="0.35"/>
    </filter>
    <linearGradient id="hoodieGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{hoodie_main}"/>
      <stop offset="100%" stop-color="#1e1b4b"/>
    </linearGradient>
  </defs>
  <g filter="url(#chibiGlow)">
    <!-- Body / Hoodie (Breathing group) -->
    <g class="chibi-body">
      <path d="M62 272 C62 212, 86 190, 120 190 C154 190, 178 212, 178 272 Z" fill="url(#hoodieGrad)" stroke="{hoodie_accent}" stroke-width="4"/>
      <path d="M100 194 L120 226 L140 194" fill="none" stroke="#38bdf8" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>
      <rect x="108" y="232" width="24" height="8" rx="4" fill="{hoodie_accent}" opacity="0.85"/>
    </g>
    <!-- Head (Tilt group) -->
    <g class="chibi-head">
      {hair_back}
      <circle cx="120" cy="118" r="62" fill="#fde2cc" stroke="#0f172a" stroke-width="4"/>
      <!-- Blush -->
      <ellipse cx="82" cy="140" rx="10" ry="6" fill="#fb7185" opacity="0.35"/>
      <ellipse cx="158" cy="140" rx="10" ry="6" fill="#fb7185" opacity="0.35"/>
      {brows}
      <!-- Eyes (Blink group) -->
      <g class="chibi-eyes">
        <circle cx="96" cy="124" r="{eye_r}" fill="#0f172a"/>
        <circle cx="144" cy="124" r="{eye_r}" fill="#0f172a"/>
        <circle cx="99" cy="120" r="3.6" fill="#f8fafc"/>
        <circle cx="147" cy="120" r="3.6" fill="#f8fafc"/>
        {sparkle}
      </g>
      {mouth}
      {hair_front}
    </g>
  </g>
</svg>'''
