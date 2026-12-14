"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { Player, type PlayerRef } from "@remotion/player";
import {
  AlertTriangle,
  CheckCircle2,
  Clapperboard,
  Download,
  Film,
  Loader2,
  Play,
  Plus,
  RefreshCw,
  Save,
  Sparkles,
  Trash2,
  Volume2,
} from "lucide-react";
import { api } from "@/lib/api";
import type {
  CalloutItem,
  MusicalIR,
  NotationFormat,
  SheetMusicResult,
  StoryboardDraft,
  StoryboardValidationReport,
  VideoRenderStatus,
  VisualFocusMode,
} from "@/lib/types";
import {
  MusicVibeComposition,
  type MusicVibeCompositionProps,
} from "@/remotion/MusicVibeComposition";
import { buildCompositeTimeline, formatClock } from "@/remotion/timeline";

const VISUAL_FOCUS_LABELS: Record<VisualFocusMode, string> = {
  melody_contour: "Melody Contour Ribbon",
  chord_voicing: "Chord Keyboard & Fretboard",
  rhythm_tempo: "Rhythm & Swing Wheel",
  vocal_performance: "Vocal Pitch, Vibrato & Dynamics",
  instrument_spotlight: "Instrument Spotlight",
};

const NOTATION_LABELS: Record<NotationFormat, string> = {
  western: "Western Staff",
  jianpu: "Jianpu (简谱)",
  guitar_tab: "Guitar TAB",
  dual_western_jianpu: "Dual: Western + Jianpu",
  dual_western_tab: "Dual: Western + TAB",
};

const FOCUS_TRACK_COLORS: Record<VisualFocusMode, string> = {
  melody_contour: "#2F6F5B",
  chord_voicing: "#B64823",
  rhythm_tempo: "#9B6D1F",
  vocal_performance: "#8B3A52",
  instrument_spotlight: "#3B5978",
};

interface VideoStudioProps {
  projectId: string;
  hasAudio: boolean;
  analysis: MusicalIR;
  draft: StoryboardDraft;
  renderStatus: VideoRenderStatus | null;
  onDraftChange: (draft: StoryboardDraft) => void;
  onRenderStatusChange: (status: VideoRenderStatus) => void;
  onError: (message: string) => void;
}

