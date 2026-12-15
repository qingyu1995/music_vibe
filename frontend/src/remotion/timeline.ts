import type { BeatEvent, QAComparisonSegment, StoryboardDraft } from "../lib/types";

export interface IntroTimelineSegment {
  kind: "intro";
  id: string;
  videoStart: number;
  videoEnd: number;
}

export interface MusicTimelineSegment {
  kind: "music";
  id: string;
  videoStart: number;
  videoEnd: number;
  musicStart: number;
  musicEnd: number;
}

export interface QAIntroTimelineSegment {
  kind: "qa_intro";
  id: string;
  videoStart: number;
  videoEnd: number;
  qaList: QAComparisonSegment[];
}

export interface QATimelineSegment {
  kind: "qa";
  id: string;
  videoStart: number;
  videoEnd: number;
  qa: QAComparisonSegment;
}

export interface OutroTimelineSegment {
  kind: "outro";
  id: string;
  videoStart: number;
  videoEnd: number;
}

export type CompositeSegment =
  | IntroTimelineSegment
  | MusicTimelineSegment
  | QAIntroTimelineSegment
  | QATimelineSegment
  | OutroTimelineSegment;

export type QAPlayPhase = "intro" | "a" | "b" | "summary";

export interface PlaybackLookup {
  mode: "intro" | "music" | "qa_intro" | "qa" | "outro";
  musicSec: number;
  localSec?: number;
  segmentDur?: number;
  qa?: QAComparisonSegment;
  qaList?: QAComparisonSegment[];
  qaLocalSec?: number;
  qaPhase?: QAPlayPhase;
}

export interface VideoThemePalette {
  isDark: boolean;
  bg: string;
  bgElevated: string;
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
  violet: string;
  violetSoft: string;
  sheetBg: string;
}

export const VIDEO_THEMES: Record<
  StoryboardDraft["video_config"]["theme"],
  VideoThemePalette
> = {
  warm_studio: {
    isDark: false,
    bg: "#FAF7F2",
    bgElevated: "#FFFFFF",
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
    violet: "#7C3AED",
    violetSoft: "#F3E8FF",
    sheetBg: "#FFFFFF",
  },
  concert_ivory: {
    isDark: false,
    bg: "#F8F6F1",
    bgElevated: "#FFFDF9",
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
    violet: "#6D28D9",
    violetSoft: "#EDE9FE",
    sheetBg: "#FFFDF9",
  },
  midnight_studio: {
    isDark: true,
    bg: "#0B0E14",
    bgElevated: "#111622",
    surface: "#151B28",
    surfaceWarm: "#1D2536",
    ink: "#F4F6FA",
    inkMuted: "#98A4BC",
    border: "#2A344B",
    accent: "#F59E0B",
    accentSoft: "rgba(245, 158, 11, 0.16)",
    sage: "#34D399",
    sageSoft: "rgba(52, 211, 153, 0.15)",
    brass: "#38BDF8",
    brassSoft: "rgba(56, 189, 248, 0.16)",
    violet: "#A78BFA",
    violetSoft: "rgba(167, 139, 250, 0.18)",
    sheetBg: "#FAF7F2",
  },
};

/**
 * Build an ordered composite video timeline:
 * - qaPlacement = "after_music" (default): [Intro Hook] -> [Full uninterrupted Music] -> [Post-music A/B Q&A summary] -> [Style Highlights Outro]
 * - qaPlacement = "inline": [Intro Hook] -> [Music with mid-song Q&A pauses] -> [Style Highlights Outro]
 */
