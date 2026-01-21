import random
from dataclasses import dataclass
from typing import Dict, List, Optional

DEFAULT_KEYS = ["C", "D", "E", "F", "G", "A", "B"]
MODES = ["major", "minor", "dorian", "mixolydian", "lydian"]

STYLE_ALIASES = {
    "house": ["house", "deep house", "dance", "edm", "tech house", "progressive"],
    "lofi": ["lofi", "lo-fi", "chill", "study", "boom bap"],
    "cinematic": ["cinematic", "film", "score", "orchestral", "soundtrack", "epic"],
    "trap": ["trap", "hiphop", "hip-hop", "drill", "808", "triphop"],
    "acoustic": ["acoustic", "folk", "singer-songwriter", "unplugged", "indie", "americana"],
    "jazz": ["jazz", "swing", "bebop", "bossa", "latin jazz", "cool jazz", "fusion"],
}

STYLE_PROFILES = {
    "house": {
        "bpm_range": (118, 126),
        "swing": 0.05,
        "drum_pattern": "groove_house",
        "voices": {
            "lead": ["Lead 1 (square)", "Lead 5 (charang)", "Lead 8 (bass + lead)"],
            "bass": ["Synth Bass 1", "Electric Bass (finger)"],
            "chord": ["Electric Piano 1", "Electric Piano 2"],
            "pad": ["Pad 2 (warm)", "Pad 6 (metallic)"],
            "perc": ["Vibraphone", "Marimba", "Steel Drums"],
            "guitar": ["Electric Guitar (jazz)", "Electric Guitar (clean)"],
            "piano": ["Electric Piano 1", "Electric Piano 2"],
        },
        "density_bias": 1.0,
        "instrumentation": ["drums", "bass", "melody", "chords", "perc", "pad"],
    },
    "lofi": {
        "bpm_range": (72, 90),
        "swing": 0.12,
        "drum_pattern": "lofi_swung",
        "voices": {
            "lead": ["Lead 8 (bass + lead)", "Lead 7 (fifths)", "Recorder"],
            "bass": ["Acoustic Bass", "Electric Bass (finger)"],
            "chord": ["Electric Piano 1", "Electric Piano 2"],
            "pad": ["Pad 1 (new age)", "Pad 4 (choir)"],
            "perc": ["Vibraphone", "Woodblock", "Kalimba"],
            "guitar": ["Acoustic Guitar (nylon)", "Acoustic Guitar (steel)"],
            "piano": ["Acoustic Grand Piano", "Electric Piano 1"],
        },
        "density_bias": 0.75,
        "instrumentation": ["drums", "bass", "melody", "chords", "pad", "guitar", "piano"],
    },
    "cinematic": {
        "bpm_range": (80, 110),
        "swing": 0.03,
        "drum_pattern": "cinematic",
        "voices": {
            "lead": ["Violin", "Oboe", "French Horn"],
            "bass": ["Contrabass", "Cello"],
            "chord": ["String Ensemble 1", "String Ensemble 2"],
            "pad": ["Choir Aahs", "Voice Oohs"],
            "perc": ["Timpani", "Taiko Drum", "Tubular Bells"],
            "guitar": ["Acoustic Guitar (nylon)"],
            "piano": ["Acoustic Grand Piano"],
        },
        "density_bias": 0.9,
        "instrumentation": ["drums", "bass", "melody", "chords", "perc", "pad", "piano", "guitar"],
    },
    "trap": {
        "bpm_range": (130, 150),
        "swing": 0.08,
        "drum_pattern": "trap_hat_rolls",
        "voices": {
            "lead": ["Lead 5 (charang)", "Lead 2 (sawtooth)", "Lead 4 (chiff)"],
            "bass": ["Synth Bass 1", "Synth Bass 2"],
            "chord": ["Pad 2 (warm)", "Pad 7 (halo)"],
            "pad": ["Pad 8 (sweep)", "Pad 3 (polysynth)"],
            "perc": ["Agogo", "Woodblock", "Synth Drum"],
            "guitar": [],
            "piano": [],
        },
        "density_bias": 0.9,
        "instrumentation": ["drums", "bass", "melody", "perc", "pad"],
    },
    "acoustic": {
        "bpm_range": (72, 112),
        "swing": 0.05,
        "drum_pattern": "acoustic",
        "voices": {
            "lead": ["Flute", "Clarinet", "Violin"],
            "bass": ["Acoustic Bass", "Cello"],
            "chord": ["Acoustic Guitar (steel)", "Acoustic Grand Piano"],
            "pad": ["String Ensemble 1", "Pad 1 (new age)"],
            "perc": ["Triangle", "Shaker", "Woodblock"],
            "guitar": ["Acoustic Guitar (steel)", "Acoustic Guitar (nylon)"],
            "piano": ["Acoustic Grand Piano"],
        },
        "density_bias": 0.85,
        "instrumentation": ["drums", "bass", "melody", "chords", "pad", "guitar", "piano", "perc"],
    },
    "jazz": {
        "bpm_range": (90, 140),
        "swing": 0.12,
        "drum_pattern": "jazz_swing",
        "voices": {
            "lead": ["Alto Sax", "Trumpet", "Tenor Sax", "Clarinet"],
            "bass": ["Acoustic Bass", "Cello"],
            "chord": ["Acoustic Grand Piano", "Electric Piano 1"],
            "pad": ["String Ensemble 1", "Pad 1 (new age)"],
            "perc": ["Vibraphone", "Ride Cymbal 1", "Ride Cymbal 2"],
            "guitar": ["Electric Guitar (jazz)", "Acoustic Guitar (nylon)"],
            "piano": ["Acoustic Grand Piano", "Electric Piano 1"],
        },
        "density_bias": 0.95,
        "instrumentation": ["drums", "bass", "melody", "chords", "piano", "guitar", "perc"],
    },
    "generic": {
        "bpm_range": (80, 128),
        "swing": 0.04,
        "drum_pattern": "balanced",
        "voices": {
            "lead": ["Lead 1 (square)", "Lead 2 (sawtooth)"],
            "bass": ["Electric Bass (finger)", "Synth Bass 1"],
            "chord": ["Pad 3 (polysynth)", "Electric Piano 1"],
            "pad": ["Pad 2 (warm)", "Pad 5 (bowed)"],
            "perc": ["Celesta", "Vibraphone", "Marimba"],
            "guitar": ["Acoustic Guitar (steel)", "Electric Guitar (clean)"],
            "piano": ["Acoustic Grand Piano"],
        },
        "density_bias": 1.0,
        "instrumentation": ["drums", "bass", "melody", "chords", "pad", "guitar", "piano"],
    },
}


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def choose_key(brightness: int) -> str:
    """Map brightness (0-100) to a key that roughly matches brighter/darker feel."""
    index = int(clamp(brightness, 0, 100) / 100 * (len(DEFAULT_KEYS) - 1))
    return DEFAULT_KEYS[index]


