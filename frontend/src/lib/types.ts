export type VisualFocusMode =
  | "melody_contour"
  | "chord_voicing"
  | "rhythm_tempo"
  | "vocal_performance"
  | "instrument_spotlight";

export type NotationFormat =
  | "western"
  | "jianpu"
  | "guitar_tab"
  | "dual_western_jianpu"
  | "dual_western_tab";

export interface HealthInfo {
  status: string;
  version: string;
  deployment_mode: string;
  ai_mode: string;
  default_language?: "en" | "zh";
  supported_languages?: string[];
  active_llm_provider: string;
  mir_runner?: string;
  vocal_critic_backend?: string;
  optional_ml_available?: {
    demucs: boolean;
    muscriptor: boolean;
    basic_pitch: boolean;
  };
  supported_symbolic_formats?: string[];
  max_concurrent_jobs: number;
  registered_profiles: string[];
  registered_analyzers: string[];
}

export interface GenreProfileInfo {
  id: string;
  display_name: string;
  description: string;
  quantize_grid: number;
  swing_expected: boolean;
  chord_vocabulary: string;
  vocal_analysis_mode: string;
  default_notation: NotationFormat;
  supported_notations: NotationFormat[];
  default_visual_focus: VisualFocusMode;
  essay_focus_points: string[];
}

export interface ProjectRecord {
  id: string;
  title: string;
  audio_filename: string | null;
  score_filename?: string | null;
  genre_profile: string;
  ai_mode: string;
  language?: "en" | "zh";
  status: string;
  current_stage: string | null;
  progress: number;
  error_message: string | null;
  completed_stages: string[];
  created_at: string;
  updated_at: string;
}

export interface ChordEvent {
  id: string;
  measure: number;
  beat: number;
  start_sec: number;
  end_sec: number;
  symbol: string;
  root: string;
  quality: string;
  pitch_classes: string[];
  roman_numeral: string;
  key_context: string;
  progression_id: string | null;
  progression_index: number | null;
  function: string;
  jazz_tags?: string[];
  recommended_scale: string | null;
  bass?: string | null;
  duration_beats?: number | null;
  /** 0 = root position, 1/2/3 = 3rd/5th/7th in the bass, null = non-chord-tone bass */
  inversion?: number | null;
  /** Tonicized target of an applied chord, e.g. "V" for V7/V */
  secondary_target?: string | null;
  /** Re-statement of a chord held over the barline (skip for harmonic analysis) */
  is_continuation?: boolean;
  confidence?: number | null;
}

export interface KeyRegion {
  start_measure: number;
  end_measure: number;
  start_sec: number;
  end_sec: number;
  tonic: string;
  mode: string;
  confidence?: number | null;
}

export interface ProgressionInfo {
  id: string;
  label: string;
  measure_range: [number, number];
  roman_sequence: string[];
  chord_ids: string[];
  loop_count?: number;
  pattern_length?: number | null;
}

export interface SectionInfo {
  id: string;
  label: string;
  start_measure: number;
  end_measure: number;
  start_sec: number;
  end_sec: number;
  recommended_visual_focus: VisualFocusMode;
  form_letter?: string;
  phrase_structure?: string | null;
  cadence_type?: string | null;
  repeats_section_id?: string | null;
}

export interface MotifOccurrence {
  measure_range: [number, number];
  start_sec: number;
  end_sec: number;
  variation: "exact" | "transposed" | "sequence" | "inversion" | "rhythmic_variation";
  transpose_semitones: number;
}

export interface MotifInfo {
  id: string;
  label: string;
  intervals: number[];
  rhythm_ratios: number[];
  pitch_names: string[];
  occurrences: MotifOccurrence[];
}

export interface BeatEvent {
  index: number;
  time_sec: number;
  measure: number;
  beat_in_measure: number;
  is_downbeat: boolean;
}

export interface MeasureInfo {
  number: number;
  start_sec: number;
  end_sec: number;
  time_signature?: string;
  key?: string;
  is_pickup?: boolean;
}

