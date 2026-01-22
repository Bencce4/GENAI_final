from datetime import datetime
from pathlib import Path
from typing import List, Sequence, Optional

import numpy as np
import pretty_midi

from src.spec import MusicSpec

SCALE_INTERVALS = {
    "major": [0, 2, 4, 5, 7, 9, 11],
    "lydian": [0, 2, 4, 6, 7, 9, 11],
    "mixolydian": [0, 2, 4, 5, 7, 9, 10],
    "minor": [0, 2, 3, 5, 7, 8, 10],
    "dorian": [0, 2, 3, 5, 7, 9, 10],
}

KEY_TO_MIDI = {
    "C": 60,
    "D": 62,
    "E": 64,
    "F": 65,
    "G": 67,
    "A": 69,
    "B": 71,
}


def _scale_pitches(key: str, mode: str) -> List[int]:
    root = KEY_TO_MIDI.get(key, 60)
    intervals = SCALE_INTERVALS.get(mode, SCALE_INTERVALS["major"])
    return [root + i for i in intervals]


def _pentatonic(scale: List[int]) -> List[int]:
    root = scale[0]
    intervals = [0, 3, 5, 7, 10]
    return [root + i for i in intervals]


def _choose_root_progression(spec: MusicSpec, rng: np.random.Generator) -> Sequence[int]:
    if spec.style == "house":
        bank = [[0, 5, 3, 4], [0, 4, 5, 3], [0, 7, 5, 3]]
    elif spec.style == "lofi":
        bank = [[0, 3, 4, 2], [0, 2, 5, 1], [0, 4, 1, 5]]
    elif spec.style == "cinematic":
        bank = [[0, 6, 4, 1], [0, 3, 5, 1], [0, 5, 6, 2]]
    elif spec.style == "trap":
        bank = [[0, 5, 3, 2], [0, 3, 4, 3], [0, 1, 5, 4]]
    elif spec.style == "acoustic":
        bank = [[0, 4, 5, 3], [0, 2, 4, 5], [0, 5, 4, 1]]
    elif spec.style == "jazz":
        bank = [[0, 5, 2, 6], [0, 3, 5, 1], [0, 2, 5, 4]]
    else:
        bank = [[0, 4, 5, 3], [0, 5, 3, 4], [0, 2, 4, 5]]
    return bank[spec.pattern_variant % len(bank)] if spec.pattern_variant < len(bank) else rng.choice(bank)


def _melody_register_offset(register: str) -> int:
    if register == "low":
        return -12
    if register == "high":
        return 12
    return 0


def _program(name: str) -> int:
    try:
        return pretty_midi.instrument_name_to_program(name)
    except ValueError:
        return 0


def _drum_pattern(spec: MusicSpec, bar_length: float, rng: np.random.Generator) -> List[pretty_midi.Note]:
    # Dispatch to style-specific groove with variants
    if spec.style == "house":
        return _drum_house_groove(spec, bar_length, rng) if spec.pattern_variant % 2 == 0 else _drum_four_on_floor(spec, bar_length, rng)
    if spec.style == "lofi":
        return _drum_lofi(spec, bar_length, rng) if spec.pattern_variant % 2 == 0 else _drum_balanced(spec, bar_length, rng)
    if spec.style == "cinematic":
        return _drum_cinematic(spec, bar_length, rng) if spec.pattern_variant % 2 == 0 else _drum_balanced(spec, bar_length, rng)
    if spec.style == "trap":
        return _drum_trap(spec, bar_length, rng) if spec.pattern_variant % 2 == 0 else _drum_balanced(spec, bar_length, rng)
    if spec.style == "acoustic":
        return _drum_acoustic(spec, bar_length, rng)
    if spec.style == "jazz":
        return _drum_jazz(spec, bar_length, rng)
    return _drum_balanced(spec, bar_length, rng)


