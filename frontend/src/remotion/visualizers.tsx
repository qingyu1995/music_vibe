import React from "react";
import type { ChordEvent, MusicalIR, NoteEvent, VisualFocusMode } from "../lib/types";
import type { VideoThemePalette } from "./timeline";

const PC_TO_NUM: Record<string, number> = {
  C: 0,
  "C#": 1,
  Db: 1,
  D: 2,
  "D#": 3,
  Eb: 3,
  E: 4,
  F: 5,
  "F#": 6,
  Gb: 6,
  G: 7,
  "G#": 8,
  Ab: 8,
  A: 9,
  "A#": 10,
  Bb: 10,
  B: 11,
};

const PC_LABELS = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"];

export function normalizePc(name: string): number {
  const clean = name.trim().replace("♯", "#").replace("♭", "b");
  return PC_TO_NUM[clean] ?? -1;
}

/**
 * Compact 2-octave SVG Piano Keyboard highlighting active pitch classes.
 * Shared by ChordVoicingVisualizer and QAComparisonOverlay.
 */
export const VirtualPianoKeyboard: React.FC<{
  pitchClasses: string[];
  root?: string;
  accentColor: string;
  rootColor: string;
  inkColor: string;
  borderColor: string;
  width?: number;
  height?: number;
}> = ({
  pitchClasses,
  root,
  accentColor,
  rootColor,
  inkColor,
  borderColor,
  width = 560,
  height = 148,
}) => {
  const activePcs = new Set(pitchClasses.map(normalizePc).filter((n) => n >= 0));
  const rootPc = root ? normalizePc(root) : pitchClasses[0] ? normalizePc(pitchClasses[0]) : -1;

  // 14 white keys across 2 octaves (C3 .. B4)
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
  const blackH = height * 0.60;

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      style={{ width: "100%", height: "auto", display: "block" }}
    >
      {whitePcs.map((pc, idx) => {
        const x = idx * whiteW;
        const isRoot = pc === rootPc;
        const isActive = activePcs.has(pc);
        const fill = isRoot ? rootColor : isActive ? accentColor : "#FFFFFF";
        return (
          <g key={`w_${idx}`}>
            <rect
              x={x + 1}
              y={1}
              width={whiteW - 2}
              height={height - 2}
              rx={5}
              fill={fill}
              stroke={borderColor}
              strokeWidth={1.5}
            />
            {(isActive || pc === 0) && (
              <text
                x={x + whiteW / 2}
                y={height - 14}
                textAnchor="middle"
                fontSize={13}
                fontWeight={isActive ? 700 : 500}
                fontFamily="monospace"
                fill={isActive ? "#FFFFFF" : inkColor}
                opacity={isActive ? 1 : 0.45}
              >
                {PC_LABELS[pc]}
              </text>
            )}
          </g>
        );
      })}
      {blackSpecs.map((b, idx) => {
        const x = (b.afterWhiteIdx + 1) * whiteW - blackW / 2;
        const isRoot = b.pc === rootPc;
        const isActive = activePcs.has(b.pc);
        const fill = isRoot ? rootColor : isActive ? accentColor : "#1F1D1B";
        return (
          <g key={`b_${idx}`}>
            <rect
              x={x}
              y={1}
              width={blackW}
              height={blackH}
              rx={4}
              fill={fill}
              stroke="#12100E"
              strokeWidth={1}
            />
            {isActive && (
              <text
                x={x + blackW / 2}
                y={blackH - 12}
                textAnchor="middle"
                fontSize={11}
                fontWeight={700}
                fontFamily="monospace"
                fill="#FFFFFF"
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

/** 1) Melody Contour Ribbon / Sliding Piano-Roll */
const MelodyContourVisualizer: React.FC<{
  notes: NoteEvent[];
  musicSec: number;
  tonicPc: number;
  theme: VideoThemePalette;
  isZh: boolean;
}> = ({ notes, musicSec, tonicPc, theme, isZh }) => {
  const windowBefore = 2.6;
  const windowAfter = 3.4;
  const w = 560;
  const h = 230;
  const visible = notes.filter(
    (n) => n.end_sec >= musicSec - windowBefore && n.start_sec <= musicSec + windowAfter
  );
  const allMidis = visible.length > 0 ? visible.map((n) => n.midi) : [60, 72];
  const minMidi = Math.min(...allMidis) - 3;
  const maxMidi = Math.max(...allMidis) + 3;
  const spanMidi = Math.max(10, maxMidi - minMidi);

  const timeToX = (t: number) =>
    ((t - (musicSec - windowBefore)) / (windowBefore + windowAfter)) * w;
  const midiToY = (m: number) => h - 28 - ((m - minMidi) / spanMidi) * (h - 52);

  const playheadX = timeToX(musicSec);
  const activeNote = visible.find((n) => musicSec >= n.start_sec && musicSec <= n.end_sec);

  // Polyline connecting note centers
  const pathPoints = visible
    .map((n) => `${timeToX((n.start_sec + n.end_sec) / 2).toFixed(1)},${midiToY(n.midi).toFixed(1)}`)
    .join(" ");

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <span style={{ fontSize: 15, fontWeight: 700, color: theme.ink }}>
          {isZh ? "旋律音高走向" : "Melody Pitch Contour"}
        </span>
        <span
          style={{
            fontSize: 14,
            fontFamily: "monospace",
            fontWeight: 700,
            color: theme.accent,
            backgroundColor: theme.accentSoft,
            padding: "4px 10px",
            borderRadius: 999,
          }}
        >
          {activeNote
            ? `${activeNote.pitch_name} · ${isZh ? "简谱" : "Deg"} ${activeNote.jianpu?.accidental ?? ""}${activeNote.jianpu?.degree ?? "—"}`
            : isZh
              ? "休止"
              : "Resting"}
        </span>
      </div>

      <svg
        viewBox={`0 0 ${w} ${h}`}
        style={{
          width: "100%",
          height: "auto",
          backgroundColor: theme.surfaceWarm,
          borderRadius: 12,
          border: `1px solid ${theme.border}`,
        }}
      >
        {/* Horizontal tonic & fifth grid lines */}
        {Array.from({ length: Math.ceil(spanMidi) + 1 }, (_, i) => Math.floor(minMidi) + i)
          .filter((m) => m % 12 === tonicPc || m % 12 === (tonicPc + 7) % 12)
          .map((m) => (
            <g key={`grid_${m}`}>
              <line
                x1={0}
                y1={midiToY(m)}
                x2={w}
                y2={midiToY(m)}
                stroke={theme.border}
                strokeDasharray={m % 12 === tonicPc ? "none" : "4 4"}
                strokeWidth={m % 12 === tonicPc ? 1.5 : 1}
              />
              <text
                x={8}
                y={midiToY(m) - 4}
                fontSize={11}
                fontFamily="monospace"
                fill={theme.inkMuted}
              >
                {m % 12 === tonicPc ? (isZh ? "1 (主音)" : "1 (Tonic)") : "5"}
              </text>
            </g>
          ))}

        {/* Connecting contour ribbon */}
        {visible.length >= 2 && (
          <polyline
            fill="none"
            stroke={theme.brass}
            strokeWidth={3}
            strokeOpacity={0.55}
            points={pathPoints}
          />
        )}

        {/* Note pills */}
        {visible.map((n) => {
          const x1 = Math.max(0, timeToX(n.start_sec));
          const x2 = Math.min(w, timeToX(n.end_sec));
          const y = midiToY(n.midi);
          const isNow = musicSec >= n.start_sec && musicSec <= n.end_sec;
          return (
            <g key={n.id}>
              <rect
                x={x1}
                y={y - 9}
                width={Math.max(12, x2 - x1)}
                height={18}
                rx={9}
                fill={isNow ? theme.accent : theme.sage}
                opacity={isNow ? 1 : 0.72}
              />
              <text
                x={x1 + Math.max(12, x2 - x1) / 2}
                y={y + 4}
                textAnchor="middle"
                fontSize={11}
                fontWeight={700}
                fontFamily="monospace"
                fill="#FFFFFF"
              >
                {n.jianpu ? `${n.jianpu.accidental}${n.jianpu.degree}` : n.pitch_name}
              </text>
            </g>
          );
        })}

        {/* Playhead line */}
        <line
          x1={playheadX}
          y1={0}
          x2={playheadX}
          y2={h}
          stroke={theme.accent}
          strokeWidth={2.5}
        />
      </svg>
    </div>
  );
};

/** 2) Chord Voicing Keyboard + Guitar Fretboard Strip */
const ChordVoicingVisualizer: React.FC<{
  chord: ChordEvent | null;
  theme: VideoThemePalette;
  isZh: boolean;
}> = ({ chord, theme, isZh }) => {
  const pcs = chord?.pitch_classes ?? [];
  const activeSet = new Set(pcs.map(normalizePc).filter((n) => n >= 0));
  const rootPc = chord ? normalizePc(chord.root) : -1;

  // Compact 6-string guitar fretboard (frets 0..6), high E to low E
  const openMidis = [64, 59, 55, 50, 45, 40];
  const stringNames = ["e", "B", "G", "D", "A", "E"];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
        <div>
          <span style={{ fontSize: 28, fontWeight: 700, fontFamily: "monospace", color: theme.ink }}>
            {chord?.symbol ?? "—"}
          </span>
          {chord?.roman_numeral && (
            <span
              style={{
                marginLeft: 10,
                fontSize: 16,
                fontWeight: 700,
                fontFamily: "monospace",
                color: theme.accent,
              }}
            >
              {chord.roman_numeral}
            </span>
          )}
        </div>
        <span style={{ fontSize: 13, color: theme.inkMuted }}>
          {chord?.recommended_scale ?? chord?.function ?? (isZh ? "和弦声部构成" : "Harmonic Voicing")}
        </span>
      </div>

      <VirtualPianoKeyboard
        pitchClasses={pcs}
        root={chord?.root}
        accentColor={theme.sage}
        rootColor={theme.accent}
        inkColor={theme.ink}
        borderColor={theme.border}
        height={136}
      />

      {/* Compact 6-string fretboard chord-tone map */}
      <svg
        viewBox="0 0 560 112"
        style={{
          width: "100%",
          height: "auto",
          backgroundColor: theme.surfaceWarm,
          borderRadius: 10,
          border: `1px solid ${theme.border}`,
        }}
      >
        {/* Frets 0..6 */}
        {[0, 1, 2, 3, 4, 5, 6].map((f) => {
          const x = 44 + f * 78;
          return (
            <line
              key={`fr_${f}`}
              x1={x}
              y1={14}
              x2={x}
              y2={98}
              stroke={f === 0 ? theme.ink : theme.border}
              strokeWidth={f === 0 ? 4 : 1.5}
            />
          );
        })}
        {openMidis.map((openMidi, sIdx) => {
          const y = 18 + sIdx * 15.5;
          return (
            <g key={`str_${sIdx}`}>
              <text x={16} y={y + 4} fontSize={12} fontFamily="monospace" fill={theme.inkMuted}>
                {stringNames[sIdx]}
              </text>
              <line x1={44} y1={y} x2={512} y2={y} stroke={theme.inkMuted} strokeOpacity={0.5} />
              {[0, 1, 2, 3, 4, 5, 6].map((fret) => {
                const pc = (openMidi + fret) % 12;
                if (!activeSet.has(pc)) return null;
                const cx = fret === 0 ? 34 : 44 + (fret - 0.5) * 78;
                const isRoot = pc === rootPc;
                return (
                  <g key={`dot_${sIdx}_${fret}`}>
                    <circle
                      cx={cx}
                      cy={y}
                      r={6.8}
                      fill={isRoot ? theme.accent : theme.sage}
                    />
                    <text
                      x={cx}
                      y={y + 3.5}
                      textAnchor="middle"
                      fontSize={8.5}
                      fontWeight={700}
                      fill="#FFFFFF"
                    >
                      {PC_LABELS[pc]}
                    </text>
                  </g>
                );
              })}
            </g>
          );
        })}
      </svg>
    </div>
  );
};

/** 3) Rhythm & Swing Beat Wheel */
const RhythmTempoVisualizer: React.FC<{
  bpm: number;
  timeSignature: string;
  swingRatio: number;
  feelType: string;
  musicSec: number;
  theme: VideoThemePalette;
  isZh: boolean;
}> = ({ bpm, timeSignature, swingRatio, feelType, musicSec, theme, isZh }) => {
  const beatsPerBar = Math.max(2, parseInt(timeSignature.split("/")[0] || "4", 10) || 4);
  const beatDur = 60 / Math.max(40, bpm);
  const totalBeats = musicSec / beatDur;
  const barFrac = (totalBeats % beatsPerBar) / beatsPerBar;
  const currentBeat = Math.floor(totalBeats % beatsPerBar) + 1;
  const angleRad = barFrac * Math.PI * 2 - Math.PI / 2;

  const cx = 128;
  const cy = 122;
  const r = 82;
  const handX = cx + Math.cos(angleRad) * (r - 12);
  const handY = cy + Math.sin(angleRad) * (r - 12);

  const swingPct = Math.round(swingRatio * 100);

  return (
    <div style={{ display: "flex", alignItems: "center", gap: 22 }}>
      <svg viewBox="0 0 256 244" style={{ width: 230, height: "auto", flexShrink: 0 }}>
        <circle
          cx={cx}
          cy={cy}
          r={r}
          fill={theme.surfaceWarm}
          stroke={theme.border}
          strokeWidth={3}
        />
        {Array.from({ length: beatsPerBar }, (_, i) => {
          const a = (i / beatsPerBar) * Math.PI * 2 - Math.PI / 2;
          const bx = cx + Math.cos(a) * r;
          const by = cy + Math.sin(a) * r;
          const active = i + 1 === currentBeat;
          return (
            <g key={`beat_${i}`}>
              <circle
                cx={bx}
                cy={by}
                r={active ? 15 : 10}
                fill={active ? (i === 0 ? theme.accent : theme.sage) : theme.surface}
                stroke={active ? theme.ink : theme.border}
                strokeWidth={2}
              />
              <text
                x={bx}
                y={by + 5}
                textAnchor="middle"
                fontSize={13}
                fontWeight={700}
                fontFamily="monospace"
                fill={active ? "#FFFFFF" : theme.ink}
              >
                {i + 1}
              </text>
            </g>
          );
        })}
        <line
          x1={cx}
          y1={cy}
          x2={handX}
          y2={handY}
          stroke={theme.accent}
          strokeWidth={4}
          strokeLinecap="round"
        />
        <circle cx={cx} cy={cy} r={8} fill={theme.ink} />
      </svg>

      <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: 14 }}>
        <div>
          <div style={{ fontSize: 12, textTransform: "uppercase", letterSpacing: 1.2, color: theme.inkMuted }}>
            {isZh ? "速度与拍号" : "Tempo & Meter"}
          </div>
          <div style={{ fontSize: 32, fontWeight: 700, fontFamily: "monospace", color: theme.ink }}>
            {Math.round(bpm)} BPM · {timeSignature}
          </div>
        </div>
        <div>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: 13, marginBottom: 6 }}>
            <span style={{ color: theme.inkMuted }}>
              {isZh ? `律动类型 (${feelType})` : `Groove Feel (${feelType})`}
            </span>
            <span style={{ fontFamily: "monospace", fontWeight: 700, color: theme.accent }}>
              {swingPct}% / {100 - swingPct}%
            </span>
          </div>
          <div
            style={{
              height: 12,
              borderRadius: 999,
              backgroundColor: theme.surfaceWarm,
              border: `1px solid ${theme.border}`,
              overflow: "hidden",
            }}
          >
            <div
              style={{
                width: `${swingPct}%`,
                height: "100%",
                backgroundColor: swingPct > 55 ? theme.brass : theme.sage,
              }}
            />
          </div>
        </div>
      </div>
    </div>
  );
};

/** 4) Vocal Performance Pitch, Vibrato & Dynamics HUD */
const VocalPerformanceVisualizer: React.FC<{
  ir: MusicalIR;
  musicSec: number;
  theme: VideoThemePalette;
  isZh: boolean;
}> = ({ ir, musicSec, theme, isZh }) => {
  const va = ir.vocal_analysis;
  const activeEvent = va.events.find(
    (e) => musicSec >= e.time_range[0] && musicSec <= e.time_range[1]
  );
  const summary = va.overall_summary;
  const vibratoHz = summary?.vibrato_avg_rate_hz ?? 5.4;
  const pitchPct = Math.round((summary?.pitch_accuracy_score ?? 0.9) * 100);
  const dynDb = summary?.dynamic_range_db ?? 12.0;

  // Animated sine wave representing vibrato oscillation at vibratoHz
  const waveW = 540;
  const waveH = 88;
  const wavePts = Array.from({ length: 64 }, (_, i) => {
    const x = (i / 63) * waveW;
    const phase = (i / 63) * Math.PI * 6 + musicSec * vibratoHz * 2.4;
    const amp = activeEvent ? 24 : 13;
    const y = waveH / 2 + Math.sin(phase) * amp;
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(" ");

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <span style={{ fontSize: 16, fontWeight: 700, color: theme.ink }}>
          {isZh ? "人声演唱监测面板" : "Vocal Performance HUD"}
        </span>
        <span
          style={{
            fontSize: 13,
            fontWeight: 700,
            padding: "4px 12px",
            borderRadius: 999,
            backgroundColor: activeEvent ? theme.accentSoft : theme.sageSoft,
            color: activeEvent ? theme.accent : theme.sage,
          }}
        >
          {activeEvent
            ? activeEvent.technique.replaceAll("_", " ")
            : va.range?.tessitura ?? (isZh ? "主唱人声" : "Lead Vocal")}
        </span>
      </div>

      {/* Vibrato & Pitch Stability Wave */}
      <svg
        viewBox={`0 0 ${waveW} ${waveH}`}
        style={{
          width: "100%",
          height: "auto",
          backgroundColor: theme.surfaceWarm,
          borderRadius: 12,
          border: `1px solid ${theme.border}`,
        }}
      >
        <line
          x1={0}
          y1={waveH / 2}
          x2={waveW}
          y2={waveH / 2}
          stroke={theme.border}
          strokeDasharray="6 6"
          strokeWidth={1.5}
        />
        <polyline
          fill="none"
          stroke={theme.accent}
          strokeWidth={3.5}
          strokeLinecap="round"
          points={wavePts}
        />
      </svg>

      {/* 3 Vocal Metric Tiles */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 10 }}>
        <div
          style={{
            padding: "10px 12px",
            borderRadius: 10,
            backgroundColor: theme.surfaceWarm,
            border: `1px solid ${theme.border}`,
          }}
        >
          <div style={{ fontSize: 11, color: theme.inkMuted }}>{isZh ? "音准" : "Intonation"}</div>
          <div style={{ fontSize: 20, fontWeight: 700, fontFamily: "monospace", color: theme.sage }}>
            {pitchPct}%
          </div>
        </div>
        <div
          style={{
            padding: "10px 12px",
            borderRadius: 10,
            backgroundColor: theme.surfaceWarm,
            border: `1px solid ${theme.border}`,
          }}
        >
          <div style={{ fontSize: 11, color: theme.inkMuted }}>{isZh ? "颤音" : "Vibrato"}</div>
          <div style={{ fontSize: 20, fontWeight: 700, fontFamily: "monospace", color: theme.ink }}>
            {vibratoHz.toFixed(1)} Hz
          </div>
        </div>
        <div
          style={{
            padding: "10px 12px",
            borderRadius: 10,
            backgroundColor: theme.surfaceWarm,
            border: `1px solid ${theme.border}`,
          }}
        >
          <div style={{ fontSize: 11, color: theme.inkMuted }}>{isZh ? "动态" : "Dynamics"}</div>
          <div style={{ fontSize: 20, fontWeight: 700, fontFamily: "monospace", color: theme.brass }}>
            {dynDb.toFixed(1)} dB
          </div>
        </div>
      </div>
    </div>
  );
};

/** 5) Instrument Spotlight Stem-Energy Activity Panel */
const InstrumentSpotlightVisualizer: React.FC<{
  ir: MusicalIR;
  musicSec: number;
  activeChord: ChordEvent | null;
  theme: VideoThemePalette;
  isZh: boolean;
}> = ({ ir, musicSec, activeChord, theme, isZh }) => {
  const beatDur = 60 / Math.max(50, ir.metadata.bpm_global);
  const beatPulse = Math.pow(1 - ((musicSec / beatDur) % 1), 2.2);
  const leadNotes = ir.tracks[0]?.notes ?? [];
  const soundingLead = leadNotes.find((n) => musicSec >= n.start_sec && musicSec <= n.end_sec);

  const stems = [
    {
      label: ir.vocal_analysis.present
        ? isZh
          ? "主唱人声"
          : "Lead Vocal"
        : isZh
          ? "主旋律"
          : "Lead Melody",
      level: soundingLead ? 0.88 : 0.24 + beatPulse * 0.14,
      color: theme.accent,
      detail: soundingLead ? soundingLead.pitch_name : isZh ? "乐句换气" : "Phrase breath",
    },
    {
      label: ir.metadata.has_guitar
        ? isZh
          ? "吉他 / 六线谱"
          : "Guitar / TAB"
        : isZh
          ? "键盘 / 伴奏"
          : "Keys / Comping",
      level: activeChord ? 0.55 + beatPulse * 0.35 : 0.3,
      color: theme.sage,
      detail: soundingLead?.guitar_tab
        ? isZh
          ? `${soundingLead.guitar_tab.string} 弦 · ${soundingLead.guitar_tab.fret} 品`
          : `Str ${soundingLead.guitar_tab.string} · Fret ${soundingLead.guitar_tab.fret}`
        : activeChord?.symbol ?? (isZh ? "伴奏织体" : "Comping"),
    },
    {
      label: isZh ? "贝斯低音基石" : "Bass Foundation",
      level: 0.45 + beatPulse * 0.45,
      color: theme.brass,
      detail: activeChord
        ? `${isZh ? "根音" : "Root"} ${activeChord.root}`
        : isZh
          ? "律动锚点"
          : "Groove anchor",
    },
    {
      label: isZh ? "鼓组 / 节奏" : "Rhythm / Drums",
      level: 0.35 + beatPulse * 0.6,
      color: theme.ink,
      detail: `${Math.round(ir.metadata.bpm_global)} BPM · ${ir.metadata.feel.type}`,
    },
  ];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div style={{ fontSize: 16, fontWeight: 700, color: theme.ink }}>
        {isZh ? "乐器聚焦与分轨能量" : "Instrument Spotlight & Stem Activity"}
      </div>
      {stems.map((s) => (
        <div key={s.label} style={{ display: "flex", flexDirection: "column", gap: 5 }}>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: 13 }}>
            <span style={{ fontWeight: 600, color: theme.ink }}>{s.label}</span>
            <span style={{ fontFamily: "monospace", color: theme.inkMuted }}>{s.detail}</span>
          </div>
          <div
            style={{
              height: 14,
              borderRadius: 7,
              backgroundColor: theme.surfaceWarm,
              border: `1px solid ${theme.border}`,
              overflow: "hidden",
            }}
          >
            <div
              style={{
                width: `${Math.round(Math.min(1, s.level) * 100)}%`,
                height: "100%",
                backgroundColor: s.color,
                borderRadius: 7,
              }}
            />
          </div>
        </div>
      ))}
    </div>
  );
};