export interface NoteEvent {
  id: string;
  midi: number;
  pitch_name: string;
  jianpu?: { degree: string; accidental: string; octave_shift: number } | null;
  guitar_tab?: { string: number; fret: number } | null;
  measure: number;
  beat: number;
  duration_beats: number;
  start_sec: number;
  end_sec: number;
  chord_relation?: string | null;
  lyric?: string | null;
}

export interface TrackNotes {
  id: string;
  role: string;
  instrument: string;
  notes: NoteEvent[];
}

export interface VocalAnalysis {
  present: boolean;
  range?: { low: string; high: string; tessitura: string } | null;
  overall_summary?: {
    pitch_accuracy_score: number;
    vibrato_avg_rate_hz: number;
    dynamic_range_db: number;
    critic_backend: string;
  } | null;
  events: Array<{
    id: string;
    measure_range: [number, number];
    time_range: [number, number];
    technique: string;
    metrics: Record<string, unknown>;
    critique: string;
  }>;
}

export interface InstrumentLayerSummary {
  role: string;
  instrument: string;
  source?: "symbolic" | "audio_stem" | "hybrid";
  active: boolean;
  activity_ratio: number;
  energy_db?: number | null;
  note_density_per_bar?: number | null;
  onset_density_per_bar?: number | null;
  polyphony_avg?: number | null;
  register_low?: string | null;
  register_high?: string | null;
  spectral_centroid_hz?: number | null;
  pattern_role?: string;
}

export interface SectionArrangement {
  section_id: string;
  section_label: string;
  measure_range: [number, number];
  time_range: [number, number];
  active_layers: string[];
  entered_layers: string[];
  exited_layers: string[];
  density_score: number;
  texture: "sparse" | "medium" | "dense" | "breakdown" | "climax";
  layers: InstrumentLayerSummary[];
}

export interface ArrangementAnalysis {
  source: "none" | "audio_stems" | "symbolic_tracks" | "hybrid";
  detected_roles: string[];
  layers_overall: InstrumentLayerSummary[];
  sections: SectionArrangement[];
  energy_arc: number[];
}

export interface MusicalIR {
  schema_version: string;
  metadata: {
    title: string;
    duration_sec: number;
    genre_profile: string;
    has_vocals: boolean;
    has_guitar: boolean;
    bpm_global: number;
    time_signature: string;
    feel: { type: string; swing_ratio: number };
    global_key: { tonic: string; mode: string; confidence?: number | null };
  };
  timeline?: {
    beats?: BeatEvent[];
    measures?: MeasureInfo[];
    beats_per_bar?: number;
    pickup_beats?: number;
    meter_confidence?: number | null;
    downbeat_confidence?: number | null;
  };
  key_regions?: KeyRegion[];
  sections: SectionInfo[];
  progressions: ProgressionInfo[];
  motifs?: MotifInfo[];
  harmony: ChordEvent[];
  tracks: TrackNotes[];
  vocal_analysis: VocalAnalysis;
  arrangement?: ArrangementAnalysis;
  theory_findings: Array<{
    id: string;
    category: string;
    type: string;
    importance: number;
    measure_range: [number, number];
    time_range: [number, number];
    recommended_visual_focus: VisualFocusMode;
    summary: string;
  }>;
}

export type SceneLayoutMode =
  | "piano_roll_spotlight"
  | "arrangement_daw"
  | "score_spotlight"
  | "studio_split";

export interface SceneSegment {
  id: string;
  section_id: string | null;
  title: string;
  start_measure: number;
  end_measure: number;
  start_sec: number;
  end_sec: number;
  notation_mode: NotationFormat;
  visual_focus: VisualFocusMode;
  layout_mode?: SceneLayoutMode;
  progression_label: string | null;
}

export interface CalloutItem {
  id: string;
  start_sec: number;
  end_sec: number;
  anchor_measure: number;
  category: string;
  title: string;
  body: string;
  badge?: string | null;
  highlight_measures: number[];
}