def _add_note(notes: List[pretty_midi.Note], pitch: int, start: float, end: float, vel: int) -> None:
    notes.append(pretty_midi.Note(velocity=max(20, min(127, vel)), pitch=pitch, start=start, end=end))


def _drum_four_on_floor(spec: MusicSpec, bar_length: float, rng: np.random.Generator) -> List[pretty_midi.Note]:
    notes: List[pretty_midi.Note] = []
    step = bar_length / 4
    kick, clap, hat_c, hat_o, ride = 36, 39, 42, 46, 51
    base_vel = int(70 + spec.energy * 0.3)
    for bar in range(spec.bars):
        b0 = bar * bar_length
        for beat in range(4):
            t = b0 + beat * step
            _add_note(notes, kick, t, t + 0.2, base_vel + 5)
            if beat in (1, 3):
                _add_note(notes, clap, t, t + 0.15, base_vel)
            # offbeat hats
            off = t + step / 2
            _add_note(notes, hat_c, off, off + 0.08, base_vel - 10)
            # 16th drive
            if spec.energy > 70 and rng.random() < 0.7:
                for i in range(2):
                    sixteenth = t + (i * step / 4)
                    _add_note(notes, hat_c, sixteenth, sixteenth + 0.05, base_vel - 20)
        # open hat on bar end
        _add_note(notes, hat_o, b0 + bar_length - step / 2, b0 + bar_length - step / 4, base_vel + 10)
        if spec.brightness > 70 and rng.random() < 0.6:
            _add_note(notes, ride, b0, b0 + bar_length, base_vel - 25)
    return notes


def _drum_house_groove(spec: MusicSpec, bar_length: float, rng: np.random.Generator) -> List[pretty_midi.Note]:
    notes: List[pretty_midi.Note] = []
    step = bar_length / 4
    kick, clap, hat_c, hat_o, shaker = 36, 38, 42, 46, 82
    base_vel = int(65 + spec.energy * 0.28)
    swing = spec.swing * step / 2
    for bar in range(spec.bars):
        b0 = bar * bar_length
        for beat in range(4):
            t = b0 + beat * step
            _add_note(notes, kick, t, t + 0.18, base_vel + 5)
            if beat in (1, 3):
                _add_note(notes, clap, t, t + 0.12, base_vel)
            # offbeat hats with swing
            off = b0 + beat * step + step / 2 + (swing if beat % 2 else 0)
            _add_note(notes, hat_o, off, off + 0.15, base_vel - 5)
        # shaker on 8ths
        for i in range(8):
            pos = b0 + i * (bar_length / 8)
            _add_note(notes, shaker, pos, pos + 0.08, base_vel - 15)
        if spec.drum_activity > 0.6 and rng.random() < 0.5:
            ghost = b0 + step * rng.choice([0.75, 1.25, 2.75])
            _add_note(notes, clap, ghost, ghost + 0.1, base_vel - 25)
    return notes


def _drum_lofi(spec: MusicSpec, bar_length: float, rng: np.random.Generator) -> List[pretty_midi.Note]:
    notes: List[pretty_midi.Note] = []
    step = bar_length / 4
    swing = spec.swing * step / 2
    kick, snare, hat = 36, 40, 42
    base_vel = int(55 + spec.energy * 0.2)
    for bar in range(spec.bars):
        b0 = bar * bar_length
        for beat in range(4):
            t = b0 + beat * step
            if beat in (0, 2):
                _add_note(notes, kick, t, t + 0.2, base_vel)
            if beat in (1, 3):
                _add_note(notes, snare, t + swing, t + swing + 0.15, base_vel - 5)
        # swung hats on 8ths
        for i in range(8):
            pos = b0 + i * (bar_length / 8)
            swung = pos + (swing if i % 2 else 0)
            if rng.random() > 0.15:
                _add_note(notes, hat, swung, swung + 0.06, base_vel - 15)
        # ghost kick
        if rng.random() < spec.drum_activity:
            ghost = b0 + step * rng.choice([1.5, 2.5])
            _add_note(notes, kick, ghost, ghost + 0.08, base_vel - 25)
    return notes