def choose_scale_mode(tension: int, brightness: int) -> str:
    if tension > 70:
        return "minor" if brightness < 60 else "dorian"
    if tension > 45:
        return "dorian" if brightness < 70 else "mixolydian"
    return "major" if brightness > 40 else "lydian"


def choose_register(brightness: int) -> str:
    if brightness < 35:
        return "low"
    if brightness < 65:
        return "mid"
    return "high"


def choose_syncopation(tension: int) -> str:
    if tension > 70:
        return "high"
    if tension > 40:
        return "medium"
    return "low"


def choose_chord_complexity(tension: int) -> str:
    if tension > 65:
        return "extended"
    if tension > 35:
        return "color"
    return "simple"


def detect_style(style_tags: List[str]) -> str:
    tags_lower = [t.lower() for t in style_tags]
    for style, aliases in STYLE_ALIASES.items():
        if any(alias in tag for tag in tags_lower for alias in aliases):
            return style
    return "generic"


def filter_known_style_tags(style_tags: List[str]) -> List[str]:
    """Keep only tags that map to a known style alias."""
    aliases_flat = {alias for aliases in STYLE_ALIASES.values() for alias in aliases}
    cleaned = []
    for tag in style_tags:
        low = tag.lower()
        if any(alias in low for alias in aliases_flat):
            cleaned.append(tag)
    return cleaned


