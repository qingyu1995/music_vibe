"""Step 2 roadmap tests: first-class MusicXML / MXL / MIDI ingestion (standalone & hybrid)."""

from __future__ import annotations

import json
import time
from pathlib import Path

import music21
import numpy as np
import soundfile as sf
from click.testing import CliRunner
from fastapi.testclient import TestClient

from music_vibe.api.app import create_app
from music_vibe.bench.annotations import ChordAnnotation, ReferenceAnnotation, evaluate_ir
from music_vibe.cli import main as cli_main
from music_vibe.config import Settings
from music_vibe.mir import extract_symbolic_ir, is_symbolic_file
from music_vibe.mir.transcription import MuScriptorTranscriptionRunner
from music_vibe.notation import render_sheet_music
from music_vibe.profiles import create_default_profile_registry
from music_vibe.synth import parse_chord_symbol as parse_voicing
from music_vibe.theory.ir import KeyInfo
from music_vibe.theory.registry import create_default_analyzer_registry

PROFILES = create_default_profile_registry()
ANALYZERS = create_default_analyzer_registry()


# ---------------------------------------------------------------------------
# Helpers to generate realistic MuScriptor-style MusicXML & MIDI test fixtures
# ---------------------------------------------------------------------------


def _build_muscriptor_style_band_score(
    bar_chords: list[str],
    *,
    bpm: float = 104.0,
    time_sig: str = "4/4",
    include_key_sig: bool = False,
    key_tonic: str = "D",
    include_chord_symbols: bool = False,
    include_pickup: bool = False,
    rehearsal_marks: dict[int, str] | None = None,
) -> music21.stream.Score:
    """Build a multi-instrument score (Vocal, Piano chords, Bass, Drums) like MuScriptor exports."""
    score = music21.stream.Score()
    ts_obj = music21.meter.TimeSignature(time_sig)
    bar_ql = float(ts_obj.barDuration.quarterLength)

    vocal_part = music21.stream.Part(id="Vocal")
    vocal_part.partName = "Voice"
    vocal_part.insert(0, music21.instrument.Vocalist())

    piano_part = music21.stream.Part(id="Piano")
    piano_part.partName = "Acoustic Piano"
    piano_part.insert(0, music21.instrument.Piano())

    bass_part = music21.stream.Part(id="Bass")
    bass_part.partName = "Electric Bass"
    bass_part.insert(0, music21.instrument.ElectricBass())

    drums_part = music21.stream.Part(id="Drums")
    drums_part.partName = "Drum Kit"
    drums_part.insert(0, music21.instrument.Percussion())

    if include_pickup:
        for p_idx, part in enumerate((vocal_part, piano_part, bass_part, drums_part)):
            m0 = music21.stream.Measure(number=0)
            m0.paddingLeft = bar_ql - 1.0
            if p_idx == 0:
                m0.insert(0, music21.tempo.MetronomeMark(number=bpm))
                m0.insert(0, music21.meter.TimeSignature(time_sig))
                if include_key_sig:
                    m0.insert(0, music21.key.Key(key_tonic))
                n = music21.note.Note("A4", quarterLength=1.0)
                n.lyric = "Oh"
                m0.append(n)
            else:
                m0.insert(0, music21.meter.TimeSignature(time_sig))
                m0.append(music21.note.Rest(quarterLength=1.0))
            part.append(m0)

    for b_idx, bar_spec in enumerate(bar_chords):
        m_num = b_idx + 1
        mv = music21.stream.Measure(number=m_num)
        mp = music21.stream.Measure(number=m_num)
        mb = music21.stream.Measure(number=m_num)
        md = music21.stream.Measure(number=m_num)

        if b_idx == 0 and not include_pickup:
            for m in (mv, mp, mb, md):
                m.insert(0, music21.meter.TimeSignature(time_sig))
            mv.insert(0, music21.tempo.MetronomeMark(number=bpm))
            if include_key_sig:
                mv.insert(0, music21.key.Key(key_tonic))
                mp.insert(0, music21.key.Key(key_tonic))

        if rehearsal_marks and m_num in rehearsal_marks:
            mv.insert(0, music21.expressions.RehearsalMark(rehearsal_marks[m_num]))

        syms = bar_spec.split()
        seg_ql = bar_ql / len(syms)
        cursor = 0.0
        for sym in syms:
            _, _, voicing = parse_voicing(sym)
            bass_midi = voicing[0]
            upper_midis = voicing[1:] or [bass_midi + 12]
            mel_midi = upper_midis[-1] + (12 if upper_midis[-1] < 65 else 0)

            if include_chord_symbols:
                mp.insert(cursor, music21.harmony.ChordSymbol(sym))

            # Polyphonic piano block chord
            c_obj = music21.chord.Chord(upper_midis, quarterLength=seg_ql)
            mp.insert(cursor, c_obj)

            # Bass line playing exact bass note (including slash bass)
            bn = music21.note.Note(bass_midi, quarterLength=seg_ql)
            mb.insert(cursor, bn)

            # Lead vocal melody
            vn = music21.note.Note(mel_midi, quarterLength=seg_ql)
            mv.insert(cursor, vn)
            cursor += seg_ql

        # Unpitched drum hits on every beat (should NOT pollute chord/key estimation)
        for beat_i in range(round(bar_ql)):
            hit = music21.note.Unpitched()
            hit.quarterLength = 1.0
            md.insert(float(beat_i), hit)

        vocal_part.append(mv)
        piano_part.append(mp)
        bass_part.append(mb)
        drums_part.append(md)

    # Deliberately insert drums & bass before vocal so track ordering is tested
    score.insert(0, drums_part)
    score.insert(0, bass_part)
    score.insert(0, piano_part)
    score.insert(0, vocal_part)
    return score


