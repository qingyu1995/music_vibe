import React from "react";
import { Composition, type CalculateMetadataFunction } from "remotion";
import {
  MusicVibeComposition,
  type MusicVibeCompositionProps,
} from "./MusicVibeComposition";
import { buildCompositeTimeline } from "./timeline";

const DEFAULT_PROPS: MusicVibeCompositionProps = {
  projectId: "preview",
  analysis: {
    schema_version: "1.1",
    metadata: {
      title: "Music Vibe 4K Preview",
      duration_sec: 12,
      genre_profile: "modern_pop",
      has_vocals: true,
      has_guitar: true,
      bpm_global: 116,
      time_signature: "4/4",
      feel: { type: "straight", swing_ratio: 0.5 },
      global_key: { tonic: "G", mode: "major" },
    },
    sections: [
      {
        id: "sec_1",
        label: "Chorus",
        start_measure: 1,
        end_measure: 4,
        start_sec: 0,
        end_sec: 12,
        recommended_visual_focus: "chord_voicing",
      },
    ],
    progressions: [
      {
        id: "prog_1",
        label: "Pop Axis Loop (I–V–vi–IV)",
        measure_range: [1, 4],
        roman_sequence: ["I", "V", "vi", "IV"],
        chord_ids: ["ch_1", "ch_2", "ch_3", "ch_4"],
      },
    ],
    harmony: [
      {
        id: "ch_1",
        measure: 1,
        beat: 1,
        start_sec: 0,
        end_sec: 3,
        symbol: "G",
        root: "G",
        quality: "major",
        pitch_classes: ["G", "B", "D"],
        roman_numeral: "I",
        key_context: "G major",
        progression_id: "prog_1",
        progression_index: 0,
        function: "tonic",
        recommended_scale: "G Ionian",
      },
      {
        id: "ch_2",
        measure: 2,
        beat: 1,
        start_sec: 3,
        end_sec: 6,
        symbol: "D",
        root: "D",
        quality: "major",
        pitch_classes: ["D", "F#", "A"],
        roman_numeral: "V",
        key_context: "G major",
        progression_id: "prog_1",
        progression_index: 1,
        function: "dominant",
        recommended_scale: "D Mixolydian",
      },
      {
        id: "ch_3",
        measure: 3,
        beat: 1,
        start_sec: 6,
        end_sec: 9,
        symbol: "Em7",
        root: "E",
        quality: "minor7",
        pitch_classes: ["E", "G", "B", "D"],
        roman_numeral: "vi7",
        key_context: "G major",
        progression_id: "prog_1",
        progression_index: 2,
        function: "tonic_parallel",
        recommended_scale: "E Aeolian",
      },
      {
        id: "ch_4",
        measure: 4,
        beat: 1,
        start_sec: 9,
        end_sec: 12,
        symbol: "C",
        root: "C",
        quality: "major",
        pitch_classes: ["C", "E", "G"],
        roman_numeral: "IV",
        key_context: "G major",
        progression_id: "prog_1",
        progression_index: 3,
        function: "subdominant",
        recommended_scale: "C Lydian",
      },
    ],
    tracks: [],
    vocal_analysis: { present: true, events: [] },
    theory_findings: [],
  },
  draft: {
    version: "1.0",
    video_config: {
      resolution: "3840x2160",
      fps: 30,
      theme: "warm_studio",
      default_notation_mode: "jianpu",
      show_progression_strip: true,
      show_roman_numerals: true,
      show_chord_scales: true,
      show_vocal_hud: true,
    },
    scenes: [
      {
        id: "scene_1",
        section_id: "sec_1",
        title: "Chorus",
        start_measure: 1,
        end_measure: 4,
        start_sec: 0,
        end_sec: 12,
        notation_mode: "jianpu",
        visual_focus: "chord_voicing",
        progression_label: "Pop Axis Loop (I–V–vi–IV)",
      },
    ],
    callouts: [],
    qa_comparisons: [],
  },
  sheets: {},
};

const calculateMetadata: CalculateMetadataFunction<MusicVibeCompositionProps> = ({ props }) => {
  const fps = props.draft.video_config.fps || 30;
  const is1080 = props.draft.video_config.resolution === "1920x1080";
  const baseDur = props.analysis.metadata.duration_sec || 12;
  const introDur = props.draft.video_config.intro_duration_sec ?? 0;
  const outroDur = props.draft.video_config.outro_duration_sec ?? 0;
  const qaPlacement = props.draft.video_config.qa_placement ?? "after_music";
  const qaIntroDur = props.draft.video_config.qa_intro_duration_sec ?? 2.6;
  const { totalDurationSec } = buildCompositeTimeline(
    baseDur,
    props.draft.qa_comparisons,
    introDur,
    outroDur,
    qaPlacement,
    qaIntroDur
  );
  return {
    width: is1080 ? 1920 : 3840,
    height: is1080 ? 1080 : 2160,
    fps,
    durationInFrames: Math.max(fps, Math.ceil(totalDurationSec * fps)),
  };
};

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="MusicVibe4K"
      component={MusicVibeComposition}
      durationInFrames={360}
      fps={30}
      width={3840}
      height={2160}
      defaultProps={DEFAULT_PROPS}
      calculateMetadata={calculateMetadata}
    />
  );
};