export function buildCompositeTimeline(
  baseDurationSec: number,
  qaComparisons: QAComparisonSegment[],
  introDurationSec = 0,
  outroDurationSec = 0,
  qaPlacement: "after_music" | "inline" = "after_music",
  qaIntroDurationSec = 2.6
): { segments: CompositeSegment[]; totalDurationSec: number } {
  const safeBase = Math.max(1.0, baseDurationSec);
  const safeIntro = Math.max(0, introDurationSec || 0);
  const safeOutro = Math.max(0, outroDurationSec || 0);
  const safeQaIntro = Math.max(0, qaIntroDurationSec || 0);
  const sortedQA = [...qaComparisons].sort((a, b) => a.trigger_sec - b.trigger_sec);

  const segments: CompositeSegment[] = [];
  let cursorVideo = 0;
  let cursorMusic = 0;

  if (safeIntro > 0.05) {
    segments.push({
      kind: "intro",
      id: "intro_hook",
      videoStart: 0,
      videoEnd: safeIntro,
    });
    cursorVideo += safeIntro;
  }

  if (qaPlacement === "after_music") {
    // Play the entire piece continuously without interruption
    segments.push({
      kind: "music",
      id: "music_full",
      videoStart: cursorVideo,
      videoEnd: cursorVideo + safeBase,
      musicStart: 0,
      musicEnd: safeBase,
    });
    cursorVideo += safeBase;

    // Dedicated Research Lab chapter card before A/B comparisons so transition never feels abrupt
    if (sortedQA.length > 0 && safeQaIntro > 0.05) {
      segments.push({
        kind: "qa_intro",
        id: "qa_research_intro",
        videoStart: cursorVideo,
        videoEnd: cursorVideo + safeQaIntro,
        qaList: sortedQA,
      });
      cursorVideo += safeQaIntro;
    }

    // Follow with all A/B comparison segments as a dedicated post-music summary chapter
    for (const qa of sortedQA) {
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
  } else {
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
  }

  if (safeOutro > 0.05) {
    segments.push({
      kind: "outro",
      id: "outro_recap",
      videoStart: cursorVideo,
      videoEnd: cursorVideo + safeOutro,
    });
    cursorVideo += safeOutro;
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
      if (seg.kind === "intro") {
        return {
          mode: "intro",
          musicSec: 0,
          localSec: clamped - seg.videoStart,
          segmentDur: seg.videoEnd - seg.videoStart,
        };
      }
      if (seg.kind === "outro") {
        return {
          mode: "outro",
          musicSec: baseDurationSec,
          localSec: clamped - seg.videoStart,
          segmentDur: seg.videoEnd - seg.videoStart,
        };
      }
      if (seg.kind === "qa_intro") {
        return {
          mode: "qa_intro",
          musicSec: seg.qaList[0]?.trigger_sec ?? baseDurationSec,
          localSec: clamped - seg.videoStart,
          segmentDur: seg.videoEnd - seg.videoStart,
          qaList: seg.qaList,
        };
      }
      if (seg.kind === "music") {
        return {
          mode: "music",
          musicSec: seg.musicStart + (clamped - seg.videoStart),
        };
      }
      const localSec = clamped - seg.videoStart;
      const dur = Math.max(4.0, seg.videoEnd - seg.videoStart);
      const introEnd = dur * 0.16;
      const aEnd = dur * 0.5;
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
  const last = segments[segments.length - 1];
  if (last?.kind === "outro") {
    return {
      mode: "outro",
      musicSec: baseDurationSec,
      localSec: last.videoEnd - last.videoStart,
      segmentDur: last.videoEnd - last.videoStart,
    };
  }
  return { mode: "music", musicSec: Math.min(baseDurationSec, clamped) };
}

/**
 * Compute an exponential decay beat impulse (1.0 on the beat -> 0.0 between beats)
 * for subtle beat-reactive glow and motion.
 */
export function computeBeatPulse(
  musicSec: number,
  beats: BeatEvent[] | undefined,
  bpm: number
): { pulse: number; isDownbeat: boolean } {
  const beatDur = 60 / Math.max(40, bpm || 110);
  if (beats && beats.length > 0) {
    let bestDelta = 999;
    let isDownbeat = false;
    for (let i = 0; i < beats.length; i++) {
      const delta = musicSec - beats[i].time_sec;
      if (delta >= 0 && delta < bestDelta) {
        bestDelta = delta;
        isDownbeat = beats[i].is_downbeat;
      }
      if (beats[i].time_sec > musicSec + 0.05) break;
    }
    if (bestDelta < beatDur * 1.5) {
      const phase = bestDelta / beatDur;
      return { pulse: Math.exp(-5.5 * phase), isDownbeat };
    }
  }
  const phase = (Math.max(0, musicSec) % beatDur) / beatDur;
  return { pulse: Math.exp(-5.5 * phase), isDownbeat: Math.floor(musicSec / beatDur) % 4 === 0 };
}

export function formatClock(sec: number): string {
  const safe = Math.max(0, Math.floor(sec));
  const m = Math.floor(safe / 60);
  const s = safe % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
}