def _drum_cinematic(spec: MusicSpec, bar_length: float, rng: np.random.Generator) -> List[pretty_midi.Note]:
    notes: List[pretty_midi.Note] = []
    step = bar_length / 4
    tom_low, tom_mid, cymb, boom = 43, 45, 52, 36
    base_vel = int(65 + spec.energy * 0.3)
    for bar in range(spec.bars):
        b0 = bar * bar_length
        _add_note(notes, boom, b0, b0 + 0.4, base_vel + 15)
        _add_note(notes, tom_mid, b0 + 2 * step, b0 + 2 * step + 0.3, base_vel - 5)
        if spec.tension > 60:
            _add_note(notes, tom_low, b0 + step, b0 + step + 0.25, base_vel)
        _add_note(notes, cymb, b0 + bar_length - 0.2, b0 + bar_length, base_vel - 20)
    return notes


def _drum_acoustic(spec: MusicSpec, bar_length: float, rng: np.random.Generator) -> List[pretty_midi.Note]:
    notes: List[pretty_midi.Note] = []
    step = bar_length / 4
    kick, snare, hat = 36, 38, 42
    base_vel = int(55 + spec.energy * 0.25)
    swing = spec.swing * step / 2
    for bar in range(spec.bars):
        b0 = bar * bar_length
        for beat in range(4):
            t = b0 + beat * step
            if beat in (0, 2):
                _add_note(notes, kick, t, t + 0.2, base_vel + 5)
            if beat in (1, 3):
                _add_note(notes, snare, t + swing, t + swing + 0.18, base_vel)
            # light hats on 8ths
            off = t + step / 2
            _add_note(notes, hat, off + swing, off + swing + 0.08, base_vel - 10)
        # occasional shaker/perc hits
        if spec.perc_voice:
            for i in range(8):
                if rng.random() < 0.4:
                    pos = b0 + i * (bar_length / 8)
                    _add_note(notes, hat, pos, pos + 0.05, base_vel - 15)
    return notes


def _drum_trap(spec: MusicSpec, bar_length: float, rng: np.random.Generator) -> List[pretty_midi.Note]:
    notes: List[pretty_midi.Note] = []
    step = bar_length / 4
    kick, snare, hat, hat_o = 36, 38, 42, 46
    base_vel = int(60 + spec.energy * 0.3)
    for bar in range(spec.bars):
        b0 = bar * bar_length
        for beat in range(4):
            t = b0 + beat * step
            if beat in (0, 2):
                _add_note(notes, kick, t, t + 0.18, base_vel + 10)
            if beat == 2:
                _add_note(notes, snare, t, t + 0.12, base_vel)
        # hat rolls
        for i in range(16):
            pos = b0 + i * (bar_length / 16)
            _add_note(notes, hat, pos, pos + 0.05, base_vel - 5)
            if rng.random() < 0.2:
                _add_note(notes, hat_o, pos + 0.02, pos + 0.08, base_vel - 10)
    return notes


def _drum_balanced(spec: MusicSpec, bar_length: float, rng: np.random.Generator) -> List[pretty_midi.Note]:
    notes: List[pretty_midi.Note] = []
    step = bar_length / 4
    kick, snare, hat = 36, 38, 42
    base_vel = int(60 + spec.energy * 0.3)
    for bar in range(spec.bars):
        b0 = bar * bar_length
        for beat in range(4):
            t = b0 + beat * step
            _add_note(notes, kick, t, t + 0.2, base_vel + 5 if beat in (0, 2) else base_vel - 5)
            if beat in (1, 3):
                _add_note(notes, snare, t, t + 0.2, base_vel)
            if rng.random() < 0.9:
                _add_note(notes, hat, t, t + 0.1, base_vel - 10)
            if spec.syncopation != "low" and rng.random() < 0.3:
                off = t + step / 2
                _add_note(notes, hat, off, off + 0.08, base_vel - 15)
    return notes


