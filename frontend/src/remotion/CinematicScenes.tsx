import React from "react";
import { interpolate, spring } from "remotion";
import type {
  CalloutItem,
  ChordEvent,
  MusicalIR,
  NoteEvent,
  ProgressionInfo,
  SceneSegment,
  SheetMusicResult,
  TrackNotes,
} from "../lib/types";
import type { VideoThemePalette } from "./timeline";
import { normalizePc } from "./visualizers";

const SANS_FONT = '"PingFang SC", "Noto Sans SC", "Microsoft YaHei", system-ui, -apple-system, sans-serif';
const SERIF_FONT = 'Georgia, "Songti SC", "Noto Serif SC", "PingFang SC", serif';

const PC_LABELS = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"];

const NCT_LABEL_ZH: Record<string, string> = {
  passing_tone: "经过音",
  neighbor_tone: "辅助音",
  suspension: "延留音",
  anticipation: "先现音",
  appoggiatura: "倚音",
  escape_tone: "逸音",
  color_tension: "色彩音",
  chromatic_non_chord_tone: "变化音",
};

const NCT_LABEL_EN: Record<string, string> = {
  passing_tone: "PT",
  neighbor_tone: "NT",
  suspension: "SUS",
  anticipation: "ANT",
  appoggiatura: "APP",
  escape_tone: "ESC",
  color_tension: "TENSION",
  chromatic_non_chord_tone: "CHROM",
};

const MOTIF_VAR_ZH: Record<string, string> = {
  exact: "原样",
  transposed: "移调",
  sequence: "模进",
  inversion: "倒影",
  rhythmic_variation: "节奏变奏",
};

const ROLE_NAME_ZH: Record<string, string> = {
  vocal: "主唱人声",
  melody: "主旋律",
  solo: "领奏主旋律",
  guitar: "吉他",
  piano: "键盘 / 电钢",
  harmony: "和声铺底",
  bass: "电贝斯",
  drums: "鼓组",
};

const PATTERN_ROLE_ZH: Record<string, string> = {
  lead_melody: "核心主旋律",
  pad_sustained: "持续和声铺底",
  chordal_comping: "柱式伴奏",
  arpeggiated_comping: "分解和弦织体",
  active_bassline: "活跃低音线条",
  root_anchor: "根音低频锚定",
  rhythmic_groove: "核心节奏律动",
};

const TEXTURE_ZH: Record<string, string> = {
  sparse: "极简留白",
  medium: "中度织体",
  dense: "织体加厚",
  breakdown: "抽离留白",
  climax: "满编高潮",
};

const ROLE_COLORS: Record<string, { main: string; glow: string; bg: string }> = {
  solo: { main: "#F59E0B", glow: "#FCD34D", bg: "rgba(245, 158, 11, 0.14)" },
  melody: { main: "#F59E0B", glow: "#FCD34D", bg: "rgba(245, 158, 11, 0.14)" },
  vocal: { main: "#FB7185", glow: "#FDA4AF", bg: "rgba(251, 113, 133, 0.14)" },
  guitar: { main: "#38BDF8", glow: "#7DD3FC", bg: "rgba(56, 189, 248, 0.14)" },
  piano: { main: "#A78BFA", glow: "#C4B5FD", bg: "rgba(167, 139, 250, 0.14)" },
  harmony: { main: "#818CF8", glow: "#A5B4FC", bg: "rgba(129, 140, 248, 0.14)" },
  bass: { main: "#34D399", glow: "#6EE7B7", bg: "rgba(52, 211, 153, 0.14)" },
  drums: { main: "#F97316", glow: "#FDBA74", bg: "rgba(249, 115, 22, 0.14)" },
};

function isNonChordRelation(rel?: string | null): boolean {
  return Boolean(
    rel &&
      rel !== "chord_tone" &&
      rel !== "guide_tone" &&
      rel !== "unclassified"
  );
}

/**
 * Glowing Dark-Studio 2-Octave Live Piano Keyboard.
 * Highlights chord root (coral/amber), chord tones (emerald), AND active melody note (bright gold cap).
 */
export const LiveGlowKeyboard: React.FC<{
  chordPcs: string[];
  chordRoot?: string;
  activeMelodyMidi?: number | null;
  theme: VideoThemePalette;
  height?: number;
}> = ({ chordPcs, chordRoot, activeMelodyMidi, theme, height = 112 }) => {
  const width = 620;
  const activeSet = new Set(chordPcs.map(normalizePc).filter((n) => n >= 0));
  const rootPc = chordRoot ? normalizePc(chordRoot) : -1;
  const melPc = activeMelodyMidi != null ? ((activeMelodyMidi % 12) + 12) % 12 : -1;

  const whitePcs = [0, 2, 4, 5, 7, 9, 11, 0, 2, 4, 5, 7, 9, 11];
  const blackSpecs: Array<{ afterWhiteIdx: number; pc: number }> = [
    { afterWhiteIdx: 0, pc: 1 },
    { afterWhiteIdx: 1, pc: 3 },
    { afterWhiteIdx: 3, pc: 6 },
    { afterWhiteIdx: 4, pc: 8 },
    { afterWhiteIdx: 5, pc: 10 },
    { afterWhiteIdx: 7, pc: 1 },
    { afterWhiteIdx: 8, pc: 3 },
    { afterWhiteIdx: 10, pc: 6 },
    { afterWhiteIdx: 11, pc: 8 },
    { afterWhiteIdx: 12, pc: 10 },
  ];

  const whiteW = width / whitePcs.length;
  const blackW = whiteW * 0.62;
  const blackH = height * 0.58;

  return (
    <svg viewBox={`0 0 ${width} ${height}`} style={{ width: "100%", height: "auto", display: "block" }}>
      {whitePcs.map((pc, idx) => {
        const x = idx * whiteW;
        const isMel = pc === melPc && idx >= 7;
        const isRoot = pc === rootPc;
        const isChord = activeSet.has(pc);
        let fill = theme.isDark ? "#E5E7EB" : "#FFFFFF";
        if (isMel) fill = "#FBBF24";
        else if (isRoot) fill = "#F97316";
        else if (isChord) fill = "#10B981";
        const isLit = isMel || isRoot || isChord;
        return (
          <g key={`kw_${idx}`}>
            <rect
              x={x + 1.2}
              y={1}
              width={whiteW - 2.4}
              height={height - 2}
              rx={5}
              fill={fill}
              stroke={theme.isDark ? "#0B0E14" : theme.border}
              strokeWidth={1.6}
            />
            {(isLit || pc === 0) && (
              <text
                x={x + whiteW / 2}
                y={height - 10}
                textAnchor="middle"
                fontSize={12}
                fontWeight={isLit ? 800 : 500}
                fontFamily="monospace"
                fill={isLit ? "#0B0E14" : "#64748B"}
              >
                {PC_LABELS[pc]}
              </text>
            )}
          </g>
        );
      })}
      {blackSpecs.map((b, idx) => {
        const x = (b.afterWhiteIdx + 1) * whiteW - blackW / 2;
        const isMel = b.pc === melPc && b.afterWhiteIdx >= 7;
        const isRoot = b.pc === rootPc;
        const isChord = activeSet.has(b.pc);
        let fill = "#0F172A";
        if (isMel) fill = "#FBBF24";
        else if (isRoot) fill = "#F97316";
        else if (isChord) fill = "#10B981";
        const isLit = isMel || isRoot || isChord;
        return (
          <g key={`kb_${idx}`}>
            <rect
              x={x}
              y={1}
              width={blackW}
              height={blackH}
              rx={4}
              fill={fill}
              stroke="#020617"
              strokeWidth={1.2}
            />
            {isLit && (
              <text
                x={x + blackW / 2}
                y={blackH - 9}
                textAnchor="middle"
                fontSize={10}
                fontWeight={800}
                fontFamily="monospace"
                fill="#0B0E14"
              >
                {PC_LABELS[b.pc]}
              </text>
            )}
          </g>
        );
      })}
    </svg>
  );
};

/**
 * Compact Spring-Animated Chord Progression Ribbon shared across cinematic scenes.
 */
