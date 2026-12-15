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
  QAResearchIntroScene,
  TakeawayOutroScene,
  TitleHookScene,
  VIDEO_SANS_FONT,
} from "./CinematicScenes";
import { QAComparisonOverlay } from "./QAComparisonOverlay";
import {
  VIDEO_THEMES,
  buildCompositeTimeline,
  computeBeatPulse,
  formatClock,
  lookupCompositeTime,
} from "./timeline";

export type MusicVibeCompositionProps = {
  projectId: string;
  analysis: MusicalIR;
  draft: StoryboardDraft;
  sheets: Partial<Record<NotationFormat, SheetMusicResult>>;
  audioUrl?: string | null;
  qaAudioUrls?: Record<string, { a?: string; b?: string }>;
  effectiveDurationSec?: number;
};

const LAYOUT_BADGE: Record<SceneLayoutMode, { en: string; zh: string }> = {
  piano_roll_spotlight: { en: "PIANO ROLL · VOICE LEADING", zh: "钢琴卷帘 · 声部进行" },
  arrangement_daw: { en: "DAW · MULTI-TRACK", zh: "编曲拉片 · 多轨分层" },
  score_spotlight: { en: "PIANO ROLL · VOICE LEADING", zh: "钢琴卷帘 · 声部进行" },
  studio_split: { en: "PIANO ROLL · VOICE LEADING", zh: "钢琴卷帘 · 声部进行" },
};

