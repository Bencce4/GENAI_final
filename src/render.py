from pathlib import Path
from typing import Optional

import numpy as np
import pretty_midi
from scipy.io.wavfile import write as wav_write


def midi_to_wav(
    midi_path: Path,
    wav_path: Optional[Path] = None,
    soundfont: Optional[Path] = None,
    sample_rate: int = 44100,
) -> Path:
    """Render MIDI to WAV using a soundfont if provided, otherwise a simple synth."""
    pm = pretty_midi.PrettyMIDI(str(midi_path))
    wav_path = wav_path or midi_path.with_suffix(".wav")

    if soundfont and soundfont.exists():
        try:
            audio = pm.fluidsynth(sf2_path=str(soundfont), fs=sample_rate)
        except ImportError:
            # Graceful fallback if pyfluidsynth is missing
            audio = pm.synthesize(fs=sample_rate)
    else:
        audio = pm.synthesize(fs=sample_rate)

    # Normalize to prevent clipping
    max_val = np.abs(audio).max() or 1.0
    audio = audio / max_val
    wav_write(wav_path, sample_rate, (audio * 32767).astype(np.int16))
    return wav_path
