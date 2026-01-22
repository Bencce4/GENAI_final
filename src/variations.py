import copy
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pretty_midi

from src.generate import KEY_TO_MIDI, SCALE_INTERVALS
from src.spec import MusicSpec


def _spec_scale(spec: MusicSpec) -> List[int]:
    """Derive pitch-class scale from spec key/mode; fallback to major C."""
    root = KEY_TO_MIDI.get(spec.key, 60) % 12
    intervals = SCALE_INTERVALS.get(spec.scale_mode, SCALE_INTERVALS["major"])
    return [(root + iv) % 12 for iv in intervals]


def _role(instr: pretty_midi.Instrument) -> str:
    name = (instr.name or "").lower()
    if instr.is_drum:
        return "drum"
    if "bass" in name:
        return "bass"
    if "lead" in name or "melody" in name:
        return "lead"
    if "pad" in name or "chord" in name:
        return "chord"
    return "other"


def _shift_rhythm(notes: List[pretty_midi.Note], swing: float, jitter_step: float, rng: np.random.Generator) -> None:
    for note in notes:
        jitter = rng.uniform(-jitter_step, jitter_step)
        new_start = max(0, note.start + jitter + swing)
        duration = max(0.05, note.end - note.start)
        note.start = new_start
        note.end = max(new_start + 0.02, new_start + duration)


def _mutate_pitch(
    notes: List[pretty_midi.Note],
    scale: List[int],
    amount: int,
    rng: np.random.Generator,
    allow_octave: bool = False,
) -> None:
    if amount <= 0:
        return
    scale_mod = [p % 12 for p in scale]
    max_step = 1 if amount == 1 else 2 if amount == 2 else 3
    step_choices = [s for s in (-3, -2, -1, 1, 2, 3) if abs(s) <= max_step]
    for note in notes:
        if rng.random() < 0.7:
            step = rng.choice(step_choices)
            candidate = note.pitch + step
            closest = min(scale_mod, key=lambda s: abs((candidate % 12) - s))
            octave = candidate // 12 * 12
            note.pitch = octave + closest
        if allow_octave and rng.random() < 0.18:
            note.pitch += rng.choice([-12, 12])


def _remix_drums(notes: List[pretty_midi.Note], rng: np.random.Generator) -> None:
    for note in notes:
        if rng.random() < 0.2:
            note.velocity = max(30, min(120, note.velocity + rng.integers(-15, 16)))
        if rng.random() < 0.1:
            note.start += rng.choice([-0.05, 0.05])


def _density_shift(notes: List[pretty_midi.Note], rng: np.random.Generator, mode: str) -> None:
    if not notes:
        return
    if mode == "thin":
        keep = []
        for note in notes:
            if rng.random() > 0.35:
                keep.append(note)
        notes[:] = keep
    elif mode == "thick":
        extras = []
        for note in notes:
            if rng.random() < 0.35:
                new_start = max(0, note.start + rng.normal(scale=0.05))
                duration = max(0.05, note.end - note.start)
                new_end = max(new_start + 0.02, new_start + duration + rng.normal(scale=0.03))
                extras.append(
                    pretty_midi.Note(
                        velocity=max(30, min(127, note.velocity + rng.integers(-10, 11))),
                        pitch=note.pitch,
                        start=new_start,
                        end=new_end,
                    )
                )
        notes.extend(extras)


def _octave_shift(notes: List[pretty_midi.Note], rng: np.random.Generator, prob: float = 0.2) -> None:
    for note in notes:
        if rng.random() < prob:
            note.pitch += rng.choice([-12, 12])


def _snap_to_scale(notes: List[pretty_midi.Note], scale: List[int]) -> None:
    scale_mod = [p % 12 for p in scale]
    for note in notes:
        closest = min(scale_mod, key=lambda s: abs((note.pitch % 12) - s))
        octave = note.pitch // 12 * 12
        note.pitch = octave + closest