export interface QAComparisonOption {
  label: string;
  chord_symbol: string;
  pitch_classes: string[];
  audio_clip_path?: string | null;
  voicing_style?: "default" | "close" | "open_spread" | "shell" | "quartal" | "power" | "arpeggio";
  bass_pattern?: "default" | "whole_note" | "half_note" | "walking" | "octave_pulse" | "pedal" | "syncopated" | "none";
  rhythm_style?: "default" | "sustained_pad" | "pop_syncopated" | "jazz_swing" | "arpeggio_8th" | "bossa" | "staccato_chop";
  arrangement_mode?: "default" | "full" | "no_melody" | "bass_and_melody" | "chords_only" | "octave_up" | "octave_down";
  pedal_bass?: string | null;
}

export interface QAComparisonSegment {
  id: string;
  anchor_measure: number;
  trigger_sec: number;
  what_if_type?: "chord_swap" | "voicing" | "bass_line" | "rhythm" | "re_orchestration";
  question: string;
  explanation: string;
  original: QAComparisonOption;
  alternative: QAComparisonOption;
  duration_sec: number;
}

export interface StoryboardDraft {
  version: string;
  video_config: {
    resolution: "3840x2160" | "1920x1080";
    fps: 30 | 60;
    theme: "warm_studio" | "midnight_studio" | "concert_ivory";
    language?: "en" | "zh";
    default_notation_mode: NotationFormat;
    show_progression_strip: boolean;
    show_roman_numerals: boolean;
    show_chord_scales: boolean;
    show_vocal_hud: boolean;
    intro_duration_sec?: number;
    outro_duration_sec?: number;
    qa_placement?: "after_music" | "inline";
    qa_intro_duration_sec?: number;
    hook_tagline?: string | null;
    takeaways?: string[];
  };
  scenes: SceneSegment[];
  callouts: CalloutItem[];
  qa_comparisons: QAComparisonSegment[];
}

export interface StoryboardValidationReport {
  valid: boolean;
  scene_count: number;
  callout_count: number;
  qa_insert_count: number;
  base_duration_sec: number;
  effective_duration_sec: number;
  warnings: string[];
}

export interface VideoRenderStatus {
  status: "idle" | "queued" | "rendering" | "completed" | "failed";
  job_id?: string | null;
  resolution: "3840x2160" | "1920x1080";
  fps: 30 | 60;
  encoder: string;
  engine: string;
  progress: number;
  message: string;
  output_filename?: string | null;
  file_size_bytes?: number | null;
  duration_sec?: number | null;
  error?: string | null;
}

export interface MeasureBox {
  measure: number;
  start_sec: number;
  end_sec: number;
  x: number;
  y: number;
  width: number;
  height: number;
  system_index: number;
}

export interface NoteBox {
  note_id: string;
  measure: number;
  start_sec: number;
  end_sec: number;
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface ScoreGeometry {
  width: number;
  height: number;
  measures: MeasureBox[];
  notes: NoteBox[];
}

export interface SheetMusicResult {
  format: NotationFormat;
  engine: string;
  svg: string;
  geometry: ScoreGeometry;
  chord_diagrams_count: number;
}

export interface CitationRef {
  token: string;
  start_measure: number;
  end_measure: number;
  start_sec: number;
  end_sec: number;
  valid: boolean;
  chords: string[];
  roman_numerals: string[];
  reason?: string | null;
}

export interface ScoreExcerpt {
  id: string;
  title: string;
  start_measure: number;
  end_measure: number;
  start_sec: number;
  end_sec: number;
  notation_format: NotationFormat;
  svg: string;
  caption: string;
}

export interface EssaySection {
  id: string;
  title: string;
  level: number;
  body_markdown: string;
  citations: CitationRef[];
  excerpt_id: string | null;
}

export interface CitationValidationReport {
  total_citations: number;
  valid_count: number;
  invalid_count: number;
  grounded_ratio: number;
  warnings: string[];
}

export interface HydratedEssay {
  project_id: string;
  title: string;
  genre_profile: string;
  depth: string;
  provider: string;
  language?: "en" | "zh";
  markdown: string;
  sections: EssaySection[];
  citations: CitationRef[];
  excerpts: ScoreExcerpt[];
  validation: CitationValidationReport;
}