export function VideoStudio({
  projectId,
  hasAudio,
  analysis,
  draft,
  renderStatus,
  onDraftChange,
  onRenderStatusChange,
  onError,
}: VideoStudioProps) {
  const playerRef = useRef<PlayerRef | null>(null);
  const qaAudioRef = useRef<HTMLAudioElement | null>(null);

  const [sheets, setSheets] = useState<Partial<Record<NotationFormat, SheetMusicResult>>>({});
  const [validation, setValidation] = useState<StoryboardValidationReport | null>(null);
  const [activeEditorTab, setActiveEditorTab] = useState<"scenes" | "callouts" | "qa">("scenes");
  const [busy, setBusy] = useState<string | null>(null);
  const [showRawJson, setShowRawJson] = useState(false);
  const [playingClip, setPlayingClip] = useState<string | null>(null);

  // Q&A form state
  const [qaMeasure, setQaMeasure] = useState<string>(
    String(analysis.harmony[0]?.measure ?? 1)
  );
  const [qaAltChord, setQaAltChord] = useState<string>("");
  const [qaQuestion, setQaQuestion] = useState<string>("");

  // New callout form state
  const [newCalloutMeasure, setNewCalloutMeasure] = useState<string>("1");
  const [newCalloutCategory, setNewCalloutCategory] = useState<CalloutItem["category"]>("harmony");
  const [newCalloutTitle, setNewCalloutTitle] = useState<string>("");
  const [newCalloutBody, setNewCalloutBody] = useState<string>("");

  const fps = draft.video_config.fps || 30;
  const baseDuration = Math.max(1, analysis.metadata.duration_sec || 10);

  const composite = useMemo(
    () => buildCompositeTimeline(baseDuration, draft.qa_comparisons),
    [baseDuration, draft.qa_comparisons]
  );

  const totalFrames = Math.max(fps, Math.ceil(composite.totalDurationSec * fps));

  // Determine which notation formats are needed by current scenes
  const neededFormatsKey = useMemo(() => {
    const set = new Set<NotationFormat>([draft.video_config.default_notation_mode]);
    for (const sc of draft.scenes) set.add(sc.notation_mode);
    return Array.from(set).sort().join(",");
  }, [draft.scenes, draft.video_config.default_notation_mode]);

  // Fetch required SVG sheets for live Remotion Player preview
  useEffect(() => {
    let cancelled = false;
    const formats = neededFormatsKey.split(",").filter(Boolean) as NotationFormat[];
    Promise.all(
      formats.map(async (fmt) => {
        try {
          const res = await api.sheetMusic(projectId, fmt);
          return [fmt, res] as const;
        } catch {
          return null;
        }
      })
    ).then((entries) => {
      if (cancelled) return;
      const next: Partial<Record<NotationFormat, SheetMusicResult>> = {};
      for (const entry of entries) {
        if (entry) next[entry[0]] = entry[1];
      }
      setSheets((prev) => ({ ...prev, ...next }));
    });
    return () => {
      cancelled = true;
    };
  }, [projectId, neededFormatsKey]);

  // Load initial validation & render status
  useEffect(() => {
    let cancelled = false;
    Promise.all([
      api.videoDraftValidation(projectId).catch(() => null),
      api.videoRenderStatus(projectId).catch(() => null),
    ]).then(([val, st]) => {
      if (cancelled) return;
      if (val) setValidation(val);
      if (st) onRenderStatusChange(st);
    });
    return () => {
      cancelled = true;
    };
  }, [projectId, onRenderStatusChange]);

  const qaAudioUrls = useMemo(() => {
    const map: Record<string, { a?: string; b?: string }> = {};
    for (const qa of draft.qa_comparisons) {
      map[qa.id] = {
        a: api.qaAudioUrl(projectId, qa.id, "a"),
        b: api.qaAudioUrl(projectId, qa.id, "b"),
      };
    }
    return map;
  }, [projectId, draft.qa_comparisons]);

  const inputProps: MusicVibeCompositionProps = useMemo(
    () => ({
      projectId,
      analysis,
      draft,
      sheets,
      audioUrl: hasAudio ? api.audioUrl(projectId) : null,
      qaAudioUrls,
      effectiveDurationSec: composite.totalDurationSec,
    }),
    [projectId, analysis, draft, sheets, hasAudio, qaAudioUrls, composite.totalDurationSec]
  );

  // Seek Remotion Player to a given music-time second (accounting for prior Q&A inserts)
  const seekPlayerToMusicSec = (musicSec: number, autoPlay = true) => {
    let targetVideoSec = musicSec;
    for (const seg of composite.segments) {
      if (seg.kind === "music" && musicSec >= seg.musicStart && musicSec <= seg.musicEnd) {
        targetVideoSec = seg.videoStart + (musicSec - seg.musicStart);
        break;
      }
    }
    const targetFrame = Math.min(totalFrames - 1, Math.max(0, Math.round(targetVideoSec * fps)));
    playerRef.current?.seekTo(targetFrame);
    if (autoPlay) playerRef.current?.play();
  };

  const seekPlayerToQA = (qaId: string) => {
    const seg = composite.segments.find((s) => s.kind === "qa" && s.qa.id === qaId);
    if (!seg) return;
    const targetFrame = Math.min(totalFrames - 1, Math.max(0, Math.round(seg.videoStart * fps)));
    playerRef.current?.seekTo(targetFrame);
    playerRef.current?.play();
  };

  const playQAClip = (qaId: string, variant: "a" | "b") => {
    const key = `${qaId}_${variant}`;
    if (!qaAudioRef.current) {
      qaAudioRef.current = new Audio();
      qaAudioRef.current.onended = () => setPlayingClip(null);
    }
    const audio = qaAudioRef.current;
    if (playingClip === key) {
      audio.pause();
      setPlayingClip(null);
      return;
    }
    audio.src = api.qaAudioUrl(projectId, qaId, variant);
    audio.currentTime = 0;
    setPlayingClip(key);
    audio.play().catch(() => setPlayingClip(null));
  };

  const handleSaveDraft = async (draftToSave = draft) => {
    setBusy("save");
    try {
      const saved = await api.saveVideoDraft(projectId, draftToSave);
      onDraftChange(saved);
      const val = await api.videoDraftValidation(projectId);
      setValidation(val);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to save video draft");
    } finally {
      setBusy(null);
    }
  };

  const handleAutoRebuild = async () => {
    setBusy("auto");
    try {
      const fresh = await api.autoRebuildVideoDraft(projectId, false);
      onDraftChange(fresh);
      const val = await api.videoDraftValidation(projectId);
      setValidation(val);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to auto-rebuild storyboard");
    } finally {
      setBusy(null);
    }
  };

  const handleAskQA = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!qaQuestion.trim()) return;
    setBusy("qa");
    try {
      const qa = await api.askDraftQA(projectId, {
        anchor_measure: Math.max(1, Number(qaMeasure) || 1),
        question: qaQuestion.trim(),
        alternative_chord: qaAltChord.trim() || undefined,
      });
      const updated = { ...draft, qa_comparisons: [...draft.qa_comparisons, qa] };
      onDraftChange(updated);
      setQaQuestion("");
      setQaAltChord("");
      const val = await api.videoDraftValidation(projectId);
      setValidation(val);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to create Q&A A/B comparison");
    } finally {
      setBusy(null);
    }
  };

  const handleDeleteQA = async (qaId: string) => {
    setBusy(`del_${qaId}`);
    try {
      const updated = await api.deleteDraftQA(projectId, qaId);
      onDraftChange(updated);
      const val = await api.videoDraftValidation(projectId);
      setValidation(val);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to remove Q&A comparison");
    } finally {
      setBusy(null);
    }
  };

  const handleAddCallout = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newCalloutTitle.trim() || !newCalloutBody.trim()) return;
    const m = Math.max(1, Number(newCalloutMeasure) || 1);
    const chord = analysis.harmony.find((c) => c.measure === m);
    const startSec = chord ? chord.start_sec : 0.5;
    const words = newCalloutBody.trim().split(/\s+/).length;
    const dur = Math.min(7.0, Math.max(3.6, words / 3.2 + 0.6));
    const item: CalloutItem = {
      id: `callout_${Date.now()}`,
      start_sec: Number(startSec.toFixed(2)),
      end_sec: Number(Math.min(baseDuration, startSec + dur).toFixed(2)),
      anchor_measure: m,
      category: newCalloutCategory,
      title: newCalloutTitle.trim(),
      body: newCalloutBody.trim(),
      highlight_measures: [m],
    };
    const updated: StoryboardDraft = {
      ...draft,
      callouts: [...draft.callouts, item].sort((a, b) => a.start_sec - b.start_sec),
    };
    onDraftChange(updated);
    setNewCalloutTitle("");
    setNewCalloutBody("");
    await handleSaveDraft(updated);
  };

  const handleDeleteCallout = async (id: string) => {
    const updated: StoryboardDraft = {
      ...draft,
      callouts: draft.callouts.filter((c) => c.id !== id),
    };
    onDraftChange(updated);
    await handleSaveDraft(updated);
  };

  const handleApproveAndRender = async () => {
    setBusy("render");
    try {
      await api.saveVideoDraft(projectId, draft);
      const status = await api.triggerVideoRender(projectId, {
        resolution: draft.video_config.resolution,
        fps: draft.video_config.fps,
      });
      onRenderStatusChange(status);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to start video render");
    } finally {
      setBusy(null);
    }
  };

  const isRendering =
    renderStatus?.status === "queued" || renderStatus?.status === "rendering";

  return (
    <div className="space-y-5">
      {/* 1. TOP VIDEO SETTINGS & 4K RENDER CTA BAR */}
      <div className="studio-card p-5 space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="flex flex-wrap items-center gap-3">
            <div>
              <label
                htmlFor="select-video-res"
                className="block text-[11px] uppercase tracking-wider font-semibold text-[var(--ink-muted)] mb-1"
              >
                Export Resolution
              </label>
              <select
                id="select-video-res"
                value={draft.video_config.resolution}
                onChange={(e) =>
                  onDraftChange({
                    ...draft,
                    video_config: {
                      ...draft.video_config,
                      resolution: e.target.value as "3840x2160" | "1920x1080",
                    },
                  })
                }
                className="studio-input px-3 py-1.5 text-xs font-mono"
              >
                <option value="3840x2160">4K UHD (3840×2160 · Default)</option>
                <option value="1920x1080">1080p HD (Fast Laptop Export)</option>
              </select>
            </div>

            <div>
              <label
                htmlFor="select-video-fps"
                className="block text-[11px] uppercase tracking-wider font-semibold text-[var(--ink-muted)] mb-1"
              >
                Frame Rate
              </label>
              <select
                id="select-video-fps"
                value={draft.video_config.fps}
                onChange={(e) =>
                  onDraftChange({
                    ...draft,
                    video_config: {
                      ...draft.video_config,
                      fps: Number(e.target.value) as 30 | 60,
                    },
                  })
                }
                className="studio-input px-3 py-1.5 text-xs font-mono"
              >
                <option value={30}>30 fps (Laptop Balanced)</option>
                <option value={60}>60 fps (Ultra Smooth)</option>
              </select>
            </div>

            <div>
              <label
                htmlFor="select-video-theme"
                className="block text-[11px] uppercase tracking-wider font-semibold text-[var(--ink-muted)] mb-1"
              >
                Visual Theme
              </label>
              <select
                id="select-video-theme"
                value={draft.video_config.theme}
                onChange={(e) =>
                  onDraftChange({
                    ...draft,
                    video_config: {
                      ...draft.video_config,
                      theme: e.target.value as
                        | "warm_studio"
                        | "midnight_studio"
                        | "concert_ivory",
                    },
                  })
                }
                className="studio-input px-3 py-1.5 text-xs"
              >
                <option value="warm_studio">Warm Acoustic Studio</option>
                <option value="concert_ivory">Concert Ivory</option>
                <option value="midnight_studio">Midnight Studio</option>
              </select>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleAutoRebuild}
              disabled={busy === "auto"}
              className="studio-btn-secondary px-3 py-2 text-xs flex items-center gap-1.5 cursor-pointer"
              title="Re-derive readability-paced scenes and callouts from analysis.json"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${busy === "auto" ? "animate-spin" : ""}`} />
              Auto-Pace
            </button>

            <button
              id="btn-save-draft"
              type="button"
              onClick={() => handleSaveDraft()}
              disabled={busy === "save"}
              className="studio-btn-secondary px-3 py-2 text-xs flex items-center gap-1.5 cursor-pointer"
            >
              <Save className="w-3.5 h-3.5" />
              {busy === "save" ? "Saving…" : "Save Draft"}
            </button>

            <button
              id="btn-render-4k"
              type="button"
              onClick={handleApproveAndRender}
              disabled={busy === "render" || isRendering}
              className="studio-btn-primary px-4 py-2 text-xs flex items-center gap-1.5 cursor-pointer"
            >
              {isRendering || busy === "render" ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <Clapperboard className="w-3.5 h-3.5" />
              )}
              {isRendering
                ? `Rendering ${Math.round((renderStatus?.progress ?? 0) * 100)}%…`
                : `Approve Draft & Render ${draft.video_config.resolution === "3840x2160" ? "4K" : "1080p"} MP4`}
            </button>
          </div>
        </div>

        {/* HUD Toggles + Readability Budget Status */}
        <div className="pt-3 border-t border-[var(--border)] flex flex-wrap items-center justify-between gap-3 text-xs">
          <div className="flex flex-wrap items-center gap-4">
            <label className="flex items-center gap-1.5 cursor-pointer">
              <input
                type="checkbox"
                checked={draft.video_config.show_progression_strip}
                onChange={(e) =>
                  onDraftChange({
                    ...draft,
                    video_config: {
                      ...draft.video_config,
                      show_progression_strip: e.target.checked,
                    },
                  })
                }
              />
              <span>Progression Strip</span>
            </label>
            <label className="flex items-center gap-1.5 cursor-pointer">
              <input
                type="checkbox"
                checked={draft.video_config.show_roman_numerals}
                onChange={(e) =>
                  onDraftChange({
                    ...draft,
                    video_config: {
                      ...draft.video_config,
                      show_roman_numerals: e.target.checked,
                    },
                  })
                }
              />
              <span>Roman Numerals</span>
            </label>
            <label className="flex items-center gap-1.5 cursor-pointer">
              <input
                type="checkbox"
                checked={draft.video_config.show_chord_scales}
                onChange={(e) =>
                  onDraftChange({
                    ...draft,
                    video_config: {
                      ...draft.video_config,
                      show_chord_scales: e.target.checked,
                    },
                  })
                }
              />
              <span>Chord-Scales</span>
            </label>
          </div>

          <div className="flex items-center gap-3 font-mono text-[11px]">
            <span className="text-[var(--ink-muted)]">
              Total Video: <strong className="text-[var(--ink)]">{formatClock(composite.totalDurationSec)}</strong>
              {draft.qa_comparisons.length > 0 && ` (+${draft.qa_comparisons.length} Q&A inserts)`}
            </span>
            {validation && (
              <span
                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full ${
                  validation.valid
                    ? "bg-[var(--sage-soft)] text-[var(--sage)]"
                    : "bg-[var(--brass-soft)] text-[var(--brass)]"
                }`}
              >
                {validation.valid ? (
                  <CheckCircle2 className="w-3 h-3" />
                ) : (
                  <AlertTriangle className="w-3 h-3" />
                )}
                {validation.valid ? "Readability OK" : `${validation.warnings.length} pacing notes`}
              </span>
            )}
          </div>
        </div>

        {/* Live Render Progress / Download Banner */}
        {renderStatus && renderStatus.status !== "idle" && (
          <div
            className={`rounded-xl border px-4 py-3 text-xs space-y-2 ${
              renderStatus.status === "completed"
                ? "bg-[var(--sage-soft)] border-[#b7d8cc] text-[var(--sage)]"
                : renderStatus.status === "failed"
                  ? "bg-[var(--accent-soft)] border-[#e3b5a4] text-[#7c2d12]"
                  : "bg-[var(--surface-warm)] border-[var(--border)] text-[var(--ink)]"
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 font-medium">
                <Film className="w-4 h-4" />
                <span>{renderStatus.message}</span>
                <span className="font-mono text-[11px] opacity-80">
                  ({renderStatus.resolution} · {renderStatus.encoder})
                </span>
              </div>
              {renderStatus.status === "completed" && (
                <a
                  href={api.videoDownloadUrl(projectId)}
                  className="studio-btn-primary px-3 py-1.5 text-xs inline-flex items-center gap-1.5"
                >
                  <Download className="w-3.5 h-3.5" />
                  Download MP4
                  {renderStatus.file_size_bytes
                    ? ` (${(renderStatus.file_size_bytes / (1024 * 1024)).toFixed(1)} MB)`
                    : ""}
                </a>
              )}
            </div>
            {isRendering && (
              <div className="h-1.5 rounded-full bg-white/70 overflow-hidden">
                <div
                  className="h-full bg-[var(--accent)] transition-all duration-300"
                  style={{ width: `${Math.max(5, Math.round(renderStatus.progress * 100))}%` }}
                />
              </div>
            )}
            {renderStatus.error && (
              <p className="text-[11px] font-mono opacity-90">{renderStatus.error}</p>
            )}
          </div>
        )}
      </div>

      {/* 2. LIVE REMOTION INTERACTIVE 4K PREVIEW PLAYER */}
      <div className="studio-card p-4 space-y-3">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h3 className="text-base font-semibold">Live 4K Play-Through Preview</h3>
            <p className="text-xs text-[var(--ink-muted)]">
              Vector-sharp browser preview of the exact Remotion composition—click any block on the timeline below to scrub.
            </p>
          </div>
          <span className="text-[11px] font-mono px-2.5 py-1 rounded-full bg-[var(--surface-warm)] border border-[var(--border)] text-[var(--ink-muted)]">
            {draft.video_config.resolution} @ {fps}fps
          </span>
        </div>

        <div className="rounded-xl overflow-hidden border border-[var(--border)] bg-[#141210] aspect-video">
          <Player
            ref={playerRef}
            component={MusicVibeComposition}
            inputProps={inputProps}
            durationInFrames={totalFrames}
            compositionWidth={1920}
            compositionHeight={1080}
            fps={fps}
            controls
            style={{ width: "100%", height: "100%" }}
          />
        </div>
      </div>

      {/* 3. MULTI-TRACK VISUAL TIMELINE (HUMAN-READABLE, ZERO RAW JSON) */}
      <div className="studio-card p-5 space-y-3">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h3 className="text-base font-semibold">Multi-Track Storyboard Timeline</h3>
            <p className="text-xs text-[var(--ink-muted)]">
              Click any section, progression, callout, or Q&amp;A insert to jump the 4K preview straight to that cue.
            </p>
          </div>
          <span className="text-xs font-mono text-[var(--ink-muted)]">
            0:00 – {formatClock(baseDuration)} track
          </span>
        </div>

        <div className="space-y-2.5">
          {/* Track A: Sections & Dynamic Visual Focus */}
          <div className="grid grid-cols-12 gap-2 items-center">
            <div className="col-span-3 sm:col-span-2 text-[11px] font-semibold text-[var(--ink-muted)] uppercase tracking-wider">
              Sections &amp; Focus
            </div>
            <div className="col-span-9 sm:col-span-10 relative h-9 rounded-lg bg-[var(--surface-warm)] border border-[var(--border)] overflow-hidden">
              {draft.scenes.map((sc) => {
                const left = (sc.start_sec / baseDuration) * 100;
                const width = Math.max(4, ((sc.end_sec - sc.start_sec) / baseDuration) * 100);
                return (
                  <button
                    key={sc.id}
                    type="button"
                    onClick={() => seekPlayerToMusicSec(sc.start_sec)}
                    style={{
                      left: `${left}%`,
                      width: `${width}%`,
                      backgroundColor: FOCUS_TRACK_COLORS[sc.visual_focus] ?? "#B64823",
                    }}
                    className="absolute top-1 bottom-1 rounded-md px-2 text-left text-[11px] font-semibold text-white truncate hover:brightness-110 transition cursor-pointer"
                    title={`${sc.title} · ${VISUAL_FOCUS_LABELS[sc.visual_focus]} (m.${sc.start_measure}–${sc.end_measure})`}
                  >
                    {sc.title}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Track B: Recognized Chord Progressions */}
          <div className="grid grid-cols-12 gap-2 items-center">
            <div className="col-span-3 sm:col-span-2 text-[11px] font-semibold text-[var(--ink-muted)] uppercase tracking-wider">
              Progressions
            </div>
            <div className="col-span-9 sm:col-span-10 relative h-8 rounded-lg bg-[var(--surface-warm)] border border-[var(--border)] overflow-hidden">
              {analysis.progressions.length > 0 ? (
                analysis.progressions.map((prog) => {
                  const firstCh = analysis.harmony.find((c) => c.measure === prog.measure_range[0]);
                  const lastCh = [...analysis.harmony]
                    .reverse()
                    .find((c) => c.measure === prog.measure_range[1]);
                  const s = firstCh?.start_sec ?? 0;
                  const e = lastCh?.end_sec ?? baseDuration;
                  const left = (s / baseDuration) * 100;
                  const width = Math.max(6, ((e - s) / baseDuration) * 100);
                  return (
                    <button
                      key={prog.id}
                      type="button"
                      onClick={() => seekPlayerToMusicSec(s)}
                      style={{ left: `${left}%`, width: `${width}%` }}
                      className="absolute top-1 bottom-1 rounded-md px-2 bg-[var(--brass-soft)] border border-[#d9c49e] text-[11px] font-mono text-[var(--brass)] truncate hover:bg-[#f0e2c8] cursor-pointer"
                      title={prog.label}
                    >
                      {prog.label}
                    </button>
                  );
                })
              ) : (
                <div className="h-full flex items-center px-3 text-[11px] text-[var(--ink-muted)]">
                  Sliding 4-chord phrase window active
                </div>
              )}
            </div>
          </div>

          {/* Track C: Timed Theory & Vocal Callouts */}
          <div className="grid grid-cols-12 gap-2 items-center">
            <div className="col-span-3 sm:col-span-2 text-[11px] font-semibold text-[var(--ink-muted)] uppercase tracking-wider">
              Callouts ({draft.callouts.length})
            </div>
            <div className="col-span-9 sm:col-span-10 relative h-8 rounded-lg bg-[var(--surface-warm)] border border-[var(--border)] overflow-hidden">
              {draft.callouts.map((c) => {
                const left = (c.start_sec / baseDuration) * 100;
                const width = Math.max(4, ((c.end_sec - c.start_sec) / baseDuration) * 100);
                return (
                  <button
                    key={c.id}
                    type="button"
                    onClick={() => seekPlayerToMusicSec(c.start_sec)}
                    style={{ left: `${left}%`, width: `${width}%` }}
                    className="absolute top-1 bottom-1 rounded-md px-2 bg-[var(--accent-soft)] border border-[#e3b5a4] text-[10px] font-medium text-[var(--accent)] truncate hover:brightness-95 cursor-pointer"
                    title={`${c.title}: ${c.body}`}
                  >
                    m.{c.anchor_measure} · {c.title}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Track D: Q&A Pause-and-Compare Inserts */}
          <div className="grid grid-cols-12 gap-2 items-center">
            <div className="col-span-3 sm:col-span-2 text-[11px] font-semibold text-[var(--ink-muted)] uppercase tracking-wider">
              Q&amp;A Inserts ({draft.qa_comparisons.length})
            </div>
            <div className="col-span-9 sm:col-span-10 relative h-8 rounded-lg bg-[var(--surface-warm)] border border-[var(--border)] overflow-hidden">
              {draft.qa_comparisons.length > 0 ? (
                draft.qa_comparisons.map((qa) => {
                  const left = Math.min(88, (qa.trigger_sec / baseDuration) * 100);
                  return (
                    <button
                      key={qa.id}
                      type="button"
                      onClick={() => seekPlayerToQA(qa.id)}
                      style={{ left: `${left}%` }}
                      className="absolute top-1 bottom-1 rounded-full px-2.5 bg-[var(--ink)] text-[#faf7f2] text-[10px] font-mono font-semibold hover:bg-[var(--accent)] transition cursor-pointer"
                      title={`Preview Pause & Compare at m.${qa.anchor_measure}: ${qa.original.chord_symbol} vs ${qa.alternative.chord_symbol}`}
                    >
                      A/B @ m.{qa.anchor_measure}
                    </button>
                  );
                })
              ) : (
                <div className="h-full flex items-center px-3 text-[11px] text-[var(--ink-muted)]">
                  No Pause-and-Compare inserts yet — add one in the Draft Q&amp;A tab below
                </div>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* 4. HUMAN-READABLE EDITOR TABS: SCENES | CALLOUTS | DRAFT Q&A */}
      <div className="studio-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border)] pb-3">
          <div className="flex gap-2">
            {(
              [
                ["scenes", `Scene Cards (${draft.scenes.length})`],
                ["callouts", `Timed Callouts (${draft.callouts.length})`],
                ["qa", `Draft Q&A A/B (${draft.qa_comparisons.length})`],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                onClick={() => setActiveEditorTab(key)}
                className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold cursor-pointer ${
                  activeEditorTab === key
                    ? "bg-[var(--ink)] text-white"
                    : "text-[var(--ink-muted)] hover:bg-[var(--surface-warm)]"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={() => setShowRawJson((v) => !v)}
            className="text-[11px] font-mono text-[var(--ink-muted)] hover:text-[var(--ink)] underline cursor-pointer"
          >
            {showRawJson ? "Hide Developer JSON" : "Developer JSON"}
          </button>
        </div>

        {/* SUB-TAB A: SCENE CARDS */}
        {activeEditorTab === "scenes" && (
          <div className="space-y-3">
            {draft.scenes.map((scene, idx) => (
              <div
                key={scene.id}
                className="studio-surface p-4 grid grid-cols-1 md:grid-cols-12 gap-3 items-center"
              >
                <div className="md:col-span-4 space-y-0.5">
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => seekPlayerToMusicSec(scene.start_sec)}
                      className="w-6 h-6 rounded-full bg-[var(--ink)] text-white flex items-center justify-center hover:bg-[var(--accent)] cursor-pointer shrink-0"
                      title={`Preview ${scene.title}`}
                    >
                      <Play className="w-3 h-3" />
                    </button>
                    <span className="font-semibold text-sm">{scene.title}</span>
                  </div>
                  <div className="text-xs font-mono text-[var(--ink-muted)] pl-8">
                    m.{scene.start_measure}–{scene.end_measure} · {scene.start_sec.toFixed(1)}s–
                    {scene.end_sec.toFixed(1)}s
                  </div>
                  {scene.progression_label && (
                    <div className="text-xs text-[var(--accent)] pl-8">
                      {scene.progression_label}
                    </div>
                  )}
                </div>

                <div className="md:col-span-4">
                  <label className="block text-[11px] text-[var(--ink-muted)] mb-1">
                    Dynamic Focus Visualizer
                  </label>
                  <select
                    value={scene.visual_focus}
                    onChange={(e) => {
                      const updated = [...draft.scenes];
                      updated[idx] = {
                        ...scene,
                        visual_focus: e.target.value as VisualFocusMode,
                      };
                      onDraftChange({ ...draft, scenes: updated });
                    }}
                    className="studio-input w-full px-2.5 py-1.5 text-xs"
                  >
                    {Object.entries(VISUAL_FOCUS_LABELS).map(([k, label]) => (
                      <option key={k} value={k}>
                        {label}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="md:col-span-4">
                  <label className="block text-[11px] text-[var(--ink-muted)] mb-1">
                    Sheet Music View
                  </label>
                  <select
                    value={scene.notation_mode}
                    onChange={(e) => {
                      const updated = [...draft.scenes];
                      updated[idx] = {
                        ...scene,
                        notation_mode: e.target.value as NotationFormat,
                      };
                      onDraftChange({ ...draft, scenes: updated });
                    }}
                    className="studio-input w-full px-2.5 py-1.5 text-xs"
                  >
                    {Object.entries(NOTATION_LABELS).map(([k, label]) => (
                      <option key={k} value={k}>
                        {label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
            ))}
          </div>
        )}

        {/* SUB-TAB B: TIMED CALLOUT EDITOR */}
        {activeEditorTab === "callouts" && (
          <div className="space-y-4">
            <form
              onSubmit={handleAddCallout}
              className="studio-surface p-4 grid grid-cols-1 sm:grid-cols-12 gap-3 items-end"
            >
              <div className="sm:col-span-2">
                <label className="block text-[11px] font-medium mb-1">Measure</label>
                <input
                  type="number"
                  min={1}
                  value={newCalloutMeasure}
                  onChange={(e) => setNewCalloutMeasure(e.target.value)}
                  className="studio-input w-full px-2.5 py-1.5 text-xs font-mono"
                />
              </div>
              <div className="sm:col-span-2">
                <label className="block text-[11px] font-medium mb-1">Category</label>
                <select
                  value={newCalloutCategory}
                  onChange={(e) =>
                    setNewCalloutCategory(e.target.value as CalloutItem["category"])
                  }
                  className="studio-input w-full px-2 py-1.5 text-xs"
                >
                  <option value="harmony">Harmony</option>
                  <option value="melody">Melody</option>
                  <option value="rhythm">Rhythm</option>
                  <option value="vocal">Vocal</option>
                  <option value="instrument">Instrument</option>
                  <option value="overview">Overview</option>
                </select>
              </div>
              <div className="sm:col-span-3">
                <label className="block text-[11px] font-medium mb-1">Callout Title</label>
                <input
                  value={newCalloutTitle}
                  onChange={(e) => setNewCalloutTitle(e.target.value)}
                  placeholder="e.g., Borrowed iv Color"
                  className="studio-input w-full px-2.5 py-1.5 text-xs"
                />
              </div>
              <div className="sm:col-span-3">
                <label className="block text-[11px] font-medium mb-1">
                  Concise Note (≤ 22 words)
                </label>
                <input
                  value={newCalloutBody}
                  onChange={(e) => setNewCalloutBody(e.target.value)}
                  placeholder="Minor iv adds bittersweet pull to I."
                  className="studio-input w-full px-2.5 py-1.5 text-xs"
                />
              </div>
              <div className="sm:col-span-2">
                <button
                  type="submit"
                  disabled={!newCalloutTitle.trim() || !newCalloutBody.trim()}
                  className="studio-btn-primary w-full px-3 py-1.5 text-xs flex items-center justify-center gap-1 cursor-pointer"
                >
                  <Plus className="w-3.5 h-3.5" />
                  Add Note
                </button>
              </div>
            </form>

            <div className="space-y-2.5">
              {draft.callouts.map((c, idx) => {
                const wordCount = c.body.trim().split(/\s+/).filter(Boolean).length;
                return (
                  <div
                    key={c.id}
                    className="rounded-xl border border-[var(--border)] bg-[var(--surface-warm)] p-3.5 space-y-2"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => seekPlayerToMusicSec(c.start_sec)}
                          className="font-mono font-semibold text-[var(--accent)] hover:underline cursor-pointer"
                        >
                          ▶ m.{c.anchor_measure} ({c.start_sec.toFixed(1)}s–{c.end_sec.toFixed(1)}s)
                        </button>
                        <span className="px-2 py-0.5 rounded-full bg-[var(--surface)] border border-[var(--border)] text-[10px] uppercase font-mono">
                          {c.category}
                        </span>
                        <span
                          className={`text-[10px] font-mono ${
                            wordCount > 22 ? "text-[var(--accent)] font-bold" : "text-[var(--ink-muted)]"
                          }`}
                        >
                          {wordCount}/22 words
                        </span>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleDeleteCallout(c.id)}
                        className="text-[var(--ink-muted)] hover:text-[var(--accent)] cursor-pointer"
                        title="Delete callout"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-12 gap-2">
                      <input
                        value={c.title}
                        onChange={(e) => {
                          const next = [...draft.callouts];
                          next[idx] = { ...c, title: e.target.value };
                          onDraftChange({ ...draft, callouts: next });
                        }}
                        className="sm:col-span-4 studio-input px-2.5 py-1.5 text-xs font-semibold"
                      />
                      <input
                        value={c.body}
                        onChange={(e) => {
                          const next = [...draft.callouts];
                          next[idx] = { ...c, body: e.target.value };
                          onDraftChange({ ...draft, callouts: next });
                        }}
                        className="sm:col-span-8 studio-input px-2.5 py-1.5 text-xs"
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* SUB-TAB C: DRAFT Q&A ("WHAT-IF" A/B COMPARISONS WITH SYNTHESIZED AUDIO) */}
        {activeEditorTab === "qa" && (
          <div className="space-y-4">
            <p className="text-xs text-[var(--ink-muted)]">
              Ask why a specific chord works at any measure—Music Vibe synthesizes local{" "}
              <strong>Original (A)</strong> and <strong>Alternative (B)</strong> audio clips in the track&rsquo;s tempo and splices a Pause-and-Compare split screen into the 4K video.
            </p>

            <form
              onSubmit={handleAskQA}
              className="studio-surface p-4 grid grid-cols-1 sm:grid-cols-12 gap-3 items-end"
            >
              <div className="sm:col-span-3">
                <label htmlFor="qa-measure" className="block text-xs font-medium mb-1">
                  Measure &amp; Chord
                </label>
                <select
                  id="qa-measure"
                  value={qaMeasure}
                  onChange={(e) => setQaMeasure(e.target.value)}
                  className="studio-input w-full px-2.5 py-1.5 text-xs font-mono"
                >
                  {analysis.harmony.map((ch) => (
                    <option key={ch.id} value={String(ch.measure)}>
                      m.{ch.measure} — {ch.symbol} ({ch.roman_numeral || ch.function})
                    </option>
                  ))}
                </select>
              </div>
              <div className="sm:col-span-2">
                <label htmlFor="qa-alt-chord" className="block text-xs font-medium mb-1">
                  Compare vs. Chord
                </label>
                <input
                  id="qa-alt-chord"
                  value={qaAltChord}
                  onChange={(e) => setQaAltChord(e.target.value)}
                  placeholder="e.g., F7 or Cm"
                  className="studio-input w-full px-2.5 py-1.5 text-xs font-mono"
                />
              </div>
              <div className="sm:col-span-5">
                <label htmlFor="qa-question" className="block text-xs font-medium mb-1">
                  Your Question
                </label>
                <input
                  id="qa-question"
                  value={qaQuestion}
                  onChange={(e) => setQaQuestion(e.target.value)}
                  placeholder="Why use this chord instead of the diatonic option?"
                  className="studio-input w-full px-2.5 py-1.5 text-xs"
                />
              </div>
              <div className="sm:col-span-2">
                <button
                  id="btn-ask-qa"
                  type="submit"
                  disabled={!qaQuestion.trim() || busy === "qa"}
                  className="studio-btn-primary w-full px-3 py-2 text-xs flex items-center justify-center gap-1 cursor-pointer"
                >
                  <Sparkles className="w-3.5 h-3.5" />
                  {busy === "qa" ? "Synthesizing…" : "Generate A/B"}
                </button>
              </div>
            </form>

            {draft.qa_comparisons.length > 0 && (
              <div className="space-y-3">
                {draft.qa_comparisons.map((qa) => (
                  <div
                    key={qa.id}
                    className="rounded-xl border border-[var(--border)] bg-[var(--surface-warm)] p-4 space-y-3"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                      <span className="font-mono font-semibold text-[var(--accent)]">
                        Pause &amp; Compare @ m.{qa.anchor_measure} ({qa.trigger_sec.toFixed(1)}s · +
                        {qa.duration_sec}s)
                      </span>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => seekPlayerToQA(qa.id)}
                          className="studio-btn-secondary px-2.5 py-1 text-[11px] flex items-center gap-1 cursor-pointer"
                        >
                          <Play className="w-3 h-3" />
                          Preview in Video
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDeleteQA(qa.id)}
                          disabled={busy === `del_${qa.id}`}
                          className="text-[var(--ink-muted)] hover:text-[var(--accent)] cursor-pointer p-1"
                          title="Remove Q&A insert"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>

                    <div>
                      <p className="text-sm font-semibold">{qa.question}</p>
                      <p className="mt-1 text-xs text-[var(--ink-muted)] leading-relaxed">
                        {qa.explanation}
                      </p>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                      <div className="rounded-lg bg-[var(--surface)] border border-[var(--border)] p-3 flex items-center justify-between gap-2">
                        <div>
                          <div className="font-mono font-semibold text-[var(--ink)]">
                            {qa.original.label}
                          </div>
                          <div className="text-[11px] font-mono text-[var(--ink-muted)]">
                            {qa.original.pitch_classes.join(" · ")}
                          </div>
                        </div>
                        <button
                          type="button"
                          onClick={() => playQAClip(qa.id, "a")}
                          className={`px-2.5 py-1.5 rounded-lg text-[11px] font-semibold flex items-center gap-1 cursor-pointer ${
                            playingClip === `${qa.id}_a`
                              ? "bg-[var(--accent)] text-white"
                              : "studio-btn-secondary"
                          }`}
                        >
                          <Volume2 className="w-3.5 h-3.5" />
                          {playingClip === `${qa.id}_a` ? "Stop A" : "Hear A"}
                        </button>
                      </div>

                      <div className="rounded-lg bg-[var(--surface)] border border-[var(--border)] p-3 flex items-center justify-between gap-2">
                        <div>
                          <div className="font-mono font-semibold text-[var(--ink)]">
                            {qa.alternative.label}
                          </div>
                          <div className="text-[11px] font-mono text-[var(--ink-muted)]">
                            {qa.alternative.pitch_classes.join(" · ")}
                          </div>
                        </div>
                        <button
                          type="button"
                          onClick={() => playQAClip(qa.id, "b")}
                          className={`px-2.5 py-1.5 rounded-lg text-[11px] font-semibold flex items-center gap-1 cursor-pointer ${
                            playingClip === `${qa.id}_b`
                              ? "bg-[var(--brass)] text-white"
                              : "studio-btn-secondary"
                          }`}
                        >
                          <Volume2 className="w-3.5 h-3.5" />
                          {playingClip === `${qa.id}_b` ? "Stop B" : "Hear B"}
                        </button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {showRawJson && (
          <pre className="studio-surface p-4 text-[11px] font-mono overflow-x-auto max-h-80">
            {JSON.stringify(draft, null, 2)}
          </pre>
        )}
      </div>
    </div>
  );
}
