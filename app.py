import base64
import json
import sys
import uuid
import os
from pathlib import Path
from typing import Dict, List, Optional

import streamlit as st
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()


BASE_DIR = Path(__file__).parent
sys.path.append(str(BASE_DIR))

from src.pipeline import generate_base_loop, generate_variations_bundle  # noqa: E402
from src.spec import MusicSpec, build_spec, preset_from_dict  # noqa: E402

ASSETS_DIR = BASE_DIR / "assets"
SOUNDFONT_PATH = ASSETS_DIR / "soundfont.sf2"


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
        "creative_names": None,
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


def build_audio_player_html(path: str, autoplay: bool = False) -> Optional[str]:
    """Return an HTML audio player (data URI) that pauses any other global-player when played."""
    try:
        audio_bytes = Path(path).read_bytes()
        b64 = base64.b64encode(audio_bytes).decode()
        token = f"{Path(path).stem}-{uuid.uuid4()}"
        auto = "autoplay" if autoplay else ""
        return f"""
        <audio class="global-player" id="player-{token}" controls {auto} style="width: 100%; height:40px;"
            onplay="
                document.querySelectorAll('audio.global-player').forEach(a => {{
                    if (a.id !== 'player-{token}') {{ a.pause(); a.currentTime = 0; }}
                }});
            ">
            <source src="data:audio/wav;base64,{b64}" type="audio/wav">
        </audio>
        """
    except OSError:
        return None


