"""Sequential laptop-safe LocalPythonMIRRunner wiring Phase 2 real DSP/ML stages."""

from __future__ import annotations

import gc
import json
from pathlib import Path
from typing import Literal

from music_vibe.mir.audio_prep import prepare_audio
from music_vibe.mir.base import ProgressCallback
from music_vibe.mir.chords import recognize_chords_and_key
from music_vibe.mir.rhythm_form import extract_rhythm_and_timeline, segment_form
from music_vibe.mir.stems import run_stem_separation
from music_vibe.mir.transcription import run_transcription
from music_vibe.mir.vocal_acoustics import analyze_vocal_stem
from music_vibe.profiles.base import GenreProfile
from music_vibe.theory.ir import MusicalIR, TrackMetadata, VocalAnalysis


class LocalPythonMIRRunner:
    """Real Phase 2 sequential local MIR pipeline (laptop RAM-safe).

    Executes:
      1. Audio decode & peak normalization (ffmpeg / librosa)
      2. Sequential stem separation (Demucs subprocess or lightweight CPU HPSS) + VAD vocal check
      3. Beat, tempo, swing ratio, meter (3/4 vs 4/4), downbeat/pickup and measure grid
      4. Beat-level chord recognition (inversions, confidences) + global key + local key regions
      5. Structural form segmentation (Intro/Verse/Chorus/Bridge or Jazz Head/Solo)
      6. Multi-instrument / lead transcription (MuScriptor or lightweight CPU F0 + MusicXML/TAB)
      7. Conditional Tier 1 vocal acoustics (pitch accuracy, FFT vibrato, range, dynamics)
    """

    name = "local_python_mir_v2"

    def __init__(
        self,
        *,
        stem_backend: Literal["auto", "demucs", "lightweight_hpss"] = "auto",
        transcription_backend: Literal["auto", "muscriptor", "basic_pitch", "lightweight_f0"] = "auto",
        muscriptor_model_size: Literal["small", "medium", "large"] = "small",
    ) -> None:
        self.stem_backend = stem_backend
        self.transcription_backend = transcription_backend
        self.muscriptor_model_size = muscriptor_model_size

    def extract(
        self,
        audio_path: Path,
        title: str,
        profile: GenreProfile,
        work_dir: Path,
        on_progress: ProgressCallback | None = None,
    ) -> MusicalIR:
        def emit(stage: str, pct: float, msg: str) -> None:
            if on_progress:
                on_progress(stage, pct, msg)

        emit("audio_prep", 0.10, f"Decoding & normalizing {audio_path.name}")
        prepared = prepare_audio(audio_path, work_dir)
        gc.collect()

        emit("stem_separation", 0.28, f"Separating stems ({self.stem_backend}) & checking vocal activity")
        stems = run_stem_separation(prepared, work_dir, profile, backend=self.stem_backend)
        gc.collect()

        emit("beats_and_tempo", 0.44, "Tracking beats, tempo, swing ratio, and measure grid")
        bpm, feel, timeline = extract_rhythm_and_timeline(prepared, stems.drums_path, profile)

        emit("chords_and_key", 0.62, f"Recognizing beat-level {profile.chord_vocabulary} chords and key regions")
        key_info, harmony, key_regions = recognize_chords_and_key(prepared, stems, timeline, profile)
        for m in timeline.measures:
            region = next((r for r in key_regions if r.start_measure <= m.number <= r.end_measure), None)
            m.key = region.label if region else key_info.label

        emit("form_segmentation", 0.72, "Segmenting musical form and visual focus sections")
        sections = segment_form(prepared, timeline.measures, profile, has_vocals=stems.has_vocals)

        emit("transcription", 0.84, f"Transcribing notes & MusicXML ({self.transcription_backend}, grid={profile.quantize_grid})")
        transcription = run_transcription(
            prepared=prepared,
            stems=stems,
            measures=timeline.measures,
            bpm=bpm,
            key=key_info,
            profile=profile,
            title=title,
            work_dir=work_dir,
            backend=self.transcription_backend,
            muscriptor_model_size=self.muscriptor_model_size,
        )
        gc.collect()

        # Conditional Tier 1 vocal acoustics (skipped automatically on instrumentals)
        vocal_analysis = VocalAnalysis(present=False)
        if stems.has_vocals and profile.vocal_analysis_mode != "off":
            emit("vocal_acoustics", 0.94, "Extracting vocal intonation, vibrato, range & dynamics")
            candidate_vocal = analyze_vocal_stem(
                stems.vocals_path,
                timeline.measures,
                sr=prepared.sample_rate,
                has_vocals=True,
            )
            # Under lightweight bandpass HPSS (without neural Demucs), conditional profiles like Jazz
            # require real singing-voice evidence (vibrato or vocal-formant spectral centroid >= 520 Hz)
            # so low-centroid instrumental piano/brass comping is not misclassified as singing.
            has_vibrato_event = any(e.technique == "sustained_vibrato" for e in candidate_vocal.events)
            peak_centroids = [
                float(e.metrics.get("spectral_centroid_hz", 0.0))
                for e in candidate_vocal.events
                if "spectral_centroid_hz" in e.metrics
            ]
            max_centroid = max(peak_centroids, default=0.0)
            if (
                stems.backend_used == "lightweight_hpss"
                and profile.vocal_analysis_mode == "conditional"
                and candidate_vocal.overall_summary is not None
                and candidate_vocal.overall_summary.vibrato_avg_rate_hz <= 0.0
                and not has_vibrato_event
                and max_centroid < 520.0
            ):
                vocal_analysis = VocalAnalysis(present=False)
                for sec in sections:
                    if sec.recommended_visual_focus == "vocal_performance":
                        sec.recommended_visual_focus = profile.default_visual_focus
            else:
                vocal_analysis = candidate_vocal
            gc.collect()

        # Per-section arrangement analysis across all separated stems (Demucs 4/6-stem or HPSS)
        from music_vibe.mir.arrangement import extract_arrangement_from_stems

        emit("arrangement", 0.97, "Analyzing per-section stem activity, density, and register")
        arrangement = extract_arrangement_from_stems(
            stems,
            sections,
            timeline.measures,
            sr=prepared.sample_rate,
            has_vocals=vocal_analysis.present,
        )
        gc.collect()

        # Persist backend provenance metadata inside mir/ for .mvibe.zip reproducibility
        provenance = {
            "mir_runner": self.name,
            "stem_backend": stems.backend_used,
            "transcription_backend": transcription.backend_used,
            "vocal_presence_score": stems.vocal_presence_score,
            "has_vocals": vocal_analysis.present,
            "arrangement_source": arrangement.source,
            "arrangement_roles": arrangement.detected_roles,
            "musicxml": transcription.musicxml_path.name,
        }
        (work_dir / "mir" / "mir_backends.json").write_text(json.dumps(provenance, indent=2), encoding="utf-8")

        emit("mir_complete", 1.0, f"MIR complete ({stems.backend_used} + {transcription.backend_used})")

        return MusicalIR(
            metadata=TrackMetadata(
                title=title,
                duration_sec=prepared.duration_sec,
                genre_profile=profile.id,
                has_vocals=vocal_analysis.present,
                has_guitar=stems.has_guitar,
                bpm_global=bpm,
                time_signature=f"{timeline.beats_per_bar}/4",
                feel=feel,
                global_key=key_info,
            ),
            timeline=timeline,
            sections=sections,
            tracks=transcription.tracks,
            harmony=harmony,
            key_regions=key_regions,
            vocal_analysis=vocal_analysis,
            arrangement=arrangement,
        )
