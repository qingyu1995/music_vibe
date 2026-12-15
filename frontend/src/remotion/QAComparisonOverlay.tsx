import React from "react";
import { interpolate, spring, useVideoConfig } from "remotion";
import type { QAComparisonOption, QAComparisonSegment } from "../lib/types";
import type { QAPlayPhase, VideoThemePalette } from "./timeline";
import { LiveGlowKeyboard, VIDEO_SANS_FONT } from "./CinematicScenes";

const STYLE_TAG_ZH: Record<string, string> = {
  open_spread: "开放排布",
  shell: "爵士壳式",
  quartal: "四度叠置",
  power: "强力和弦",
  arpeggio: "分解琶音",
  whole_note: "全音符低音",
  half_note: "二分低音",
  walking: "步行低音",
  octave_pulse: "八度脉冲",
  pedal: "持续低音",
  syncopated: "切分低音",
  none: "无贝斯",
  sustained_pad: "长音铺底",
  bossa: "波萨律动",
  jazz_swing: "摇摆律动",
  arpeggio_8th: "八分分解",
  staccato_chop: "切分短音",
  bass_and_melody: "低音+旋律留白",
  chords_only: "纯和弦声部",
  no_melody: "纯伴奏",
};

function optionBadges(opt: QAComparisonOption, isZh: boolean): string[] {
  const out: string[] = [];
  if (opt.voicing_style && opt.voicing_style !== "default") {
    out.push(isZh ? (STYLE_TAG_ZH[opt.voicing_style] ?? opt.voicing_style) : `voicing: ${opt.voicing_style}`);
  }
  if (opt.bass_pattern && opt.bass_pattern !== "default") {
    out.push(isZh ? (STYLE_TAG_ZH[opt.bass_pattern] ?? opt.bass_pattern) : `bass: ${opt.bass_pattern}`);
  }
  if (opt.rhythm_style && opt.rhythm_style !== "default") {
    out.push(isZh ? (STYLE_TAG_ZH[opt.rhythm_style] ?? opt.rhythm_style) : `rhythm: ${opt.rhythm_style}`);
  }
  if (opt.arrangement_mode && opt.arrangement_mode !== "default") {
    out.push(isZh ? (STYLE_TAG_ZH[opt.arrangement_mode] ?? opt.arrangement_mode) : opt.arrangement_mode);
  }
  if (opt.pedal_bass) {
    out.push(isZh ? `持续低音 ${opt.pedal_bass}` : `pedal ${opt.pedal_bass}`);
  }
  return out;
}

const MiniEqualizer: React.FC<{ active: boolean; localSec: number; color: string }> = ({
  active,
  localSec,
  color,
}) => {
  if (!active) return null;
  return (
    <div style={{ display: "flex", alignItems: "flex-end", gap: 3, height: 22 }}>
      {[0, 1, 2, 3, 4].map((i) => {
        const h = 6 + Math.abs(Math.sin(localSec * 11 + i * 1.45)) * 16;
        return (
          <div
            key={`eq_${i}`}
            style={{
              width: 4,
              height: h,
              borderRadius: 2,
              backgroundColor: color,
            }}
          />
        );
      })}
    </div>
  );
};