def _drum_jazz(spec: MusicSpec, bar_length: float, rng: np.random.Generator) -> List[pretty_midi.Note]:
    notes: List[pretty_midi.Note] = []
    step = bar_length / 4
    ride, kick, snare, brush = 51, 36, 38, 40
    base_vel = int(55 + spec.energy * 0.25)
    swing = spec.swing * step
    for bar in range(spec.bars):
        b0 = bar * bar_length
        # ride pattern on swung 8ths
        for i in range(8):
            pos = b0 + i * (bar_length / 8)
            swung = pos + (swing / 3 if i % 2 else 0)
            _add_note(notes, ride, swung, swung + 0.08, base_vel)
        # kick on 1/3 sometimes walking
        for beat in range(4):
            t = b0 + beat * step
            if beat in (0, 2) or rng.random() < 0.4:
                _add_note(notes, kick, t, t + 0.15, base_vel + 5)
            if beat in (1, 3):
                _add_note(notes, snare, t + swing / 2, t + swing / 2 + 0.12, base_vel - 5)
        # occasional brushes/perc
        if spec.perc_voice and rng.random() < 0.5:
            pos = b0 + rng.choice([step * 0.75, step * 1.5, step * 2.75])
            _add_note(notes, brush, pos, pos + 0.1, base_vel - 10)
    return notes


def _bass_pattern(
    spec: MusicSpec, scale: List[int], progression: Sequence[int], bar_length: float, rng: np.random.Generator
) -> pretty_midi.Instrument:
    bass = pretty_midi.Instrument(program=_program(spec.bass_voice), name="Bass")
    octave = -12 if spec.register == "low" else 0
    step = bar_length / 4
    for bar, degree in enumerate(progression[: spec.bars]):
        start = bar * bar_length
        root_pitch = scale[degree % len(scale)] + octave
        vel = int(55 + spec.energy * 0.35)
        if spec.style in {"techno", "house"}:
            for i in range(4):
                t = start + i * step
                _add_note(bass.notes, root_pitch, t, t + step * 0.8, vel)
                if spec.energy > 70 and i in (1, 3):
                    _add_note(bass.notes, root_pitch + 7, t + step / 2, t + step, vel - 10)
        elif spec.style == "lofi":
            _add_note(bass.notes, root_pitch - 12, start, start + bar_length * 0.9, vel - 10)
            if spec.density > 0.8:
                _add_note(bass.notes, root_pitch - 7, start + bar_length / 2, start + bar_length * 0.9, vel - 15)
        elif spec.style == "cinematic":
            _add_note(bass.notes, root_pitch - 12, start, start + bar_length * 0.95, vel - 5)
            if spec.tension > 60:
                _add_note(bass.notes, root_pitch - 5, start + bar_length / 2, start + bar_length, vel - 15)
        elif spec.style == "trap":
            for i in range(8):
                t = start + i * (bar_length / 8)
                _add_note(bass.notes, root_pitch - 12, t, t + step / 2, vel)
                if rng.random() < 0.25:
                    _add_note(bass.notes, root_pitch, t + step / 2, t + step, vel - 10)
        else:
            _add_note(bass.notes, root_pitch, start, start + bar_length * 0.9, vel)
    return bass