def _synthesize_vocal_wav(path: Path, duration_sec: float = 4.0, sr: int = 22050) -> None:
    t = np.linspace(0.0, duration_sec, int(duration_sec * sr), endpoint=False)
    pad = (
        0.20 * np.sin(2 * np.pi * 196.0 * t)
        + 0.16 * np.sin(2 * np.pi * 246.94 * t)
        + 0.16 * np.sin(2 * np.pi * 293.66 * t)
    )
    f0 = 493.88 * (2.0 ** ((0.38 * np.sin(2 * np.pi * 5.4 * t)) / 12.0))
    voc = 0.42 * np.sin(2 * np.pi * np.cumsum(f0) / sr)
    sig = np.clip(pad + voc, -0.95, 0.95).astype(np.float32)
    sf.write(str(path), sig, sr, subtype="PCM_16")


# ---------------------------------------------------------------------------
# Unit tests: symbolic extraction & MuScriptor parser
# ---------------------------------------------------------------------------


def test_is_symbolic_file_helper() -> None:
    for name in ("song.musicxml", "song.xml", "song.mxl", "song.mid", "SONG.MIDI"):
        assert is_symbolic_file(name) is True
    for name in ("song.wav", "song.mp3", "song.flac", "project.mvibe.zip", None, ""):
        assert is_symbolic_file(name) is False


def test_muscriptor_style_musicxml_infers_two_chords_per_bar_and_inversions(tmp_path: Path) -> None:
    # No chord symbols, no key signature — pure multi-instrument notes like muscriptor.kyutai.org
    bars = ["D A/C#", "Bm G", "D A", "G A", "D A/C#", "Bm G", "Em A", "D"]
    score = _build_muscriptor_style_band_score(
        bars, bpm=100.0, include_key_sig=False, include_chord_symbols=False
    )
    xml_path = tmp_path / "muscriptor_pop.musicxml"
    score.write("musicxml", fp=str(xml_path))

    profile = PROFILES.get("modern_pop")
    ir = extract_symbolic_ir(xml_path, "MuScriptor Pop", profile, tmp_path / "work")
    ANALYZERS.run_all(ir, profile)

    # All 4 tracks kept, lead vocal ordered first, polyphonic piano chords expanded
    roles = [t.role for t in ir.tracks]
    assert roles == ["vocal", "piano", "bass", "drums"]
    piano_track = next(t for t in ir.tracks if t.role == "piano")
    # 15 chord segments x >= 3 notes per block chord
    assert len(piano_track.notes) >= 45
    assert any(n.beat >= 3.0 for n in piano_track.notes)

    assert ir.metadata.global_key.label == "D major"
    assert ir.metadata.time_signature == "4/4"
    assert ir.timeline.meter_confidence == 1.0

    changes = ir.harmonic_events()
    assert any(c.beat == 3.0 for c in changes)
    assert any(c.symbol == "A/C#" and c.inversion == 1 and c.roman_numeral == "V⁶" for c in changes)

    # Score against exact ground truth using mir_eval
    beat_sec = 60.0 / 100.0
    segs: list[tuple[float, float, str]] = []
    t = 0.0
    for b in bars:
        parts = b.split()
        dur = (4.0 / len(parts)) * beat_sec
        for sym in parts:
            segs.append((round(t, 4), round(t + dur, 4), sym))
            t += dur
    ref = ReferenceAnnotation(
        chords=ChordAnnotation.from_segments(segs),
        beats=np.array([i * beat_sec for i in range(len(bars) * 4)]),
        downbeats=np.array([i * 4 * beat_sec for i in range(len(bars))]),
        beats_per_bar=4,
        pickup_beats=0,
        global_key="D major",
    )
    metrics = evaluate_ir(ir, ref)
    assert metrics["beat_f_measure"] == 1.0
    assert metrics["downbeat_f_measure"] == 1.0
    assert metrics["chord_root_overlap"] >= 0.95
    if "chord_majmin_inv" in metrics:
        assert metrics["chord_majmin_inv"] >= 0.95