export const DynamicFocusPanel: React.FC<{
  mode: VisualFocusMode;
  ir: MusicalIR;
  musicSec: number;
  activeChord: ChordEvent | null;
  theme: VideoThemePalette;
  language?: "en" | "zh";
}> = ({ mode, ir, musicSec, activeChord, theme, language = "en" }) => {
  const isZh = language === "zh";
  const tonicPc = normalizePc(ir.metadata.global_key.tonic);
  const leadTrack =
    ir.tracks.find((t) => t.role === "lead_vocal" || t.role === "lead_melody") ?? ir.tracks[0];
  const notes = leadTrack?.notes ?? [];

  if (mode === "chord_voicing") {
    return <ChordVoicingVisualizer chord={activeChord} theme={theme} isZh={isZh} />;
  }
  if (mode === "rhythm_tempo") {
    return (
      <RhythmTempoVisualizer
        bpm={ir.metadata.bpm_global}
        timeSignature={ir.metadata.time_signature}
        swingRatio={ir.metadata.feel.swing_ratio}
        feelType={ir.metadata.feel.type}
        musicSec={musicSec}
        theme={theme}
        isZh={isZh}
      />
    );
  }
  if (mode === "vocal_performance" && ir.vocal_analysis.present) {
    return <VocalPerformanceVisualizer ir={ir} musicSec={musicSec} theme={theme} isZh={isZh} />;
  }
  if (mode === "instrument_spotlight") {
    return (
      <InstrumentSpotlightVisualizer
        ir={ir}
        musicSec={musicSec}
        activeChord={activeChord}
        theme={theme}
        isZh={isZh}
      />
    );
  }
  return (
    <MelodyContourVisualizer
      notes={notes}
      musicSec={musicSec}
      tonicPc={tonicPc >= 0 ? tonicPc : 0}
      theme={theme}
      isZh={isZh}
    />
  );
};