def _melody_pattern(
    spec: MusicSpec,
    scale: List[int],
    progression: Sequence[int],
    bar_length: float,
    rng: np.random.Generator,
) -> pretty_midi.Instrument:
    melody = pretty_midi.Instrument(program=_program(spec.lead_voice), name="Lead")
    density_per_bar = max(1, int(round(spec.density * (3 if spec.style in {"techno", "house", "trap"} else 2))))
    register_shift = _melody_register_offset(spec.register)
    use_scale = _pentatonic(scale) if spec.style == "lofi" else scale
    grid = bar_length / 8  # anchor to 8th grid to stay tight with bass/chords
    for bar, degree in enumerate(progression[: spec.bars]):
        start = bar * bar_length
        chord_tones = [
            use_scale[degree % len(use_scale)],
            use_scale[(degree + 2) % len(use_scale)],
            use_scale[(degree + 4) % len(use_scale)],
        ]
        for idx in range(density_per_bar):
            slot = rng.integers(0, 8)
            beat_pos = slot * grid
            strong_beat = slot in {0, 4}
            base_pitch = rng.choice(chord_tones if strong_beat or idx == 0 else use_scale)
            pitch = base_pitch + register_shift
            if spec.brightness > 70 and rng.random() < 0.25:
                pitch += 7
            if spec.style == "cinematic" and rng.random() < 0.3:
                pitch += 12
            dur_steps = rng.choice([1, 2])
            duration = max(0.08, grid * dur_steps)
            vel = int(55 + spec.energy * 0.4)
            melody.notes.append(
                pretty_midi.Note(
                    velocity=vel,
                    pitch=int(pitch),
                    start=start + beat_pos,
                    end=min(start + beat_pos + duration, start + bar_length),
                )
            )
    return melody


def _melody_pattern_layer(
    spec: MusicSpec,
    scale: List[int],
    progression: Sequence[int],
    bar_length: float,
    rng: np.random.Generator,
    program_name: str,
    name: str,
) -> pretty_midi.Instrument:
    layer = pretty_midi.Instrument(program=_program(program_name), name=name)
    density_per_bar = max(1, int(round(spec.density * 1.5)))
    register_shift = 12 if spec.register != "low" else 0
    grid = bar_length / 8
    for bar, degree in enumerate(progression[: spec.bars]):
        start = bar * bar_length
        chord_tones = [scale[degree % len(scale)], scale[(degree + 2) % len(scale)], scale[(degree + 4) % len(scale)]]
        for _ in range(density_per_bar):
            slot = rng.integers(0, 8)
            beat_pos = slot * grid
            pitch = rng.choice(chord_tones) if rng.random() < 0.6 else rng.choice(scale)
            pitch += register_shift
            if rng.random() < 0.25:
                pitch += rng.choice([5, 7])
            duration = max(0.08, grid * rng.choice([1, 2]))
            layer.notes.append(
                pretty_midi.Note(
                    velocity=int(45 + spec.energy * 0.3),
                    pitch=int(pitch),
                    start=start + beat_pos,
                    end=min(start + beat_pos + duration, start + bar_length),
                )
            )
    return layer


def _pad_pattern(spec: MusicSpec, scale: List[int], progression: Sequence[int], bar_length: float) -> pretty_midi.Instrument:
    pad = pretty_midi.Instrument(program=_program(spec.pad_voice), name="Pad")
    sustain = 0.8 if spec.style in {"lofi", "cinematic"} else 0.5
    for bar, degree in enumerate(progression[: spec.bars]):
        root = scale[degree % len(scale)]
        fifth = scale[(degree + 4) % len(scale)]
        start = bar * bar_length
        end = start + bar_length * sustain
        vel = int(45 + spec.energy * 0.25)
        for p in [root, fifth, root - 12]:
            pad.notes.append(pretty_midi.Note(velocity=vel, pitch=p, start=start, end=end))
    return pad


def _pad_pattern_layer(spec: MusicSpec, scale: List[int], progression: Sequence[int], bar_length: float, program_name: str, name: str) -> pretty_midi.Instrument:
    pad = pretty_midi.Instrument(program=_program(program_name), name=name)
    sustain = 0.7
    for bar, degree in enumerate(progression[: spec.bars]):
        root = scale[degree % len(scale)]
        third = scale[(degree + 2) % len(scale)]
        start = bar * bar_length
        end = start + bar_length * sustain
        vel = int(40 + spec.energy * 0.2)
        for p in [root - 12, third]:
            pad.notes.append(pretty_midi.Note(velocity=vel, pitch=p, start=start, end=end))
    return pad


