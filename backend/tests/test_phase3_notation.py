"""Phase 3 tests: Verovio Western SVG, Jianpu SVG, Guitar TAB + chord diagrams, Dual views, MusicXML/MIDI, and API sync."""

from __future__ import annotations

import asyncio
import io
from pathlib import Path

import numpy as np
import soundfile as sf
from fastapi.testclient import TestClient

from music_vibe.api.app import create_app
from music_vibe.config import Settings
from music_vibe.notation import (
    export_midi_bytes,
    export_musicxml_bytes,
    render_printable_html,
    render_sheet_music,
    voicing_for_chord,
)
from music_vibe.theory.ir import (
    ChordEvent,
    GuitarTabPosition,
    JianpuNote,
    KeyInfo,
    MeasureInfo,
    MusicalIR,
    NoteEvent,
    SectionInfo,
    Timeline,
    TrackMetadata,
    TrackNotes,
)


def _sample_jazz_ir() -> MusicalIR:
    measures = [
        MeasureInfo(number=i + 1, start_sec=i * 2.0, end_sec=(i + 1) * 2.0, key="Bb major")
        for i in range(4)
    ]
    harmony = [
        ChordEvent(id="ch_01", measure=1, start_sec=0.0, end_sec=2.0, symbol="Cm9", root="C", quality="min9", roman_numeral="ii9"),
        ChordEvent(id="ch_02", measure=2, start_sec=2.0, end_sec=4.0, symbol="F13", root="F", quality="dom13", roman_numeral="V13"),
        ChordEvent(id="ch_03", measure=3, start_sec=4.0, end_sec=6.0, symbol="Bbmaj7", root="Bb", quality="maj7", roman_numeral="Imaj7"),
        ChordEvent(id="ch_04", measure=4, start_sec=6.0, end_sec=8.0, symbol="B7#11", root="B", quality="dom7#11", roman_numeral="bII7#11"),
    ]
    notes = [
        NoteEvent(
            id="n_0001",
            midi=62,
            pitch_name="D4",
            jianpu=JianpuNote(degree="3", octave_shift=0),
            guitar_tab=GuitarTabPosition(string=3, fret=7),
            measure=1,
            beat=1.0,
            duration_beats=2.0,
            start_sec=0.0,
            end_sec=1.0,
        ),
        NoteEvent(
            id="n_0002",
            midi=74,
            pitch_name="D5",
            jianpu=JianpuNote(degree="3", octave_shift=1),
            guitar_tab=GuitarTabPosition(string=1, fret=10),
            measure=2,
            beat=1.0,
            duration_beats=0.5,
            start_sec=2.0,
            end_sec=2.25,
        ),
        NoteEvent(
            id="n_0003",
            midi=70,
            pitch_name="A#4",
            jianpu=JianpuNote(degree="1", octave_shift=1),
            guitar_tab=GuitarTabPosition(string=1, fret=6),
            measure=3,
            beat=1.0,
            duration_beats=4.0,
            start_sec=4.0,
            end_sec=6.0,
        ),
        NoteEvent(
            id="n_0004",
            midi=69,
            pitch_name="A4",
            jianpu=JianpuNote(degree="7", octave_shift=0),
            guitar_tab=GuitarTabPosition(string=1, fret=5),
            measure=4,
            beat=1.0,
            duration_beats=1.5,
            start_sec=6.0,
            end_sec=6.75,
        ),
    ]
    return MusicalIR(
        metadata=TrackMetadata(
            title="Blue Turnaround",
            duration_sec=8.0,
            genre_profile="jazz",
            bpm_global=120.0,
            global_key=KeyInfo(tonic="Bb", mode="major"),
        ),
        timeline=Timeline(measures=measures),
        sections=[SectionInfo(id="sec_1", label="Head (A1)", start_measure=1, end_measure=4, start_sec=0.0, end_sec=8.0)],
        harmony=harmony,
        tracks=[TrackNotes(id="lead", role="melody", instrument="tenor_sax", notes=notes)],
    )