export const QAComparisonOverlay: React.FC<{
  qa: QAComparisonSegment;
  localSec: number;
  phase: QAPlayPhase;
  theme: VideoThemePalette;
  language?: "en" | "zh";
  qaPlacement?: "after_music" | "inline";
}> = ({ qa, localSec, phase, theme, language = "en", qaPlacement = "after_music" }) => {
  const { fps } = useVideoConfig();
  const isZh = language === "zh";
  const isAfterMusic = qaPlacement === "after_music";
  const totalDur = Math.max(4.0, qa.duration_sec || 12.0);
  const pct = Math.min(100, Math.max(0, (localSec / totalDur) * 100));
  const isA = phase === "a";
  const isB = phase === "b";

  const enterSpr = spring({
    frame: Math.round(localSec * fps),
    fps,
    config: { damping: 18, stiffness: 130 },
  });
  const enterOp = interpolate(localSec, [0, 0.45], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const exitOp = interpolate(localSec, [Math.max(0.8, totalDur - 0.85), totalDur], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const modalScale = interpolate(enterSpr, [0, 1], [0.95, 1]);
  const modalOpacity = Math.min(enterOp, exitOp);

  const badgesA = optionBadges(qa.original, isZh);
  const badgesB = optionBadges(qa.alternative, isZh);

  return (
    <div
      style={{
        position: "absolute",
        inset: 0,
        backgroundColor: "rgba(6, 9, 15, 0.90)",
        backdropFilter: "blur(14px)",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: 52,
        zIndex: 40,
        opacity: modalOpacity,
        fontFamily: VIDEO_SANS_FONT,
      }}
    >
      <div
        style={{
          width: "100%",
          maxWidth: 1680,
          backgroundColor: theme.surface,
          borderRadius: 28,
          border: `2px solid ${theme.border}`,
          padding: "42px 52px",
          display: "flex",
          flexDirection: "column",
          gap: 26,
          transform: `scale(${modalScale.toFixed(4)})`,
          boxShadow: "0 28px 80px rgba(0, 0, 0, 0.65)",
        }}
      >
        {/* Header */}
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
            <span
              style={{
                backgroundColor: theme.accent,
                color: "#0B0E14",
                fontFamily: VIDEO_SANS_FONT,
                fontWeight: 900,
                fontSize: 18,
                padding: "7px 18px",
                borderRadius: 999,
                letterSpacing: 0.6,
              }}
            >
              {isZh
                ? isAfterMusic
                  ? `曲末对比实验 A/B · 回顾第 ${qa.anchor_measure} 小节`
                  : `暂停对比 A/B · 第 ${qa.anchor_measure} 小节`
                : isAfterMusic
                  ? `A/B COMPARISON RECAP · MEASURE ${qa.anchor_measure}`
                  : `PAUSE & COMPARE A/B · MEASURE ${qa.anchor_measure}`}
            </span>
            <span style={{ fontSize: 20, fontWeight: 700, color: "#DCE4F2", fontFamily: VIDEO_SANS_FONT }}>
              {phase === "intro" && (isZh ? "回顾关键小节和声对比…" : "Setting up comparison…")}
              {phase === "a" && (isZh ? "正在试听原版 (A)" : "Listening to Original (A)")}
              {phase === "b" && (isZh ? "正在试听对比方案 (B)" : "Listening to Alternative (B)")}
              {phase === "summary" &&
                (isZh
                  ? isAfterMusic
                    ? "即将进入风格亮点总结…"
                    : "即将恢复主曲目播放…"
                  : isAfterMusic
                    ? "Moving to style highlights…"
                    : "Resuming main track…")}
            </span>
          </div>
          <span style={{ fontFamily: "monospace", fontSize: 18, fontWeight: 700, color: theme.inkMuted }}>
            {localSec.toFixed(1)}s / {totalDur.toFixed(1)}s
          </span>
        </div>

        {/* Question & Explanation */}
        <div>
          <div
            style={{
              fontSize: 38,
              fontWeight: 800,
              color: theme.ink,
              fontFamily: VIDEO_SANS_FONT,
              lineHeight: 1.32,
            }}
          >
            {isZh ? `「${qa.question}」` : `“${qa.question}”`}
          </div>
          <p
            style={{
              marginTop: 14,
              fontSize: 23,
              lineHeight: 1.56,
              fontWeight: 500,
              color: theme.isDark ? "#D7E1F2" : theme.inkMuted,
              fontFamily: VIDEO_SANS_FONT,
            }}
          >
            {qa.explanation}
          </p>
        </div>

        {/* Split-Screen A vs B */}
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 28 }}>
          {/* Option A */}
          <div
            style={{
              borderRadius: 20,
              padding: 26,
              backgroundColor: isA ? theme.accentSoft : theme.surfaceWarm,
              border: `2.5px solid ${isA ? theme.accent : theme.border}`,
              boxShadow: isA ? `0 0 36px ${theme.accent}35` : "none",
              transform: `scale(${isA ? 1.015 : 0.99})`,
              display: "flex",
              flexDirection: "column",
              gap: 16,
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
              <span style={{ fontSize: 25, fontWeight: 800, fontFamily: VIDEO_SANS_FONT, color: theme.ink }}>
                {qa.original.label}
              </span>
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <MiniEqualizer active={isA} localSec={localSec} color={theme.accent} />
                {isA && (
                  <span
                    style={{
                      fontSize: 15,
                      fontWeight: 900,
                      fontFamily: VIDEO_SANS_FONT,
                      backgroundColor: theme.accent,
                      color: "#0B0E14",
                      padding: "5px 14px",
                      borderRadius: 999,
                    }}
                  >
                    {isZh ? "播放中 A" : "PLAYING A"}
                  </span>
                )}
              </div>
            </div>
            <LiveGlowKeyboard
              chordPcs={qa.original.pitch_classes}
              chordRoot={qa.original.pitch_classes[0]}
              theme={theme}
              height={128}
            />
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
              {qa.original.pitch_classes.map((pc) => (
                <span
                  key={`a_${pc}`}
                  style={{
                    fontSize: 16,
                    fontFamily: "monospace",
                    fontWeight: 800,
                    padding: "5px 12px",
                    borderRadius: 8,
                    backgroundColor: theme.surface,
                    border: `1px solid ${theme.border}`,
                    color: theme.ink,
                  }}
                >
                  {pc}
                </span>
              ))}
              {badgesA.map((b) => (
                <span
                  key={`ab_${b}`}
                  style={{
                    fontSize: 16,
                    fontWeight: 700,
                    padding: "5px 12px",
                    borderRadius: 999,
                    backgroundColor: theme.accentSoft,
                    color: theme.accent,
                  }}
                >
                  {b}
                </span>
              ))}
            </div>
          </div>

          {/* Option B */}
          <div
            style={{
              borderRadius: 20,
              padding: 26,
              backgroundColor: isB ? theme.brassSoft : theme.surfaceWarm,
              border: `2.5px solid ${isB ? theme.brass : theme.border}`,
              boxShadow: isB ? `0 0 36px ${theme.brass}35` : "none",
              transform: `scale(${isB ? 1.015 : 0.99})`,
              display: "flex",
              flexDirection: "column",
              gap: 16,
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
              <span style={{ fontSize: 25, fontWeight: 800, fontFamily: VIDEO_SANS_FONT, color: theme.ink }}>
                {qa.alternative.label}
              </span>
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <MiniEqualizer active={isB} localSec={localSec} color={theme.brass} />
                {isB && (
                  <span
                    style={{
                      fontSize: 15,
                      fontWeight: 900,
                      fontFamily: VIDEO_SANS_FONT,
                      backgroundColor: theme.brass,
                      color: "#0B0E14",
                      padding: "5px 14px",
                      borderRadius: 999,
                    }}
                  >
                    {isZh ? "播放中 B" : "PLAYING B"}
                  </span>
                )}
              </div>
            </div>
            <LiveGlowKeyboard
              chordPcs={qa.alternative.pitch_classes}
              chordRoot={qa.alternative.pitch_classes[0]}
              theme={theme}
              height={128}
            />
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
              {qa.alternative.pitch_classes.map((pc) => (
                <span
                  key={`b_${pc}`}
                  style={{
                    fontSize: 16,
                    fontFamily: "monospace",
                    fontWeight: 800,
                    padding: "5px 12px",
                    borderRadius: 8,
                    backgroundColor: theme.surface,
                    border: `1px solid ${theme.border}`,
                    color: theme.ink,
                  }}
                >
                  {pc}
                </span>
              ))}
              {badgesB.map((b) => (
                <span
                  key={`bb_${b}`}
                  style={{
                    fontSize: 16,
                    fontWeight: 700,
                    padding: "5px 12px",
                    borderRadius: 999,
                    backgroundColor: theme.brassSoft,
                    color: theme.brass,
                  }}
                >
                  {b}
                </span>
              ))}
            </div>
          </div>
        </div>

        {/* Comparison progress bar */}
        <div
          style={{
            height: 8,
            borderRadius: 999,
            backgroundColor: theme.surfaceWarm,
            overflow: "hidden",
          }}
        >
          <div
            style={{
              width: `${pct}%`,
              height: "100%",
              backgroundColor: isB ? theme.brass : theme.accent,
            }}
          />
        </div>
      </div>
    </div>
  );
};