def test_midi_modulation_and_secondary_dominants(tmp_path: Path) -> None:
    bars = [
        "C", "A7", "Dm", "G7", "C", "D7", "G", "G7",
        "C", "Am", "F", "G", "C", "Am", "Dm G7", "A7",
        "D", "Bm", "G", "A", "D", "Bm", "Em A7", "D",
    ]
    score = _build_muscriptor_style_band_score(
        bars, bpm=120.0, include_key_sig=False, include_chord_symbols=False
    )
    mid_path = tmp_path / "modulating_song.mid"
    score.write("midi", fp=str(mid_path))

    profile = PROFILES.get("modern_pop")
    ir = extract_symbolic_ir(mid_path, "Modulating MIDI", profile, tmp_path / "work")
    ANALYZERS.run_all(ir, profile)

    labels = [r.label for r in ir.key_regions]
    assert "C major" in labels and "D major" in labels
    assert any(f.type == "modulation" for f in ir.theory_findings)
    assert any(c.secondary_target for c in ir.harmonic_events())
    assert ir.metadata.bpm_global == 120.0


def test_musicxml_pickup_triple_meter_explicit_chords_and_rehearsal_marks(tmp_path: Path) -> None:
    bars = ["G", "G", "D/F#", "Em", "C", "D7", "G", "G"]
    score = _build_muscriptor_style_band_score(
        bars,
        bpm=132.0,
        time_sig="3/4",
        include_key_sig=True,
        key_tonic="G",
        include_chord_symbols=True,
        include_pickup=True,
        rehearsal_marks={1: "Verse", 5: "Chorus"},
    )
    xml_path = tmp_path / "waltz_pickup.musicxml"
    score.write("musicxml", fp=str(xml_path))

    profile = PROFILES.get("modern_pop")
    ir = extract_symbolic_ir(xml_path, "Waltz Pickup", profile, tmp_path / "work")
    ANALYZERS.run_all(ir, profile)

    assert ir.metadata.time_signature == "3/4"
    assert ir.timeline.beats_per_bar == 3
    assert ir.timeline.pickup_beats == 1
    assert ir.timeline.measures[0].number == 0 and ir.timeline.measures[0].is_pickup is True
    assert ir.metadata.global_key.label == "G major"
    assert ir.metadata.global_key.confidence == 1.0
    assert [s.label for s in ir.sections] == ["Verse", "Chorus"]
    # Explicit chord symbols preserve confidence=1.0 and slash inversion
    assert all(c.confidence == 1.0 for c in ir.harmony)
    assert any(c.symbol == "D/F#" and c.roman_numeral == "V⁶" for c in ir.harmony)
    # Bar 2 repeats G from bar 1 -> continuation or repeated explicit symbol cleanly handled
    assert ir.tracks[0].notes[0].lyric == "Oh"

    # Sheet music renders cleanly in every format
    for fmt in ("western", "jianpu", "guitar_tab", "dual_western_jianpu"):
        res = render_sheet_music(ir, fmt)  # type: ignore[arg-type]
        assert res.svg


def test_muscriptor_runner_parse_musicxml_preserves_polyphony_and_timestamps(tmp_path: Path) -> None:
    score = _build_muscriptor_style_band_score(["C G", "Am F"], bpm=120.0)
    xml_path = tmp_path / "poly.musicxml"
    score.write("musicxml", fp=str(xml_path))

    tracks = MuScriptorTranscriptionRunner._parse_musicxml(
        xml_path, measures=[], key=KeyInfo(tonic="C", mode="major")
    )
    piano = next(t for t in tracks if t.role == "piano")
    # Beat 3 of bar 1 at 120 BPM starts at 1.0s (not 0.0s!)
    assert any(abs(n.start_sec - 1.0) < 0.05 for n in piano.notes)
    # Multiple simultaneous notes on beat 1 (polyphonic chord preserved)
    beat1_notes = [n for n in piano.notes if n.measure == 1 and n.beat == 1.0]
    assert len(beat1_notes) >= 3


