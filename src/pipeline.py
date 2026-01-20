import json
from pathlib import Path
from typing import Dict, List, Optional

from src.generate import generate_base_midi
from src.metrics import average_pairwise_diversity, load_midi, similarity, summarize
from src.model_gen import generate_musicgen_audio, get_musicgen, transcribe_audio_to_midi
from src.render import midi_to_wav
from src.spec import MusicSpec
from src.variations import create_variations

LOG_PATH = Path("outputs/log.jsonl")


def _write_log(entry: Dict) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a") as f:
        f.write(json.dumps(entry) + "\n")


def generate_base_loop(
    spec: MusicSpec,
    soundfont: Optional[Path] = None,
    output_dir: str = "outputs",
    model_path: Optional[Path] = None,
) -> Dict:
    prompt = spec.to_prompt()
    model = get_musicgen(model_path)
    if model:
        audio_path = generate_musicgen_audio(spec, model, output_dir=output_dir)
        midi_path = transcribe_audio_to_midi(audio_path, output_dir=output_dir)
        pm = load_midi(midi_path)
        metrics = summarize(pm, spec.bars)
        entry = {
            "type": "base_model",
            "spec": spec.to_dict(),
            "prompt": prompt,
            "midi": str(midi_path),
            "audio": str(audio_path),
            "metrics": metrics,
            "model": str(model_path or "assets/models/musicgen-small.pt"),
        }
        _write_log(entry)
        return {
            "midi": midi_path,
            "audio": audio_path,
            "metrics": metrics,
            "prompt": prompt,
            "source": "model",
            "spec": spec.to_dict(),
        }

    midi_path = generate_base_midi(spec, output_dir=output_dir)
    wav_path = midi_to_wav(midi_path, soundfont=soundfont)
    pm = load_midi(midi_path)
    metrics = summarize(pm, spec.bars)
    entry = {"type": "base", "spec": spec.to_dict(), "prompt": prompt, "midi": str(midi_path), "metrics": metrics}
    _write_log(entry)
    return {
        "midi": midi_path,
        "audio": wav_path,
        "metrics": metrics,
        "prompt": prompt,
        "source": "procedural",
        "spec": spec.to_dict(),
    }


def generate_variations_bundle(
    spec: MusicSpec,
    base_midi: Path,
    num_variations: int = 8,
    locks: Optional[Dict[str, bool]] = None,
    soundfont: Optional[Path] = None,
    output_dir: str = "outputs",
    drift: int = 50,
) -> List[Dict]:
    base_pm = load_midi(base_midi)
    variation_paths = create_variations(
        base_midi, spec, num_variations=num_variations, locks=locks, output_dir=output_dir, drift=drift
    )
    results = []
    pm_list = []
    for path in variation_paths:
        pm = load_midi(path)
        pm_list.append(pm)
        wav = midi_to_wav(path, soundfont=soundfont)
        metrics = summarize(pm, spec.bars)
        sim = similarity(base_pm, pm)
        entry = {
            "type": "variation",
            "spec": spec.to_dict(),
            "from": str(base_midi),
            "midi": str(path),
            "metrics": metrics,
            "similarity": sim,
            "locks": locks or {},
        }
        _write_log(entry)
        results.append({"midi": path, "audio": wav, "metrics": metrics, "similarity": sim})
    if pm_list:
        diversity = average_pairwise_diversity(pm_list)
        for r in results:
            r["diversity"] = diversity
    return results
