import React from "react";
import { interpolate, spring } from "remotion";
import type {
  CalloutItem,
  ChordEvent,
  MusicalIR,
  NoteEvent,
  ProgressionInfo,
  QAComparisonSegment,
  SceneSegment,
  SheetMusicResult,
  TrackNotes,
} from "../lib/types";
import type { VideoThemePalette } from "./timeline";
import { normalizePc } from "./visualizers";

export const VIDEO_SANS_FONT =
  '"Noto Sans CJK SC", "Noto Sans SC", "PingFang SC", "Microsoft YaHei", system-ui, -apple-system, sans-serif';
export const VIDEO_SERIF_FONT =
  '"Noto Sans CJK SC", "Noto Serif CJK SC", "Noto Sans SC", "PingFang SC", Georgia, serif';

const SANS_FONT = VIDEO_SANS_FONT;
const SERIF_FONT = VIDEO_SERIF_FONT;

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
  passing_tone: "Passing Tone",
  neighbor_tone: "Neighbor Tone",
  suspension: "Suspension",
  anticipation: "Anticipation",
  appoggiatura: "Appoggiatura",
  escape_tone: "Escape Tone",
  color_tension: "Color Tension",
  chromatic_non_chord_tone: "Chromatic NCT",
};

const NCT_STYLE: Record<string, { main: string; glow: string; bg: string }> = {
  passing_tone: { main: "#06B6D4", glow: "#67E8F9", bg: "rgba(6, 182, 212, 0.24)" },
  color_tension: { main: "#EC4899", glow: "#F9A8D4", bg: "rgba(236, 72, 153, 0.24)" },
  neighbor_tone: { main: "#A855F7", glow: "#D8B4FE", bg: "rgba(168, 85, 247, 0.24)" },
  suspension: { main: "#F43F5E", glow: "#FDA4AF", bg: "rgba(244, 63, 94, 0.24)" },
  anticipation: { main: "#84CC16", glow: "#BEF264", bg: "rgba(132, 204, 22, 0.24)" },
  appoggiatura: { main: "#FB923C", glow: "#FDBA74", bg: "rgba(251, 146, 60, 0.24)" },
  escape_tone: { main: "#14B8A6", glow: "#5EEAD4", bg: "rgba(20, 184, 166, 0.24)" },
  chromatic_non_chord_tone: { main: "#E879F9", glow: "#F5D0FE", bg: "rgba(232, 121, 249, 0.24)" },
};

