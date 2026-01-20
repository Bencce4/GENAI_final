import base64
import json
import sys
import uuid
from pathlib import Path
from typing import Dict, List, Optional

import streamlit as st

BASE_DIR = Path(__file__).parent
sys.path.append(str(BASE_DIR))

from src.pipeline import generate_base_loop, generate_variations_bundle  # noqa: E402
from src.spec import MusicSpec, build_spec, preset_from_dict  # noqa: E402

ASSETS_DIR = BASE_DIR / "assets"
SOUNDFONT_PATH = ASSETS_DIR / "soundfont.sf2"
MODEL_PATH = ASSETS_DIR / "models" / "musicgen-small.pt"


def load_presets() -> Dict[str, MusicSpec]:
    preset_path = ASSETS_DIR / "presets.json"
    if not preset_path.exists():
        return {}
    data = json.loads(preset_path.read_text())
    return {name: preset_from_dict(values) for name, values in data.items()}


def ensure_session_state() -> None:
    defaults = {
        "base": None,
        "variations": [],
        "favorites": [],
        "now_playing": None,
        "now_playing_label": None,
        "history": [],
        "node_counter": 0,
        "current_node_id": None,
        "play_token": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def set_now_playing(path: Path, label: str) -> None:
    st.session_state.now_playing = str(path)
    st.session_state.now_playing_label = label
    st.session_state.play_token = f"{label}-{Path(path).stem}-{uuid.uuid4()}"


def available_soundfont() -> Optional[Path]:
    """Return a valid soundfont path if present and non-empty."""
    if SOUNDFONT_PATH.exists():
        try:
            if SOUNDFONT_PATH.stat().st_size > 1024:
                return SOUNDFONT_PATH
        except OSError:
            return None
    return None


def render_metrics(metrics: Dict) -> None:
    cols = st.columns(len(metrics))
    for col, (name, val) in zip(cols, metrics.items()):
        col.metric(label=name, value=val)


def render_autoplay_audio(path: str) -> None:
    token = st.session_state.get("play_token", "")
    try:
        audio_bytes = Path(path).read_bytes()
        b64 = base64.b64encode(audio_bytes).decode()
        audio_html = f"""
        <audio id="singleton-player" key="{token}" controls autoplay style="width: 100%;">
            <source src="data:audio/wav;base64,{b64}" type="audio/wav">
        </audio>
        <script>
            const p = document.getElementById('singleton-player');
            if (p) {{
                p.pause();
                p.currentTime = 0;
                p.load();
                p.play();
            }}
        </script>
        """
        st.markdown(audio_html, unsafe_allow_html=True)
    except OSError:
        st.audio(path)


def add_history_node(parent_id, spec, midi_path, metrics):
    st.session_state.node_counter += 1
    node_id = st.session_state.node_counter
    st.session_state.history.append(
        {"id": node_id, "parent_id": parent_id, "spec": spec, "midi": str(midi_path), "metrics": metrics}
    )
    st.session_state.current_node_id = node_id


def main():
    st.set_page_config(page_title="Mood-to-Music Sketcher", layout="wide")
    ensure_session_state()
    presets = load_presets()
    sf_path = available_soundfont()

    st.title("Mood-to-Music Sketcher")
    st.caption("Generate mood-driven MIDI sketches, explore variations, and keep control.")

    preset_choice = st.sidebar.selectbox("Preset", ["Custom"] + list(presets.keys()))
    preset_spec = presets.get(preset_choice) if preset_choice != "Custom" else None

    with st.sidebar:
        st.markdown("**Locks**")
        lock_drums = st.checkbox("Keep drums", value=False)
        lock_bass = st.checkbox("Keep bass", value=False)
        lock_melody = st.checkbox("Keep melody", value=False)
        st.markdown("---")
        use_model = st.checkbox("Use MusicGen model if available", value=True)
        if use_model and MODEL_PATH.exists():
            st.success("MusicGen model found. Will use it for base generation.")
        elif use_model:
            st.warning("MusicGen model missing. Download to assets/models/musicgen-small.pt or disable this toggle.")
        else:
            st.caption("Model disabled; using procedural generator.")

    col_controls, col_output = st.columns([1, 2])
    with col_controls:
        st.subheader("Mood + Constraints")
        energy = st.slider("Energy", 0, 100, preset_spec.energy if preset_spec else 55)
        tension = st.slider("Tension", 0, 100, preset_spec.tension if preset_spec else 45)
        brightness = st.slider("Brightness", 0, 100, preset_spec.brightness if preset_spec else 60)
        bpm = st.slider("BPM (anchor)", 60, 160, preset_spec.bpm if preset_spec else 110)
        bars = st.selectbox("Bars", [2, 4, 8], index=[2, 4, 8].index(preset_spec.bars) if preset_spec else 1)
        style_input = st.text_input(
            "Style tags (comma-separated)",
            value=",".join(preset_spec.style_tags) if preset_spec else "lofi, chill",
            help="Examples: house, cinematic, lo-fi, trap, ambient",
        )
        style_tags = [tag.strip() for tag in style_input.split(",") if tag.strip()]
        gen_col1, gen_col2 = st.columns(2)
        generate_base = gen_col1.button("Generate base loop", use_container_width=True)
        generate_vars = gen_col2.button("Generate variations", use_container_width=True)
        variation_count = st.slider("Number of variations", 4, 12, 8)
        drift = st.slider("Drift (mutation strength)", 0, 100, 40, help="0 = safe, 100 = wild mutations")

    locks = {"drums": lock_drums, "bass": lock_bass, "melody": lock_melody}
    spec = preset_spec or build_spec(energy, tension, brightness, bpm, bars, style_tags)

    with col_output:
        st.subheader("Now playing")
        if st.session_state.now_playing:
            st.caption(st.session_state.now_playing_label or "")
            render_autoplay_audio(st.session_state.now_playing)
        else:
            st.info("Nothing playing. Hit a Play button on base or a variation.")

    if generate_base:
        model_path = MODEL_PATH if use_model else None
        st.session_state.base = generate_base_loop(
            spec,
            soundfont=sf_path,
            model_path=model_path if model_path and model_path.exists() else None,
        )
        st.session_state.variations = []
        set_now_playing(st.session_state.base["audio"], "Base loop")
        add_history_node(None, st.session_state.base.get("spec"), st.session_state.base["midi"], st.session_state.base["metrics"])
        st.success("Base loop generated.")

    if generate_vars:
        if not st.session_state.base:
            st.warning("Generate a base loop first.")
        else:
            base_midi = st.session_state.base["midi"]
            st.session_state.variations = generate_variations_bundle(
                spec,
                base_midi=base_midi,
                num_variations=variation_count,
                locks=locks,
                soundfont=sf_path,
                drift=drift,
            )
            # switch autoplay to first variation if present
            if st.session_state.variations:
                first_var = st.session_state.variations[0]
                set_now_playing(first_var["audio"], "Variation 1")
            st.success(f"{len(st.session_state.variations)} variations ready.")

    with col_output:
        st.subheader("Output")
        if st.session_state.base:
            base = st.session_state.base
            st.markdown("**Prompt sent to generator**")
            st.code(base["prompt"])
            st.markdown("**Base loop**")
            if st.button("Play base", key="play_base"):
                set_now_playing(base["audio"], "Base loop")
            render_metrics(base["metrics"])
            with st.expander("Explain why", expanded=True):
                st.write("- Energy affected BPM and note density.")
                st.write("- Tension influenced scale mode and syncopation.")
                st.write("- Brightness shifted register/scale choice.")
                st.write("- High rhythm entropy = more complex groove; wide pitch range = more melodic movement.")
        else:
            st.info("Set your mood, then generate a base loop.")

        if st.session_state.variations:
            st.markdown("---")
            st.markdown("### Variations")
            diversity_vals = [v.get("diversity", 0) for v in st.session_state.variations if v.get("diversity") is not None]
            if diversity_vals:
                st.info(f"Avg diversity across variations: {diversity_vals[0]}")
            cols = st.columns(3)
            for idx, variation in enumerate(st.session_state.variations):
                col = cols[idx % 3]
                with col:
                    st.caption(f"Var {idx+1} | Sim {variation['similarity']}")
                    mini = {"density": variation["metrics"]["density"], "pitch_range": variation["metrics"]["pitch_range"]}
                    render_metrics(mini)
                    c1, c2, c3 = st.columns(3)
                    if c1.button("Play", key=f"play_var_{idx}"):
                        st.session_state.play_token = None
                        set_now_playing(variation["audio"], f"Variation {idx+1}")
                        st.session_state.variations[idx]["play_token"] = st.session_state.play_token
                    if c2.button("Save ⭐", key=f"fav_{idx}"):
                        st.session_state.favorites.append(variation)
                        st.toast("Added to favorites.")
                    if c3.button("Branch 🌱", key=f"branch_{idx}"):
                        st.session_state.base = {
                            "midi": variation["midi"],
                            "audio": variation["audio"],
                            "metrics": variation["metrics"],
                            "prompt": base["prompt"],
                            "source": "variation",
                            "spec": base.get("spec"),
                        }
                        st.session_state.variations = []
                        set_now_playing(variation["audio"], f"Branched from Var {idx+1}")
                        add_history_node(st.session_state.current_node_id, base.get("spec"), variation["midi"], variation["metrics"])
                        st.rerun()

        if st.session_state.favorites:
            st.markdown("---")
            st.markdown("### Favorites")
            for i, fav in enumerate(st.session_state.favorites):
                fav_col1, fav_col2 = st.columns([1, 3])
                with fav_col1:
                    if st.button("Play", key=f"play_fav_{i}"):
                        st.session_state.play_token = None
                        set_now_playing(fav["audio"], f"Favorite {i+1}")
                with fav_col2:
                    render_metrics(fav["metrics"])


if __name__ == "__main__":
    main()
