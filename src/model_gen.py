from pathlib import Path
from typing import Optional, Any

import torchaudio
from basic_pitch.inference import predict_and_save

_MODEL_CACHE: dict[str, Any] = {}


def get_musicgen(model_path: Optional[Path] = None, device: str = "cpu") -> Optional[Any]:
    """Load MusicGen from a local checkpoint if available, otherwise return None."""
    path = Path(model_path or "assets/models/musicgen-small.pt")
    if not path.exists():
        return None
    try:
        from audiocraft.models import MusicGen  # type: ignore
    except Exception:
        return None

    key = f"{path.resolve()}::{device}"
    if key in _MODEL_CACHE:
        return _MODEL_CACHE[key]
    try:
        model = MusicGen.get_pretrained(path, device=device)
    except Exception:
        return None
    _MODEL_CACHE[key] = model
    return model


def generate_musicgen_audio(spec, model: Any, output_dir: str = "outputs") -> Path:
    """Generate an audio loop from the MusicSpec using MusicGen."""
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    duration = max(2.0, spec.bars * 4 * 60.0 / max(1, spec.bpm))
    model.set_generation_params(
        use_sampling=True,
        top_k=250,
        top_p=0.95,
        temperature=0.8,
        duration=duration,
    )
    prompt = spec.to_prompt()
    wav = model.generate([prompt], progress=False)[0].cpu()
    audio_path = Path(output_dir) / "musicgen_base.wav"
    torchaudio.save(str(audio_path), wav, sample_rate=32000)
    return audio_path


def transcribe_audio_to_midi(audio_path: Path, output_dir: str = "outputs") -> Path:
    """Transcribe audio to MIDI using basic-pitch."""
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    predict_and_save(
        audio_fpath=str(audio_path),
        output_dir=output_dir,
        save_midi=True,
        sonify_midi=False,
        save_notes=False,
        save_onsets=False,
        save_pitch_bends=False,
    )
    midi_path = Path(output_dir) / f"{audio_path.stem}_basic_pitch.mid"
    return midi_path
