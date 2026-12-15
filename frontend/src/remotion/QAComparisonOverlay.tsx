import React from "react";
import type { QAComparisonSegment } from "../lib/types";
import type { QAPlayPhase, VideoThemePalette } from "./timeline";
import { VirtualPianoKeyboard } from "./visualizers";

export const QAComparisonOverlay: React.FC<{
  qa: QAComparisonSegment;
  localSec: number;
  phase: QAPlayPhase;
  theme: VideoThemePalette;
  language?: "en" | "zh";
}> = ({ qa, localSec, phase, theme, language = "en" }) => {
  const isZh = language === "zh";
  const totalDur = Math.max(4.0, qa.duration_sec || 12.0);
  const pct = Math.min(100, Math.max(0, (localSec / totalDur) * 100));
  const isA = phase === "a";
  const isB = phase === "b";

  return (
    <div
      style={{
        position: "absolute",
        inset: 0,
        backgroundColor: "rgba(24, 21, 18, 0.86)",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: 64,
        zIndex: 40,
      }}
    >
      <div
        style={{
          width: "100%",
          maxWidth: 1620,
          backgroundColor: theme.surface,
          borderRadius: 24,
          border: `2px solid ${theme.border}`,
          padding: "42px 48px",
          display: "flex",
          flexDirection: "column",
          gap: 28,
          boxShadow: "0 24px 64px rgba(0,0,0,0.35)",
        }}
      >
        {/* Header */}
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
            <span
              style={{
                backgroundColor: theme.accent,
                color: "#FFFFFF",
                fontFamily: "monospace",
                fontWeight: 700,
                fontSize: 15,
                padding: "6px 14px",
                borderRadius: 999,
                letterSpacing: 0.8,
              }}
            >
              {isZh
                ? `暂停对比 · 第 ${qa.anchor_measure} 小节`
                : `PAUSE & COMPARE · MEASURE ${qa.anchor_measure}`}
            </span>
            <span style={{ fontSize: 15, color: theme.inkMuted, fontFamily: "monospace" }}>
              {phase === "intro" && (isZh ? "正在准备和声对比…" : "Setting up harmonic comparison…")}
              {phase === "a" && (isZh ? "正在播放原版 (A)" : "Playing Original (A)")}
              {phase === "b" && (isZh ? "正在播放对比方案 (B)" : "Playing Alternative (B)")}
              {phase === "summary" && (isZh ? "即将恢复主曲目播放…" : "Resuming main track…")}
            </span>
          </div>
          <span style={{ fontFamily: "monospace", fontSize: 15, color: theme.inkMuted }}>
            {localSec.toFixed(1)}s / {totalDur.toFixed(1)}s
          </span>
        </div>

        {/* Question & Explanation */}
        <div>
          <div
            style={{
              fontSize: 34,
              fontWeight: 700,
              color: theme.ink,
              fontFamily: 'Georgia, "Songti SC", "Noto Serif SC", "PingFang SC", serif',
              lineHeight: 1.25,
            }}
          >
            {isZh ? `「${qa.question}」` : `“${qa.question}”`}
          </div>
          <p
            style={{
              marginTop: 12,
              fontSize: 20,
              lineHeight: 1.5,
              color: theme.inkMuted,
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
              borderRadius: 18,
              padding: 24,
              backgroundColor: isA ? theme.accentSoft : theme.surfaceWarm,
              border: `3px solid ${isA ? theme.accent : theme.border}`,
              display: "flex",
              flexDirection: "column",
              gap: 16,
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <span style={{ fontSize: 24, fontWeight: 700, fontFamily: "monospace", color: theme.ink }}>
                {qa.original.label}
              </span>
              {isA && (
                <span
                  style={{
                    fontSize: 13,
                    fontWeight: 700,
                    fontFamily: "monospace",
                    backgroundColor: theme.accent,
                    color: "#FFFFFF",
                    padding: "4px 12px",
                    borderRadius: 999,
                  }}
                >
                  {isZh ? "正在播放 A" : "NOW PLAYING A"}
                </span>
              )}
            </div>
            <VirtualPianoKeyboard
              pitchClasses={qa.original.pitch_classes}
              root={qa.original.pitch_classes[0]}
              accentColor={theme.sage}
              rootColor={theme.accent}
              inkColor={theme.ink}
              borderColor={theme.border}
              height={138}
            />
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              {qa.original.pitch_classes.map((pc) => (
                <span
                  key={`a_${pc}`}
                  style={{
                    fontSize: 14,
                    fontFamily: "monospace",
                    fontWeight: 700,
                    padding: "4px 10px",
                    borderRadius: 8,
                    backgroundColor: theme.surface,
                    border: `1px solid ${theme.border}`,
                    color: theme.ink,
                  }}
                >
                  {pc}
                </span>
              ))}
            </div>
          </div>

          {/* Option B */}
          <div
            style={{
              borderRadius: 18,
              padding: 24,
              backgroundColor: isB ? theme.brassSoft : theme.surfaceWarm,
              border: `3px solid ${isB ? theme.brass : theme.border}`,
              display: "flex",
              flexDirection: "column",
              gap: 16,
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <span style={{ fontSize: 24, fontWeight: 700, fontFamily: "monospace", color: theme.ink }}>
                {qa.alternative.label}
              </span>
              {isB && (
                <span
                  style={{
                    fontSize: 13,
                    fontWeight: 700,
                    fontFamily: "monospace",
                    backgroundColor: theme.brass,
                    color: "#FFFFFF",
                    padding: "4px 12px",
                    borderRadius: 999,
                  }}
                >
                  {isZh ? "正在播放 B" : "NOW PLAYING B"}
                </span>
              )}
            </div>
            <VirtualPianoKeyboard
              pitchClasses={qa.alternative.pitch_classes}
              root={qa.alternative.pitch_classes[0]}
              accentColor={theme.brass}
              rootColor={theme.ink}
              inkColor={theme.ink}
              borderColor={theme.border}
              height={138}
            />
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              {qa.alternative.pitch_classes.map((pc) => (
                <span
                  key={`b_${pc}`}
                  style={{
                    fontSize: 14,
                    fontFamily: "monospace",
                    fontWeight: 700,
                    padding: "4px 10px",
                    borderRadius: 8,
                    backgroundColor: theme.surface,
                    border: `1px solid ${theme.border}`,
                    color: theme.ink,
                  }}
                >
                  {pc}
                </span>
              ))}
            </div>
          </div>
        </div>

        {/* Comparison progress bar */}
        <div
          style={{
            height: 10,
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