export const CompactProgressionRibbon: React.FC<{
  progression: ProgressionInfo | null;
  chords: ChordEvent[];
  activeChord: ChordEvent | null;
  showRoman: boolean;
  showScale: boolean;
  beatPulse: number;
  theme: VideoThemePalette;
  isZh: boolean;
}> = ({ progression, chords, activeChord, showRoman, showScale, beatPulse, theme, isZh }) => {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10, height: "100%", justifyContent: "space-between" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10, minWidth: 0 }}>
          <span
            style={{
              fontSize: 11,
              fontFamily: "monospace",
              fontWeight: 700,
              letterSpacing: 1.4,
              color: theme.inkMuted,
              textTransform: "uppercase",
            }}
          >
            {isZh ? "和弦进行" : "PROGRESSION"}
          </span>
          <span
            style={{
              fontSize: 15,
              fontWeight: 700,
              color: theme.accent,
              whiteSpace: "nowrap",
              overflow: "hidden",
              textOverflow: "ellipsis",
            }}
          >
            {progression?.label ?? (isZh ? "当前和声乐句" : "Active Harmonic Phrase")}
          </span>
        </div>
        {showScale && activeChord?.recommended_scale && (
          <span
            style={{
              fontSize: 12,
              fontFamily: "monospace",
              fontWeight: 700,
              color: theme.sage,
              backgroundColor: theme.sageSoft,
              border: `1px solid ${theme.sage}55`,
              padding: "3px 10px",
              borderRadius: 999,
              flexShrink: 0,
            }}
          >
            {activeChord.recommended_scale}
          </span>
        )}
      </div>

      <div style={{ display: "flex", alignItems: "stretch", gap: 10, flex: 1 }}>
        {chords.slice(0, 5).map((c) => {
          const isActive = activeChord?.id === c.id;
          const isBorrowed = c.function === "modal_interchange";
          const isSecDom = Boolean(c.secondary_target);
          const highlightColor = isBorrowed
            ? theme.violet
            : isSecDom
              ? "#FB7185"
              : theme.accent;
          const highlightBg = isBorrowed
            ? theme.violetSoft
            : isSecDom
              ? "rgba(251, 113, 133, 0.16)"
              : theme.accentSoft;
          const pulseScale = isActive ? 1 + beatPulse * 0.024 : 1;

          return (
            <div
              key={c.id}
              style={{
                flex: isActive ? "1.55 1 0%" : "1 1 0%",
                borderRadius: 12,
                padding: "10px 14px",
                backgroundColor: isActive ? highlightBg : theme.surfaceWarm,
                border: `2px solid ${isActive ? highlightColor : theme.border}`,
                boxShadow: isActive ? `0 0 ${Math.round(14 + beatPulse * 14)}px ${highlightColor}44` : "none",
                transform: `scale(${pulseScale.toFixed(4)})`,
                display: "flex",
                flexDirection: "column",
                justifyContent: "center",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 6 }}>
                <span
                  style={{
                    fontSize: isActive ? 28 : 20,
                    fontWeight: 800,
                    fontFamily: "monospace",
                    color: isActive ? highlightColor : theme.ink,
                    lineHeight: 1.08,
                  }}
                >
                  {c.symbol}
                </span>
                {isActive && (isBorrowed || isSecDom) && (
                  <span
                    style={{
                      fontSize: 10,
                      fontWeight: 800,
                      padding: "2px 6px",
                      borderRadius: 6,
                      backgroundColor: highlightColor,
                      color: "#0B0E14",
                    }}
                  >
                    {isBorrowed ? (isZh ? "借用" : "BORR") : isZh ? "离调" : "SEC"}
                  </span>
                )}
              </div>
              {showRoman && (
                <div
                  style={{
                    fontSize: 13,
                    fontFamily: "monospace",
                    color: isActive ? theme.ink : theme.inkMuted,
                    marginTop: 3,
                  }}
                >
                  {c.roman_numeral || c.function} · m.{c.measure}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
};

/**
 * Vox-Style Floating Kinetic Callout Toast (slides in only when active — never leaves an empty box).
 */
export const KineticCalloutToast: React.FC<{
  callout: CalloutItem;
  musicSec: number;
  fps: number;
  theme: VideoThemePalette;
  isZh: boolean;
}> = ({ callout, musicSec, fps, theme, isZh }) => {
  const localSec = Math.max(0, musicSec - callout.start_sec);
  const remainSec = Math.max(0, callout.end_sec - musicSec);

  const enterSpr = spring({
    frame: Math.round(localSec * fps),
    fps,
    config: { damping: 16, stiffness: 170, mass: 0.8 },
  });
  const exitOp = interpolate(remainSec, [0, 0.35], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const sweepPct = interpolate(localSec, [0.12, 0.62], [0, 100], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const translateX = interpolate(enterSpr, [0, 1], [56, 0]);
  const opacity = Math.min(enterSpr, exitOp);

  const catColor =
    callout.category === "harmony"
      ? theme.violet
      : callout.category === "instrument"
        ? theme.brass
        : callout.category === "vocal"
          ? "#FB7185"
          : theme.accent;

  return (
    <div
      style={{
        position: "absolute",
        top: 96,
        right: 36,
        maxWidth: 540,
        zIndex: 25,
        opacity,
        transform: `translateX(${translateX.toFixed(1)}px)`,
        backgroundColor: theme.isDark ? "rgba(15, 20, 32, 0.92)" : "rgba(255, 255, 255, 0.96)",
        borderRadius: 18,
        border: `1.5px solid ${catColor}88`,
        boxShadow: `0 18px 46px rgba(0, 0, 0, 0.45), 0 0 24px ${catColor}26`,
        padding: "16px 22px",
        backdropFilter: "blur(10px)",
      }}
    >
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <span
            style={{
              backgroundColor: catColor,
              color: "#0B0E14",
              fontSize: 12,
              fontWeight: 900,
              padding: "3px 10px",
              borderRadius: 999,
              letterSpacing: 0.6,
            }}
          >
            {callout.badge || (isZh ? "乐理亮点" : "SPOTLIGHT")}
          </span>
          <span style={{ fontSize: 12, fontFamily: "monospace", color: theme.inkMuted }}>
            m.{callout.anchor_measure}
          </span>
        </div>
      </div>

      {/* Vox-style highlighter sweep behind title */}
      <div style={{ position: "relative", display: "inline-block", marginTop: 8 }}>
        <div
          style={{
            position: "absolute",
            left: -4,
            bottom: 2,
            height: 11,
            width: `calc(${sweepPct.toFixed(1)}% + 8px)`,
            backgroundColor: `${catColor}42`,
            borderRadius: 4,
            zIndex: 0,
          }}
        />
        <div
          style={{
            position: "relative",
            zIndex: 1,
            fontSize: 21,
            fontWeight: 800,
            fontFamily: SERIF_FONT,
            color: theme.ink,
            lineHeight: 1.25,
          }}
        >
          {callout.title}
        </div>
      </div>

      <p
        style={{
          margin: "8px 0 0 0",
          fontSize: 16,
          lineHeight: 1.48,
          color: theme.inkMuted,
          fontFamily: SANS_FONT,
        }}
      >
        {callout.body}
      </p>
    </div>
  );
};

/**
 * 1. CINEMATIC TITLE HOOK INTRO (Opening ~3s before beat 1)
 */
export const TitleHookScene: React.FC<{
  ir: MusicalIR;
  scenes: SceneSegment[];
  hookTagline?: string | null;
  localSec: number;
  totalSec: number;
  fps: number;
  theme: VideoThemePalette;
  isZh: boolean;
}> = ({ ir, scenes, hookTagline, localSec, totalSec, fps, theme, isZh }) => {
  const localFrame = Math.round(localSec * fps);
  const titleSpr = spring({ frame: localFrame, fps, config: { damping: 15, stiffness: 120 } });
  const tagSpr = spring({ frame: Math.max(0, localFrame - 8), fps, config: { damping: 16, stiffness: 130 } });
  const formSpr = spring({ frame: Math.max(0, localFrame - 16), fps, config: { damping: 16, stiffness: 140 } });

  const fadeOut = interpolate(localSec, [Math.max(0.2, totalSec - 0.55), totalSec], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const sweepPct = interpolate(localSec, [0.45, 1.35], [0, 100], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const leadTrack =
    ir.tracks.find((t) => t.role === "vocal" || t.role === "melody" || t.role === "solo") ??
    ir.tracks[0];
  const teaserNotes = (leadTrack?.notes ?? []).slice(0, 24);
  const minM = teaserNotes.length ? Math.min(...teaserNotes.map((n) => n.midi)) - 2 : 58;
  const maxM = teaserNotes.length ? Math.max(...teaserNotes.map((n) => n.midi)) + 2 : 76;
  const spanM = Math.max(12, maxM - minM);

  return (
    <div
      style={{
        width: 1920,
        height: 1080,
        position: "relative",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        padding: "80px 120px",
        opacity: fadeOut,
        fontFamily: SANS_FONT,
        overflow: "hidden",
      }}
    >
      {/* Ambient cinema radial spotlight */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          background: theme.isDark
            ? "radial-gradient(ellipse 75% 65% at 50% 42%, rgba(245, 158, 11, 0.16), rgba(56, 189, 248, 0.06) 45%, transparent 75%)"
            : "radial-gradient(ellipse 75% 65% at 50% 42%, rgba(182, 72, 35, 0.11), transparent 72%)",
          pointerEvents: "none",
        }}
      />

      {/* Animated subtle piano-roll melody silhouette behind title */}
      {teaserNotes.length > 2 && (
        <svg
          viewBox="0 0 1600 260"
          style={{
            position: "absolute",
            bottom: 48,
            left: 160,
            width: 1600,
            height: 260,
            opacity: 0.24,
            pointerEvents: "none",
          }}
        >
          {teaserNotes.map((n, i) => {
            const reveal = interpolate(localSec, [i * 0.05, i * 0.05 + 0.35], [0, 1], {
              extrapolateLeft: "clamp",
              extrapolateRight: "clamp",
            });
            const x = (i / Math.max(1, teaserNotes.length)) * 1540 + 20;
            const y = 230 - ((n.midi - minM) / spanM) * 200;
            const w = Math.max(26, (n.duration_beats || 1) * 42);
            return (
              <rect
                key={`teaser_${n.id}`}
                x={x}
                y={y}
                width={w * reveal}
                height={14}
                rx={7}
                fill={i % 4 === 0 ? theme.accent : theme.brass}
              />
            );
          })}
        </svg>
      )}

      {/* Top Genre / Key / BPM pill */}
      <div
        style={{
          transform: `translateY(${interpolate(titleSpr, [0, 1], [24, 0]).toFixed(1)}px)`,
          opacity: titleSpr,
          display: "flex",
          alignItems: "center",
          gap: 12,
          padding: "8px 20px",
          borderRadius: 999,
          backgroundColor: theme.surface,
          border: `1.5px solid ${theme.border}`,
          fontSize: 15,
          fontFamily: "monospace",
          color: theme.accent,
          fontWeight: 700,
          letterSpacing: 1,
        }}
      >
        <span>{isZh ? "作曲与编曲深度拆解" : "COMPOSITION & ARRANGEMENT BREAKDOWN"}</span>
        <span style={{ color: theme.inkMuted }}>·</span>
        <span style={{ color: theme.ink }}>
          {ir.metadata.global_key.tonic} {ir.metadata.global_key.mode} · {Math.round(ir.metadata.bpm_global)} BPM ·{" "}
          {ir.metadata.time_signature}
        </span>
      </div>

      {/* Main Song Title */}
      <h1
        style={{
          margin: "28px 0 0 0",
          fontSize: 74,
          fontWeight: 800,
          fontFamily: SERIF_FONT,
          color: theme.ink,
          textAlign: "center",
          lineHeight: 1.15,
          transform: `scale(${interpolate(titleSpr, [0, 1], [0.94, 1]).toFixed(4)})`,
          opacity: titleSpr,
        }}
      >
        {ir.metadata.title}
      </h1>

      {/* Vox-style Highlighter Tagline */}
      {hookTagline && (
        <div
          style={{
            position: "relative",
            marginTop: 26,
            padding: "8px 18px",
            transform: `translateY(${interpolate(tagSpr, [0, 1], [20, 0]).toFixed(1)}px)`,
            opacity: tagSpr,
          }}
        >
          <div
            style={{
              position: "absolute",
              left: 0,
              bottom: 4,
              height: 18,
              width: `${sweepPct.toFixed(1)}%`,
              backgroundColor: `${theme.accent}38`,
              borderRadius: 6,
            }}
          />
          <span
            style={{
              position: "relative",
              zIndex: 1,
              fontSize: 28,
              fontWeight: 700,
              color: theme.ink,
              letterSpacing: 0.4,
            }}
          >
            {hookTagline}
          </span>
        </div>
      )}

      {/* Macro Form Roadmap Pills */}
      <div
        style={{
          marginTop: 46,
          display: "flex",
          alignItems: "center",
          gap: 14,
          transform: `translateY(${interpolate(formSpr, [0, 1], [22, 0]).toFixed(1)}px)`,
          opacity: formSpr,
        }}
      >
        {scenes.slice(0, 6).map((sc, idx) => {
          const secInfo = ir.sections.find((s) => s.id === sc.section_id);
          return (
            <React.Fragment key={sc.id}>
              <div
                style={{
                  padding: "10px 20px",
                  borderRadius: 12,
                  backgroundColor: theme.surface,
                  border: `1.5px solid ${idx === 0 ? theme.accent : theme.border}`,
                  display: "flex",
                  alignItems: "center",
                  gap: 10,
                }}
              >
                {secInfo?.form_letter && (
                  <span
                    style={{
                      fontSize: 14,
                      fontWeight: 900,
                      fontFamily: "monospace",
                      padding: "2px 8px",
                      borderRadius: 6,
                      backgroundColor: theme.accentSoft,
                      color: theme.accent,
                    }}
                  >
                    {secInfo.form_letter}
                  </span>
                )}
                <span style={{ fontSize: 16, fontWeight: 700, color: theme.ink }}>{sc.title}</span>
                <span style={{ fontSize: 13, fontFamily: "monospace", color: theme.inkMuted }}>
                  m.{sc.start_measure}–{sc.end_measure}
                </span>
              </div>
              {idx < Math.min(scenes.length, 6) - 1 && (
                <span style={{ fontSize: 18, color: theme.inkMuted }}>→</span>
              )}
            </React.Fragment>
          );
        })}
      </div>
    </div>
  );
};

/**
 * 2. FLAGSHIP HERO STAGE: DARK-STUDIO PIANO-ROLL & VOICE-LEADING SPOTLIGHT
 * (David Bennett / 好和弦 NiceChord style — glowing note blocks, NCT tags, bass voice-leading arcs, motif brackets)
 */
export const PianoRollVoiceLeadingStage: React.FC<{
  ir: MusicalIR;
  musicSec: number;
  activeChord: ChordEvent | null;
  activeProgression: ProgressionInfo | null;
  progressionChords: ChordEvent[];
  showRoman: boolean;
  showScale: boolean;
  beatPulse: number;
  theme: VideoThemePalette;
  isZh: boolean;
}> = ({
  ir,
  musicSec,
  activeChord,
  activeProgression,
  progressionChords,
  showRoman,
  showScale,
  beatPulse,
  theme,
  isZh,
}) => {
  const stageW = 1856;
  const rollH = 668;
  const windowBefore = 2.4;
  const windowAfter = 4.4;
  const windowTotal = windowBefore + windowAfter;
  const timeToX = (t: number) => ((t - (musicSec - windowBefore)) / windowTotal) * stageW;
  const playheadX = timeToX(musicSec);

  // Separate lead, bass, and accompaniment tracks
  const leadTrack =
    ir.tracks.find((t) => t.role === "vocal" || t.role === "melody" || t.role === "solo") ??
    ir.tracks[0];
  const bassTrack = ir.tracks.find((t) => t.role === "bass") ?? null;
  const accompTracks = ir.tracks.filter(
    (t) => t.id !== leadTrack?.id && t.id !== bassTrack?.id && t.role !== "drums"
  );

  const visibleLead = (leadTrack?.notes ?? []).filter(
    (n) => n.end_sec >= musicSec - windowBefore - 0.5 && n.start_sec <= musicSec + windowAfter + 0.5
  );
  const visibleBass = (bassTrack?.notes ?? []).filter(
    (n) => n.end_sec >= musicSec - windowBefore - 1.0 && n.start_sec <= musicSec + windowAfter + 1.0
  );
  const visibleAccomp: NoteEvent[] = [];
  for (const tr of accompTracks) {
    for (const n of tr.notes) {
      if (n.end_sec >= musicSec - windowBefore - 0.5 && n.start_sec <= musicSec + windowAfter + 0.5) {
        visibleAccomp.push(n);
      }
    }
  }

  // Stable global pitch bounds so the roll doesn't jump jitterily every bar
  const allPitched = [
    ...(leadTrack?.notes ?? []),
    ...(bassTrack?.notes ?? []),
    ...accompTracks.flatMap((t) => t.notes),
  ];
  const globalMin = allPitched.length ? Math.min(...allPitched.map((n) => n.midi)) - 3 : 40;
  const globalMax = allPitched.length ? Math.max(...allPitched.map((n) => n.midi)) + 4 : 84;
  const minMidi = Math.max(32, globalMin);
  const maxMidi = Math.min(96, Math.max(minMidi + 24, globalMax));
  const spanMidi = maxMidi - minMidi;

  const topPad = 88; // Room for chord symbols, Roman numerals, and motif brackets
  const bottomPad = 34;
  const midiToY = (m: number) =>
    rollH - bottomPad - ((m - minMidi) / spanMidi) * (rollH - topPad - bottomPad);
  const noteH = Math.max(10, Math.min(18, (rollH - topPad - bottomPad) / spanMidi * 0.92));

  const tonicPc = normalizePc(ir.metadata.global_key.tonic);
  const visibleMeasures = (ir.timeline?.measures ?? []).filter(
    (m) => m.end_sec >= musicSec - windowBefore && m.start_sec <= musicSec + windowAfter
  );
  const visibleChords = ir.harmony.filter(
    (c) => !c.is_continuation && c.end_sec >= musicSec - windowBefore && c.start_sec <= musicSec + windowAfter
  );

  // Active melody note for live piano keyboard cap
  const activeLeadNote = visibleLead.find((n) => musicSec >= n.start_sec && musicSec <= n.end_sec) ?? null;

  // Build bass voice-leading curved SVG path segments
  const bassArcs: Array<{ id: string; d: string; x1: number; y1: number; x2: number; y2: number; isActive: boolean }> = [];
  for (let i = 0; i < visibleBass.length - 1; i++) {
    const a = visibleBass[i];
    const b = visibleBass[i + 1];
    if (b.start_sec - a.end_sec > 1.2) continue;
    const x1 = timeToX(a.end_sec);
    const y1 = midiToY(a.midi);
    const x2 = timeToX(b.start_sec);
    const y2 = midiToY(b.midi);
    const mx = (x1 + x2) / 2;
    const isActive = musicSec >= a.start_sec && musicSec <= b.end_sec;
    bassArcs.push({
      id: `ba_${a.id}_${b.id}`,
      d: `M ${x1.toFixed(1)} ${y1.toFixed(1)} C ${mx.toFixed(1)} ${y1.toFixed(1)}, ${mx.toFixed(1)} ${y2.toFixed(1)}, ${x2.toFixed(1)} ${y2.toFixed(1)}`,
      x1,
      y1,
      x2,
      y2,
      isActive,
    });
  }

  // Visible motif brackets from Step 4 `ir.motifs`
  const visibleMotifs: Array<{
    key: string;
    label: string;
    x1: number;
    x2: number;
    yTop: number;
    isCurrent: boolean;
  }> = [];
  for (const motif of (ir.motifs ?? []).slice(0, 2)) {
    const shortId = motif.label.split("(")[0].trim();
    for (const occ of motif.occurrences) {
      if (occ.end_sec < musicSec - windowBefore || occ.start_sec > musicSec + windowAfter) continue;
      const notesInOcc = visibleLead.filter(
        (n) => n.start_sec >= occ.start_sec - 0.08 && n.start_sec <= occ.end_sec + 0.08
      );
      const topMidi = notesInOcc.length ? Math.max(...notesInOcc.map((n) => n.midi)) : maxMidi - 4;
      const varTxt = isZh ? (MOTIF_VAR_ZH[occ.variation] ?? occ.variation) : occ.variation;
      const octTxt = occ.transpose_semitones === 12 ? " +8度!" : occ.transpose_semitones === -12 ? " -8度" : "";
      visibleMotifs.push({
        key: `${motif.id}_${occ.start_sec.toFixed(2)}`,
        label: `${shortId} · ${varTxt}${octTxt}`,
        x1: timeToX(occ.start_sec),
        x2: timeToX(occ.end_sec),
        yTop: Math.max(topPad + 6, midiToY(topMidi) - 24),
        isCurrent: musicSec >= occ.start_sec && musicSec <= occ.end_sec,
      });
    }
  }

  return (
    <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: 14, minHeight: 0 }}>
      {/* HERO SCROLLING PIANO-ROLL CANVAS */}
      <div
        style={{
          flex: 1,
          backgroundColor: theme.isDark ? "#0F1420" : theme.surface,
          borderRadius: 20,
          border: `1.5px solid ${theme.border}`,
          position: "relative",
          overflow: "hidden",
          boxShadow: theme.isDark ? "inset 0 1px 0 rgba(255,255,255,0.05)" : "none",
        }}
      >
        <svg viewBox={`0 0 ${stageW} ${rollH}`} style={{ width: "100%", height: "100%", display: "block" }}>
          <defs>
            <linearGradient id="playheadGlow" x1="0" y1="0" x2="1" y2="0">
              <stop offset="0%" stopColor={theme.accent} stopOpacity="0" />
              <stop offset="50%" stopColor={theme.accent} stopOpacity="0.22" />
              <stop offset="100%" stopColor={theme.accent} stopOpacity="0" />
            </linearGradient>
            <filter id="noteBloom" x="-20%" y="-40%" width="140%" height="180%">
              <feGaussianBlur stdDeviation="4" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>

          {/* Subtle pitch grid (tonic & fifth octaves) */}
          {Array.from({ length: spanMidi + 1 }, (_, i) => minMidi + i)
            .filter((m) => m % 12 === tonicPc || m % 12 === (tonicPc + 7) % 12)
            .map((m) => {
              const isTonic = m % 12 === tonicPc;
              const y = midiToY(m);
              const octave = Math.floor(m / 12) - 1;
              return (
                <g key={`pg_${m}`}>
                  <line
                    x1={0}
                    y1={y}
                    x2={stageW}
                    y2={y}
                    stroke={isTonic ? `${theme.accent}2A` : `${theme.border}88`}
                    strokeDasharray={isTonic ? "none" : "4 6"}
                    strokeWidth={isTonic ? 1.4 : 1}
                  />
                  {isTonic && (
                    <text
                      x={14}
                      y={y - 5}
                      fontSize={12}
                      fontFamily="monospace"
                      fontWeight={700}
                      fill={theme.inkMuted}
                      opacity={0.7}
                    >
                      {ir.metadata.global_key.tonic}
                      {octave}
                    </text>
                  )}
                </g>
              );
            })}

          {/* Vertical barlines + Measure numbers */}
          {visibleMeasures.map((m) => {
            const x = timeToX(m.start_sec);
            return (
              <g key={`bar_${m.number}`}>
                <line
                  x1={x}
                  y1={topPad - 12}
                  x2={x}
                  y2={rollH}
                  stroke={theme.border}
                  strokeWidth={1.3}
                  opacity={0.75}
                />
                <text
                  x={x + 8}
                  y={rollH - 12}
                  fontSize={12}
                  fontFamily="monospace"
                  fontWeight={700}
                  fill={theme.inkMuted}
                  opacity={0.65}
                >
                  m.{m.number}
                </text>
              </g>
            );
          })}

          {/* Top Chord & Roman Numeral Lane (beats + borrowed/secondary dominant highlights) */}
          {visibleChords.map((c) => {
            const x = timeToX(c.start_sec);
            const isNow = activeChord?.id === c.id;
            const isBorrowed = c.function === "modal_interchange";
            const isSecDom = Boolean(c.secondary_target);
            const isInv = (c.inversion ?? 0) > 0;
            const badgeColor = isBorrowed
              ? theme.violet
              : isSecDom
                ? "#FB7185"
                : isInv
                  ? theme.sage
                  : theme.accent;
            return (
              <g key={`ch_hdr_${c.id}`}>
                {/* Subtle vertical chord-change divider */}
                <line
                  x1={x}
                  y1={24}
                  x2={x}
                  y2={topPad - 12}
                  stroke={isNow ? badgeColor : theme.border}
                  strokeWidth={isNow ? 2.5 : 1.2}
                />
                <rect
                  x={x + 6}
                  y={16}
                  width={Math.max(108, c.symbol.length * 14 + 54)}
                  height={48}
                  rx={10}
                  fill={isNow ? `${badgeColor}28` : theme.surface}
                  stroke={isNow || isBorrowed || isSecDom ? badgeColor : theme.border}
                  strokeWidth={isNow ? 2.2 : 1.2}
                />
                <text
                  x={x + 18}
                  y={39}
                  fontSize={20}
                  fontWeight={800}
                  fontFamily="monospace"
                  fill={isNow || isBorrowed || isSecDom ? badgeColor : theme.ink}
                >
                  {c.symbol}
                </text>
                <text
                  x={x + 18}
                  y={56}
                  fontSize={12}
                  fontWeight={700}
                  fontFamily="monospace"
                  fill={theme.inkMuted}
                >
                  {c.roman_numeral || c.function}
                  {isBorrowed ? (isZh ? " · 借用" : " · borrowed") : ""}
                  {isSecDom ? (isZh ? " · 副属" : " · applied") : ""}
                </text>
              </g>
            );
          })}

          {/* Accompaniment (Piano / Guitar) translucent chord-voicing blocks */}
          {visibleAccomp.map((n) => {
            const x1 = timeToX(n.start_sec);
            const x2 = timeToX(n.end_sec);
            const w = Math.max(8, x2 - x1 - 2);
            const y = midiToY(n.midi) - noteH * 0.45;
            const isSounding = musicSec >= n.start_sec && musicSec <= n.end_sec;
            return (
              <rect
                key={`acc_${n.id}`}
                x={x1}
                y={y}
                width={w}
                height={noteH * 0.85}
                rx={4}
                fill={isSounding ? "#818CF8" : "#6366F1"}
                fillOpacity={isSounding ? 0.62 : 0.25}
              />
            );
          })}

          {/* Bass Voice-Leading Curved Arcs */}
          {bassArcs.map((arc) => (
            <path
              key={arc.id}
              d={arc.d}
              fill="none"
              stroke={theme.sage}
              strokeWidth={arc.isActive ? 3.5 : 2.2}
              strokeOpacity={arc.isActive ? 0.9 : 0.52}
              strokeDasharray={arc.isActive ? "none" : "5 4"}
            />
          ))}

          {/* Bass Note Blocks (emerald glow) */}
          {visibleBass.map((n) => {
            const x1 = timeToX(n.start_sec);
            const x2 = timeToX(n.end_sec);
            const w = Math.max(12, x2 - x1 - 3);
            const y = midiToY(n.midi) - noteH * 0.55;
            const isSounding = musicSec >= n.start_sec && musicSec <= n.end_sec;
            return (
              <g key={`bs_${n.id}`} filter={isSounding ? "url(#noteBloom)" : undefined}>
                <rect
                  x={x1}
                  y={y}
                  width={w}
                  height={noteH * 1.1}
                  rx={6}
                  fill={isSounding ? "#34D399" : "#10B981"}
                  fillOpacity={isSounding ? 1 : 0.72}
                  stroke={isSounding ? "#ECFDF5" : "none"}
                  strokeWidth={isSounding ? 1.8 : 0}
                />
                {w >= 34 && (
                  <text
                    x={x1 + 8}
                    y={y + noteH * 0.85}
                    fontSize={11}
                    fontWeight={800}
                    fontFamily="monospace"
                    fill="#042F2E"
                  >
                    {n.pitch_name}
                  </text>
                )}
              </g>
            );
          })}

          {/* Lead Melody Connecting Contour Line */}
          {visibleLead.length >= 2 && (
            <polyline
              fill="none"
              stroke={theme.accent}
              strokeWidth={2.5}
              strokeOpacity={0.35}
              points={visibleLead
                .map((n) => `${timeToX((n.start_sec + n.end_sec) / 2).toFixed(1)},${midiToY(n.midi).toFixed(1)}`)
                .join(" ")}
            />
          )}

          {/* Lead Melody Note Blocks (Gold = Chord/Guide Tone, Cyan = Real-Chord NCT!) */}
          {visibleLead.map((n) => {
            const x1 = timeToX(n.start_sec);
            const x2 = timeToX(n.end_sec);
            const w = Math.max(14, x2 - x1 - 3);
            const isNct = isNonChordRelation(n.chord_relation);
            const isSounding = musicSec >= n.start_sec && musicSec <= n.end_sec;
            const hBoost = isSounding ? 3 : 0;
            const y = midiToY(n.midi) - (noteH + hBoost) * 0.55;
            const fill = isNct
              ? isSounding
                ? "#7DD3FC"
                : "#38BDF8"
              : isSounding
                ? "#FDE047"
                : "#F59E0B";
            const nctTag = isNct
              ? (isZh ? NCT_LABEL_ZH[n.chord_relation ?? ""] : NCT_LABEL_EN[n.chord_relation ?? ""]) ?? ""
              : "";

            return (
              <g key={`ld_${n.id}`} filter={isSounding ? "url(#noteBloom)" : undefined}>
                <rect
                  x={x1}
                  y={y}
                  width={w}
                  height={noteH * 1.15 + hBoost}
                  rx={7}
                  fill={fill}
                  fillOpacity={isSounding ? 1 : 0.88}
                  stroke={isSounding ? "#FFFFFF" : "none"}
                  strokeWidth={isSounding ? 2 : 0}
                />
                {w >= 34 && (
                  <text
                    x={x1 + 8}
                    y={y + noteH * 0.88}
                    fontSize={12}
                    fontWeight={800}
                    fontFamily="monospace"
                    fill="#0B0E14"
                  >
                    {n.pitch_name}
                  </text>
                )}
                {nctTag && (
                  <g>
                    <rect
                      x={x1}
                      y={y - 20}
                      width={isZh ? 48 : 34}
                      height={17}
                      rx={5}
                      fill="#0EA5E9"
                    />
                    <text
                      x={x1 + (isZh ? 24 : 17)}
                      y={y - 8}
                      textAnchor="middle"
                      fontSize={10}
                      fontWeight={800}
                      fill="#0B0E14"
                    >
                      {nctTag}
                    </text>
                  </g>
                )}
              </g>
            );
          })}

          {/* Animated Motif Brackets (from Step 4 `ir.motifs`) */}
          {visibleMotifs.map((mb) => {
            const w = Math.max(40, mb.x2 - mb.x1);
            return (
              <g key={mb.key} opacity={mb.isCurrent ? 1 : 0.72}>
                <path
                  d={`M ${mb.x1.toFixed(1)} ${(mb.yTop + 8).toFixed(1)} L ${mb.x1.toFixed(1)} ${mb.yTop.toFixed(1)} L ${(mb.x1 + w).toFixed(1)} ${mb.yTop.toFixed(1)} L ${(mb.x1 + w).toFixed(1)} ${(mb.yTop + 8).toFixed(1)}`}
                  fill="none"
                  stroke={mb.isCurrent ? "#FDE047" : theme.accent}
                  strokeWidth={mb.isCurrent ? 2.5 : 1.6}
                />
                <rect
                  x={mb.x1 + 6}
                  y={mb.yTop - 21}
                  width={Math.max(94, mb.label.length * 10 + 18)}
                  height={19}
                  rx={5}
                  fill={mb.isCurrent ? theme.accent : theme.surfaceWarm}
                  stroke={theme.accent}
                  strokeWidth={1}
                />
                <text
                  x={mb.x1 + 14}
                  y={mb.yTop - 8}
                  fontSize={11}
                  fontWeight={800}
                  fill={mb.isCurrent ? "#0B0E14" : theme.accent}
                >
                  {mb.label}
                </text>
              </g>
            );
          })}

          {/* Beat-Reactive Glowing Playhead */}
          <rect
            x={playheadX - 36}
            y={0}
            width={72}
            height={rollH}
            fill="url(#playheadGlow)"
            opacity={0.55 + beatPulse * 0.45}
          />
          <line
            x1={playheadX}
            y1={0}
            x2={playheadX}
            y2={rollH}
            stroke={theme.accent}
            strokeWidth={3.2}
          />
          <circle
            cx={playheadX}
            cy={12}
            r={5 + beatPulse * 3}
            fill={theme.accent}
          />
        </svg>

        {/* Compact Color Legend (Bottom-Left Inside Roll) */}
        <div
          style={{
            position: "absolute",
            left: 18,
            bottom: 14,
            display: "flex",
            alignItems: "center",
            gap: 16,
            padding: "6px 14px",
            borderRadius: 999,
            backgroundColor: theme.isDark ? "rgba(11, 14, 20, 0.82)" : "rgba(255,255,255,0.88)",
            border: `1px solid ${theme.border}`,
            fontSize: 12,
            color: theme.inkMuted,
          }}
        >
          <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <span style={{ width: 10, height: 10, borderRadius: 3, backgroundColor: "#F59E0B" }} />
            {isZh ? "主旋律和弦音" : "Lead Chord Tone"}
          </span>
          <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <span style={{ width: 10, height: 10, borderRadius: 3, backgroundColor: "#38BDF8" }} />
            {isZh ? "非和弦音 (NCT)" : "Non-Chord Tone"}
          </span>
          <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <span style={{ width: 10, height: 10, borderRadius: 3, backgroundColor: "#34D399" }} />
            {isZh ? "低音声部进行" : "Bass Voice-Leading"}
          </span>
          <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <span style={{ width: 10, height: 10, borderRadius: 3, backgroundColor: "#818CF8" }} />
            {isZh ? "和声伴奏" : "Harmony Comp"}
          </span>
        </div>
      </div>

      {/* FLOATING BOTTOM DOCK: LIVE GLOWING KEYBOARD (LEFT) + CHORD PROGRESSION RIBBON (RIGHT) */}
      <div
        style={{
          height: 176,
          display: "grid",
          gridTemplateColumns: "680px 1fr",
          gap: 16,
          flexShrink: 0,
        }}
      >
        <div
          style={{
            backgroundColor: theme.surface,
            borderRadius: 18,
            border: `1.5px solid ${theme.border}`,
            padding: "12px 18px",
            display: "flex",
            flexDirection: "column",
            justifyContent: "space-between",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span style={{ fontSize: 12, fontFamily: "monospace", fontWeight: 700, color: theme.inkMuted }}>
              {isZh ? "实时声部键盘 · LIVE VOICING" : "LIVE VOICING KEYBOARD"}
            </span>
            <span style={{ fontSize: 13, fontFamily: "monospace", fontWeight: 800, color: theme.accent }}>
              {activeChord ? `${activeChord.symbol} (${activeChord.pitch_classes.join(" · ")})` : "—"}
              {activeLeadNote ? `  |  ♪ ${activeLeadNote.pitch_name}` : ""}
            </span>
          </div>
          <LiveGlowKeyboard
            chordPcs={activeChord?.pitch_classes ?? []}
            chordRoot={activeChord?.root}
            activeMelodyMidi={activeLeadNote?.midi ?? null}
            theme={theme}
            height={112}
          />
        </div>

        <div
          style={{
            backgroundColor: theme.surface,
            borderRadius: 18,
            border: `1.5px solid ${theme.border}`,
            padding: "14px 20px",
          }}
        >
          <CompactProgressionRibbon
            progression={activeProgression}
            chords={progressionChords}
            activeChord={activeChord}
            showRoman={showRoman}
            showScale={showScale}
            beatPulse={beatPulse}
            theme={theme}
            isZh={isZh}
          />
        </div>
      </div>
    </div>
  );
};

/**
 * 3. DAW MULTI-TRACK ARRANGEMENT STAGE (Bilibili 编曲拉片 / Jacob Collier DAW Lanes)
 */
export const DAWArrangementStage: React.FC<{
  ir: MusicalIR;
  activeScene: SceneSegment | null;
  musicSec: number;
  activeChord: ChordEvent | null;
  activeProgression: ProgressionInfo | null;
  progressionChords: ChordEvent[];
  showRoman: boolean;
  showScale: boolean;
  beatPulse: number;
  fps: number;
  theme: VideoThemePalette;
  isZh: boolean;
}> = ({
  ir,
  activeScene,
  musicSec,
  activeChord,
  activeProgression,
  progressionChords,
  showRoman,
  showScale,
  beatPulse,
  fps,
  theme,
  isZh,
}) => {
  const secArr =
    ir.arrangement?.sections.find((s) => s.section_id === activeScene?.section_id) ??
    ir.arrangement?.sections.find(
      (s) => musicSec >= s.time_range[0] && musicSec <= s.time_range[1]
    ) ??
    null;

  const enteredSet = new Set(secArr?.entered_layers ?? []);
  const energyArc = ir.arrangement?.energy_arc ?? [];

  // Order tracks cleanly: Lead/Vocal -> Guitar -> Piano/Harmony -> Bass -> Drums
  const roleOrder = ["vocal", "solo", "melody", "guitar", "piano", "harmony", "bass", "drums"];
  const orderedTracks: TrackNotes[] = [...ir.tracks].sort(
    (a, b) =>
      (roleOrder.indexOf(a.role) === -1 ? 99 : roleOrder.indexOf(a.role)) -
      (roleOrder.indexOf(b.role) === -1 ? 99 : roleOrder.indexOf(b.role))
  );

  const windowBefore = 2.6;
  const windowAfter = 5.4;
  const laneCanvasW = 1480;
  const timeToX = (t: number) =>
    ((t - (musicSec - windowBefore)) / (windowBefore + windowAfter)) * laneCanvasW;
  const playheadX = timeToX(musicSec);

  const sceneLocalFrames = Math.max(
    0,
    Math.round((musicSec - (activeScene?.start_sec ?? 0)) * fps)
  );
  const entryBadgeSpr = spring({
    frame: sceneLocalFrames,
    fps,
    config: { damping: 12, stiffness: 180 },
  });

  return (
    <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: 14, minHeight: 0 }}>
      {/* DAW HEADER + LIVE ENERGY ARC SPARKLINE */}
      <div
        style={{
          height: 82,
          backgroundColor: theme.surface,
          borderRadius: 18,
          border: `1.5px solid ${theme.border}`,
          padding: "0 24px",
          display: "flex",
          alignItems: "center",
          justifyContent: "flex-start",
          gap: 36,
          flexShrink: 0,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
          <span
            style={{
              backgroundColor: theme.brass,
              color: "#0B0E14",
              fontSize: 12,
              fontWeight: 900,
              fontFamily: "monospace",
              padding: "5px 12px",
              borderRadius: 999,
            }}
          >
            {isZh ? "编曲多轨拉片 · DAW LANES" : "MULTI-TRACK ARRANGEMENT"}
          </span>
          <span style={{ fontSize: 22, fontWeight: 800, fontFamily: SERIF_FONT, color: theme.ink }}>
            {activeScene?.title ?? (isZh ? "段落编配" : "Section Arrangement")}
          </span>
          {secArr && (
            <span
              style={{
                fontSize: 13,
                fontWeight: 700,
                padding: "4px 12px",
                borderRadius: 999,
                backgroundColor: secArr.texture === "climax" ? theme.accentSoft : theme.surfaceWarm,
                color: secArr.texture === "climax" ? theme.accent : theme.inkMuted,
                border: `1px solid ${secArr.texture === "climax" ? theme.accent : theme.border}`,
              }}
            >
              {isZh ? (TEXTURE_ZH[secArr.texture] ?? secArr.texture) : secArr.texture.toUpperCase()} ·{" "}
              {Math.round(secArr.density_score * 100)}%
            </span>
          )}
        </div>

        {/* Energy Arc Mini Sparkline */}
        {energyArc.length >= 2 && (
          <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
            <span style={{ fontSize: 12, fontFamily: "monospace", color: theme.inkMuted }}>
              {isZh ? "全曲能量曲线" : "ENERGY ARC"}
            </span>
            <svg viewBox="0 0 220 46" style={{ width: 220, height: 46 }}>
              <polyline
                fill="none"
                stroke={theme.accent}
                strokeWidth={3}
                strokeLinecap="round"
                strokeLinejoin="round"
                points={energyArc
                  .map((e, i) => {
                    const x = 14 + (i / Math.max(1, energyArc.length - 1)) * 192;
                    const y = 38 - Math.min(1, Math.max(0, e)) * 30;
                    return `${x.toFixed(1)},${y.toFixed(1)}`;
                  })
                  .join(" ")}
              />
              {energyArc.map((e, i) => {
                const x = 14 + (i / Math.max(1, energyArc.length - 1)) * 192;
                const y = 38 - Math.min(1, Math.max(0, e)) * 30;
                const isThisSec = ir.arrangement?.sections[i]?.section_id === secArr?.section_id;
                return (
                  <circle
                    key={`ea_${i}`}
                    cx={x}
                    cy={y}
                    r={isThisSec ? 6 + beatPulse * 2 : 3.5}
                    fill={isThisSec ? "#FDE047" : theme.accent}
                    stroke="#0B0E14"
                    strokeWidth={1.5}
                  />
                );
              })}
            </svg>
          </div>
        )}
      </div>

      {/* MULTI-TRACK HORIZONTAL DAW LANES */}
      <div
        style={{
          flex: 1,
          backgroundColor: theme.isDark ? "#0F1420" : theme.surface,
          borderRadius: 20,
          border: `1.5px solid ${theme.border}`,
          padding: "16px 20px",
          display: "flex",
          flexDirection: "column",
          gap: 12,
          overflow: "hidden",
        }}
      >
        {orderedTracks.slice(0, 5).map((tr) => {
          const palette = ROLE_COLORS[tr.role] ?? ROLE_COLORS.harmony;
          const layerInfo = secArr?.layers.find((ly) => ly.role === tr.role) ?? null;
          const isActiveLayer = layerInfo ? layerInfo.active : true;
          const isNewlyEntered = enteredSet.has(tr.role);

          const visNotes = tr.notes.filter(
            (n) => n.end_sec >= musicSec - windowBefore && n.start_sec <= musicSec + windowAfter
          );
          const soundingNow = visNotes.some((n) => musicSec >= n.start_sec && musicSec <= n.end_sec);
          const meterLevel = soundingNow ? 0.68 + beatPulse * 0.3 : isActiveLayer ? 0.18 : 0.04;

          const minTrM = tr.notes.length ? Math.min(...tr.notes.map((n) => n.midi)) - 2 : 48;
          const maxTrM = tr.notes.length ? Math.max(...tr.notes.map((n) => n.midi)) + 2 : 72;
          const spanTr = Math.max(12, maxTrM - minTrM);

          const roleLabel = isZh ? (ROLE_NAME_ZH[tr.role] ?? tr.instrument) : tr.instrument;
          const patLabel = layerInfo?.pattern_role
            ? isZh
              ? (PATTERN_ROLE_ZH[layerInfo.pattern_role] ?? layerInfo.pattern_role)
              : layerInfo.pattern_role.replaceAll("_", " ")
            : "";

          return (
            <div
              key={tr.id}
              style={{
                flex: 1,
                display: "grid",
                gridTemplateColumns: "320px 1fr",
                gap: 14,
                backgroundColor: isNewlyEntered ? palette.bg : theme.surface,
                borderRadius: 14,
                border: `1.5px solid ${isNewlyEntered || soundingNow ? palette.main : theme.border}`,
                opacity: isActiveLayer ? 1 : 0.42,
                overflow: "hidden",
                boxShadow: isNewlyEntered ? `0 0 24px ${palette.main}2A` : "none",
              }}
            >
              {/* Left Track Header */}
              <div
                style={{
                  padding: "12px 16px",
                  borderRight: `1px solid ${theme.border}`,
                  display: "flex",
                  flexDirection: "column",
                  justifyContent: "space-between",
                  position: "relative",
                }}
              >
                <div
                  style={{
                    position: "absolute",
                    left: 0,
                    top: 0,
                    bottom: 0,
                    width: 6,
                    backgroundColor: palette.main,
                  }}
                />
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                  <span style={{ fontSize: 17, fontWeight: 800, color: theme.ink }}>{roleLabel}</span>
                  {isNewlyEntered && (
                    <span
                      style={{
                        fontSize: 11,
                        fontWeight: 900,
                        backgroundColor: palette.main,
                        color: "#0B0E14",
                        padding: "2px 8px",
                        borderRadius: 999,
                        transform: `scale(${interpolate(entryBadgeSpr, [0, 1], [0.7, 1]).toFixed(3)})`,
                      }}
                    >
                      {isZh ? "+ 新声部进入!" : "+ NEW LAYER!"}
                    </span>
                  )}
                </div>

                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: 12, color: theme.inkMuted }}>
                  <span>{patLabel || tr.instrument}</span>
                  {layerInfo?.register_low && layerInfo?.register_high && (
                    <span style={{ fontFamily: "monospace", color: palette.glow }}>
                      {layerInfo.register_low}–{layerInfo.register_high}
                    </span>
                  )}
                </div>

                {/* Animated LED Track Level Meter */}
                <div style={{ height: 7, borderRadius: 999, backgroundColor: theme.surfaceWarm, overflow: "hidden" }}>
                  <div
                    style={{
                      width: `${Math.round(meterLevel * 100)}%`,
                      height: "100%",
                      backgroundColor: soundingNow ? palette.glow : palette.main,
                      borderRadius: 999,
                    }}
                  />
                </div>
              </div>

              {/* Right Scrolling MIDI Clip Lane */}
              <div style={{ position: "relative", overflow: "hidden" }}>
                <svg viewBox={`0 0 ${laneCanvasW} 100`} preserveAspectRatio="none" style={{ width: "100%", height: "100%", display: "block" }}>
                  {(ir.timeline?.measures ?? [])
                    .filter((m) => m.end_sec >= musicSec - windowBefore && m.start_sec <= musicSec + windowAfter)
                    .map((m) => (
                      <line
                        key={`dl_${tr.id}_${m.number}`}
                        x1={timeToX(m.start_sec)}
                        y1={0}
                        x2={timeToX(m.start_sec)}
                        y2={100}
                        stroke={theme.border}
                        strokeWidth={1.2}
                        opacity={0.55}
                      />
                    ))}

                  {visNotes.map((n) => {
                    const x1 = timeToX(n.start_sec);
                    const x2 = timeToX(n.end_sec);
                    const w = Math.max(8, x2 - x1 - 2);
                    const y = 86 - ((n.midi - minTrM) / spanTr) * 72;
                    const hit = musicSec >= n.start_sec && musicSec <= n.end_sec;
                    return (
                      <rect
                        key={`dn_${tr.id}_${n.id}`}
                        x={x1}
                        y={y}
                        width={w}
                        height={hit ? 14 : 10}
                        rx={4}
                        fill={hit ? palette.glow : palette.main}
                        fillOpacity={hit ? 1 : 0.72}
                      />
                    );
                  })}

                  <line
                    x1={playheadX}
                    y1={0}
                    x2={playheadX}
                    y2={100}
                    stroke={theme.accent}
                    strokeWidth={3}
                  />
                </svg>
              </div>
            </div>
          );
        })}
      </div>

      {/* BOTTOM PROGRESSION RIBBON */}
      <div
        style={{
          height: 146,
          backgroundColor: theme.surface,
          borderRadius: 18,
          border: `1.5px solid ${theme.border}`,
          padding: "14px 22px",
          flexShrink: 0,
        }}
      >
        <CompactProgressionRibbon
          progression={activeProgression}
          chords={progressionChords}
          activeChord={activeChord}
          showRoman={showRoman}
          showScale={showScale}
          beatPulse={beatPulse}
          theme={theme}
          isZh={isZh}
        />
      </div>
    </div>
  );
};

/**
 * 4. SMOOTH ZOOMED PAPER-ON-DARK-DESK SCORE SPOTLIGHT
 * (Fixes clipped SVG headers & snapping scrollY with smooth interpolated camera glide + Vox amber highlighter)
 */
export const ScoreSpotlightStage: React.FC<{
  activeSheet: SheetMusicResult | null;
  notationTitle: string;
  activeScene: SceneSegment | null;
  activeMeasure: number;
  musicSec: number;
  activeChord: ChordEvent | null;
  activeProgression: ProgressionInfo | null;
  progressionChords: ChordEvent[];
  showRoman: boolean;
  showScale: boolean;
  beatPulse: number;
  theme: VideoThemePalette;
  isZh: boolean;
}> = ({
  activeSheet,
  notationTitle,
  activeScene,
  activeMeasure,
  musicSec,
  activeChord,
  activeProgression,
  progressionChords,
  showRoman,
  showScale,
  beatPulse,
  theme,
  isZh,
}) => {
  const stageW = 1760;
  const stageH = 610;
  const geoW = activeSheet?.geometry.width || 960;
  const geoH = activeSheet?.geometry.height || 520;
  const svgScale = stageW / Math.max(1, geoW);

  const measures = activeSheet?.geometry.measures ?? [];
  const activeBox = measures.find((m) => m.measure === activeMeasure) ?? measures[0] ?? null;

  // Smoothly interpolate scrollY across measure transitions so the score never jumps abruptly
  let scrollY = 0;
  if (activeBox) {
    const targetFor = (box: typeof activeBox) => {
      const center = (box.y + box.height / 2) * svgScale;
      const maxS = Math.max(0, geoH * svgScale - stageH + 140);
      return Math.min(maxS, Math.max(0, center - stageH * 0.45));
    };
    scrollY = targetFor(activeBox);
    const prevBox = measures.find((m) => m.measure === activeMeasure - 1);
    if (prevBox && Math.abs(prevBox.y - activeBox.y) > 8) {
      const elapsed = Math.max(0, musicSec - activeBox.start_sec);
      const tSmooth = interpolate(elapsed, [0, 0.55], [0, 1], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
      });
      const eased = 1 - Math.pow(1 - tSmooth, 3);
      scrollY = targetFor(prevBox) + (scrollY - targetFor(prevBox)) * eased;
    }
  }

  let playheadX = 0;
  let fillPct = 0;
  if (activeBox) {
    const span = Math.max(0.1, activeBox.end_sec - activeBox.start_sec);
    fillPct = Math.min(1, Math.max(0, (musicSec - activeBox.start_sec) / span));
    playheadX = (activeBox.x + activeBox.width * fillPct) * svgScale;
  }

  return (
    <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: 14, minHeight: 0 }}>
      {/* FLOATING IVORY PAPER SCORE CARD ON DARK STUDIO DESK */}
      <div
        style={{
          flex: 1,
          backgroundColor: theme.sheetBg,
          borderRadius: 20,
          border: `2px solid ${theme.border}`,
          boxShadow: theme.isDark ? "0 20px 56px rgba(0, 0, 0, 0.55)" : "none",
          display: "flex",
          flexDirection: "column",
          overflow: "hidden",
        }}
      >
        <div
          style={{
            height: 46,
            padding: "0 24px",
            backgroundColor: "#EFEAE0",
            borderBottom: "1px solid #DDD6C8",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            fontSize: 14,
            color: "#1B1917",
          }}
        >
          <span style={{ fontWeight: 800 }}>
            {isZh ? "乐谱聚焦 · " : "SCORE SPOTLIGHT · "}
            {notationTitle}
          </span>
          <span style={{ fontFamily: "monospace", color: "#57534E", fontWeight: 700 }}>
            {activeScene ? `${activeScene.title} (m.${activeScene.start_measure}–${activeScene.end_measure})` : `m.${activeMeasure}`}
          </span>
        </div>

        <div style={{ flex: 1, position: "relative", overflow: "hidden", padding: "28px 48px" }}>
          {activeSheet ? (
            <div
              style={{
                position: "relative",
                width: stageW,
                transform: `translateY(${-scrollY.toFixed(1)}px)`,
              }}
            >
              <div style={{ width: stageW, position: "relative", zIndex: 1 }} dangerouslySetInnerHTML={{ __html: activeSheet.svg }} />
              {activeBox && (
                <>
                  {/* Vox Amber Highlighter Sweep across active measure (rendered above SVG with multiply blend) */}
                  <div
                    style={{
                      position: "absolute",
                      zIndex: 2,
                      left: activeBox.x * svgScale,
                      top: activeBox.y * svgScale,
                      width: activeBox.width * svgScale * Math.max(0.06, fillPct),
                      height: activeBox.height * svgScale,
                      backgroundColor: "rgba(245, 158, 11, 0.28)",
                      mixBlendMode: "multiply",
                      borderRadius: 6,
                      pointerEvents: "none",
                    }}
                  />
                  <div
                    style={{
                      position: "absolute",
                      zIndex: 3,
                      left: activeBox.x * svgScale,
                      top: activeBox.y * svgScale,
                      width: activeBox.width * svgScale,
                      height: activeBox.height * svgScale,
                      border: "2.5px solid #D97706",
                      borderRadius: 8,
                      boxShadow: "0 0 14px rgba(217, 119, 6, 0.25)",
                      pointerEvents: "none",
                    }}
                  />
                  <div
                    style={{
                      position: "absolute",
                      zIndex: 4,
                      left: playheadX,
                      top: activeBox.y * svgScale - 6,
                      width: 3.5,
                      height: activeBox.height * svgScale + 12,
                      backgroundColor: "#D97706",
                      borderRadius: 2,
                      pointerEvents: "none",
                    }}
                  />
                </>
              )}
            </div>
          ) : (
            <div
              style={{
                height: "100%",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                color: "#57534E",
                fontSize: 20,
              }}
            >
              {isZh ? "正在加载矢量乐谱…" : "Loading engraved sheet music…"}
            </div>
          )}
        </div>
      </div>

      {/* BOTTOM PROGRESSION RIBBON */}
      <div
        style={{
          height: 148,
          backgroundColor: theme.surface,
          borderRadius: 18,
          border: `1.5px solid ${theme.border}`,
          padding: "14px 22px",
          flexShrink: 0,
        }}
      >
        <CompactProgressionRibbon
          progression={activeProgression}
          chords={progressionChords}
          activeChord={activeChord}
          showRoman={showRoman}
          showScale={showScale}
          beatPulse={beatPulse}
          theme={theme}
          isZh={isZh}
        />
      </div>
    </div>
  );
};

/**
 * 5. TAKEAWAY RECAP OUTRO SCENE (~4.5s closing editorial card)
 */
export const TakeawayOutroScene: React.FC<{
  ir: MusicalIR;
  takeaways: string[];
  localSec: number;
  fps: number;
  theme: VideoThemePalette;
  isZh: boolean;
}> = ({ ir, takeaways, localSec, fps, theme, isZh }) => {
  const localFrame = Math.round(localSec * fps);
  const headSpr = spring({ frame: localFrame, fps, config: { damping: 16, stiffness: 120 } });
  const items =
    takeaways.length > 0
      ? takeaways
      : [
          isZh
            ? `主调 ${ir.metadata.global_key.tonic} ${ir.metadata.global_key.mode} · ${Math.round(ir.metadata.bpm_global)} BPM 完整分析完成`
            : `Complete ${ir.metadata.global_key.tonic} ${ir.metadata.global_key.mode} analysis at ${Math.round(ir.metadata.bpm_global)} BPM`,
        ];

  return (
    <div
      style={{
        width: 1920,
        height: 1080,
        position: "relative",
        display: "flex",
        flexDirection: "column",
        justifyContent: "center",
        padding: "76px 140px",
        fontFamily: SANS_FONT,
        gap: 28,
      }}
    >
      <div
        style={{
          position: "absolute",
          inset: 0,
          background: theme.isDark
            ? "radial-gradient(ellipse 70% 60% at 22% 28%, rgba(52, 211, 153, 0.12), transparent 65%), radial-gradient(ellipse 65% 55% at 82% 76%, rgba(245, 158, 11, 0.14), transparent 65%)"
            : "none",
          pointerEvents: "none",
        }}
      />

      <div style={{ opacity: headSpr, transform: `translateY(${interpolate(headSpr, [0, 1], [18, 0]).toFixed(1)}px)` }}>
        <span
          style={{
            fontSize: 14,
            fontWeight: 800,
            fontFamily: "monospace",
            letterSpacing: 1.5,
            color: theme.sage,
            backgroundColor: theme.sageSoft,
            padding: "6px 14px",
            borderRadius: 999,
          }}
        >
          {isZh ? "创作与编曲复盘 · KEY TAKEAWAYS" : "COMPOSITION & ARRANGEMENT TAKEAWAYS"}
        </span>
        <h2
          style={{
            margin: "18px 0 0 0",
            fontSize: 52,
            fontWeight: 800,
            fontFamily: SERIF_FONT,
            color: theme.ink,
          }}
        >
          {isZh
            ? `从《${ir.metadata.title}》带走的 ${items.length} 个技法`
            : `${items.length} Techniques to Reuse from ${ir.metadata.title}`}
        </h2>
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: 18, marginTop: 8 }}>
        {items.slice(0, 4).map((text, idx) => {
          const itemSpr = spring({
            frame: Math.max(0, localFrame - (idx + 1) * 9),
            fps,
            config: { damping: 16, stiffness: 135 },
          });
          return (
            <div
              key={`tk_${idx}`}
              style={{
                opacity: itemSpr,
                transform: `translateX(${interpolate(itemSpr, [0, 1], [44, 0]).toFixed(1)}px)`,
                backgroundColor: theme.surface,
                borderRadius: 18,
                border: `1.5px solid ${theme.border}`,
                padding: "22px 28px",
                display: "flex",
                alignItems: "center",
                gap: 22,
              }}
            >
              <span
                style={{
                  width: 44,
                  height: 44,
                  borderRadius: 12,
                  backgroundColor: theme.accentSoft,
                  border: `1.5px solid ${theme.accent}`,
                  color: theme.accent,
                  fontFamily: "monospace",
                  fontWeight: 900,
                  fontSize: 18,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  flexShrink: 0,
                }}
              >
                0{idx + 1}
              </span>
              <span style={{ fontSize: 24, fontWeight: 600, color: theme.ink, lineHeight: 1.38 }}>
                {text}
              </span>
            </div>
          );
        })}
      </div>

      <div
        style={{
          marginTop: 12,
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          fontSize: 15,
          fontFamily: "monospace",
          color: theme.inkMuted,
          opacity: headSpr,
        }}
      >
        <span>
          Music Vibe · {ir.metadata.global_key.tonic} {ir.metadata.global_key.mode} ·{" "}
          {Math.round(ir.metadata.bpm_global)} BPM
        </span>
        <span>{isZh ? "理论分析 × 多轨编曲 × 交互对比" : "Theory × Arrangement × A/B Comparisons"}</span>
      </div>
    </div>
  );
};
