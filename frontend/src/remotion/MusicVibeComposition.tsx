import React, { useMemo } from "react";
import {
  AbsoluteFill,
  Audio,
  Sequence,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import type {
  ChordEvent,
  MusicalIR,
  NotationFormat,
  SceneLayoutMode,
  SheetMusicResult,
  StoryboardDraft,
} from "../lib/types";
import {
  DAWArrangementStage,
  KineticCalloutToast,
  PianoRollVoiceLeadingStage,
  ScoreSpotlightStage,
  TakeawayOutroScene,
  TitleHookScene,
} from "./CinematicScenes";
import { QAComparisonOverlay } from "./QAComparisonOverlay";
import {
  VIDEO_THEMES,
  buildCompositeTimeline,
  computeBeatPulse,
  formatClock,
  lookupCompositeTime,
} from "./timeline";
import { DynamicFocusPanel } from "./visualizers";

export type MusicVibeCompositionProps = {
  projectId: string;
  analysis: MusicalIR;
  draft: StoryboardDraft;
  sheets: Partial<Record<NotationFormat, SheetMusicResult>>;
  audioUrl?: string | null;
  qaAudioUrls?: Record<string, { a?: string; b?: string }>;
  effectiveDurationSec?: number;
};

const VISUAL_FOCUS_TITLES: Record<string, { en: string; zh: string }> = {
  melody_contour: { en: "MELODY CONTOUR", zh: "旋律走向" },
  chord_voicing: { en: "CHORD VOICING", zh: "和弦声部" },
  rhythm_tempo: { en: "RHYTHM & GROOVE", zh: "节奏律动" },
  vocal_performance: { en: "VOCAL PERFORMANCE", zh: "人声表现" },
  instrument_spotlight: { en: "INSTRUMENT SPOTLIGHT", zh: "乐器聚焦" },
};

const NOTATION_TITLES: Record<string, { en: string; zh: string }> = {
  western: { en: "Western Staff", zh: "五线谱" },
  jianpu: { en: "Jianpu (简谱)", zh: "简谱 (Jianpu)" },
  guitar_tab: { en: "Guitar TAB", zh: "吉他六线谱 (TAB)" },
  dual_western_jianpu: { en: "Dual: Western + Jianpu", zh: "双谱：五线谱 + 简谱" },
  dual_western_tab: { en: "Dual: Western + TAB", zh: "双谱：五线谱 + 吉他谱" },
};

const LAYOUT_BADGE: Record<SceneLayoutMode, { en: string; zh: string }> = {
  piano_roll_spotlight: { en: "PIANO ROLL · VOICE LEADING", zh: "钢琴卷帘 · 声部进行" },
  arrangement_daw: { en: "DAW · MULTI-TRACK", zh: "编曲拉片 · 多轨分层" },
  score_spotlight: { en: "SCORE · SPOTLIGHT", zh: "乐谱聚焦 · 记谱视图" },
  studio_split: { en: "STUDIO SPLIT", zh: "双栏视图" },
};

export const MusicVibeComposition: React.FC<MusicVibeCompositionProps> = ({
  analysis,
  draft,
  sheets,
  audioUrl,
  qaAudioUrls = {},
}) => {
  const frame = useCurrentFrame();
  const { fps, width } = useVideoConfig();
  const scale = width / 1920;

  const isZh = draft.video_config.language === "zh";
  const langKey = isZh ? "zh" : "en";
  const theme = VIDEO_THEMES[draft.video_config.theme] ?? VIDEO_THEMES.midnight_studio;
  const baseDuration = Math.max(1, analysis.metadata.duration_sec || 10);
  const introDur = draft.video_config.intro_duration_sec ?? 0;
  const outroDur = draft.video_config.outro_duration_sec ?? 0;

  const composite = useMemo(
    () => buildCompositeTimeline(baseDuration, draft.qa_comparisons, introDur, outroDur),
    [baseDuration, draft.qa_comparisons, introDur, outroDur]
  );

  const videoSec = frame / Math.max(1, fps);
  const lookup = lookupCompositeTime(videoSec, composite.segments, baseDuration);
  const musicSec = lookup.musicSec;

  const { pulse: beatPulse, isDownbeat } = computeBeatPulse(
    musicSec,
    analysis.timeline?.beats,
    analysis.metadata.bpm_global
  );

  // Locate active scene, chord, callout, progression, and arrangement energy
  const activeScene =
    draft.scenes.find((s) => musicSec >= s.start_sec && musicSec <= s.end_sec) ??
    draft.scenes[0] ??
    null;

  const activeChord: ChordEvent | null =
    analysis.harmony.find((c) => musicSec >= c.start_sec && musicSec < c.end_sec) ??
    (analysis.harmony.length > 0 && musicSec < analysis.harmony[0].start_sec
      ? analysis.harmony[0]
      : analysis.harmony[analysis.harmony.length - 1]) ??
    null;

  const activeMeasure = activeChord?.measure ?? activeScene?.start_measure ?? 1;

  const activeCallout =
    lookup.mode === "music"
      ? (draft.callouts.find((c) => musicSec >= c.start_sec && musicSec <= c.end_sec) ?? null)
      : null;

  const activeProgression =
    (activeChord?.progression_id
      ? analysis.progressions.find((p) => p.id === activeChord.progression_id)
      : null) ??
    analysis.progressions.find(
      (p) => activeMeasure >= p.measure_range[0] && activeMeasure <= p.measure_range[1]
    ) ??
    null;

  const progressionChords: ChordEvent[] = useMemo(() => {
    if (activeProgression) {
      const list = activeProgression.chord_ids
        .map((cid) => analysis.harmony.find((c) => c.id === cid))
        .filter((c): c is ChordEvent => Boolean(c));
      if (list.length > 0) return list;
    }
    const idx = activeChord ? analysis.harmony.findIndex((c) => c.id === activeChord.id) : 0;
    const windowStart = Math.max(0, Math.floor(Math.max(0, idx) / 4) * 4);
    return analysis.harmony.slice(windowStart, windowStart + 4);
  }, [activeProgression, activeChord, analysis.harmony]);

  // Select active layout mode (defaults to flagship Piano-Roll & Voice-Leading spotlight!)
  const layoutMode: SceneLayoutMode = activeScene?.layout_mode ?? "piano_roll_spotlight";

  // Smooth Vox-style scene entrance spring + subtle camera-blur cut on section change
  const sceneElapsedSec = Math.max(0, musicSec - (activeScene?.start_sec ?? 0));
  const sceneSpr = spring({
    frame: Math.round(sceneElapsedSec * fps),
    fps,
    config: { damping: 18, stiffness: 160, mass: 0.85 },
  });
  const sceneScale = interpolate(sceneSpr, [0, 1], [0.984, 1]);
  const sceneBlur = interpolate(sceneElapsedSec, [0, 0.28], [5, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const sceneOpacity = interpolate(sceneElapsedSec, [0, 0.22], [0.45, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // Energy-reactive ambient studio lighting (subtle warmth intensifies from Verse -> Climax)
  const activeSecArr =
    analysis.arrangement?.sections.find((s) => s.section_id === activeScene?.section_id) ?? null;
  const energyLevel = activeSecArr?.density_score ?? 0.55;
  const ambientGlowOpacity = 0.1 + energyLevel * 0.14 + beatPulse * 0.04;

  // Select SVG sheet for score spotlight / studio split
  const desiredFormat: NotationFormat =
    activeScene?.notation_mode ?? draft.video_config.default_notation_mode ?? "jianpu";
  const activeSheet: SheetMusicResult | null =
    sheets[desiredFormat] ??
    sheets[draft.video_config.default_notation_mode] ??
    Object.values(sheets).find((s): s is SheetMusicResult => Boolean(s)) ??
    null;

  const keyLabel = `${analysis.metadata.global_key.tonic} ${analysis.metadata.global_key.mode}`;
  const focusMode = activeScene?.visual_focus ?? "melody_contour";
  const sansFont = '"PingFang SC", "Noto Sans SC", "Microsoft YaHei", system-ui, -apple-system, sans-serif';
  const serifFont = 'Georgia, "Songti SC", "Noto Serif SC", "PingFang SC", serif';

  return (
    <AbsoluteFill style={{ backgroundColor: theme.bg, overflow: "hidden" }}>
      {/* Audio Tracks: Synchronized music segments + Q&A A/B audio inserts */}
      {audioUrl &&
        composite.segments.map((seg) => {
          if (seg.kind === "intro" || seg.kind === "outro") return null;
          const fromFrame = Math.round(seg.videoStart * fps);
          const durFrames = Math.max(1, Math.round((seg.videoEnd - seg.videoStart) * fps));
          if (seg.kind === "music") {
            return (
              <Sequence key={seg.id} from={fromFrame} durationInFrames={durFrames}>
                <Audio
                  src={audioUrl}
                  startFrom={Math.round(seg.musicStart * fps)}
                  endAt={Math.round(seg.musicEnd * fps) + 1}
                />
              </Sequence>
            );
          }

          const urls = qaAudioUrls[seg.qa.id];
          if (!urls) return null;
          const segDur = seg.videoEnd - seg.videoStart;
          const aStartFrame = fromFrame + Math.round(segDur * 0.16 * fps);
          const aDurFrames = Math.max(1, Math.round(segDur * 0.34 * fps));
          const bStartFrame = fromFrame + Math.round(segDur * 0.5 * fps);
          const bDurFrames = Math.max(1, Math.round(segDur * 0.34 * fps));

          return (
            <React.Fragment key={seg.id}>
              {urls.a && (
                <Sequence from={aStartFrame} durationInFrames={aDurFrames}>
                  <Audio src={urls.a} />
                </Sequence>
              )}
              {urls.b && (
                <Sequence from={bStartFrame} durationInFrames={bDurFrames}>
                  <Audio src={urls.b} />
                </Sequence>
              )}
            </React.Fragment>
          );
        })}

      {/* Resolution-Independent 1920×1080 Vector Layout Scaled Crisp to 4K (3840×2160) */}
      <div
        style={{
          width: 1920,
          height: 1080,
          transform: `scale(${scale})`,
          transformOrigin: "top left",
          color: theme.ink,
          fontFamily: sansFont,
          boxSizing: "border-box",
          position: "relative",
          overflow: "hidden",
        }}
      >
        {/* Dynamic Energy-Reactive Ambient Studio Backdrop */}
        {theme.isDark && (
          <div
            style={{
              position: "absolute",
              inset: 0,
              background:
                layoutMode === "arrangement_daw"
                  ? `radial-gradient(ellipse 65% 55% at 72% 20%, rgba(56, 189, 248, ${ambientGlowOpacity.toFixed(3)}), transparent 70%), radial-gradient(ellipse 60% 50% at 20% 85%, rgba(245, 158, 11, ${(ambientGlowOpacity * 0.8).toFixed(3)}), transparent 68%)`
                  : `radial-gradient(ellipse 70% 55% at 35% 18%, rgba(245, 158, 11, ${ambientGlowOpacity.toFixed(3)}), transparent 72%), radial-gradient(ellipse 55% 50% at 85% 82%, rgba(167, 139, 250, ${(ambientGlowOpacity * 0.7).toFixed(3)}), transparent 70%)`,
              pointerEvents: "none",
            }}
          />
        )}

        {/* CHAPTER 1: TITLE HOOK INTRO */}
        {lookup.mode === "intro" && (
          <TitleHookScene
            ir={analysis}
            scenes={draft.scenes}
            hookTagline={draft.video_config.hook_tagline}
            localSec={lookup.localSec ?? 0}
            totalSec={lookup.segmentDur ?? Math.max(1, introDur)}
            fps={fps}
            theme={theme}
            isZh={isZh}
          />
        )}

        {/* CHAPTER 3: TAKEAWAY RECAP OUTRO */}
        {lookup.mode === "outro" && (
          <TakeawayOutroScene
            ir={analysis}
            takeaways={draft.video_config.takeaways ?? []}
            localSec={lookup.localSec ?? 0}
            fps={fps}
            theme={theme}
            isZh={isZh}
          />
        )}

        {/* CHAPTER 2: MAIN DIRECTED MULTI-LAYOUT MUSIC & Q&A STAGE */}
        {(lookup.mode === "music" || lookup.mode === "qa") && (
          <div
            style={{
              width: "100%",
              height: "100%",
              display: "flex",
              flexDirection: "column",
              padding: "18px 32px 22px 32px",
              gap: 14,
              boxSizing: "border-box",
              position: "relative",
            }}
          >
            {/* SLIM FLOATING CINEMA HUD BAR */}
            <div
              style={{
                height: 64,
                backgroundColor: theme.isDark ? "rgba(21, 27, 40, 0.86)" : theme.surface,
                borderRadius: 16,
                border: `1.5px solid ${theme.border}`,
                padding: "0 22px",
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                gap: 20,
                flexShrink: 0,
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: 14, minWidth: 0 }}>
                {/* Beat-reactive studio pulse dot */}
                <div
                  style={{
                    width: 14,
                    height: 14,
                    borderRadius: 999,
                    backgroundColor: isDownbeat ? theme.accent : theme.sage,
                    boxShadow: `0 0 ${Math.round(8 + beatPulse * 14)}px ${isDownbeat ? theme.accent : theme.sage}`,
                    transform: `scale(${(0.92 + beatPulse * 0.35).toFixed(3)})`,
                    flexShrink: 0,
                  }}
                />
                <span
                  style={{
                    fontSize: 21,
                    fontWeight: 800,
                    fontFamily: serifFont,
                    whiteSpace: "nowrap",
                    overflow: "hidden",
                    textOverflow: "ellipsis",
                  }}
                >
                  {analysis.metadata.title}
                </span>
                <span
                  style={{
                    fontSize: 12,
                    fontFamily: "monospace",
                    color: theme.inkMuted,
                    padding: "3px 10px",
                    borderRadius: 999,
                    backgroundColor: theme.surfaceWarm,
                    border: `1px solid ${theme.border}`,
                    flexShrink: 0,
                  }}
                >
                  {keyLabel} · {Math.round(analysis.metadata.bpm_global)} BPM · {analysis.metadata.time_signature}
                </span>
                <span
                  style={{
                    fontSize: 11,
                    fontFamily: "monospace",
                    fontWeight: 800,
                    color: theme.brass,
                    letterSpacing: 0.8,
                    flexShrink: 0,
                  }}
                >
                  {LAYOUT_BADGE[layoutMode]?.[langKey]}
                </span>
              </div>

              {/* Section Roadmap Pills + Active Measure Clock */}
              <div style={{ display: "flex", alignItems: "center", gap: 8, flexShrink: 0 }}>
                {draft.scenes.slice(0, 7).map((sc) => {
                  const isCurrent = activeScene?.id === sc.id;
                  const secInfo = analysis.sections.find((s) => s.id === sc.section_id);
                  return (
                    <div
                      key={sc.id}
                      style={{
                        padding: "6px 13px",
                        borderRadius: 10,
                        fontSize: 13,
                        fontWeight: isCurrent ? 800 : 600,
                        backgroundColor: isCurrent ? theme.accent : theme.surfaceWarm,
                        color: isCurrent ? "#0B0E14" : theme.inkMuted,
                        border: `1px solid ${isCurrent ? theme.accent : theme.border}`,
                        display: "flex",
                        alignItems: "center",
                        gap: 6,
                      }}
                    >
                      {secInfo?.form_letter && (
                        <span style={{ fontFamily: "monospace", fontWeight: 900, opacity: isCurrent ? 0.9 : 0.7 }}>
                          {secInfo.form_letter}
                        </span>
                      )}
                      <span>{sc.title}</span>
                    </div>
                  );
                })}
                <span
                  style={{
                    marginLeft: 10,
                    fontSize: 15,
                    fontFamily: "monospace",
                    fontWeight: 800,
                    color: theme.ink,
                  }}
                >
                  m.{activeMeasure} · {formatClock(musicSec)}
                </span>
              </div>
            </div>

            {/* DIRECTED MULTI-LAYOUT STAGE WITH SMOOTH CAMERA-BLUR SCENE TRANSITION */}
            <div
              style={{
                flex: 1,
                minHeight: 0,
                display: "flex",
                flexDirection: "column",
                transform: `scale(${sceneScale.toFixed(4)})`,
                opacity: sceneOpacity,
                filter: sceneBlur > 0.2 ? `blur(${sceneBlur.toFixed(1)}px)` : undefined,
              }}
            >
              {layoutMode === "piano_roll_spotlight" && (
                <PianoRollVoiceLeadingStage
                  ir={analysis}
                  musicSec={musicSec}
                  activeChord={activeChord}
                  activeProgression={activeProgression}
                  progressionChords={progressionChords}
                  showRoman={draft.video_config.show_roman_numerals}
                  showScale={draft.video_config.show_chord_scales}
                  beatPulse={beatPulse}
                  theme={theme}
                  isZh={isZh}
                />
              )}

              {layoutMode === "arrangement_daw" && (
                <DAWArrangementStage
                  ir={analysis}
                  activeScene={activeScene}
                  musicSec={musicSec}
                  activeChord={activeChord}
                  activeProgression={activeProgression}
                  progressionChords={progressionChords}
                  showRoman={draft.video_config.show_roman_numerals}
                  showScale={draft.video_config.show_chord_scales}
                  beatPulse={beatPulse}
                  fps={fps}
                  theme={theme}
                  isZh={isZh}
                />
              )}

              {layoutMode === "score_spotlight" && (
                <ScoreSpotlightStage
                  activeSheet={activeSheet}
                  notationTitle={NOTATION_TITLES[desiredFormat]?.[langKey] ?? desiredFormat}
                  activeScene={activeScene}
                  activeMeasure={activeMeasure}
                  musicSec={musicSec}
                  activeChord={activeChord}
                  activeProgression={activeProgression}
                  progressionChords={progressionChords}
                  showRoman={draft.video_config.show_roman_numerals}
                  showScale={draft.video_config.show_chord_scales}
                  beatPulse={beatPulse}
                  theme={theme}
                  isZh={isZh}
                />
              )}

              {layoutMode === "studio_split" && (
                <div style={{ flex: 1, display: "grid", gridTemplateColumns: "1200px 1fr", gap: 18, minHeight: 0 }}>
                  <ScoreSpotlightStage
                    activeSheet={activeSheet}
                    notationTitle={NOTATION_TITLES[desiredFormat]?.[langKey] ?? desiredFormat}
                    activeScene={activeScene}
                    activeMeasure={activeMeasure}
                    musicSec={musicSec}
                    activeChord={activeChord}
                    activeProgression={activeProgression}
                    progressionChords={progressionChords}
                    showRoman={draft.video_config.show_roman_numerals}
                    showScale={draft.video_config.show_chord_scales}
                    beatPulse={beatPulse}
                    theme={theme}
                    isZh={isZh}
                  />
                  <div
                    style={{
                      backgroundColor: theme.surface,
                      borderRadius: 18,
                      border: `1.5px solid ${theme.border}`,
                      padding: "20px 22px",
                      display: "flex",
                      flexDirection: "column",
                      gap: 14,
                    }}
                  >
                    <span style={{ fontSize: 12, fontFamily: "monospace", fontWeight: 800, color: theme.accent }}>
                      {VISUAL_FOCUS_TITLES[focusMode]?.[langKey] ?? focusMode}
                    </span>
                    <DynamicFocusPanel
                      mode={focusMode}
                      ir={analysis}
                      musicSec={musicSec}
                      activeChord={activeChord}
                      theme={theme}
                      language={langKey}
                    />
                  </div>
                </div>
              )}
            </div>

            {/* FLOATING VOX-STYLE KINETIC CALLOUT TOAST (ONLY WHEN ACTIVE!) */}
            {activeCallout && (
              <KineticCalloutToast
                callout={activeCallout}
                musicSec={musicSec}
                fps={fps}
                theme={theme}
                isZh={isZh}
              />
            )}

            {/* PAUSE-AND-COMPARE Q&A SPLIT-SCREEN OVERLAY */}
            {lookup.mode === "qa" && lookup.qa && (
              <QAComparisonOverlay
                qa={lookup.qa}
                localSec={lookup.qaLocalSec ?? 0}
                phase={lookup.qaPhase ?? "intro"}
                theme={theme}
                language={langKey}
              />
            )}
          </div>
        )}
      </div>
    </AbsoluteFill>
  );
};