# ---------------------------------------------------------------------------
# End-to-end REST API, hybrid audio+score, bundle round-trip, and CLI
# ---------------------------------------------------------------------------


def _wait_project_done(client: TestClient, pid: str, timeout_s: float = 30.0) -> dict:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        data = client.get(f"/api/projects/{pid}").json()
        if data["status"] in {"draft_ready", "completed", "failed"}:
            return data
        time.sleep(0.05)
    raise AssertionError(f"Project {pid} timed out waiting for analysis")


def test_api_standalone_musicxml_hybrid_audio_and_bundle_roundtrip(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data", ai_mode="antigravity", stem_backend="lightweight_hpss")
    app = create_app(settings)

    score = _build_muscriptor_style_band_score(["G", "D", "Em", "C"], bpm=120.0)
    xml_path = tmp_path / "axis.musicxml"
    score.write("musicxml", fp=str(xml_path))
    xml_bytes = xml_path.read_bytes()

    wav_path = tmp_path / "axis_vocal.wav"
    _synthesize_vocal_wav(wav_path, duration_sec=4.0)
    wav_bytes = wav_path.read_bytes()

    with TestClient(app) as client:
        # Health advertises symbolic formats
        health = client.get("/api/health").json()
        assert ".musicxml" in health["supported_symbolic_formats"]
        assert ".mid" in health["supported_symbolic_formats"]

        # 1) Standalone MusicXML upload
        resp = client.post(
            "/api/projects",
            files={"file": ("axis.musicxml", xml_bytes, "application/vnd.recordare.musicxml+xml")},
            data={"title": "Symbolic Axis", "genre_profile": "modern_pop", "auto_analyze": "true"},
        )
        assert resp.status_code == 201
        proj = resp.json()
        assert proj["score_filename"] == "axis.musicxml"
        assert proj["audio_filename"] is None

        done = _wait_project_done(client, proj["id"])
        assert done["status"] == "draft_ready", done.get("error_message")

        ir = client.get(f"/api/projects/{proj['id']}/analysis").json()
        assert ir["metadata"]["global_key"]["tonic"] == "G"
        assert len(ir["tracks"]) == 4

        # Sheet music & essay work with zero invalid citations; audio returns 404 cleanly
        assert client.get(f"/api/projects/{proj['id']}/sheet-music?format=jianpu").status_code == 200
        essay = client.get(f"/api/projects/{proj['id']}/essay").json()
        assert essay["validation"]["invalid_count"] == 0
        assert client.get(f"/api/projects/{proj['id']}/audio").status_code == 404

        # Export & re-import .mvibe.zip preserves score_filename
        bundle_resp = client.get(f"/api/projects/{proj['id']}/bundle")
        assert bundle_resp.status_code == 200
        imp_resp = client.post(
            "/api/projects/import",
            files={"file": ("symbolic.mvibe.zip", bundle_resp.content, "application/zip")},
        )
        assert imp_resp.status_code == 201
        imported = imp_resp.json()
        assert imported["score_filename"] == "axis.musicxml"
        assert "mir" in imported["completed_stages"]

        # 2) Hybrid upload: audio + paired MuScriptor MusicXML
        hybrid_resp = client.post(
            "/api/projects",
            files={
                "file": ("axis_vocal.wav", wav_bytes, "audio/wav"),
                "score_file": ("axis.musicxml", xml_bytes, "application/vnd.recordare.musicxml+xml"),
            },
            data={"title": "Hybrid Axis", "genre_profile": "modern_pop", "auto_analyze": "true"},
        )
        assert hybrid_resp.status_code == 201
        hproj = hybrid_resp.json()
        assert hproj["audio_filename"] == "axis_vocal.wav"
        assert hproj["score_filename"] == "axis.musicxml"
        hdone = _wait_project_done(client, hproj["id"])
        assert hdone["status"] == "draft_ready", hdone.get("error_message")
        hir = client.get(f"/api/projects/{hproj['id']}/analysis").json()
        # Symbolic tracks preserved + vocal acoustics enriched from audio
        assert len(hir["tracks"]) == 4
        assert hir["vocal_analysis"]["present"] is True

        # 3) Attach score to an existing audio project via POST /api/projects/{id}/score
        attach_resp = client.post(
            f"/api/projects/{proj['id']}/score",
            files={"file": ("updated.musicxml", xml_bytes, "application/xml")},
            data={"reanalyze": "false"},
        )
        assert attach_resp.status_code == 200
        assert attach_resp.json()["score_filename"] == "updated.musicxml"

        # 4) Explicit audio_file + score_file without primary `file`, plus validation
        explicit_resp = client.post(
            "/api/projects",
            files={
                "audio_file": ("paired_song.wav", wav_bytes, "audio/wav"),
                "score_file": ("paired_score.musicxml", xml_bytes, "application/vnd.recordare.musicxml+xml"),
            },
            data={"genre_profile": "modern_pop", "auto_analyze": "false"},
        )
        assert explicit_resp.status_code == 201
        eproj = explicit_resp.json()
        assert eproj["title"] == "paired_song"
        assert eproj["audio_filename"] == "paired_song.wav"
        assert eproj["score_filename"] == "paired_score.musicxml"

        no_file_resp = client.post(
            "/api/projects",
            data={"genre_profile": "modern_pop", "auto_analyze": "false"},
        )
        assert no_file_resp.status_code == 400

        bad_audio_resp = client.post(
            "/api/projects",
            files={"audio_file": ("wrong.musicxml", xml_bytes, "application/xml")},
            data={"genre_profile": "modern_pop", "auto_analyze": "false"},
        )
        assert bad_audio_resp.status_code == 400


def test_cli_analyze_and_evaluate_with_symbolic_score(tmp_path: Path) -> None:
    score = _build_muscriptor_style_band_score(["G", "D", "Em", "C"], bpm=120.0)
    xml_path = tmp_path / "cli_axis.musicxml"
    score.write("musicxml", fp=str(xml_path))

    lab_path = tmp_path / "cli_axis.lab"
    lab_path.write_text("0.0 2.0 G:maj\n2.0 4.0 D:maj\n4.0 6.0 E:min\n6.0 8.0 C:maj\n", encoding="utf-8")

    out_dir = tmp_path / "cli_out"
    metrics_json = tmp_path / "metrics.json"
    runner = CliRunner()

    res1 = runner.invoke(cli_main, ["analyze", str(xml_path), "--output-dir", str(out_dir)])
    assert res1.exit_code == 0, res1.output
    assert (out_dir / "analysis.json").exists()
    assert "G major" in res1.output

    res2 = runner.invoke(
        cli_main,
        ["evaluate", "--score", str(xml_path), "--chords", str(lab_path), "--key", "G major", "--json-out", str(metrics_json)],
    )
    assert res2.exit_code == 0, res2.output
    metrics = json.loads(metrics_json.read_text(encoding="utf-8"))
    assert metrics["chord_root_overlap"] >= 0.95
    assert metrics["key_detected"] == "G major"


def test_compressed_mxl_and_compound_six_eight_meter(tmp_path: Path) -> None:
    score = _build_muscriptor_style_band_score(
        ["Am", "F", "C", "G"],
        bpm=108.0,
        time_sig="6/8",
        include_key_sig=False,
        include_chord_symbols=True,
    )
    mxl_path = tmp_path / "ballad_68.mxl"
    score.write("mxl", fp=str(mxl_path))

    profile = PROFILES.get("modern_pop")
    ir = extract_symbolic_ir(mxl_path, "Ballad 6/8", profile, tmp_path / "work")
    ANALYZERS.run_all(ir, profile)

    assert ir.metadata.time_signature == "6/8"
    assert len(ir.timeline.measures) == 4
    assert len(ir.harmony) == 4
    assert ir.harmony[0].symbol == "Am"
    assert render_sheet_music(ir, "jianpu").svg


def test_sqlite_migrates_legacy_db_without_score_filename(tmp_path: Path) -> None:
    import sqlite3

    from music_vibe.core.database import Database

    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        """
        CREATE TABLE projects (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            audio_filename TEXT,
            genre_profile TEXT NOT NULL DEFAULT 'modern_pop',
            ai_mode TEXT NOT NULL DEFAULT 'antigravity',
            status TEXT NOT NULL DEFAULT 'created',
            current_stage TEXT,
            progress REAL NOT NULL DEFAULT 0.0,
            error_message TEXT,
            completed_stages_json TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "INSERT INTO projects (id, title, audio_filename, created_at, updated_at) VALUES ('p1', 'Old', 'old.wav', '2026-01-01', '2026-01-01')"
    )
    conn.commit()
    conn.close()

    db = Database(db_path)
    p = db.get_project("p1")
    assert p is not None
    assert p.score_filename is None
    updated = db.update_project("p1", score_filename="migrated.musicxml")
    assert updated is not None and updated.score_filename == "migrated.musicxml"