def style_profile(style: str) -> Dict:
    return STYLE_PROFILES.get(style, STYLE_PROFILES["generic"])


@dataclass
class MusicSpec:
    energy: int
    tension: int
    brightness: int
    bpm: int
    bars: int
    style_tags: List[str]
    key: str
    scale_mode: str
    density: float
    syncopation: str
    register: str
    chord_complexity: str
    instrumentation: List[str]
    drum_activity: float
    dissonance_prob: float
    style: str
    swing: float
    drum_pattern: str
    lead_voice: str
    bass_voice: str
    chord_voice: str
    pad_voice: str
    lead_voice_2: Optional[str]
    pad_voice_2: Optional[str]
    perc_voice: Optional[str]
    guitar_voice: Optional[str]
    piano_voice: Optional[str]
    pattern_variant: int

    def to_prompt(self) -> str:
        """Compact textual prompt for a text-to-MIDI model."""
        tags = ", ".join(self.style_tags) if self.style_tags else "no specific style"
        return (
            f"{self.bpm} bpm {self.scale_mode} in {self.key} with {self.bars} bars; style {self.style}; "
            f"energy {self.energy}/100, tension {self.tension}/100, brightness {self.brightness}/100; "
            f"density {self.density:.2f}, syncopation {self.syncopation}, register {self.register}, swing {self.swing:.2f}; "
            f"instruments: {', '.join(self.instrumentation)}; "
            f"voices lead={self.lead_voice}"
            f"{'+' + self.lead_voice_2 if self.lead_voice_2 else ''}, "
            f"bass={self.bass_voice}, chords={self.chord_voice}, pad={self.pad_voice}"
            f"{'+' + self.pad_voice_2 if self.pad_voice_2 else ''}"
            f"{', perc=' + self.perc_voice if self.perc_voice else ''}"
            f"{', guitar=' + self.guitar_voice if self.guitar_voice else ''}"
            f"{', piano=' + self.piano_voice if self.piano_voice else ''}; "
            f"pattern_variant {self.pattern_variant}; "
            f"styles: {tags}; chord complexity {self.chord_complexity}."
        )

    def to_dict(self) -> Dict[str, str]:
        return {
            "energy": self.energy,
            "tension": self.tension,
            "brightness": self.brightness,
            "bpm": self.bpm,
            "bars": self.bars,
            "style_tags": self.style_tags,
            "key": self.key,
            "scale_mode": self.scale_mode,
            "density": self.density,
            "syncopation": self.syncopation,
            "register": self.register,
            "chord_complexity": self.chord_complexity,
            "instrumentation": self.instrumentation,
            "drum_activity": self.drum_activity,
            "dissonance_prob": self.dissonance_prob,
            "style": self.style,
            "swing": self.swing,
            "drum_pattern": self.drum_pattern,
            "lead_voice": self.lead_voice,
            "bass_voice": self.bass_voice,
            "chord_voice": self.chord_voice,
            "pad_voice": self.pad_voice,
            "lead_voice_2": self.lead_voice_2,
            "pad_voice_2": self.pad_voice_2,
            "perc_voice": self.perc_voice,
            "guitar_voice": self.guitar_voice,
            "piano_voice": self.piano_voice,
            "pattern_variant": self.pattern_variant,
        }


def slider_to_bpm(energy: int, user_bpm: int, profile: Dict) -> int:
    low, high = profile["bpm_range"]
    style_bpm = low + (energy / 100) * (high - low)
    return int((style_bpm * 0.7) + (user_bpm * 0.3))


def slider_to_density(energy: int, density_bias: float) -> float:
    return round((0.25 + (energy / 100) * 1.3) * density_bias, 2)


def slider_to_dissonance(tension: int) -> float:
    return round(0.05 + (tension / 100) * 0.25, 2)


