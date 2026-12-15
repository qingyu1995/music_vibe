import React, { useMemo } from "react";
import {
  AbsoluteFill,
  Audio,
  Sequence,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import type {
  ChordEvent,
  MusicalIR,
  NotationFormat,
  SheetMusicResult,
  StoryboardDraft,
} from "../lib/types";
import { QAComparisonOverlay } from "./QAComparisonOverlay";
import {
  VIDEO_THEMES,
  buildCompositeTimeline,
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

const CALLOUT_CAT_ZH: Record<string, string> = {
  harmony: "和声",
  melody: "旋律",
  rhythm: "节奏",
  vocal: "人声",
  instrument: "器乐",
  overview: "总览",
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
  const theme = VIDEO_THEMES[draft.video_config.theme] ?? VIDEO_THEMES.warm_studio;
  const baseDuration = Math.max(1, analysis.metadata.duration_sec || 10);

  const composite = useMemo(
    () => buildCompositeTimeline(baseDuration, draft.qa_comparisons),
    [baseDuration, draft.qa_comparisons]
  );

  const videoSec = frame / Math.max(1, fps);
  const lookup = lookupCompositeTime(videoSec, composite.segments, baseDuration);
  const musicSec = lookup.musicSec;

  // Locate active scene, active chord, active callout, and active progression phrase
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
    draft.callouts.find((c) => musicSec >= c.start_sec && musicSec <= c.end_sec) ?? null;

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
    // Sliding 4-chord phrase window fallback
    const idx = activeChord ? analysis.harmony.findIndex((c) => c.id === activeChord.id) : 0;
    const windowStart = Math.max(0, Math.floor(Math.max(0, idx) / 4) * 4);
    return analysis.harmony.slice(windowStart, windowStart + 4);
  }, [activeProgression, activeChord, analysis.harmony]);

  // Select SVG sheet for active scene notation mode
  const desiredFormat: NotationFormat =
    activeScene?.notation_mode ?? draft.video_config.default_notation_mode ?? "jianpu";
  const activeSheet: SheetMusicResult | null =
    sheets[desiredFormat] ??
    sheets[draft.video_config.default_notation_mode] ??
    Object.values(sheets).find((s): s is SheetMusicResult => Boolean(s)) ??
    null;

  // Compute smooth vertical scroll offset + active measure overlay coordinates
  const stageW = 1170;
  const stageH = 664;
  const geoW = activeSheet?.geometry.width || 960;
  const geoH = activeSheet?.geometry.height || 520;
  const svgScale = stageW / Math.max(1, geoW);
  const activeBox =
    activeSheet?.geometry.measures.find((m) => m.measure === activeMeasure) ??
    activeSheet?.geometry.measures[0] ??
    null;

  let scrollY = 0;
  if (activeBox) {
    const centerInStage = (activeBox.y + activeBox.height / 2) * svgScale;
    const maxScroll = Math.max(0, geoH * svgScale - stageH + 40);
    scrollY = Math.min(maxScroll, Math.max(0, centerInStage - stageH * 0.44));
  }

  let playheadX = 0;
  if (activeBox) {
    const span = Math.max(0.1, activeBox.end_sec - activeBox.start_sec);
    const frac = Math.min(1, Math.max(0, (musicSec - activeBox.start_sec) / span));
    playheadX = (activeBox.x + activeBox.width * frac) * svgScale;
  }

  const keyLabel = `${analysis.metadata.global_key.tonic} ${analysis.metadata.global_key.mode}`;
  const focusMode = activeScene?.visual_focus ?? "melody_contour";
  const sansFont = '"PingFang SC", "Noto Sans SC", "Microsoft YaHei", system-ui, -apple-system, sans-serif';
  const serifFont = 'Georgia, "Songti SC", "Noto Serif SC", "PingFang SC", serif';

  return (
    <AbsoluteFill style={{ backgroundColor: theme.bg, overflow: "hidden" }}>
      {/* Audio Tracks: Synchronized music segments + Q&A A/B audio inserts */}
      {audioUrl &&
        composite.segments.map((seg) => {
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
          const bStartFrame = fromFrame + Math.round(segDur * 0.50 * fps);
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
          display: "flex",
          flexDirection: "column",
          padding: "24px 32px",
          gap: 18,
          color: theme.ink,
          fontFamily: sansFont,
          boxSizing: "border-box",
          position: "relative",
        }}
      >
        {/* TOP HUD & SECTION PROGRESS MAP */}
        <div
          style={{
            height: 82,
            backgroundColor: theme.surface,
            borderRadius: 16,
            border: `1.5px solid ${theme.border}`,
            padding: "0 24px",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 24,
            flexShrink: 0,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 16, minWidth: 0 }}>
            <div
              style={{
                width: 44,
                height: 44,
                borderRadius: 10,
                backgroundColor: theme.ink,
                color: theme.bg,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                fontFamily: serifFont,
                fontWeight: 700,
                fontSize: 22,
                flexShrink: 0,
              }}
            >
              ♪
            </div>
            <div style={{ minWidth: 0 }}>
              <div
                style={{
                  fontSize: 24,
                  fontWeight: 700,
                  fontFamily: serifFont,
                  whiteSpace: "nowrap",
                  overflow: "hidden",
                  textOverflow: "ellipsis",
                }}
              >
                {analysis.metadata.title}
              </div>
              <div style={{ fontSize: 13, color: theme.inkMuted, fontFamily: "monospace" }}>
                {isZh ? "调性" : "Key"}: {keyLabel} · {Math.round(analysis.metadata.bpm_global)} BPM ·{" "}
                {analysis.metadata.time_signature} · {analysis.metadata.feel.type}
              </div>
            </div>
          </div>

          {/* Section Map */}
          <div style={{ display: "flex", alignItems: "center", gap: 8, flexShrink: 0 }}>
            {draft.scenes.slice(0, 7).map((sc) => {
              const isCurrent = activeScene?.id === sc.id;
              return (
                <div
                  key={sc.id}
                  style={{
                    padding: "7px 14px",
                    borderRadius: 10,
                    fontSize: 13,
                    fontWeight: isCurrent ? 700 : 500,
                    backgroundColor: isCurrent ? theme.accent : theme.surfaceWarm,
                    color: isCurrent ? "#FFFFFF" : theme.inkMuted,
                    border: `1px solid ${isCurrent ? theme.accent : theme.border}`,
                  }}
                >
                  {sc.title}
                </div>
              );
            })}
            <span
              style={{
                marginLeft: 10,
                fontSize: 15,
                fontFamily: "monospace",
                fontWeight: 700,
                color: theme.ink,
              }}
            >
              m.{activeMeasure} · {formatClock(musicSec)}
            </span>
          </div>
        </div>

        {/* MAIN STAGE: LEFT SCROLLING SHEET MUSIC (65%) + RIGHT DYNAMIC FOCUS & CALLOUT (35%) */}
        <div
          style={{
            flex: 1,
            display: "grid",
            gridTemplateColumns: "1218px 1fr",
            gap: 20,
            minHeight: 0,
          }}
        >
          {/* Left: Scrolling Vector Sheet Music */}
          <div
            style={{
              backgroundColor: theme.sheetBg,
              borderRadius: 18,
              border: `1.5px solid ${theme.border}`,
              display: "flex",
              flexDirection: "column",
              overflow: "hidden",
              position: "relative",
            }}
          >
            <div
              style={{
                height: 44,
                padding: "0 20px",
                backgroundColor: theme.surfaceWarm,
                borderBottom: `1px solid ${theme.border}`,
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                fontSize: 13,
              }}
            >
              <span style={{ fontWeight: 700, color: theme.ink }}>
                {NOTATION_TITLES[desiredFormat]?.[langKey] ?? desiredFormat}
              </span>
              <span style={{ fontFamily: "monospace", color: theme.inkMuted }}>
                {activeScene
                  ? `${activeScene.title} (m.${activeScene.start_measure}–${activeScene.end_measure})`
                  : isZh
                    ? `第 ${activeMeasure} 小节`
                    : `Measure ${activeMeasure}`}
              </span>
            </div>

            <div
              style={{
                flex: 1,
                position: "relative",
                overflow: "hidden",
                padding: "14px 24px",
              }}
            >
              {activeSheet ? (
                <div
                  style={{
                    position: "relative",
                    width: stageW,
                    transform: `translateY(${-scrollY}px)`,
                  }}
                >
                  {/* Active Measure Highlight Box */}
                  {activeBox && (
                    <>
                      <div
                        style={{
                          position: "absolute",
                          left: activeBox.x * svgScale,
                          top: activeBox.y * svgScale,
                          width: activeBox.width * svgScale,
                          height: activeBox.height * svgScale,
                          backgroundColor: "rgba(182, 72, 35, 0.13)",
                          border: `2px solid ${theme.accent}`,
                          borderRadius: 6,
                          pointerEvents: "none",
                        }}
                      />
                      {/* Smooth Beat Playhead */}
                      <div
                        style={{
                          position: "absolute",
                          left: playheadX,
                          top: activeBox.y * svgScale - 4,
                          width: 3,
                          height: activeBox.height * svgScale + 8,
                          backgroundColor: theme.accent,
                          borderRadius: 2,
                          pointerEvents: "none",
                        }}
                      />
                    </>
                  )}
                  <div
                    style={{ width: stageW }}
                    dangerouslySetInnerHTML={{ __html: activeSheet.svg }}
                  />
                </div>
              ) : (
                <div
                  style={{
                    height: "100%",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    color: theme.inkMuted,
                    fontSize: 20,
                  }}
                >
                  {isZh ? "正在加载矢量乐谱…" : "Loading engraved sheet music…"}
                </div>
              )}
            </div>
          </div>

          {/* Right: Dynamic Focus Panel (Top) + Timed Theory/Vocal Callout (Bottom) */}
          <div style={{ display: "flex", flexDirection: "column", gap: 18, minHeight: 0 }}>
            {/* Dynamic Focus Visualizer Card */}
            <div
              style={{
                flex: "1 1 58%",
                backgroundColor: theme.surface,
                borderRadius: 18,
                border: `1.5px solid ${theme.border}`,
                padding: "20px 22px",
                display: "flex",
                flexDirection: "column",
                gap: 14,
                overflow: "hidden",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span
                  style={{
                    fontSize: 12,
                    fontFamily: "monospace",
                    fontWeight: 700,
                    letterSpacing: 1.2,
                    color: theme.accent,
                  }}
                >
                  {isZh ? "动态焦点" : "DYNAMIC FOCUS"} ·{" "}
                  {VISUAL_FOCUS_TITLES[focusMode]?.[langKey] ?? focusMode}
                </span>
                <span style={{ fontSize: 12, fontFamily: "monospace", color: theme.inkMuted }}>
                  {activeScene?.title ?? (isZh ? "段落" : "Section")}
                </span>
              </div>

              <div style={{ flex: 1, display: "flex", flexDirection: "column", justifyContent: "center" }}>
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

            {/* Timed Theory / Vocal Callout Card */}
            <div
              style={{
                flex: "0 0 248px",
                backgroundColor: activeCallout ? theme.accentSoft : theme.surface,
                borderRadius: 18,
                border: `2px solid ${activeCallout ? theme.accent : theme.border}`,
                padding: "20px 22px",
                display: "flex",
                flexDirection: "column",
                justifyContent: "space-between",
              }}
            >
              {activeCallout ? (
                <>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <span
                      style={{
                        fontSize: 12,
                        fontWeight: 700,
                        fontFamily: "monospace",
                        textTransform: "uppercase",
                        letterSpacing: 1.1,
                        color: theme.accent,
                      }}
                    >
                      {isZh
                        ? `乐理批注 · ${CALLOUT_CAT_ZH[activeCallout.category] ?? activeCallout.category}`
                        : `THEORY NOTE · ${activeCallout.category}`}
                    </span>
                    <span
                      style={{
                        fontSize: 12,
                        fontFamily: "monospace",
                        color: theme.inkMuted,
                        backgroundColor: theme.surface,
                        padding: "3px 9px",
                        borderRadius: 999,
                        border: `1px solid ${theme.border}`,
                      }}
                    >
                      m.{activeCallout.anchor_measure}
                    </span>
                  </div>
                  <div
                    style={{
                      fontSize: 22,
                      fontWeight: 700,
                      fontFamily: serifFont,
                      color: theme.ink,
                      marginTop: 6,
                    }}
                  >
                    {activeCallout.title}
                  </div>
                  <p
                    style={{
                      fontSize: 17,
                      lineHeight: 1.45,
                      color: theme.ink,
                      margin: "8px 0 0 0",
                    }}
                  >
                    {activeCallout.body}
                  </p>
                </>
              ) : (
                <>
                  <div
                    style={{
                      fontSize: 12,
                      fontWeight: 700,
                      fontFamily: "monospace",
                      textTransform: "uppercase",
                      letterSpacing: 1.1,
                      color: theme.inkMuted,
                    }}
                  >
                    {isZh ? "聆听导览" : "LISTENING CONTEXT"}
                  </div>
                  <div
                    style={{
                      fontSize: 21,
                      fontWeight: 700,
                      fontFamily: serifFont,
                      color: theme.ink,
                    }}
                  >
                    {activeScene?.title ?? (isZh ? "演奏导览" : "Play-Through")} ·{" "}
                    {isZh ? `第 ${activeMeasure} 小节` : `Measure ${activeMeasure}`}
                  </div>
                  <p style={{ fontSize: 16, lineHeight: 1.45, color: theme.inkMuted, margin: 0 }}>
                    {activeChord
                      ? isZh
                        ? `当前和声：${activeChord.symbol}（${activeChord.roman_numeral || activeChord.function}）${
                            activeChord.recommended_scale ? ` · 音阶：${activeChord.recommended_scale}` : ""
                          }。`
                        : `Current harmony: ${activeChord.symbol} (${activeChord.roman_numeral || activeChord.function})${
                            activeChord.recommended_scale ? ` · Scale: ${activeChord.recommended_scale}` : ""
                          }.`
                      : isZh
                        ? "跟随高亮乐谱与下方和弦进行条聆听全曲结构。"
                        : "Follow the highlighted score and harmonic progression strip below."}
                  </p>
                </>
              )}
            </div>
          </div>
        </div>

        {/* LOWER-THIRD HUD: RECOGNIZED CHORD PROGRESSION STRIP */}
        {draft.video_config.show_progression_strip && (
          <div
            style={{
              height: 152,
              backgroundColor: theme.surface,
              borderRadius: 18,
              border: `1.5px solid ${theme.border}`,
              padding: "16px 24px",
              display: "flex",
              flexDirection: "column",
              justifyContent: "space-between",
              flexShrink: 0,
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                <span
                  style={{
                    fontSize: 12,
                    fontFamily: "monospace",
                    fontWeight: 700,
                    letterSpacing: 1.2,
                    color: theme.inkMuted,
                  }}
                >
                  {isZh ? "识别和弦进行" : "RECOGNIZED PROGRESSION"}
                </span>
                <span
                  style={{
                    fontSize: 16,
                    fontWeight: 700,
                    color: theme.accent,
                  }}
                >
                  {activeProgression?.label ?? (isZh ? "和声乐句窗口" : "Harmonic Phrase Window")}
                </span>
              </div>
              {activeChord?.recommended_scale && draft.video_config.show_chord_scales && (
                <span
                  style={{
                    fontSize: 13,
                    fontFamily: "monospace",
                    color: theme.sage,
                    backgroundColor: theme.sageSoft,
                    padding: "4px 12px",
                    borderRadius: 999,
                    fontWeight: 600,
                  }}
                >
                  {isZh ? "和弦音阶" : "Chord-Scale"}: {activeChord.recommended_scale}
                </span>
              )}
            </div>

            <div style={{ display: "flex", alignItems: "stretch", gap: 14 }}>
              {progressionChords.map((c) => {
                const isActive = activeChord?.id === c.id;
                return (
                  <div
                    key={c.id}
                    style={{
                      flex: isActive ? "1.65 1 0%" : "1 1 0%",
                      borderRadius: 12,
                      padding: "10px 18px",
                      backgroundColor: isActive ? theme.accentSoft : theme.surfaceWarm,
                      border: `2px solid ${isActive ? theme.accent : theme.border}`,
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      gap: 12,
                    }}
                  >
                    <div>
                      <div
                        style={{
                          fontSize: isActive ? 30 : 22,
                          fontWeight: 700,
                          fontFamily: "monospace",
                          color: isActive ? theme.accent : theme.ink,
                          lineHeight: 1.1,
                        }}
                      >
                        {c.symbol}
                      </div>
                      {draft.video_config.show_roman_numerals && (
                        <div
                          style={{
                            fontSize: 14,
                            fontFamily: "monospace",
                            color: theme.inkMuted,
                            marginTop: 2,
                          }}
                        >
                          {c.roman_numeral || c.function} · m.{c.measure}
                        </div>
                      )}
                    </div>
                    {isActive && (
                      <div style={{ textAlign: "right" }}>
                        <div
                          style={{
                            fontSize: 11,
                            fontFamily: "monospace",
                            fontWeight: 700,
                            textTransform: "uppercase",
                            color: theme.accent,
                          }}
                        >
                          {isZh ? "正在播放" : "NOW PLAYING"}
                        </div>
                        <div style={{ fontSize: 13, color: theme.inkMuted }}>
                          {c.function.replaceAll("_", " ")}
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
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
    </AbsoluteFill>
  );
};