def build_autoplay_audio_html(path: str) -> Optional[str]:
    """Return an autoplay audio player HTML string; caller renders it."""
    token = f"{Path(path).stem}-{uuid.uuid4()}"
    try:
        audio_bytes = Path(path).read_bytes()
        b64 = base64.b64encode(audio_bytes).decode()
        return f"""
        <audio id="singleton-player" key="{token}" controls autoplay style="width: 100%; height:40px;">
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
    except OSError:
        return None


def add_history_node(parent_id, spec, midi_path, metrics):
    st.session_state.node_counter += 1
    node_id = st.session_state.node_counter
    st.session_state.history.append(
        {"id": node_id, "parent_id": parent_id, "spec": spec, "midi": str(midi_path), "metrics": metrics}
    )
    st.session_state.current_node_id = node_id


def generate_creative_names(preset: str, energy: int, tension: int, brightness: int, tags: str):
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return "Error: GEMINI_API_KEY not found in .env file."

    genai.configure(api_key=api_key)
    # Use gemini-2.0-flash
    model = genai.GenerativeModel("gemini-2.0-flash")

    prompt = (
        f"Based on a musical mood with the following parameters:\n"
        f"- Preset: {preset}\n"
        f"- Energy: {energy}/100\n"
        f"- Tension: {tension}/100\n"
        f"- Brightness: {brightness}/100\n"
        f"- Style Tags: {tags}\n\n"
        "Generate 3 creative options for an imaginary release. "
        "For each option, provide an Artist Name, an Album Name, and a formatted list of 8 Song Names. "
        "Return ONLY valid JSON with this structure: "
        "[{'artist': '...', 'album': '...', 'tracks': ['song1', 'song2', ..., 'song8']}, ...]"
    )

    try:
        response = model.generate_content(prompt)
        # cleanup response.text to ensure it is json
        txt = response.text
        if txt.startswith("```json"):
            txt = txt[7:]
        if txt.endswith("```"):
            txt = txt[:-3]
        return json.loads(txt)
    except Exception as e:
        return [{"artist": "Error", "album": "Generation Failed", "tracks": [str(e)]}]


def main():
    st.set_page_config(page_title="Mood-to-Music Sketcher", layout="wide")
    ensure_session_state()
    presets = load_presets()
    sf_path = available_soundfont()

    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;500;600;700&display=swap');
        :root {
            --glass-bg: rgba(255,255,255,0.05);
            --glass-border: rgba(255,255,255,0.12);
            --glass-shadow: 0 20px 60px rgba(0,0,0,0.35);
            --accent-1: #22d3ee;
            --accent-2: #8b5cf6;
            --accent-3: #ec4899;
        }
        * {font-family: 'Space Grotesk', 'Inter', system-ui, -apple-system, sans-serif;}
        body {
            background:
              radial-gradient(circle at 10% 20%, rgba(34,211,238,0.08), transparent 25%),
              radial-gradient(circle at 80% 10%, rgba(236,72,153,0.08), transparent 25%),
              linear-gradient(145deg, #0a0c14, #0f1629 55%, #0b1020);
            color: #e5e7eb;
        }
        .block-container {padding-top: 2.5rem;}
        /* Glass containers */
        /* Pills & buttons */
        .pill {display:inline-block; padding:8px 14px; border-radius:999px; background:rgba(34,211,238,0.15); margin:4px 8px 4px 0; color:#cbd5e1; font-size:12px; letter-spacing:0.2px;}
        .cta, .stButton > button {
            background: linear-gradient(120deg, var(--accent-1), var(--accent-2), var(--accent-3));
            color:white; padding:12px 16px; border-radius:14px; border:none;
            box-shadow: 0 14px 32px rgba(139,92,246,0.35);
            transition: transform 120ms ease, box-shadow 120ms ease;
        }
        .stButton > button:hover {transform: translateY(-2px); box-shadow: 0 18px 40px rgba(139,92,246,0.4);}
        /* Expander header */
        [data-testid="stExpander"] > details > summary {
            background: rgba(255,255,255,0.04) !important;
            border: 1px solid rgba(255,255,255,0.08) !important;
            border-radius:14px !important;
            padding:14px !important;
            box-shadow: 0 10px 30px rgba(0,0,0,0.25);
        }
        /* Inputs */
        .stTextInput input, .stSelectbox > div > div {
            background: rgba(255,255,255,0.04);
            border: 1px solid rgba(255,255,255,0.08);
            border-radius: 12px;
            color: #333333;
        }
        /* Slider styling — tactile / premium */
        [data-testid="stSlider"] > div > div > div > div {
            background: linear-gradient(90deg, rgba(34,211,238,0.9), rgba(139,92,246,0.9), rgba(236,72,153,0.9));
            height: 14px;
            border-radius: 999px;
            box-shadow: 0 12px 26px rgba(0,0,0,0.5), 0 0 18px rgba(139,92,246,0.35);
            position: relative;
            overflow: visible;
        }
        [data-testid="stSlider"] [role="slider"] {
            background: radial-gradient(circle, #9ae6ff 0%, #34d399 40%, #a855f7 95%);
            border: 2px solid rgba(255,255,255,0.4);
            box-shadow: 0 0 0 8px rgba(34,211,238,0.18), 0 10px 24px rgba(0,0,0,0.35);
            width: 28px;
            height: 28px;
            transition: transform 140ms ease, box-shadow 140ms ease;
        }
        [data-testid="stSlider"] [role="slider"]:hover {
            transform: scale(1.06);
            box-shadow: 0 0 0 10px rgba(139,92,246,0.18), 0 12px 30px rgba(0,0,0,0.4);
        }
        [data-testid="stSlider"] [role="slider"]:active {
            transform: scale(1.12);
            box-shadow: 0 0 0 12px rgba(236,72,153,0.2), 0 14px 34px rgba(0,0,0,0.5);
        }
        /* Loop bars segmented look for select_slider */
        [data-testid="stSlider"] div[role="radiogroup"] {
            background: rgba(255,255,255,0.04);
            padding: 12px 14px;
            border-radius: 16px;
            border: 1px solid rgba(255,255,255,0.08);
            box-shadow: 0 12px 28px rgba(0,0,0,0.22);
        }
        /* Audio controls */
        audio.global-player {background: rgba(255,255,255,0.04); border-radius:12px;}
        /* Hover micro-interactions */
        .stSelectbox, .stTextInput, .stSlider, .stRadio, .stButton {
            transition: transform 120ms ease, filter 120ms ease;
        }
        .stSelectbox:hover, .stTextInput:hover, .stSlider:hover, .stRadio:hover {filter: drop-shadow(0 10px 24px rgba(34,211,238,0.14));}
        </style>
        <script>
        document.addEventListener('play', function(e){
            const els = document.querySelectorAll('audio.global-player');
            els.forEach(a => {
                if(a !== e.target){
                    a.pause();
                    a.currentTime = 0;
                }
            });
        }, true);
        </script>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("## Mood→Music Sketcher")
    st.markdown("### Guided flow: set mood → generate → explore.")

    # --- Step 1: Mood & style ---
    with st.expander("1) Mood & Style", expanded=True):
        col_preset, _ = st.columns([1.4, 1])
        with col_preset:
            p_keys = list(presets.keys())
            try:
                def_ix = p_keys.index("Cinematic")
            except ValueError:
                def_ix = 0
            preset_choice = st.selectbox(
                "Preset",
                p_keys,
                index=def_ix,
                key="preset_select",
                help="Quick-start moods",
            )
            st.caption("Pick a preset to auto-fill the mood sliders.")
        preset_spec = presets.get(preset_choice)

        c1, c2 = st.columns(2)
        with c1:
            energy = st.slider(
                "How intense should it feel? (Energy)",
                0,
                100,
                preset_spec.energy if preset_spec else 55,
                help="Low = calm, High = driving",
            )
            tension = st.slider(
                "How much suspense? (Tension)",
                0,
                100,
                preset_spec.tension if preset_spec else 45,
                help="Low = relaxed, High = suspenseful",
            )
            brightness = st.slider(
                "How bright or dark? (Brightness)",
                0,
                100,
                preset_spec.brightness if preset_spec else 60,
                help="Low = dark/warm, High = bright/shiny",
            )
        with c2:
            style_input = st.text_input(
                "Style tags",
                value=",".join(preset_spec.style_tags) if preset_spec else "lofi, chill",
                help="Short list, e.g. house, jazz, cinematic, trap, acoustic, tech house, bossa",
            )
            bpm = st.slider("BPM", 60, 160, preset_spec.bpm if preset_spec else 110)
            bars = st.select_slider(
                "Loop bars",
                options=[2, 4, 8],
                value=preset_spec.bars if preset_spec else 4,
                help="Choose loop length",
            )
        st.markdown("##### Quick guide")
        st.write(
            "- Mood sliders steer BPM, density, mode, and register\n"
            "- Drift controls how bold the variations are\n"
            "- Locks keep drums/bass/melody fixed when making variations\n"
            "- Branch turns a variation into the new base so you can evolve ideas"
        )
        # end mood

    with st.expander("Create Artist, Album, and Song Title"):
        st.write("Get inspired by creative artist/track names based on your mood settings.")
        if st.button("Generate Ideas"):
            with st.spinner("Asking Gemini..."):
                result = generate_creative_names(preset_choice, energy, tension, brightness, style_input)
                st.session_state["creative_names"] = result
        
        if st.session_state["creative_names"] and isinstance(st.session_state["creative_names"], list):
            cols = st.columns(3)
            for idx, item in enumerate(st.session_state["creative_names"]):
                if idx < 3:
                    with cols[idx]:
                        artist = item.get('artist', 'Artist')
                        album = item.get('album', 'Album')
                        st.markdown(f"### Artist: {artist}")
                        st.caption(f"Album: {album}")
                        
                        track_strs = []
                        for t_idx, track in enumerate(item.get("tracks", [])):
                            track_strs.append(f"**Track {t_idx+1}:** {track}")
                        
                        st.markdown("\n".join(track_strs))
                        
                        if st.button(f"Generate '{album}'", key=f"gen_{idx}"):
                            st.session_state["inspiration_track"] = f"{album} by {artist}"
                            st.session_state["expand_step_2"] = True
                            st.rerun()

    # Build spec from inputs
    style_tags = [tag.strip() for tag in style_input.split(",") if tag.strip()]
    spec = preset_spec or build_spec(energy, tension, brightness, bpm, bars, style_tags)

    # --- Step 2: Generate base loop ---
    # Check if we should expand
    is_expanded = st.session_state.get("expand_step_2", False)
    # Reset flag so it doesn't stay stuck open if user closes it manually (though streamlit manages state awkwardly here)
    # keeping it simple: use the flag once then maybe don't force it?
    # Actually, let's keep it expanded if the flag is true.
    
    with st.expander("2) Generate base loop", expanded=is_expanded):
        if st.session_state.get("inspiration_track"):
            parts = st.session_state.inspiration_track.split(" by ")
            if len(parts) == 2:
                st.info(f"Now you can create the lead single for **{parts[0]}** by **{parts[1]}**")
            else:
                st.info(f"Now you can create the lead single for **{st.session_state.inspiration_track}**")
            
        generate_base = st.button("Generate base loop", use_container_width=True)
        st.caption("Creates a fresh MIDI + audio render from the current mood/spec.")

        # PROMPT FIX: If generation happened on this run, we need to handle it 
        # BEFORE displaying the content in this Expander.
        # But 'generate_base' logic is below. Solution: Check session state
        # in a way that respects the rerun.
        # However, logic below updates session_state.
        # For immediate feedback in the same run, we can force rerun or move logic up.
        # Given Streamlit's flow, moving logic up is cleaner.

        if generate_base:
            st.session_state.base = generate_base_loop(
                spec,
                soundfont=sf_path,
                model_path=None,  # procedural only
            )
            st.session_state.variations = []
            add_history_node(None, st.session_state.base.get("spec"), st.session_state.base["midi"], st.session_state.base["metrics"])

        if st.session_state.base:
            st.markdown("**Latest base loop**")
            html = build_audio_player_html(st.session_state.base["audio"], autoplay=False)
            if html:
                st.markdown(html, unsafe_allow_html=True)
            else:
                st.audio(str(st.session_state.base["audio"]))
            st.markdown("**Prompt details**")
            st.code(st.session_state.base.get("prompt", ""))

    # --- Step 3: Make variations ---
    with st.expander("3) Make variations", expanded=False):
        g1, g2 = st.columns(2)
        with g1:
            variation_count = st.slider("How many variations?", 4, 12, 8)
        with g2:
            drift = st.slider("How different should they get?", 0, 100, 40, help="0 = subtle tweaks, 100 = wild mutations")

        st.markdown("##### Locks & controls")
        lc1, lc2, lc3 = st.columns(3)
        with lc1:
            lock_drums = st.checkbox("Lock drums", value=False, help="Keep drum track unchanged", key="lock_drums_big")
        with lc2:
            lock_bass = st.checkbox("Lock bass", value=False, help="Keep bass line unchanged", key="lock_bass_big")
        with lc3:
            lock_melody = st.checkbox("Lock melody", value=False, help="Keep melody unchanged", key="lock_melody_big")

        generate_vars = st.button(
            "Make variations",
            use_container_width=True,
            disabled=st.session_state.base is None,
            help="Generate a base loop first" if st.session_state.base is None else None,
        )

        locks = {"drums": lock_drums if "lock_drums" in locals() else False,
             "bass": lock_bass if "lock_bass" in locals() else False,
             "melody": lock_melody if "lock_melody" in locals() else False}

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

        if st.session_state.variations:
            st.markdown("---")
            st.markdown("**Variations**")
            diversity_vals = [v.get("diversity", 0) for v in st.session_state.variations if v.get("diversity") is not None]
            if diversity_vals:
                st.caption(f"Avg diversity: {diversity_vals[0]}")
            cols = st.columns(3)
            for idx, variation in enumerate(st.session_state.variations):
                col = cols[idx % 3]
                with col:
                    with st.container():
                        st.markdown(
                            f"<div style='font-size:18px; font-weight:700;'>Variation {idx+1}</div>"
                            f"<div style='margin-bottom:10px; color:#9ca3af;'>Similarity {variation['similarity']}</div>",
                            unsafe_allow_html=True,
                        )
                        mini = {
                            "Note density": variation["metrics"]["density"],
                            "Pitch range (semitones)": variation["metrics"]["pitch_range"],
                        }
                        render_metrics(mini)
                        save, branch = st.columns(2)
                        if save.button("Favorite ⭐", key=f"fav_{idx}", help="Save this variation to Favorites"):
                            st.session_state.favorites.append(variation)
                            st.toast("Saved to favorites.")
                        if branch.button("Branch 🌱", key=f"branch_{idx}", help="Turn this variation into the new base"):
                            st.session_state.base = {
                                "midi": variation["midi"],
                                "audio": variation["audio"],
                                "metrics": variation["metrics"],
                                "prompt": st.session_state.base["prompt"],
                                "source": "variation",
                                "spec": st.session_state.base.get("spec"),
                            }
                            st.session_state.variations = []
                            set_now_playing(variation["audio"], f"Branched from Var {idx+1}")
                            add_history_node(st.session_state.current_node_id, st.session_state.base.get("spec"), variation["midi"], variation["metrics"])
                            st.rerun()
                        html = build_audio_player_html(variation["audio"], autoplay=False)
                        if html:
                            st.markdown(html, unsafe_allow_html=True)
                        else:
                            st.audio(str(variation["audio"]))

        if st.session_state.favorites:
            st.markdown("---")
            st.markdown("**Favorites**")
            for i, fav in enumerate(st.session_state.favorites):
                fav_col1, fav_col2 = st.columns([1, 3])
                with fav_col1:
                    if st.button("Play", key=f"play_fav_{i}"):
                        st.session_state.play_token = None
                        set_now_playing(fav["audio"], f"Favorite {i+1}")
                        render_autoplay_audio(fav["audio"])
                with fav_col2:
                    render_metrics(fav["metrics"])
        st.markdown("</div>", unsafe_allow_html=True)

    # Quick guide now moved into Step 1 expander


if __name__ == "__main__":
    main()