def _motif_copy(instr: pretty_midi.Instrument, bar_length: float, rng: np.random.Generator) -> None:
    if not instr.notes or bar_length <= 0:
        return
    start_bar = rng.integers(0, max(1, int(instr.notes[-1].end // bar_length) + 1))
    target_bar = rng.integers(0, max(1, int(instr.notes[-1].end // bar_length) + 1))
    if start_bar == target_bar:
        return
    src_start = start_bar * bar_length
    src_end = src_start + bar_length
    tgt_start = target_bar * bar_length
    motif = [n for n in instr.notes if src_start <= n.start < src_end]
    for n in motif:
        offset = n.start - src_start
        dur = max(0.05, n.end - n.start)
        instr.notes.append(
            pretty_midi.Note(
                velocity=n.velocity,
                pitch=n.pitch,
                start=tgt_start + offset,
                end=tgt_start + offset + dur,
            )
        )


def _syncopation_injection(instr: pretty_midi.Instrument, bar_length: float, rng: np.random.Generator, strength: float) -> None:
    if bar_length <= 0:
        return
    offbeat = bar_length / 8
    count = int(1 + strength * 4)
    for _ in range(count):
        bar = rng.integers(0, max(1, int((instr.notes[-1].end if instr.notes else bar_length) // bar_length) + 1))
        pos = bar * bar_length + rng.choice([offbeat, offbeat * 3, offbeat * 5])
        dur = offbeat * 0.6
        pitch = instr.notes[0].pitch if instr.notes else 60
        instr.notes.append(
            pretty_midi.Note(
                velocity=80,
                pitch=pitch,
                start=pos,
                end=pos + dur,
            )
        )


def _add_drum_fill(instr: pretty_midi.Instrument, bar_length: float, end_time: float, rng: np.random.Generator) -> None:
    if not instr.notes:
        return
    pitches = [n.pitch for n in instr.notes]
    common_pitch = max(set(pitches), key=pitches.count)
    start = end_time - bar_length / 2
    step = bar_length / 8
    for i in range(4):
        t = start + i * step
        instr.notes.append(
            pretty_midi.Note(
                velocity=int(80 + rng.integers(-10, 15)),
                pitch=common_pitch,
                start=t,
                end=min(end_time, t + 0.1),
            )
        )


def create_variations(
    midi_path: Path,
    spec: MusicSpec,
    num_variations: int = 8,
    locks: Optional[Dict[str, bool]] = None,
    output_dir: str = "outputs",
    seed: Optional[int] = None,
    drift: int = 50,
) -> List[Path]:
    """Generate rule-based MIDI variations while respecting locked tracks."""
    locks = locks or {}
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    base_pm = pretty_midi.PrettyMIDI(str(midi_path))
    # Primary scale from spec; fallback to histogram of non-drum tracks.
    scale = _spec_scale(spec)
    if not scale:
        hist = np.zeros(12)
        for instr in base_pm.instruments:
            if instr.is_drum:
                continue
            hist += instr.get_pitch_class_histogram()
        scale = [i for i, v in enumerate(hist) if v > 0.01] or [0, 2, 4, 5, 7, 9, 11]
    rng = np.random.default_rng(seed)
    outputs: List[Path] = []
    bar_length = base_pm.get_end_time() / max(1, spec.bars)
    drift_intensity = max(0.0, min(1.0, drift / 100))

    for idx in range(num_variations):
        new_pm = copy.deepcopy(base_pm)
        for instr in new_pm.instruments:
            role = _role(instr)
            if instr.is_drum and locks.get("drums"):
                continue
            if instr.name and instr.name.lower().startswith("bass") and locks.get("bass"):
                continue
            if instr.name and instr.name.lower().startswith("lead") and locks.get("melody"):
                continue

            swing = spec.swing if hasattr(spec, "swing") else (0.0 if spec.syncopation == "low" else 0.04)
            jitter_step = (bar_length / 16) * drift_intensity
            _shift_rhythm(instr.notes, swing=swing, jitter_step=jitter_step, rng=rng)
            if instr.is_drum:
                _remix_drums(instr.notes, rng)
                if rng.random() < 0.5 * drift_intensity:
                    _add_drum_fill(instr, bar_length, base_pm.get_end_time(), rng)
                if drift_intensity > 0.4:
                    _syncopation_injection(instr, bar_length, rng, strength=drift_intensity)
            else:
                base_amount = 1 + int(drift_intensity * 2)
                role_amount = 1 if role in {"bass", "chord"} else min(3, base_amount)
                _mutate_pitch(instr.notes, scale, amount=role_amount, rng=rng, allow_octave=role == "lead")
                if rng.random() < 0.4 + 0.4 * drift_intensity:
                    mode = rng.choice(["thin", "thick"])
                    _density_shift(instr.notes, rng, mode)
                if role == "lead" and rng.random() < 0.3 * drift_intensity:
                    _octave_shift(instr.notes, rng, prob=0.4 * drift_intensity)
                if rng.random() < 0.35:
                    _motif_copy(instr, bar_length, rng)
                if rng.random() < 0.4 * drift_intensity:
                    _syncopation_injection(instr, bar_length, rng, strength=drift_intensity)
                _snap_to_scale(instr.notes, scale)

        out_path = Path(output_dir) / f"{midi_path.stem}_var{idx+1}.mid"
        new_pm.write(out_path)
        outputs.append(out_path)
    return outputs