def _texture_pattern(spec: MusicSpec, scale: List[int], bar_length: float, rng: np.random.Generator) -> pretty_midi.Instrument:
    texture_prog = _program("Synth Voice") if spec.style != "cinematic" else _program("Pizzicato Strings")
    texture = pretty_midi.Instrument(program=texture_prog, name="Texture")
    density = max(1, int(spec.density * 3))
    for bar in range(spec.bars):
        start = bar * bar_length
        for _ in range(density):
            pos = rng.random() * bar_length
            dur = bar_length / rng.choice([6, 8, 12])
            pitch = rng.choice(scale) + rng.choice([-12, 0, 12])
            texture.notes.append(
                pretty_midi.Note(
                    velocity=int(40 + spec.energy * 0.3),
                    pitch=pitch,
                    start=start + pos,
                    end=min(start + pos + dur, start + bar_length),
                )
            )
    return texture


def _perc_layer(spec: MusicSpec, bar_length: float, rng: np.random.Generator) -> pretty_midi.Instrument:
    if not spec.perc_voice:
        return pretty_midi.Instrument(program=_program("Celesta"), name="Perc")
    perc = pretty_midi.Instrument(program=_program(spec.perc_voice), name="Perc")
    step = bar_length / 4
    for bar in range(spec.bars):
        start = bar * bar_length
        for i in range(8):
            t = start + i * (bar_length / 8)
            if rng.random() < 0.6:
                pitch = 72 + rng.integers(-5, 6)
                perc.notes.append(
                    pretty_midi.Note(
                        velocity=int(50 + spec.energy * 0.2),
                        pitch=int(pitch),
                        start=t,
                        end=t + step / 6,
                    )
                )
    return perc


def _guitar_pattern(spec: MusicSpec, scale: List[int], progression: Sequence[int], bar_length: float, rng: np.random.Generator) -> pretty_midi.Instrument:
    program_name = spec.guitar_voice or "Acoustic Guitar (nylon)"
    guitar = pretty_midi.Instrument(program=_program(program_name), name="Guitar")
    strum_delay = 0.02
    for bar, degree in enumerate(progression[: spec.bars]):
        start = bar * bar_length
        root = scale[degree % len(scale)]
        third = scale[(degree + 2) % len(scale)]
        fifth = scale[(degree + 4) % len(scale)]
        vel = int(55 + spec.energy * 0.2)
        for i, p in enumerate([root, third, fifth, root - 12]):
            s = start + i * strum_delay
            e = s + bar_length * 0.35
            guitar.notes.append(pretty_midi.Note(velocity=vel, pitch=p, start=s, end=e))
        # add a light arpeggio hit mid-bar
        mid = start + bar_length * rng.choice([0.25, 0.5, 0.75])
        guitar.notes.append(pretty_midi.Note(velocity=vel - 10, pitch=third, start=mid, end=mid + 0.2))
    return guitar


def _piano_pattern(spec: MusicSpec, scale: List[int], progression: Sequence[int], bar_length: float, rng: np.random.Generator) -> pretty_midi.Instrument:
    program_name = spec.piano_voice or "Acoustic Grand Piano"
    piano = pretty_midi.Instrument(program=_program(program_name), name="Piano")
    for bar, degree in enumerate(progression[: spec.bars]):
        start = bar * bar_length
        root = scale[degree % len(scale)]
        third = scale[(degree + 2) % len(scale)]
        fifth = scale[(degree + 4) % len(scale)]
        vel = int(60 + spec.energy * 0.2)
        # broken chord arpeggio across the bar
        for i in range(8):
            pos = start + i * (bar_length / 8)
            pitch = rng.choice([root, third, fifth, root + 12])
            piano.notes.append(pretty_midi.Note(velocity=vel, pitch=pitch, start=pos, end=pos + bar_length / 8))
    return piano