def build_spec(
    energy: int,
    tension: int,
    brightness: int,
    bpm: int,
    bars: int,
    style_tags: List[str],
) -> MusicSpec:
    style_tags = filter_known_style_tags(style_tags)
    style = detect_style(style_tags)
    profile = style_profile(style)
    key = choose_key(brightness)
    scale_mode = choose_scale_mode(tension, brightness)
    register = choose_register(brightness)
    syncopation = choose_syncopation(tension)
    chord_complexity = choose_chord_complexity(tension)
    instrumentation = list(dict.fromkeys(profile["instrumentation"]))
    if brightness > 70 and "texture" not in instrumentation:
        instrumentation.append("texture")
    density = slider_to_density(energy, profile["density_bias"])
    drum_activity = round(0.25 + (energy / 100) * 0.75, 2)
    dissonance_prob = slider_to_dissonance(tension)
    final_bpm = slider_to_bpm(energy, bpm, profile)
    voices = profile["voices"]
    lead_voice = random.choice(voices["lead"]) if isinstance(voices["lead"], list) else voices["lead"]
    lead_voice_2: Optional[str] = None
    if isinstance(voices["lead"], list) and len(voices["lead"]) > 1 and random.random() < 0.6:
        cand = random.choice([v for v in voices["lead"] if v != lead_voice])
        lead_voice_2 = cand
    bass_voice = random.choice(voices["bass"]) if isinstance(voices["bass"], list) else voices["bass"]
    chord_voice = random.choice(voices["chord"]) if isinstance(voices["chord"], list) else voices["chord"]
    pad_voice = random.choice(voices["pad"]) if isinstance(voices["pad"], list) else voices["pad"]
    pad_voice_2: Optional[str] = None
    if isinstance(voices["pad"], list) and len(voices["pad"]) > 1 and random.random() < 0.5:
        cand = random.choice([v for v in voices["pad"] if v != pad_voice])
        pad_voice_2 = cand
    perc_voice: Optional[str] = None
    if "perc" in instrumentation and "perc" in voices:
        perc_list = voices["perc"]
        perc_voice = random.choice(perc_list) if isinstance(perc_list, list) else perc_list
    guitar_voice: Optional[str] = None
    if "guitar" in instrumentation and voices.get("guitar"):
        g_list = voices["guitar"]
        guitar_voice = random.choice(g_list) if isinstance(g_list, list) and g_list else (g_list if isinstance(g_list, str) else None)
    piano_voice: Optional[str] = None
    if "piano" in instrumentation and voices.get("piano"):
        p_list = voices["piano"]
        piano_voice = random.choice(p_list) if isinstance(p_list, list) and p_list else (p_list if isinstance(p_list, str) else None)
    pattern_variant = random.randint(0, 2)

    return MusicSpec(
        energy=energy,
        tension=tension,
        brightness=brightness,
        bpm=final_bpm,
        bars=bars,
        style_tags=style_tags,
        key=key,
        scale_mode=scale_mode,
        density=density,
        syncopation=syncopation,
        register=register,
        chord_complexity=chord_complexity,
        instrumentation=instrumentation,
        drum_activity=drum_activity,
        dissonance_prob=dissonance_prob,
        style=style,
        swing=profile["swing"],
        drum_pattern=profile["drum_pattern"],
        lead_voice=lead_voice,
        lead_voice_2=lead_voice_2,
        bass_voice=bass_voice,
        chord_voice=chord_voice,
        pad_voice=pad_voice,
        pad_voice_2=pad_voice_2,
        perc_voice=perc_voice,
        guitar_voice=guitar_voice,
        piano_voice=piano_voice,
        pattern_variant=pattern_variant,
    )


def preset_from_dict(data: Dict[str, int]) -> MusicSpec:
    return build_spec(
        energy=int(data.get("energy", 50)),
        tension=int(data.get("tension", 50)),
        brightness=int(data.get("brightness", 50)),
        bpm=int(data.get("bpm", 110)),
        bars=int(data.get("bars", 4)),
        style_tags=data.get("style_tags", []),
    )