export const MusicVibeComposition: React.FC<MusicVibeCompositionProps> = ({
  analysis,
  draft,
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
  const qaPlacement = draft.video_config.qa_placement ?? "after_music";
  const qaIntroDur = draft.video_config.qa_intro_duration_sec ?? 2.6;

  const composite = useMemo(
    () =>
      buildCompositeTimeline(
        baseDuration,
        draft.qa_comparisons,
        introDur,
        outroDur,
        qaPlacement,
        qaIntroDur
      ),
    [baseDuration, draft.qa_comparisons, introDur, outroDur, qaPlacement, qaIntroDur]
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

  // Keep dark-studio visual consistency across the entire video: always use Piano Roll or DAW (never Jianpu paper)
  const layoutMode: "piano_roll_spotlight" | "arrangement_daw" =
    activeScene?.layout_mode === "arrangement_daw" ? "arrangement_daw" : "piano_roll_spotlight";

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

  // Gentle visual fade-to-dark over the final 0.55s of music before Research Lab / Outro
  const musicTailFade =
    lookup.mode === "music"
      ? interpolate(musicSec, [Math.max(0, baseDuration - 0.55), baseDuration], [1, 0], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        })
      : 1;

  // Energy-reactive ambient studio lighting (subtle warmth intensifies from Verse -> Climax)
  const activeSecArr =
    analysis.arrangement?.sections.find((s) => s.section_id === activeScene?.section_id) ?? null;
  const energyLevel = activeSecArr?.density_score ?? 0.55;
  const ambientGlowOpacity = 0.1 + energyLevel * 0.14 + beatPulse * 0.04;

  const keyLabel = `${analysis.metadata.global_key.tonic} ${analysis.metadata.global_key.mode}`;

  return (
    <AbsoluteFill style={{ backgroundColor: theme.bg, overflow: "hidden" }}>
      {/* Audio Tracks: Synchronized music segments + Q&A A/B audio inserts with smooth fade-in & fade-out */}
      {audioUrl &&
        composite.segments.map((seg) => {
          if (seg.kind === "intro" || seg.kind === "outro" || seg.kind === "qa_intro") return null;
          const fromFrame = Math.round(seg.videoStart * fps);
          const durFrames = Math.max(1, Math.round((seg.videoEnd - seg.videoStart) * fps));
          if (seg.kind === "music") {
            const fadeInFrames = Math.max(1, Math.round(0.25 * fps));
            const fadeOutFrames = Math.max(1, Math.round(1.35 * fps));
            return (
              <Sequence key={seg.id} from={fromFrame} durationInFrames={durFrames}>
                <Audio
                  src={audioUrl}
                  startFrom={Math.round(seg.musicStart * fps)}
                  endAt={Math.round(seg.musicEnd * fps) + 1}
                  volume={(f) => {
                    const fadeIn = interpolate(f, [0, fadeInFrames], [0, 1], {
                      extrapolateLeft: "clamp",
                      extrapolateRight: "clamp",
                    });
                    const fadeOut = interpolate(
                      f,
                      [Math.max(fadeInFrames, durFrames - fadeOutFrames), durFrames],
                      [1, 0],
                      { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
                    );
                    return Math.min(fadeIn, fadeOut);
                  }}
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
          const bDurFrames = Math.max(1, Math.round(segDur * 0.36 * fps));
          const qaFadeIn = Math.max(1, Math.round(0.14 * fps));
          const qaFadeOut = Math.max(1, Math.round(0.95 * fps));

          const makeQaVol = (clipFrames: number) => (f: number) => {
            const fi = interpolate(f, [0, qaFadeIn], [0, 1], {
              extrapolateLeft: "clamp",
              extrapolateRight: "clamp",
            });
            const fo = interpolate(
              f,
              [Math.max(qaFadeIn, clipFrames - qaFadeOut), clipFrames],
              [1, 0],
              { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
            );
            return Math.min(fi, fo);
          };

          return (
            <React.Fragment key={seg.id}>
              {urls.a && (
                <Sequence from={aStartFrame} durationInFrames={aDurFrames}>
                  <Audio src={urls.a} volume={makeQaVol(aDurFrames)} />
                </Sequence>
              )}
              {urls.b && (
                <Sequence from={bStartFrame} durationInFrames={bDurFrames}>
                  <Audio src={urls.b} volume={makeQaVol(bDurFrames)} />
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
          fontFamily: VIDEO_SANS_FONT,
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

        {/* CHAPTER 3: RESEARCH LAB OPENER BEFORE POST-MUSIC A/B COMPARISONS */}
        {lookup.mode === "qa_intro" && (
          <QAResearchIntroScene
            ir={analysis}
            qaList={lookup.qaList ?? draft.qa_comparisons}
            localSec={lookup.localSec ?? 0}
            totalSec={lookup.segmentDur ?? Math.max(1, qaIntroDur)}
            fps={fps}
            theme={theme}
            isZh={isZh}
          />
        )}

        {/* CHAPTER 4: STYLE HIGHLIGHTS OUTRO */}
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
              padding: "16px 32px 20px 32px",
              gap: 14,
              boxSizing: "border-box",
              position: "relative",
              opacity: musicTailFade,
            }}
          >
            {/* SLIM FLOATING CINEMA HUD BAR (Enlarged High-Contrast Noto Sans CJK SC) */}
            <div
              style={{
                height: 70,
                backgroundColor: theme.isDark ? "rgba(21, 27, 40, 0.90)" : theme.surface,
                borderRadius: 16,
                border: `1.5px solid ${theme.border}`,
                padding: "0 24px",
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
                    fontSize: 25,
                    fontWeight: 800,
                    fontFamily: VIDEO_SANS_FONT,
                    whiteSpace: "nowrap",
                    overflow: "hidden",
                    textOverflow: "ellipsis",
                  }}
                >
                  {analysis.metadata.title}
                </span>
                <span
                  style={{
                    fontSize: 15,
                    fontFamily: "monospace",
                    fontWeight: 700,
                    color: "#CBD5E1",
                    padding: "4px 12px",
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
                    fontSize: 15,
                    fontFamily: VIDEO_SANS_FONT,
                    fontWeight: 800,
                    color: theme.brass,
                    letterSpacing: 0.4,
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
                        padding: "7px 15px",
                        borderRadius: 11,
                        fontSize: 16,
                        fontWeight: isCurrent ? 900 : 700,
                        fontFamily: VIDEO_SANS_FONT,
                        backgroundColor: isCurrent ? theme.accent : theme.surfaceWarm,
                        color: isCurrent ? "#0B0E14" : "#CBD5E1",
                        border: `1px solid ${isCurrent ? theme.accent : theme.border}`,
                        display: "flex",
                        alignItems: "center",
                        gap: 6,
                      }}
                    >
                      {secInfo?.form_letter && (
                        <span style={{ fontFamily: "monospace", fontWeight: 900, opacity: isCurrent ? 0.92 : 0.78 }}>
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
                    fontSize: 18,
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
              {layoutMode === "piano_roll_spotlight" ? (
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
              ) : (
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

            {/* POST-MUSIC (OR INLINE) A/B COMPARISON SPLIT-SCREEN OVERLAY */}
            {lookup.mode === "qa" && lookup.qa && (
              <QAComparisonOverlay
                qa={lookup.qa}
                localSec={lookup.qaLocalSec ?? 0}
                phase={lookup.qaPhase ?? "intro"}
                theme={theme}
                language={langKey}
                qaPlacement={qaPlacement}
              />
            )}
          </div>
        )}
      </div>
    </AbsoluteFill>
  );
};