const DEFAULT_NCT_STYLE = { main: "#06B6D4", glow: "#67E8F9", bg: "rgba(6, 182, 212, 0.24)" };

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
    <div style={{ display: "flex", flexDirection: "column", gap: 10, height: "100%", justifyContent: "space-between", fontFamily: SANS_FONT }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 12, minWidth: 0 }}>
          <span
            style={{
              fontSize: 15,
              fontFamily: SANS_FONT,
              fontWeight: 800,
              letterSpacing: 0.8,
              color: theme.isDark ? "#CBD5E1" : theme.inkMuted,
              textTransform: "uppercase",
            }}
          >
            {isZh ? "和弦进行" : "PROGRESSION"}
          </span>
          <span
            style={{
              fontSize: 18,
              fontWeight: 800,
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
              fontSize: 15,
              fontFamily: "monospace",
              fontWeight: 800,
              color: theme.sage,
              backgroundColor: theme.sageSoft,
              border: `1px solid ${theme.sage}55`,
              padding: "4px 12px",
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
                padding: "10px 16px",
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
                    fontSize: isActive ? 30 : 22,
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
                      fontSize: 13,
                      fontWeight: 900,
                      fontFamily: SANS_FONT,
                      padding: "3px 8px",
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
                    fontSize: 15,
                    fontFamily: "monospace",
                    fontWeight: 700,
                    color: isActive ? theme.ink : "#B8C4D9",
                    marginTop: 4,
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
        top: 102,
        right: 36,
        maxWidth: 620,
        zIndex: 25,
        opacity,
        transform: `translateX(${translateX.toFixed(1)}px)`,
        backgroundColor: theme.isDark ? "rgba(13, 18, 30, 0.95)" : "rgba(255, 255, 255, 0.97)",
        borderRadius: 20,
        border: `2px solid ${catColor}AA`,
        boxShadow: `0 20px 52px rgba(0, 0, 0, 0.55), 0 0 28px ${catColor}30`,
        padding: "20px 26px",
        backdropFilter: "blur(12px)",
        fontFamily: SANS_FONT,
      }}
    >
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <span
            style={{
              backgroundColor: catColor,
              color: "#0B0E14",
              fontSize: 15,
              fontWeight: 900,
              fontFamily: SANS_FONT,
              padding: "4px 13px",
              borderRadius: 999,
              letterSpacing: 0.5,
            }}
          >
            {callout.badge || (isZh ? "乐理亮点" : "SPOTLIGHT")}
          </span>
          <span style={{ fontSize: 15, fontFamily: "monospace", fontWeight: 700, color: "#CBD5E1" }}>
            m.{callout.anchor_measure}
          </span>
        </div>
      </div>

      {/* Vox-style highlighter sweep behind title */}
      <div style={{ position: "relative", display: "inline-block", marginTop: 10 }}>
        <div
          style={{
            position: "absolute",
            left: -4,
            bottom: 2,
            height: 13,
            width: `calc(${sweepPct.toFixed(1)}% + 8px)`,
            backgroundColor: `${catColor}46`,
            borderRadius: 4,
            zIndex: 0,
          }}
        />
        <div
          style={{
            position: "relative",
            zIndex: 1,
            fontSize: 27,
            fontWeight: 800,
            fontFamily: SANS_FONT,
            color: theme.ink,
            lineHeight: 1.28,
          }}
        >
          {callout.title}
        </div>
      </div>

      <p
        style={{
          margin: "10px 0 0 0",
          fontSize: 20,
          fontWeight: 500,
          lineHeight: 1.52,
          color: theme.isDark ? "#E2E8F0" : theme.inkMuted,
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
          gap: 14,
          padding: "10px 26px",
          borderRadius: 999,
          backgroundColor: theme.surface,
          border: `1.5px solid ${theme.border}`,
          fontSize: 19,
          fontFamily: SANS_FONT,
          color: theme.accent,
          fontWeight: 800,
          letterSpacing: 0.8,
        }}
      >
        <span>{isZh ? "作曲与编曲深度拆解" : "COMPOSITION & ARRANGEMENT BREAKDOWN"}</span>
        <span style={{ color: theme.inkMuted }}>·</span>
        <span style={{ color: theme.ink, fontFamily: "monospace" }}>
          {ir.metadata.global_key.tonic} {ir.metadata.global_key.mode} · {Math.round(ir.metadata.bpm_global)} BPM ·{" "}
          {ir.metadata.time_signature}
        </span>
      </div>

      {/* Main Song Title */}
      <h1
        style={{
          margin: "28px 0 0 0",
          fontSize: 82,
          fontWeight: 900,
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
            marginTop: 28,
            padding: "8px 20px",
            transform: `translateY(${interpolate(tagSpr, [0, 1], [20, 0]).toFixed(1)}px)`,
            opacity: tagSpr,
          }}
        >
          <div
            style={{
              position: "absolute",
              left: 0,
              bottom: 4,
              height: 20,
              width: `${sweepPct.toFixed(1)}%`,
              backgroundColor: `${theme.accent}3E`,
              borderRadius: 6,
            }}
          />
          <span
            style={{
              position: "relative",
              zIndex: 1,
              fontSize: 32,
              fontWeight: 800,
              fontFamily: SANS_FONT,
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
          marginTop: 48,
          display: "flex",
          alignItems: "center",
          gap: 16,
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
                  padding: "12px 22px",
                  borderRadius: 14,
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
                      fontSize: 16,
                      fontWeight: 900,
                      fontFamily: "monospace",
                      padding: "3px 9px",
                      borderRadius: 6,
                      backgroundColor: theme.accentSoft,
                      color: theme.accent,
                    }}
                  >
                    {secInfo.form_letter}
                  </span>
                )}
                <span style={{ fontSize: 20, fontWeight: 800, color: theme.ink, fontFamily: SANS_FONT }}>{sc.title}</span>
                <span style={{ fontSize: 15, fontFamily: "monospace", color: "#CBD5E1" }}>
                  m.{sc.start_measure}–{sc.end_measure}
                </span>
              </div>
              {idx < Math.min(scenes.length, 6) - 1 && (
                <span style={{ fontSize: 22, color: theme.inkMuted }}>→</span>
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
  for (const [mIdx, motif] of (ir.motifs ?? []).slice(0, 2).entries()) {
    const shortId = motif.label.split("(")[0].trim();
    for (const occ of motif.occurrences) {
      if (occ.end_sec < musicSec - windowBefore || occ.start_sec > musicSec + windowAfter) continue;
      const notesInOcc = visibleLead.filter(
        (n) => n.start_sec >= occ.start_sec - 0.08 && n.start_sec <= occ.end_sec + 0.08
      );
      const topMidi = notesInOcc.length ? Math.max(...notesInOcc.map((n) => n.midi)) : maxMidi - 4;
      const varTxt = isZh ? (MOTIF_VAR_ZH[occ.variation] ?? occ.variation) : occ.variation;
      const octTxt = occ.transpose_semitones === 12 ? " +8度!" : occ.transpose_semitones === -12 ? " -8度" : "";
      const x1 = timeToX(occ.start_sec);
      const x2 = timeToX(occ.end_sec);
      const baseY = Math.max(topPad + 38, midiToY(topMidi) - 34);
      const overlapsPrev = visibleMotifs.some(
        (prev) => x1 < prev.x2 + 12 && x2 > prev.x1 - 12 && Math.abs(prev.yTop - baseY) < 42
      );
      visibleMotifs.push({
        key: `${motif.id}_${occ.start_sec.toFixed(2)}`,
        label: `${shortId} · ${varTxt}${octTxt}`,
        x1,
        x2,
        yTop: overlapsPrev ? Math.max(topPad + 36, baseY - 46 - mIdx * 4) : baseY,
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
            <pattern id="nctDiagStripe" width="10" height="10" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
              <rect width="10" height="10" fill="#06B6D4" />
              <line x1="0" y1="0" x2="0" y2="10" stroke="rgba(255,255,255,0.45)" strokeWidth="4" />
            </pattern>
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
                      fontSize={14}
                      fontFamily="monospace"
                      fontWeight={700}
                      fill={theme.inkMuted}
                      opacity={0.8}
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
                  y={rollH - 14}
                  fontSize={14}
                  fontFamily="monospace"
                  fontWeight={700}
                  fill={theme.inkMuted}
                  opacity={0.72}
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
                  y={14}
                  width={Math.max(132, c.symbol.length * 16 + (isBorrowed || isSecDom ? 88 : 58))}
                  height={56}
                  rx={12}
                  fill={isNow ? `${badgeColor}28` : theme.surface}
                  stroke={isNow || isBorrowed || isSecDom ? badgeColor : theme.border}
                  strokeWidth={isNow ? 2.4 : 1.3}
                />
                <text
                  x={x + 18}
                  y={40}
                  fontSize={24}
                  fontWeight={800}
                  fontFamily="monospace"
                  fill={isNow || isBorrowed || isSecDom ? badgeColor : theme.ink}
                >
                  {c.symbol}
                </text>
                <text
                  x={x + 18}
                  y={61}
                  fontSize={15}
                  fontWeight={700}
                  fontFamily={SANS_FONT}
                  fill={isNow ? theme.ink : "#B8C4D9"}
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

          {/* Subtle Color-Matched Resolution Arcs for Non-Chord Tones (no text clutter in roll) */}
          {visibleLead.map((n, idx) => {
            if (!isNonChordRelation(n.chord_relation)) return null;
            const nctStyle = NCT_STYLE[n.chord_relation ?? ""] ?? DEFAULT_NCT_STYLE;
            const prev = idx > 0 ? visibleLead[idx - 1] : null;
            const next = idx < visibleLead.length - 1 ? visibleLead[idx + 1] : null;
            const cx = timeToX((n.start_sec + n.end_sec) / 2);
            const cy = midiToY(n.midi);
            const nearPlayhead = musicSec >= n.start_sec - 0.45 && musicSec <= n.end_sec + 0.65;
            return (
              <g key={`nct_arc_${n.id}`} opacity={nearPlayhead ? 0.95 : 0.48}>
                {prev && n.start_sec - prev.end_sec < 1.2 && (
                  <path
                    d={`M ${timeToX((prev.start_sec + prev.end_sec) / 2).toFixed(1)} ${midiToY(prev.midi).toFixed(1)} Q ${((timeToX((prev.start_sec + prev.end_sec) / 2) + cx) / 2).toFixed(1)} ${(Math.min(midiToY(prev.midi), cy) - 20).toFixed(1)} ${cx.toFixed(1)} ${cy.toFixed(1)}`}
                    fill="none"
                    stroke={nctStyle.main}
                    strokeWidth={nearPlayhead ? 3 : 2}
                    strokeDasharray="5 4"
                  />
                )}
                {next && next.start_sec - n.end_sec < 1.2 && (
                  <>
                    <path
                      d={`M ${cx.toFixed(1)} ${cy.toFixed(1)} Q ${((cx + timeToX((next.start_sec + next.end_sec) / 2)) / 2).toFixed(1)} ${(Math.min(cy, midiToY(next.midi)) - 20).toFixed(1)} ${timeToX((next.start_sec + next.end_sec) / 2).toFixed(1)} ${midiToY(next.midi).toFixed(1)}`}
                      fill="none"
                      stroke={nctStyle.glow}
                      strokeWidth={nearPlayhead ? 3.2 : 2.2}
                    />
                    <circle
                      cx={timeToX((next.start_sec + next.end_sec) / 2)}
                      cy={midiToY(next.midi)}
                      r={nearPlayhead ? 5.5 : 3.6}
                      fill={nctStyle.glow}
                      stroke="#0B0E14"
                      strokeWidth={1.4}
                    />
                  </>
                )}
              </g>
            );
          })}

          {/* Lead Melody Note Blocks (Clean Pure Color Coding — NO floating text tags over notes!) */}
          {visibleLead.map((n) => {
            const x1 = timeToX(n.start_sec);
            const x2 = timeToX(n.end_sec);
            const w = Math.max(16, x2 - x1 - 3);
            const isNct = isNonChordRelation(n.chord_relation);
            const nctStyle = NCT_STYLE[n.chord_relation ?? ""] ?? DEFAULT_NCT_STYLE;
            const isSounding = musicSec >= n.start_sec && musicSec <= n.end_sec;
            const hBoost = isSounding ? 4 : isNct ? 1.5 : 0;
            const y = midiToY(n.midi) - (noteH + hBoost) * 0.55;
            const fill = isNct
              ? isSounding
                ? nctStyle.glow
                : nctStyle.main
              : isSounding
                ? "#FDE047"
                : "#F59E0B";

            return (
              <g key={`ld_${n.id}`} filter={isSounding ? "url(#noteBloom)" : undefined}>
                <rect
                  x={x1}
                  y={y}
                  width={w}
                  height={noteH * 1.18 + hBoost}
                  rx={7}
                  fill={fill}
                  fillOpacity={isSounding ? 1 : 0.94}
                  stroke={isSounding ? "#FFFFFF" : isNct ? nctStyle.glow : "none"}
                  strokeWidth={isSounding ? 2.4 : isNct ? 1.6 : 0}
                />
                {w >= 36 && (
                  <text
                    x={x1 + 8}
                    y={y + noteH * 0.9}
                    fontSize={13}
                    fontWeight={900}
                    fontFamily="monospace"
                    fill="#0B0E14"
                  >
                    {n.pitch_name}
                  </text>
                )}
              </g>
            );
          })}

          {/* Animated Motif Brackets (Enlarged 21px Bold for Effortless Video Readability) */}
          {visibleMotifs.map((mb) => {
            const w = Math.max(64, mb.x2 - mb.x1);
            // Measure approximate pill width accounting for wider CJK glyphs vs ASCII
            let approxTextW = 0;
            for (const ch of mb.label) {
              approxTextW += ch.charCodeAt(0) > 255 ? 22 : 12.5;
            }
            const pillW = Math.max(176, Math.round(approxTextW + 36));
            return (
              <g key={mb.key} opacity={mb.isCurrent ? 1 : 0.86}>
                <path
                  d={`M ${mb.x1.toFixed(1)} ${(mb.yTop + 12).toFixed(1)} L ${mb.x1.toFixed(1)} ${mb.yTop.toFixed(1)} L ${(mb.x1 + w).toFixed(1)} ${mb.yTop.toFixed(1)} L ${(mb.x1 + w).toFixed(1)} ${(mb.yTop + 12).toFixed(1)}`}
                  fill="none"
                  stroke={mb.isCurrent ? "#FDE047" : theme.accent}
                  strokeWidth={mb.isCurrent ? 3.5 : 2.2}
                />
                <rect
                  x={mb.x1 + 6}
                  y={mb.yTop - 38}
                  width={pillW}
                  height={36}
                  rx={10}
                  fill={mb.isCurrent ? theme.accent : "rgba(21, 27, 42, 0.94)"}
                  stroke={mb.isCurrent ? "#FDE047" : theme.accent}
                  strokeWidth={mb.isCurrent ? 2.4 : 1.8}
                />
                <text
                  x={mb.x1 + 22}
                  y={mb.yTop - 13}
                  fontSize={21}
                  fontWeight={900}
                  fontFamily={SANS_FONT}
                  fill={mb.isCurrent ? "#0B0E14" : "#FDE047"}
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

        {/* Bottom-Left Base Voice Color Legend */}
        <div
          style={{
            position: "absolute",
            left: 18,
            bottom: 14,
            display: "flex",
            alignItems: "center",
            gap: 20,
            padding: "9px 20px",
            borderRadius: 14,
            backgroundColor: theme.isDark ? "rgba(11, 14, 22, 0.90)" : "rgba(255,255,255,0.92)",
            border: `1.5px solid ${theme.border}`,
            fontSize: 16,
            fontWeight: 700,
            fontFamily: SANS_FONT,
            color: theme.isDark ? "#E2E8F0" : theme.inkMuted,
          }}
        >
          <span style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <span style={{ width: 14, height: 14, borderRadius: 4, backgroundColor: "#F59E0B" }} />
            {isZh ? "主旋律和弦音" : "Chord Tone"}
          </span>
          <span style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <span style={{ width: 14, height: 14, borderRadius: 4, backgroundColor: "#34D399" }} />
            {isZh ? "低音声部" : "Bass"}
          </span>
          <span style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <span style={{ width: 14, height: 14, borderRadius: 4, backgroundColor: "#818CF8" }} />
            {isZh ? "和声伴奏" : "Harmony"}
          </span>
        </div>

        {/* Dedicated Dynamic Color-Key Tab (opens automatically ONLY when non-chord tones appear in view!) */}
        {(() => {
          const presentSet = new Set<string>();
          const activeSet = new Set<string>();
          for (const n of visibleLead) {
            if (isNonChordRelation(n.chord_relation) && n.chord_relation) {
              presentSet.add(n.chord_relation);
              if (musicSec >= n.start_sec - 0.12 && musicSec <= n.end_sec + 0.45) {
                activeSet.add(n.chord_relation);
              }
            }
          }
          const orderedTypes = Object.keys(NCT_LABEL_ZH).filter((k) => presentSet.has(k));
          if (orderedTypes.length === 0) return null;

          return (
            <div
              style={{
                position: "absolute",
                right: 18,
                bottom: 14,
                display: "flex",
                alignItems: "center",
                gap: 12,
                padding: "8px 18px",
                borderRadius: 16,
                backgroundColor: "rgba(13, 18, 30, 0.94)",
                border: `1.5px solid ${activeSet.size > 0 ? "#67E8F9" : theme.border}`,
                boxShadow:
                  activeSet.size > 0
                    ? "0 10px 32px rgba(0, 0, 0, 0.5), 0 0 20px rgba(6, 182, 212, 0.25)"
                    : "0 10px 28px rgba(0, 0, 0, 0.4)",
                fontFamily: SANS_FONT,
              }}
            >
              <span
                style={{
                  fontSize: 14,
                  fontWeight: 800,
                  color: "#94A3B8",
                  paddingRight: 10,
                  borderRight: `1px solid ${theme.border}`,
                  letterSpacing: 0.4,
                }}
              >
                {isZh ? "非和弦音色标" : "NCT COLOR KEY"}
              </span>
              {orderedTypes.map((rel) => {
                const st = NCT_STYLE[rel] ?? DEFAULT_NCT_STYLE;
                const label = isZh ? (NCT_LABEL_ZH[rel] ?? rel) : (NCT_LABEL_EN[rel] ?? rel);
                const isLit = activeSet.has(rel);
                return (
                  <div
                    key={`nct_tab_${rel}`}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: 9,
                      padding: "5px 14px",
                      borderRadius: 10,
                      backgroundColor: isLit ? st.bg : "rgba(255, 255, 255, 0.04)",
                      border: `2px solid ${isLit ? st.glow : `${st.main}66`}`,
                      boxShadow: isLit ? `0 0 18px ${st.main}55` : "none",
                      transform: `scale(${isLit ? 1.06 : 1})`,
                    }}
                  >
                    <span
                      style={{
                        width: 16,
                        height: 16,
                        borderRadius: 4,
                        backgroundColor: isLit ? st.glow : st.main,
                        boxShadow: isLit ? `0 0 10px ${st.glow}` : "none",
                        flexShrink: 0,
                      }}
                    />
                    <span
                      style={{
                        fontSize: 17,
                        fontWeight: 800,
                        color: isLit ? "#FFFFFF" : "#E2E8F0",
                      }}
                    >
                      {label}
                    </span>
                  </div>
                );
              })}
            </div>
          );
        })()}
      </div>

      {/* FLOATING BOTTOM DOCK: LIVE GLOWING KEYBOARD (LEFT) + CHORD PROGRESSION RIBBON (RIGHT) */}
      <div
        style={{
          height: 182,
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
            <span style={{ fontSize: 15, fontFamily: SANS_FONT, fontWeight: 800, color: "#CBD5E1" }}>
              {isZh ? "实时声部键盘 · LIVE VOICING" : "LIVE VOICING KEYBOARD"}
            </span>
            <span style={{ fontSize: 16, fontFamily: "monospace", fontWeight: 800, color: theme.accent }}>
              {activeChord ? `${activeChord.symbol} (${activeChord.pitch_classes.join(" · ")})` : "—"}
              {activeLeadNote ? `  |  ♪ ${activeLeadNote.pitch_name}` : ""}
            </span>
          </div>
          <LiveGlowKeyboard
            chordPcs={activeChord?.pitch_classes ?? []}
            chordRoot={activeChord?.root}
            activeMelodyMidi={activeLeadNote?.midi ?? null}
            theme={theme}
            height={114}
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
        <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
          <span
            style={{
              backgroundColor: theme.brass,
              color: "#0B0E14",
              fontSize: 15,
              fontWeight: 900,
              fontFamily: SANS_FONT,
              padding: "6px 14px",
              borderRadius: 999,
            }}
          >
            {isZh ? "编曲多轨拉片 · DAW LANES" : "MULTI-TRACK ARRANGEMENT"}
          </span>
          <span style={{ fontSize: 27, fontWeight: 800, fontFamily: SANS_FONT, color: theme.ink }}>
            {activeScene?.title ?? (isZh ? "段落编配" : "Section Arrangement")}
          </span>
          {secArr && (
            <span
              style={{
                fontSize: 16,
                fontWeight: 800,
                fontFamily: SANS_FONT,
                padding: "5px 14px",
                borderRadius: 999,
                backgroundColor: secArr.texture === "climax" ? theme.accentSoft : theme.surfaceWarm,
                color: secArr.texture === "climax" ? theme.accent : "#CBD5E1",
                border: `1.5px solid ${secArr.texture === "climax" ? theme.accent : theme.border}`,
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
            <span style={{ fontSize: 15, fontFamily: SANS_FONT, fontWeight: 700, color: "#CBD5E1" }}>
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
                gridTemplateColumns: "340px 1fr",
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
                  padding: "12px 18px",
                  borderRight: `1px solid ${theme.border}`,
                  display: "flex",
                  flexDirection: "column",
                  justifyContent: "space-between",
                  position: "relative",
                  fontFamily: SANS_FONT,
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
                  <span style={{ fontSize: 23, fontWeight: 800, color: theme.ink }}>{roleLabel}</span>
                  {isNewlyEntered && (
                    <span
                      style={{
                        fontSize: 14,
                        fontWeight: 900,
                        backgroundColor: palette.main,
                        color: "#0B0E14",
                        padding: "3px 10px",
                        borderRadius: 999,
                        transform: `scale(${interpolate(entryBadgeSpr, [0, 1], [0.7, 1]).toFixed(3)})`,
                      }}
                    >
                      {isZh ? "+ 新声部进入!" : "+ NEW LAYER!"}
                    </span>
                  )}
                </div>

                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: 16, fontWeight: 600, color: "#D1DCEF" }}>
                  <span>{patLabel || tr.instrument}</span>
                  {layerInfo?.register_low && layerInfo?.register_high && (
                    <span style={{ fontFamily: "monospace", fontSize: 15, fontWeight: 700, color: palette.glow }}>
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
 * 5. A/B RESEARCH LAB CHAPTER INTRO (~2.6s breathing card between full music & A/B comparisons)
 */
export const QAResearchIntroScene: React.FC<{
  ir: MusicalIR;
  qaList: QAComparisonSegment[];
  localSec: number;
  totalSec: number;
  fps: number;
  theme: VideoThemePalette;
  isZh: boolean;
}> = ({ ir, qaList, localSec, totalSec, fps, theme, isZh }) => {
  const localFrame = Math.round(localSec * fps);
  const headSpr = spring({ frame: localFrame, fps, config: { damping: 16, stiffness: 120 } });
  const cardSpr = spring({ frame: Math.max(0, localFrame - 10), fps, config: { damping: 16, stiffness: 130 } });
  const fadeIn = interpolate(localSec, [0, 0.35], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const fadeOut = interpolate(localSec, [Math.max(0.5, totalSec - 0.5), totalSec], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const sweepPct = interpolate(localSec, [0.35, 1.2], [0, 100], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const firstQa = qaList[0];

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
        padding: "80px 140px",
        fontFamily: SANS_FONT,
        opacity: Math.min(fadeIn, fadeOut),
        gap: 28,
        overflow: "hidden",
      }}
    >
      {/* Ambient Violet + Amber Research Lab Glow */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          background:
            "radial-gradient(ellipse 70% 60% at 32% 35%, rgba(167, 139, 250, 0.18), transparent 68%), radial-gradient(ellipse 65% 55% at 72% 68%, rgba(245, 158, 11, 0.16), transparent 68%)",
          pointerEvents: "none",
        }}
      />

      {/* Animated Equalizer Lab Emblem */}
      <div
        style={{
          display: "flex",
          alignItems: "flex-end",
          gap: 7,
          height: 44,
          opacity: headSpr,
          transform: `translateY(${interpolate(headSpr, [0, 1], [16, 0]).toFixed(1)}px)`,
        }}
      >
        {[0, 1, 2, 3, 4, 5, 6].map((i) => {
          const h = 14 + Math.abs(Math.sin(localSec * 5.2 + i * 0.9)) * 28;
          return (
            <div
              key={`lab_eq_${i}`}
              style={{
                width: 7,
                height: h,
                borderRadius: 4,
                backgroundColor: i % 2 === 0 ? theme.accent : theme.violet,
              }}
            />
          );
        })}
      </div>

      <span
        style={{
          opacity: headSpr,
          fontSize: 19,
          fontWeight: 900,
          letterSpacing: 1.2,
          color: theme.violet,
          backgroundColor: theme.violetSoft,
          border: `1.5px solid ${theme.violet}77`,
          padding: "8px 22px",
          borderRadius: 999,
        }}
      >
        {isZh ? "曲末深度对比实验室 · A/B RESEARCH LAB" : "POST-TRACK DEEP DIVE · A/B RESEARCH LAB"}
      </span>

      <div style={{ position: "relative", opacity: headSpr, textAlign: "center" }}>
        <div
          style={{
            position: "absolute",
            left: -8,
            bottom: 4,
            height: 22,
            width: `calc(${sweepPct.toFixed(1)}% + 16px)`,
            backgroundColor: `${theme.accent}35`,
            borderRadius: 8,
          }}
        />
        <h2
          style={{
            position: "relative",
            zIndex: 1,
            margin: 0,
            fontSize: 64,
            fontWeight: 900,
            fontFamily: SANS_FONT,
            color: theme.ink,
          }}
        >
          {isZh ? "接下来：和声与编曲对比实验" : "Up Next: Harmony & Arrangement Lab"}
        </h2>
      </div>

      {/* Preview Card of Upcoming A/B Research Questions */}
      {firstQa && (
        <div
          style={{
            marginTop: 12,
            opacity: cardSpr,
            transform: `translateY(${interpolate(cardSpr, [0, 1], [24, 0]).toFixed(1)}px)`,
            backgroundColor: theme.surface,
            borderRadius: 22,
            border: `2px solid ${theme.border}`,
            padding: "28px 40px",
            maxWidth: 1320,
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            gap: 14,
            boxShadow: "0 20px 60px rgba(0, 0, 0, 0.45)",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 14, fontSize: 22, fontWeight: 800 }}>
            <span
              style={{
                padding: "4px 14px",
                borderRadius: 999,
                backgroundColor: theme.accentSoft,
                color: theme.accent,
                border: `1.5px solid ${theme.accent}`,
              }}
            >
              {isZh ? `回顾第 ${firstQa.anchor_measure} 小节` : `Revisit Measure ${firstQa.anchor_measure}`}
            </span>
            <span style={{ color: theme.accent, fontFamily: "monospace" }}>
              {firstQa.original.chord_symbol}
            </span>
            <span style={{ color: theme.inkMuted }}>VS</span>
            <span style={{ color: theme.brass, fontFamily: "monospace" }}>
              {firstQa.alternative.chord_symbol}
            </span>
          </div>
          <div style={{ fontSize: 26, fontWeight: 700, color: "#E2E8F0", textAlign: "center", lineHeight: 1.45 }}>
            {firstQa.question}
          </div>
          <div style={{ fontSize: 18, color: theme.inkMuted }}>
            {isZh
              ? `来自《${ir.metadata.title}》 · 依次试听原版 (A) 与对比改编方案 (B)`
              : `From ${ir.metadata.title} · Listen to Original (A) vs. Alternative (B)`}
          </div>
        </div>
      )}
    </div>
  );
};

/**
 * 6. STYLE HIGHLIGHTS OUTRO SCENE (~4.5s closing editorial card)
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
  const fadeIn = interpolate(localSec, [0, 0.35], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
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
        padding: "70px 132px",
        fontFamily: SANS_FONT,
        gap: 28,
        opacity: fadeIn,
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
            fontSize: 19,
            fontWeight: 800,
            fontFamily: SANS_FONT,
            letterSpacing: 1,
            color: theme.sage,
            backgroundColor: theme.sageSoft,
            border: `1px solid ${theme.sage}55`,
            padding: "8px 18px",
            borderRadius: 999,
          }}
        >
          {isZh ? `《${ir.metadata.title}》 · 风格亮点复盘` : `${ir.metadata.title} · STYLE HIGHLIGHTS`}
        </span>
        <h2
          style={{
            margin: "20px 0 0 0",
            fontSize: 58,
            fontWeight: 900,
            fontFamily: SANS_FONT,
            color: theme.ink,
          }}
        >
          {isZh ? "这首曲子的风格特色与亮点" : "Style & Arrangement Highlights"}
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
                padding: "24px 30px",
                display: "flex",
                alignItems: "center",
                gap: 24,
              }}
            >
              <span
                style={{
                  width: 50,
                  height: 50,
                  borderRadius: 14,
                  backgroundColor: theme.accentSoft,
                  border: `2px solid ${theme.accent}`,
                  color: theme.accent,
                  fontFamily: "monospace",
                  fontWeight: 900,
                  fontSize: 21,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  flexShrink: 0,
                }}
              >
                0{idx + 1}
              </span>
              <span style={{ fontSize: 28, fontWeight: 700, color: theme.ink, lineHeight: 1.42, fontFamily: SANS_FONT }}>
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
          fontSize: 18,
          fontWeight: 700,
          fontFamily: SANS_FONT,
          color: "#CBD5E1",
          opacity: headSpr,
        }}
      >
        <span style={{ fontFamily: "monospace" }}>
          Music Vibe · {ir.metadata.global_key.tonic} {ir.metadata.global_key.mode} ·{" "}
          {Math.round(ir.metadata.bpm_global)} BPM
        </span>
        <span>{isZh ? "理论分析 × 多轨编曲 × 交互对比" : "Theory × Arrangement × A/B Comparisons"}</span>
      </div>
    </div>
  );
};
