import type { QAComparisonSegment, StoryboardDraft } from "../lib/types";

export interface MusicTimelineSegment {
  kind: "music";
  id: string;
  videoStart: number;
  videoEnd: number;
  musicStart: number;
  musicEnd: number;
}

export interface QATimelineSegment {
  kind: "qa";
  id: string;
  videoStart: number;
  videoEnd: number;
  qa: QAComparisonSegment;
}

export type CompositeSegment = MusicTimelineSegment | QATimelineSegment;

export type QAPlayPhase = "intro" | "a" | "b" | "summary";

export interface PlaybackLookup {
  mode: "music" | "qa";
  musicSec: number;
  qa?: QAComparisonSegment;
  qaLocalSec?: number;
  qaPhase?: QAPlayPhase;
}

export interface VideoThemePalette {
  bg: string;
  surface: string;
  surfaceWarm: string;
  ink: string;
  inkMuted: string;
  border: string;
  accent: string;
  accentSoft: string;
  sage: string;
  sageSoft: string;
  brass: string;
  brassSoft: string;
  sheetBg: string;
}

export const VIDEO_THEMES: Record<
  StoryboardDraft["video_config"]["theme"],
  VideoThemePalette
> = {
  warm_studio: {
    bg: "#FAF7F2",
    surface: "#FFFFFF",
    surfaceWarm: "#F4EFE6",
    ink: "#1B1917",
    inkMuted: "#6B645C",
    border: "#E6DFD3",
    accent: "#B64823",
    accentSoft: "#FBECE6",
    sage: "#2F6F5B",
    sageSoft: "#E6F2EE",
    brass: "#9B6D1F",
    brassSoft: "#F7EFE0",
    sheetBg: "#FFFFFF",
  },
  concert_ivory: {
    bg: "#F8F6F1",
    surface: "#FFFDF9",
    surfaceWarm: "#EFECE4",
    ink: "#161513",
    inkMuted: "#5E5A54",
    border: "#DDD8CC",
    accent: "#9C3A1B",
    accentSoft: "#F8E7DF",
    sage: "#275E4D",
    sageSoft: "#E4F0EC",
    brass: "#8B5E14",
    brassSoft: "#F5ECDC",
    sheetBg: "#FFFDF9",
  },
  midnight_studio: {
    bg: "#171513",
    surface: "#211E1B",
    surfaceWarm: "#2A2622",
    ink: "#F6F2EB",
    inkMuted: "#AFA599",
    border: "#3B352F",
    accent: "#E06B43",
    accentSoft: "#3B241C",
    sage: "#56B094",
    sageSoft: "#1D352D",
    brass: "#D9A441",
    brassSoft: "#352B19",
    sheetBg: "#FCFBF8",
  },
};

/**
 * Build an ordered composite video timeline by splicing Pause-and-Compare Q&A
 * segments into the base audio track at each insert's `trigger_sec`.
 */
export function buildCompositeTimeline(
  baseDurationSec: number,
  qaComparisons: QAComparisonSegment[]
): { segments: CompositeSegment[]; totalDurationSec: number } {
  const safeBase = Math.max(1.0, baseDurationSec);
  const sortedQA = [...qaComparisons].sort((a, b) => a.trigger_sec - b.trigger_sec);

  const segments: CompositeSegment[] = [];
  let cursorVideo = 0;
  let cursorMusic = 0;

  for (const qa of sortedQA) {
    const trigger = Math.min(safeBase, Math.max(cursorMusic, qa.trigger_sec));
    if (trigger > cursorMusic + 0.02) {
      const musicDur = trigger - cursorMusic;
      segments.push({
        kind: "music",
        id: `music_${segments.length}`,
        videoStart: cursorVideo,
        videoEnd: cursorVideo + musicDur,
        musicStart: cursorMusic,
        musicEnd: trigger,
      });
      cursorVideo += musicDur;
      cursorMusic = trigger;
    }

    const qaDur = Math.max(4.0, qa.duration_sec || 12.0);
    segments.push({
      kind: "qa",
      id: `qa_seg_${qa.id}`,
      videoStart: cursorVideo,
      videoEnd: cursorVideo + qaDur,
      qa,
    });
    cursorVideo += qaDur;
  }

  if (cursorMusic < safeBase) {
    const tailDur = safeBase - cursorMusic;
    segments.push({
      kind: "music",
      id: `music_${segments.length}`,
      videoStart: cursorVideo,
      videoEnd: cursorVideo + tailDur,
      musicStart: cursorMusic,
      musicEnd: safeBase,
    });
    cursorVideo += tailDur;
  }

  return {
    segments,
    totalDurationSec: Math.max(1.0, Number(cursorVideo.toFixed(2))),
  };
}

export function lookupCompositeTime(
  videoSec: number,
  segments: CompositeSegment[],
  baseDurationSec: number
): PlaybackLookup {
  const clamped = Math.max(0, videoSec);
  for (const seg of segments) {
    if (clamped >= seg.videoStart && clamped < seg.videoEnd) {
      if (seg.kind === "music") {
        return {
          mode: "music",
          musicSec: seg.musicStart + (clamped - seg.videoStart),
        };
      }
      const localSec = clamped - seg.videoStart;
      const dur = Math.max(4.0, seg.videoEnd - seg.videoStart);
      const introEnd = dur * 0.16;
      const aEnd = dur * 0.50;
      const bEnd = dur * 0.84;
      let phase: QAPlayPhase = "summary";
      if (localSec < introEnd) phase = "intro";
      else if (localSec < aEnd) phase = "a";
      else if (localSec < bEnd) phase = "b";

      return {
        mode: "qa",
        musicSec: seg.qa.trigger_sec,
        qa: seg.qa,
        qaLocalSec: localSec,
        qaPhase: phase,
      };
    }
  }
  return { mode: "music", musicSec: Math.min(baseDurationSec, clamped) };
}

export function formatClock(sec: number): string {
  const safe = Math.max(0, Math.floor(sec));
  const m = Math.floor(safe / 60);
  const s = safe % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
}