def test_western_jianpu_tab_and_dual_svg_engravers() -> None:
    ir = _sample_jazz_ir()

    # 1. Western Staff (Verovio)
    western = render_sheet_music(ir, "western")
    assert western.engine.startswith("verovio:")
    assert "<svg" in western.svg
    assert 'data-measure-id="m_1"' in western.svg
    assert 'data-measure-id="m_4"' in western.svg
    assert len(western.geometry.measures) == 4

    # 2. Custom Jianpu (简谱)
    jianpu = render_sheet_music(ir, "jianpu")
    assert "1 = Bb" in jianpu.svg
    assert 'data-measure-id="m_1"' in jianpu.svg
    assert 'data-note-id="n_0002"' in jianpu.svg
    assert "<circle" in jianpu.svg  # Upper octave dot & augmentation dot
    assert len(jianpu.geometry.measures) == 4
    assert len(jianpu.geometry.notes) == 4

    # 3. Guitar TAB + Pop/Jazz chord diagrams (including algorithmic voicing fallback)
    tab = render_sheet_music(ir, "guitar_tab")
    assert "mv-chord-diagram" in tab.svg
    assert tab.chord_diagrams_count == 4
    assert 'data-measure-id="m_3"' in tab.svg
    assert 'data-note-id="n_0001"' in tab.svg

    exotic = ChordEvent(
        id="ch_x",
        measure=1,
        start_sec=0.0,
        end_sec=2.0,
        symbol="Dbmaj9",
        root="Db",
        quality="maj9",
        pitch_classes=["Db", "F", "Ab", "C", "Eb"],
    )
    voicing = voicing_for_chord(exotic)
    assert len(voicing.frets) == 6
    assert any(f >= 0 for f in voicing.frets)

    # 4. Dual Stacked Views
    dual_wj = render_sheet_music(ir, "dual_western_jianpu")
    assert dual_wj.svg.count('data-measure-id="m_1"') == 2
    assert "1 = Bb" in dual_wj.svg

    dual_wt = render_sheet_music(ir, "dual_western_tab")
    assert dual_wt.svg.count('data-measure-id="m_1"') == 2
    assert "mv-chord-diagram" in dual_wt.svg

    # 5. Enriched MusicXML, MIDI, and Print HTML
    xml_bytes = export_musicxml_bytes(ir)
    assert b"<score-partwise" in xml_bytes
    assert b"Head (A1)" in xml_bytes

    midi_bytes = export_midi_bytes(ir)
    assert midi_bytes[:4] == b"MThd"

    html = render_printable_html(ir, dual_wj)
    assert "window.print()" in html
    assert "Blue Turnaround" in html


def test_sheet_music_and_audio_api_endpoints_with_override_cache_invalidation(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data", ai_mode="antigravity")
    app = create_app(settings)

    sr = 22050
    t = np.linspace(0.0, 4.0, sr * 4, endpoint=False)
    sig = (0.3 * np.sin(2 * np.pi * 196.0 * t) + 0.3 * np.sin(2 * np.pi * 246.94 * t)).astype(np.float32)
    buf = io.BytesIO()
    sf.write(buf, sig, sr, format="WAV", subtype="PCM_16")

    with TestClient(app) as client:
        resp = client.post(
            "/api/projects",
            files={"file": ("pop_sheet.wav", buf.getvalue(), "audio/wav")},
            data={"title": "Pop Sheet", "genre_profile": "modern_pop", "auto_analyze": "false"},
        )
        assert resp.status_code == 201
        pid = resp.json()["id"]
        asyncio.run(app.state.orchestrator.run_analysis(pid))

        # Audio stream endpoint
        audio_resp = client.get(f"/api/projects/{pid}/audio")
        assert audio_resp.status_code == 200
        assert audio_resp.headers["content-type"] == "audio/wav"

        # Sheet music JSON + SVG across formats
        for fmt in ("western", "jianpu", "guitar_tab", "dual_western_jianpu", "dual_western_tab"):
            sm = client.get(f"/api/projects/{pid}/sheet-music?format={fmt}")
            assert sm.status_code == 200
            data = sm.json()
            assert data["format"] == fmt
            assert "<svg" in data["svg"]
            assert len(data["geometry"]["measures"]) >= 1

        # Exports (SVG, MusicXML, MIDI, Print HTML)
        svg_dl = client.get(f"/api/projects/{pid}/sheet-music/export?export_type=svg&format=jianpu")
        assert svg_dl.status_code == 200
        assert "image/svg+xml" in svg_dl.headers["content-type"]

        xml_dl = client.get(f"/api/projects/{pid}/sheet-music/export?export_type=musicxml")
        assert xml_dl.status_code == 200
        assert b"<score-partwise" in xml_dl.content

        mid_dl = client.get(f"/api/projects/{pid}/sheet-music/export?export_type=midi")
        assert mid_dl.status_code == 200
        assert mid_dl.content[:4] == b"MThd"

        print_dl = client.get(f"/api/projects/{pid}/sheet-music/export?export_type=print_html&format=guitar_tab")
        assert print_dl.status_code == 200
        assert "text/html" in print_dl.headers["content-type"]

        # Patch key override -> must invalidate notation cache and update Jianpu header to "1 = D"
        patch_resp = client.patch(
            f"/api/projects/{pid}/overrides",
            json={"global_key": {"tonic": "D", "mode": "major"}},
        )
        assert patch_resp.status_code == 200
        refreshed = client.get(f"/api/projects/{pid}/sheet-music?format=jianpu").json()
        assert "1 = D" in refreshed["svg"]