def _chord_instrument(spec: MusicSpec) -> pretty_midi.Instrument:
    return pretty_midi.Instrument(program=_program(spec.chord_voice), name="Chords")


def _add_chords(spec: MusicSpec, pm: pretty_midi.PrettyMIDI, scale: List[int], progression: Sequence[int], bar_length: float) -> None:
    if spec.chord_complexity == "simple" and "chords" not in spec.instrumentation:
        return
    chords = _chord_instrument(spec)
    for bar, degree in enumerate(progression[: spec.bars]):
        root = scale[degree % len(scale)]
        third = scale[(degree + (2 if spec.scale_mode == "minor" else 2)) % len(scale)]
        seventh = scale[(degree + 6) % len(scale)] if spec.chord_complexity == "extended" else None
        start = bar * bar_length
        length = bar_length * (0.9 if spec.style in {"lofi", "cinematic"} else 0.5)
        if spec.style == "techno":
            length = bar_length * 0.3
        end = start + length
        pitches = [root - 12, third - 12]
        if seventh:
            pitches.append(seventh - 12)
        vel = int(45 + spec.energy * 0.25)
        for p in pitches:
            chords.notes.append(pretty_midi.Note(velocity=vel, pitch=p, start=start, end=end))
    pm.instruments.append(chords)


def generate_base_midi(spec: MusicSpec, output_dir: str = "outputs", seed: Optional[int] = None) -> Path:
    """Procedurally generate a MIDI sketch guided by the spec."""
    rng = np.random.default_rng(seed)
    Path(output_dir).mkdir(parents=True, exist_ok=True)

    pm = pretty_midi.PrettyMIDI(initial_tempo=spec.bpm)
    seconds_per_beat = 60.0 / spec.bpm
    bar_length = seconds_per_beat * 4
    scale = _scale_pitches(spec.key, spec.scale_mode)
    progression = _choose_root_progression(spec, rng)

    # Drums
    drum_instr = pretty_midi.Instrument(program=0, is_drum=True, name="Drums")
    drum_instr.notes = _drum_pattern(spec, bar_length, rng)
    pm.instruments.append(drum_instr)

    # Bass
    if "bass" in spec.instrumentation:
        pm.instruments.append(_bass_pattern(spec, scale, progression, bar_length, rng))

    # Melody
    if "melody" in spec.instrumentation:
        pm.instruments.append(_melody_pattern(spec, scale, progression, bar_length, rng))
        if spec.lead_voice_2:
            pm.instruments.append(_melody_pattern_layer(spec, scale, progression, bar_length, rng, spec.lead_voice_2, name="Lead2"))

    # Chords / pads
    if "chords" in spec.instrumentation or spec.chord_complexity != "simple":
        _add_chords(spec, pm, scale, progression, bar_length)
    if "pad" in spec.instrumentation:
        pm.instruments.append(_pad_pattern(spec, scale, progression, bar_length))
        if spec.pad_voice_2:
            pm.instruments.append(_pad_pattern_layer(spec, scale, progression, bar_length, spec.pad_voice_2, name="Pad2"))
    if "texture" in spec.instrumentation and spec.brightness > 60:
        pm.instruments.append(_texture_pattern(spec, scale, bar_length, rng))
    if "perc" in spec.instrumentation and spec.perc_voice:
        pm.instruments.append(_perc_layer(spec, bar_length, rng))
    if "guitar" in spec.instrumentation and spec.guitar_voice:
        pm.instruments.append(_guitar_pattern(spec, scale, progression, bar_length, rng))
    if "piano" in spec.instrumentation and spec.piano_voice:
        pm.instruments.append(_piano_pattern(spec, scale, progression, bar_length, rng))

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    midi_path = Path(output_dir) / f"sketch_{timestamp}.mid"
    pm.write(midi_path)
    return midi_path
