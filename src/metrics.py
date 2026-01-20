from pathlib import Path
from typing import Dict

import numpy as np
import pretty_midi


def load_midi(path: Path) -> pretty_midi.PrettyMIDI:
    return pretty_midi.PrettyMIDI(str(path))


def note_density(pm: pretty_midi.PrettyMIDI, bars: int) -> float:
    total_notes = sum(len(instr.notes) for instr in pm.instruments)
    return round(total_notes / max(1, bars), 3)


def pitch_range(pm: pretty_midi.PrettyMIDI) -> int:
    pitches = [note.pitch for instr in pm.instruments for note in instr.notes]
    return max(pitches) - min(pitches) if pitches else 0


def rhythm_entropy(pm: pretty_midi.PrettyMIDI, subdiv: int = 16) -> float:
    if not pm.instruments:
        return 0.0
    total_duration = pm.get_end_time()
    if total_duration == 0:
        return 0.0
    bin_width = total_duration / subdiv
    hist = np.zeros(subdiv)
    for note in [n for instr in pm.instruments for n in instr.notes]:
        idx = min(subdiv - 1, int(note.start // bin_width))
        hist[idx] += 1
    prob = hist / hist.sum() if hist.sum() else hist
    nonzero = prob[prob > 0]
    return round(-(nonzero * np.log2(nonzero)).sum(), 3)


def similarity(base: pretty_midi.PrettyMIDI, other: pretty_midi.PrettyMIDI) -> float:
    base_hist = base.get_pitch_class_histogram()
    other_hist = other.get_pitch_class_histogram()
    if np.linalg.norm(base_hist) == 0 or np.linalg.norm(other_hist) == 0:
        return 0.0
    cos = float(base_hist @ other_hist / (np.linalg.norm(base_hist) * np.linalg.norm(other_hist)))
    return round(cos, 3)


def summarize(pm: pretty_midi.PrettyMIDI, bars: int) -> Dict[str, float]:
    return {
        "density": note_density(pm, bars),
        "pitch_range": pitch_range(pm),
        "rhythm_entropy": rhythm_entropy(pm),
    }


def average_pairwise_diversity(pms: list[pretty_midi.PrettyMIDI]) -> float:
    if len(pms) < 2:
        return 0.0
    sims = []
    for i in range(len(pms)):
        for j in range(i + 1, len(pms)):
            sims.append(similarity(pms[i], pms[j]))
    if not sims:
        return 0.0
    # diversity as 1 - similarity
    divs = [1 - s for s in sims]
    return round(float(sum(divs) / len(divs)), 3)
