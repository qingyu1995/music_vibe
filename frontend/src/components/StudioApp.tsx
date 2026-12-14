"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  Archive,
  BookOpen,
  CheckCircle2,
  Download,
  FileAudio,
  Film,
  FolderOpen,
  Mic,
  Music2,
  Pause,
  Play,
  Plus,
  RefreshCw,
  Save,
  Sliders,
  Sparkles,
  Upload,
  Volume2,
} from "lucide-react";

import SheetMusicViewer from "@/components/SheetMusicViewer";
import { api } from "@/lib/api";
import type {
  GenreProfileInfo,
  HealthInfo,
  MusicalIR,
  NotationFormat,
  ProjectRecord,
  StoryboardDraft,
  VisualFocusMode,
} from "@/lib/types";

type StudioTab = "sheet" | "essay" | "video";

const VISUAL_FOCUS_LABELS: Record<VisualFocusMode, string> = {
  melody_contour: "Melody Contour Ribbon",
  chord_voicing: "Chord Keyboard / Fretboard",
  rhythm_tempo: "Groove & Tempo Wheel",
  vocal_performance: "Vocal Pitch & Vibrato",
  instrument_spotlight: "Instrument Spotlight",
};

const NOTATION_LABELS: Record<NotationFormat, string> = {
  western: "Western Staff",
  jianpu: "Jianpu (简谱)",
  guitar_tab: "Guitar TAB",
  dual_western_jianpu: "Dual: Western + Jianpu",
  dual_western_tab: "Dual: Western + Guitar TAB",
};

const PIPELINE_STAGES = [
  { id: "mir", label: "Local MIR & Stems" },
  { id: "theory", label: "Theory & Vocal" },
  { id: "essay", label: "Grounded Essay" },
  { id: "storyboard", label: "4K Video Draft" },
];

function formatClock(sec: number): string {
  const safe = Number.isFinite(sec) && sec > 0 ? sec : 0;
  const m = Math.floor(safe / 60);
  const s = Math.floor(safe % 60);
  return `${m}:${s.toString().padStart(2, "0")}`;
}

export default function StudioApp() {
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [profiles, setProfiles] = useState<GenreProfileInfo[]>([]);
  const [projects, setProjects] = useState<ProjectRecord[]>([]);
  const [activeProjectId, setActiveProjectId] = useState<string | null>(null);

  // Active workspace data
  const [activeProject, setActiveProject] = useState<ProjectRecord | null>(null);
  const [analysis, setAnalysis] = useState<MusicalIR | null>(null);
  const [essay, setEssay] = useState<string | null>(null);
  const [draft, setDraft] = useState<StoryboardDraft | null>(null);
  const [liveMessage, setLiveMessage] = useState<string>("");

  // Synced audio playback state
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTimeSec, setCurrentTimeSec] = useState(0);
  const [audioDuration, setAudioDuration] = useState(0);
  const [activeMeasure, setActiveMeasure] = useState(1);
  const [sheetRefreshNonce, setSheetRefreshNonce] = useState(0);

  // UI state
  const [activeTab, setActiveTab] = useState<StudioTab>("sheet");
  const [notationView, setNotationView] = useState<NotationFormat>("dual_western_jianpu");
  const [uploadMode, setUploadMode] = useState<"audio" | "bundle">("audio");
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [showRawJson, setShowRawJson] = useState<boolean>(false);

  // Upload form
  const [titleInput, setTitleInput] = useState("");
  const [genreInput, setGenreInput] = useState("modern_pop");
  const [aiModeInput, setAiModeInput] = useState("antigravity");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  // Overrides form
  const [overrideTonic, setOverrideTonic] = useState("G");
  const [overrideMode, setOverrideMode] = useState("major");
  const [overrideBpm, setOverrideBpm] = useState("118");
  const [overrideChordId, setOverrideChordId] = useState("");
  const [overrideChordSymbol, setOverrideChordSymbol] = useState("");

  // Essay controls
  const [essayDepth, setEssayDepth] = useState("intermediate");
  const [essayFocus, setEssayFocus] = useState("");

  // Draft Q&A form
  const [qaMeasure, setQaMeasure] = useState("4");
  const [qaQuestion, setQaQuestion] = useState("");
  const [qaAltChord, setQaAltChord] = useState("");

  const refreshProjects = useCallback(async () => {
    const list = await api.projects();
    setProjects(list);
    return list;
  }, []);

  const loadProjectArtifacts = useCallback(async (projectId: string) => {
    const proj = await api.project(projectId);
    setActiveProject(proj);

    if (proj.completed_stages.includes("theory")) {
      const ir = await api.analysis(projectId);
      setAnalysis(ir);
      setOverrideTonic(ir.metadata.global_key.tonic);
      setOverrideMode(ir.metadata.global_key.mode);
      setOverrideBpm(String(Math.round(ir.metadata.bpm_global)));
      setActiveMeasure(1);
    } else {
      setAnalysis(null);
    }

    if (proj.completed_stages.includes("essay")) {
      const e = await api.essay(projectId);
      setEssay(e.markdown);
    } else {
      setEssay(null);
    }

    if (proj.completed_stages.includes("storyboard")) {
      const sb = await api.videoDraft(projectId);
      setDraft(sb);
      setNotationView(sb.video_config.default_notation_mode);
    } else {
      setDraft(null);
    }
  }, []);

  const handleSeekToMeasure = useCallback((measureNum: number, startSec: number) => {
    setActiveMeasure(measureNum);
    setCurrentTimeSec(startSec);
    if (audioRef.current) {
      audioRef.current.currentTime = Math.max(0, startSec);
    }
  }, []);

  const togglePlayback = useCallback(() => {
    const el = audioRef.current;
    if (!el) return;
    if (el.paused) {
      void el.play().catch(() => {});
    } else {
      el.pause();
    }
  }, []);

  const handleAudioTimeUpdate = useCallback(() => {
    const el = audioRef.current;
    if (!el) return;
    const t = el.currentTime;
    setCurrentTimeSec(t);
    if (analysis && analysis.harmony.length > 0) {
      const matched = analysis.harmony.find((c) => t >= c.start_sec && t < c.end_sec);
      if (matched) {
        setActiveMeasure(matched.measure);
      }
    }
  }, [analysis]);

  useEffect(() => {
    (async () => {
      try {
        const [h, profs, projs] = await Promise.all([
          api.health(),
          api.profiles(),
          api.projects(),
        ]);
        setHealth(h);
        setProfiles(profs);
        setProjects(projs);
        setAiModeInput(h.ai_mode);
        if (projs.length > 0) {
          setActiveProjectId(projs[0].id);
        }
      } catch (err) {
        setErrorBanner(
          `Unable to reach local backend API (${err instanceof Error ? err.message : "offline"}). Start it with \`uv run music-vibe start --backend-only\`.`
        );
      }
    })();
  }, []);

  const handleClearSelection = useCallback(() => {
    if (audioRef.current) {
      audioRef.current.pause();
    }
    setIsPlaying(false);
    setCurrentTimeSec(0);
    setActiveProjectId(null);
    setActiveProject(null);
    setAnalysis(null);
    setEssay(null);
    setDraft(null);
    setLiveMessage("");
  }, []);

  useEffect(() => {
    if (!activeProjectId) {
      return;
    }

    let unsubscribe: (() => void) | null = null;
    (async () => {
      try {
        await loadProjectArtifacts(activeProjectId);
        unsubscribe = api.subscribeEvents(activeProjectId, (evt) => {
          if (evt.message) setLiveMessage(evt.message);
          setActiveProject((prev) =>
            prev
              ? {
                  ...prev,
                  status: evt.status ?? prev.status,
                  current_stage: evt.stage ?? prev.current_stage,
                  progress: evt.progress ?? prev.progress,
                  completed_stages: evt.completed_stages ?? prev.completed_stages,
                }
              : prev
          );
          if (evt.status === "draft_ready" || evt.status === "completed") {
            void loadProjectArtifacts(activeProjectId);
            void refreshProjects();
            setSheetRefreshNonce((n) => n + 1);
          }
        });
      } catch (err) {
        setErrorBanner(err instanceof Error ? err.message : "Failed to load project");
      }
    })();

    return () => {
      if (unsubscribe) unsubscribe();
    };
  }, [activeProjectId, loadProjectArtifacts, refreshProjects]);

  const handleUploadSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFile) {
      setErrorBanner("Please select a file first.");
      return;
    }
    setErrorBanner(null);
    setBusyAction("upload");
    try {
      const created =
        uploadMode === "audio"
          ? await api.uploadProject({
              file: selectedFile,
              title: titleInput || selectedFile.name.replace(/\.[^.]+$/, ""),
              genreProfile: genreInput,
              aiMode: aiModeInput,
            })
          : await api.importBundle(selectedFile);

      setTitleInput("");
      setSelectedFile(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
      await refreshProjects();
      setActiveProjectId(created.id);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setBusyAction(null);
    }
  };

  const handleSaveOverrides = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeProjectId) return;
    setBusyAction("overrides");
    setErrorBanner(null);
    try {
      const chordOverrides =
        overrideChordId && overrideChordSymbol.trim()
          ? [{ chord_id: overrideChordId, symbol: overrideChordSymbol.trim() }]
          : [];
      const updated = await api.patchOverrides(activeProjectId, {
        global_key: { tonic: overrideTonic, mode: overrideMode },
        bpm_global: Number(overrideBpm) || 120,
        chords: chordOverrides,
      });
      setOverrideChordSymbol("");
      setAnalysis(updated);
      await loadProjectArtifacts(activeProjectId);
      setSheetRefreshNonce((n) => n + 1);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Failed to apply overrides");
    } finally {
      setBusyAction(null);
    }
  };

  const handleRegenerateEssay = async () => {
    if (!activeProjectId) return;
    setBusyAction("essay");
    setErrorBanner(null);
    try {
      const res = await api.regenerateEssay(activeProjectId, essayDepth, essayFocus);
      setEssay(res.markdown);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Failed to regenerate essay");
    } finally {
      setBusyAction(null);
    }
  };

  const handleSaveDraft = async () => {
    if (!activeProjectId || !draft) return;
    setBusyAction("save_draft");
    setErrorBanner(null);
    try {
      const saved = await api.saveVideoDraft(activeProjectId, draft);
      setDraft(saved);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Failed to save draft");
    } finally {
      setBusyAction(null);
    }
  };

  const handleAskQA = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeProjectId || !qaQuestion.trim()) return;
    setBusyAction("qa");
    setErrorBanner(null);
    try {
      const qa = await api.askDraftQA(activeProjectId, {
        anchor_measure: Math.max(1, Number(qaMeasure) || 1),
        question: qaQuestion.trim(),
        alternative_chord: qaAltChord.trim() || undefined,
      });
      setDraft((prev) =>
        prev ? { ...prev, qa_comparisons: [...prev.qa_comparisons, qa] } : prev
      );
      setQaQuestion("");
      setQaAltChord("");
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Failed to generate Q&A comparison");
    } finally {
      setBusyAction(null);
    }
  };

  const activeChord =
    analysis?.harmony.find((c) => c.measure === activeMeasure) ?? analysis?.harmony[0] ?? null;

  const activeProgression =
    (activeChord?.progression_id
      ? analysis?.progressions.find((p) => p.id === activeChord.progression_id)
      : null) ??
    analysis?.progressions[0] ??
    null;

  const progressionChords =
    activeProgression && analysis
      ? activeProgression.chord_ids
          .map((cid) => analysis.harmony.find((c) => c.id === cid))
          .filter(Boolean)
      : analysis?.harmony.slice(0, 4) ?? [];

  return (
    <div className="min-h-screen flex flex-col">
      {/* Top Studio Header */}
      <header className="border-b border-[var(--border)] bg-[var(--surface)]">
        <div className="max-w-7xl mx-auto px-5 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-lg bg-[var(--ink)] text-[#faf7f2] flex items-center justify-center">
              <Music2 className="w-5 h-5" />
            </div>
            <div>
              <span className="font-serif text-xl font-semibold tracking-tight block leading-none">
                Music Vibe
              </span>
              <span className="text-xs text-[var(--ink-muted)]">
                Automatic Music Theory &amp; Vocal Studio
              </span>
            </div>
          </div>

          <div className="flex items-center gap-3 text-xs">
            {health ? (
              <div className="hidden sm:flex items-center gap-2 px-3 py-1.5 rounded-full bg-[var(--surface-warm)] border border-[var(--border)] text-[var(--ink-muted)]">
                <span className="w-2 h-2 rounded-full bg-[var(--sage)]" />
                <span>Laptop Mode</span>
                <span className="text-[var(--border-strong)]">·</span>
                <span className="font-mono text-[var(--ink)]">{health.ai_mode}</span>
                <span className="text-[var(--border-strong)]">·</span>
                <span>{health.registered_profiles.length} profiles</span>
              </div>
            ) : (
              <span className="text-[var(--ink-muted)]">Connecting to local API…</span>
            )}
            <button
              id="btn-new-analysis"
              type="button"
              onClick={handleClearSelection}
              className="studio-btn-secondary px-3 py-1.5 text-xs flex items-center gap-1.5 cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5" />
              New / Import
            </button>
          </div>
        </div>
      </header>

      {errorBanner && (
        <div className="max-w-7xl w-full mx-auto px-5 pt-4">
          <div className="rounded-lg border border-[#e3b5a4] bg-[var(--accent-soft)] text-[#7c2d12] px-4 py-3 text-sm flex items-center justify-between gap-4">
            <span>{errorBanner}</span>
            <button
              type="button"
              onClick={() => setErrorBanner(null)}
              className="text-xs font-semibold underline cursor-pointer"
            >
              Dismiss
            </button>
          </div>
        </div>
      )}

      {/* Main Two-Column Studio */}
      <main className="max-w-7xl w-full mx-auto px-5 py-6 flex-1 grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Left Sidebar: Saved Projects & Portable Bundles */}
        <aside className="lg:col-span-3 space-y-4">
          <div className="studio-card p-4">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-base font-semibold">Studio Sessions</h2>
              <span className="text-xs font-mono text-[var(--ink-muted)]">{projects.length}</span>
            </div>

            {projects.length === 0 ? (
              <p className="text-xs text-[var(--ink-muted)] leading-relaxed">
                Upload an audio track or import a saved <code className="text-[var(--ink)]">.mvibe.zip</code> bundle to begin.
              </p>
            ) : (
              <ul className="space-y-2">
                {projects.map((p) => {
                  const selected = p.id === activeProjectId;
                  return (
                    <li key={p.id}>
                      <div
                        className={`rounded-xl border p-3 transition-colors ${
                          selected
                            ? "bg-[var(--surface-warm)] border-[var(--ink)]"
                            : "bg-[var(--surface)] border-[var(--border)] hover:border-[var(--border-strong)]"
                        }`}
                      >
                        <button
                          type="button"
                          onClick={() => setActiveProjectId(p.id)}
                          className="w-full text-left cursor-pointer"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-medium text-sm truncate">{p.title}</span>
                            <span
                              className={`text-[10px] font-mono px-1.5 py-0.5 rounded ${
                                p.status === "draft_ready"
                                  ? "bg-[var(--sage-soft)] text-[var(--sage)]"
                                  : "bg-[var(--brass-soft)] text-[var(--brass)]"
                              }`}
                            >
                              {p.status}
                            </span>
                          </div>
                          <div className="mt-1 flex items-center gap-2 text-xs text-[var(--ink-muted)]">
                            <span>{p.genre_profile.replace("_", " ")}</span>
                            <span>·</span>
                            <span className="font-mono">{p.completed_stages.length}/4 stages</span>
                          </div>
                        </button>
                        <div className="mt-2 pt-2 border-t border-[var(--border)] flex justify-end">
                          <a
                            href={api.bundleUrl(p.id, true)}
                            className="text-[11px] text-[var(--ink-muted)] hover:text-[var(--accent)] flex items-center gap-1"
                            title="Download portable .mvibe.zip stage cache"
                          >
                            <Download className="w-3 h-3" />
                            Export .mvibe.zip
                          </a>
                        </div>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          <div className="studio-surface p-4 text-xs text-[var(--ink-muted)] space-y-1.5">
            <div className="font-semibold text-[var(--ink)] flex items-center gap-1.5">
              <Archive className="w-3.5 h-3.5 text-[var(--accent)]" />
              Portable Stage Caches
            </div>
            <p>
              Download any session as a <code className="text-[var(--ink)]">.mvibe.zip</code> bundle and re-upload it later to continue editing without re-running audio MIR.
            </p>
          </div>
        </aside>

        {/* Right Primary Workspace */}
        <section className="lg:col-span-9 space-y-6">
          {!activeProject ? (
            /* Upload / Import Workspace */
            <div className="studio-card p-6 sm:p-8">
              <div className="max-w-2xl">
                <h1 className="text-3xl font-semibold text-[var(--ink)]">
                  Analyze a piece of music
                </h1>
                <p className="mt-2 text-sm text-[var(--ink-muted)]">
                  Generate Western, Jianpu (简谱), and Guitar TAB notation, a grounded music theory &amp; vocal performance essay, and a 4K play-through analysis video draft—all running lightly on your laptop.
                </p>
              </div>

              <div className="mt-6 flex gap-2 border-b border-[var(--border)] pb-3">
                <button
                  id="tab-upload-audio"
                  type="button"
                  onClick={() => setUploadMode("audio")}
                  className={`px-3.5 py-1.5 text-sm rounded-lg flex items-center gap-2 cursor-pointer ${
                    uploadMode === "audio"
                      ? "bg-[var(--ink)] text-white"
                      : "text-[var(--ink-muted)] hover:bg-[var(--surface-warm)]"
                  }`}
                >
                  <FileAudio className="w-4 h-4" />
                  Upload Audio Track
                </button>
                <button
                  id="tab-import-bundle"
                  type="button"
                  onClick={() => setUploadMode("bundle")}
                  className={`px-3.5 py-1.5 text-sm rounded-lg flex items-center gap-2 cursor-pointer ${
                    uploadMode === "bundle"
                      ? "bg-[var(--ink)] text-white"
                      : "text-[var(--ink-muted)] hover:bg-[var(--surface-warm)]"
                  }`}
                >
                  <FolderOpen className="w-4 h-4" />
                  Import .mvibe.zip Cache
                </button>
              </div>

              <form onSubmit={handleUploadSubmit} className="mt-6 space-y-5">
                <div className="studio-surface p-5 border-dashed border-2 border-[var(--border-strong)]">
                  <label
                    htmlFor="input-project-file"
                    className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 cursor-pointer"
                  >
                    <div className="flex items-center gap-3">
                      <Upload className="w-5 h-5 text-[var(--accent)]" />
                      <div>
                        <div className="text-sm font-semibold">
                          {selectedFile
                            ? selectedFile.name
                            : uploadMode === "audio"
                              ? "Choose audio file (.wav, .mp3, .flac, .m4a)"
                              : "Choose saved stage cache (.mvibe.zip)"}
                        </div>
                        <div className="text-xs text-[var(--ink-muted)]">
                          {uploadMode === "audio"
                            ? "Sequential local MIR keeps laptop memory usage bounded."
                            : "Instantly restores verified analysis, essay, overrides, and 4K video draft."}
                        </div>
                      </div>
                    </div>
                    <span className="studio-btn-secondary px-3 py-1.5 text-xs shrink-0 text-center">
                      Browse file
                    </span>
                    <input
                      ref={fileInputRef}
                      id="input-project-file"
                      type="file"
                      accept={uploadMode === "audio" ? "audio/*,.wav,.mp3,.flac,.m4a" : ".zip,.mvibe.zip"}
                      className="sr-only"
                      onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
                    />
                  </label>
                </div>

                {uploadMode === "audio" && (
                  <>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                      <div>
                        <label htmlFor="input-title" className="block text-xs font-semibold mb-1.5">
                          Track Title (optional)
                        </label>
                        <input
                          id="input-title"
                          type="text"
                          value={titleInput}
                          onChange={(e) => setTitleInput(e.target.value)}
                          placeholder="e.g., Midnight Pop Hook or Autumn Leaves"
                          className="studio-input w-full px-3 py-2 text-sm"
                        />
                      </div>

                      <div>
                        <label htmlFor="select-ai-mode" className="block text-xs font-semibold mb-1.5">
                          AI Execution Mode
                        </label>
                        <select
                          id="select-ai-mode"
                          value={aiModeInput}
                          onChange={(e) => setAiModeInput(e.target.value)}
                          className="studio-input w-full px-3 py-2 text-sm"
                        >
                          <option value="antigravity">Antigravity Plugin (Local MCP — No API Key)</option>
                          <option value="gemini">Gemini Cloud API (Text + Multimodal Vocals)</option>
                          <option value="claude">Claude Cloud API</option>
                        </select>
                      </div>
                    </div>

                    <div>
                      <span className="block text-xs font-semibold mb-2">
                        Genre Profile (Extensible Registry)
                      </span>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                        {profiles.map((prof) => {
                          const active = genreInput === prof.id;
                          return (
                            <button
                              key={prof.id}
                              type="button"
                              onClick={() => setGenreInput(prof.id)}
                              className={`text-left p-4 rounded-xl border transition-colors cursor-pointer ${
                                active
                                  ? "border-[var(--accent)] bg-[var(--accent-soft)]"
                                  : "border-[var(--border)] bg-[var(--surface)] hover:border-[var(--border-strong)]"
                              }`}
                            >
                              <div className="flex items-center justify-between">
                                <span className="font-semibold text-sm">{prof.display_name}</span>
                                <span className="text-[11px] font-mono text-[var(--ink-muted)]">
                                  grid {prof.quantize_grid} · vocal:{prof.vocal_analysis_mode}
                                </span>
                              </div>
                              <p className="mt-1.5 text-xs text-[var(--ink-muted)] leading-relaxed">
                                {prof.description}
                              </p>
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  </>
                )}

                <div className="flex items-center justify-end">
                  <button
                    id="btn-submit-project"
                    type="submit"
                    disabled={!selectedFile || busyAction === "upload"}
                    className="studio-btn-primary px-5 py-2.5 text-sm flex items-center gap-2 cursor-pointer"
                  >
                    <Sparkles className="w-4 h-4" />
                    {busyAction === "upload"
                      ? "Processing…"
                      : uploadMode === "audio"
                        ? "Start Analysis Pipeline"
                        : "Import & Restore Session"}
                  </button>
                </div>
              </form>
            </div>
          ) : (
            /* Active Project Analysis Studio */
            <>
              {/* Project Summary Header & Pipeline Stepper */}
              <div className="studio-card p-5 space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div>
                    <h1 className="text-2xl font-semibold">{activeProject.title}</h1>
                    <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-[var(--ink-muted)]">
                      <span className="font-mono text-[var(--ink)]">
                        {analysis
                          ? `${analysis.metadata.global_key.tonic} ${analysis.metadata.global_key.mode}`
                          : activeProject.genre_profile}
                      </span>
                      {analysis && (
                        <>
                          <span>·</span>
                          <span className="font-mono">
                            {Math.round(analysis.metadata.bpm_global)} BPM ({analysis.metadata.feel.type})
                          </span>
                          <span>·</span>
                          <span className="font-mono">{analysis.metadata.time_signature}</span>
                          {analysis.vocal_analysis.present && (
                            <>
                              <span>·</span>
                              <span className="inline-flex items-center gap-1 text-[var(--sage)] font-medium">
                                <Mic className="w-3 h-3" /> Vocal Analysis Active
                              </span>
                            </>
                          )}
                        </>
                      )}
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
                    <a
                      href={api.bundleUrl(activeProject.id, true)}
                      className="studio-btn-secondary px-3 py-1.5 text-xs flex items-center gap-1.5"
                    >
                      <Download className="w-3.5 h-3.5" />
                      Download .mvibe.zip
                    </a>
                  </div>
                </div>

                {/* Stage Progress Stepper */}
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-1">
                  {PIPELINE_STAGES.map((st) => {
                    const done = activeProject.completed_stages.includes(st.id);
                    const running = activeProject.current_stage === st.id && !done;
                    return (
                      <div
                        key={st.id}
                        className={`rounded-lg px-3 py-2 border text-xs flex items-center gap-2 ${
                          done
                            ? "bg-[var(--sage-soft)] border-[#c6e3d4] text-[var(--sage)]"
                            : running
                              ? "bg-[var(--brass-soft)] border-[#e5d3a3] text-[var(--brass)]"
                              : "bg-[var(--surface-warm)] border-[var(--border)] text-[var(--ink-muted)]"
                        }`}
                      >
                        <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
                        <span className="font-medium truncate">{st.label}</span>
                      </div>
                    );
                  })}
                </div>
                {liveMessage && activeProject.status !== "draft_ready" && (
                  <p className="text-xs font-mono text-[var(--ink-muted)]">{liveMessage}</p>
                )}

                {/* Persistent Synced Audio Bar */}
                {activeProject.audio_filename && (
                  <div className="pt-3 border-t border-[var(--border)] flex flex-wrap items-center gap-3">
                    <audio
                      ref={audioRef}
                      src={api.audioUrl(activeProject.id)}
                      onPlay={() => setIsPlaying(true)}
                      onPause={() => setIsPlaying(false)}
                      onEnded={() => setIsPlaying(false)}
                      onTimeUpdate={handleAudioTimeUpdate}
                      onLoadedMetadata={(e) =>
                        setAudioDuration(e.currentTarget.duration || analysis?.metadata.duration_sec || 0)
                      }
                      preload="metadata"
                    />
                    <button
                      id="btn-audio-toggle"
                      type="button"
                      onClick={togglePlayback}
                      className="studio-btn-primary w-9 h-9 flex items-center justify-center shrink-0 cursor-pointer"
                      aria-label={isPlaying ? "Pause audio" : "Play audio"}
                    >
                      {isPlaying ? <Pause className="w-4 h-4" /> : <Play className="w-4 h-4 ml-0.5" />}
                    </button>

                    <div className="flex-1 min-w-[180px] flex items-center gap-2.5">
                      <span className="text-[11px] font-mono text-[var(--ink-muted)] w-9 text-right">
                        {formatClock(currentTimeSec)}
                      </span>
                      <input
                        id="audio-scrubber"
                        type="range"
                        min={0}
                        max={Math.max(audioDuration || analysis?.metadata.duration_sec || 1, 0.1)}
                        step={0.05}
                        value={currentTimeSec}
                        onChange={(e) => {
                          const t = Number(e.target.value);
                          setCurrentTimeSec(t);
                          if (audioRef.current) audioRef.current.currentTime = t;
                          const m = analysis?.harmony.find((c) => t >= c.start_sec && t < c.end_sec);
                          if (m) setActiveMeasure(m.measure);
                        }}
                        className="flex-1 accent-[var(--accent)] cursor-pointer"
                      />
                      <span className="text-[11px] font-mono text-[var(--ink-muted)] w-9">
                        {formatClock(audioDuration || analysis?.metadata.duration_sec || 0)}
                      </span>
                    </div>

                    {activeChord && (
                      <div className="flex items-center gap-2 px-3 py-1 rounded-lg bg-[var(--surface-warm)] border border-[var(--border)] text-xs font-mono">
                        <Volume2 className="w-3.5 h-3.5 text-[var(--accent)]" />
                        <span>m.{activeChord.measure}</span>
                        <span className="font-semibold text-[var(--ink)]">{activeChord.symbol}</span>
                        <span className="text-[var(--accent)]">{activeChord.roman_numeral}</span>
                      </div>
                    )}
                  </div>
                )}
              </div>

              {/* Studio Navigation Tabs */}
              <div className="flex flex-wrap gap-2 border-b border-[var(--border)] pb-3">
                <button
                  id="studio-tab-sheet"
                  type="button"
                  onClick={() => setActiveTab("sheet")}
                  className={`px-4 py-2 rounded-lg text-sm font-medium flex items-center gap-2 cursor-pointer ${
                    activeTab === "sheet"
                      ? "bg-[var(--ink)] text-white"
                      : "bg-[var(--surface)] border border-[var(--border)] text-[var(--ink)] hover:bg-[var(--surface-warm)]"
                  }`}
                >
                  <Music2 className="w-4 h-4" />
                  Sheet Music &amp; Harmony
                </button>
                <button
                  id="studio-tab-essay"
                  type="button"
                  onClick={() => setActiveTab("essay")}
                  className={`px-4 py-2 rounded-lg text-sm font-medium flex items-center gap-2 cursor-pointer ${
                    activeTab === "essay"
                      ? "bg-[var(--ink)] text-white"
                      : "bg-[var(--surface)] border border-[var(--border)] text-[var(--ink)] hover:bg-[var(--surface-warm)]"
                  }`}
                >
                  <BookOpen className="w-4 h-4" />
                  Theory &amp; Vocal Essay
                </button>
                <button
                  id="studio-tab-video"
                  type="button"
                  onClick={() => setActiveTab("video")}
                  className={`px-4 py-2 rounded-lg text-sm font-medium flex items-center gap-2 cursor-pointer ${
                    activeTab === "video"
                      ? "bg-[var(--ink)] text-white"
                      : "bg-[var(--surface)] border border-[var(--border)] text-[var(--ink)] hover:bg-[var(--surface-warm)]"
                  }`}
                >
                  <Film className="w-4 h-4" />
                  4K Video Draft &amp; Timeline
                </button>
              </div>

              {/* TAB 1: SHEET MUSIC, PROGRESSION STRIP & OVERRIDES */}
              {activeTab === "sheet" && analysis && (
                <div className="space-y-5">
                  {/* Recognized Chord Progression Strip */}
                  <div className="studio-card p-5 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <span className="text-[11px] uppercase tracking-wider font-semibold text-[var(--ink-muted)]">
                          Recognized Chord Progression
                        </span>
                        <h3 className="text-lg font-semibold">
                          {activeProgression ? activeProgression.label : "Harmonic Sequence"}
                        </h3>
                      </div>
                      {activeChord?.recommended_scale && (
                        <span className="text-xs font-mono px-2.5 py-1 rounded-md bg-[var(--surface-warm)] border border-[var(--border)] text-[var(--ink-muted)]">
                          Scale: <strong className="text-[var(--ink)]">{activeChord.recommended_scale}</strong>
                        </span>
                      )}
                    </div>

                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                      {progressionChords.map((ch, idx) => {
                        if (!ch) return null;
                        const isActive = activeChord?.id === ch.id;
                        return (
                          <button
                            key={ch.id}
                            type="button"
                            onClick={() => handleSeekToMeasure(ch.measure, ch.start_sec)}
                            className={`text-left p-3 rounded-xl border transition-colors cursor-pointer ${
                              isActive
                                ? "bg-[var(--ink)] text-[#faf7f2] border-[var(--ink)]"
                                : "bg-[var(--surface-warm)] border-[var(--border)] hover:border-[var(--border-strong)]"
                            }`}
                          >
                            <div className="flex items-baseline justify-between">
                              <span className="font-mono text-lg font-semibold">{ch.symbol}</span>
                              <span
                                className={`text-xs font-mono ${
                                  isActive ? "text-[#e4ddd1]" : "text-[var(--ink-muted)]"
                                }`}
                              >
                                {ch.roman_numeral}
                              </span>
                            </div>
                            <div
                              className={`mt-1 text-[11px] truncate ${
                                isActive ? "text-[#d3c9b8]" : "text-[var(--ink-muted)]"
                              }`}
                            >
                              m.{ch.measure} · {ch.recommended_scale || ch.function}
                            </div>
                            {idx < progressionChords.length - 1 && (
                              <span className="sr-only">followed by</span>
                            )}
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  {/* Interactive Multi-Format Vector Sheet Music (Western Verovio / Jianpu / Guitar TAB / Dual) */}
                  <SheetMusicViewer
                    projectId={activeProject.id}
                    analysis={analysis}
                    notationFormat={notationView}
                    onNotationFormatChange={setNotationView}
                    activeMeasure={activeMeasure}
                    currentTimeSec={currentTimeSec}
                    onSeekToMeasure={handleSeekToMeasure}
                    refreshNonce={sheetRefreshNonce}
                  />

                  {/* Detected Theory & Vocal Highlights */}
                  {analysis.theory_findings.length > 0 && (
                    <div className="studio-card p-5 space-y-3">
                      <h3 className="text-base font-semibold">
                        Detected Theory &amp; Vocal Highlights
                      </h3>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                        {analysis.theory_findings.map((finding) => (
                          <div
                            key={finding.id}
                            className="studio-surface p-3.5 space-y-1 text-xs"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-semibold text-[var(--ink)] capitalize">
                                {finding.type.replaceAll("_", " ")}
                              </span>
                              <span className="font-mono text-[11px] text-[var(--accent)]">
                                m.{finding.measure_range[0]}
                                {finding.measure_range[1] !== finding.measure_range[0]
                                  ? `–${finding.measure_range[1]}`
                                  : ""}
                              </span>
                            </div>
                            <p className="text-[var(--ink-muted)] leading-relaxed">
                              {finding.summary}
                            </p>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Non-Destructive Quick Fix Overrides */}
                  <form onSubmit={handleSaveOverrides} className="studio-card p-5 space-y-3">
                    <div className="flex items-center gap-2">
                      <Sliders className="w-4 h-4 text-[var(--accent)]" />
                      <h3 className="text-base font-semibold">
                        Quick-Fix Overrides (Skips Audio MIR)
                      </h3>
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-6 gap-3 items-end">
                      <div>
                        <label htmlFor="override-tonic" className="block text-xs font-medium mb-1">
                          Key Tonic
                        </label>
                        <input
                          id="override-tonic"
                          value={overrideTonic}
                          onChange={(e) => setOverrideTonic(e.target.value)}
                          className="studio-input w-full px-3 py-1.5 text-sm font-mono"
                        />
                      </div>
                      <div>
                        <label htmlFor="override-mode" className="block text-xs font-medium mb-1">
                          Mode
                        </label>
                        <select
                          id="override-mode"
                          value={overrideMode}
                          onChange={(e) => setOverrideMode(e.target.value)}
                          className="studio-input w-full px-3 py-1.5 text-sm"
                        >
                          <option value="major">major</option>
                          <option value="minor">minor</option>
                          <option value="dorian">dorian</option>
                          <option value="mixolydian">mixolydian</option>
                        </select>
                      </div>
                      <div>
                        <label htmlFor="override-bpm" className="block text-xs font-medium mb-1">
                          Global BPM
                        </label>
                        <input
                          id="override-bpm"
                          type="number"
                          value={overrideBpm}
                          onChange={(e) => setOverrideBpm(e.target.value)}
                          className="studio-input w-full px-3 py-1.5 text-sm font-mono"
                        />
                      </div>
                      <div>
                        <label htmlFor="override-chord-bar" className="block text-xs font-medium mb-1">
                          Fix Bar (opt.)
                        </label>
                        <select
                          id="override-chord-bar"
                          value={overrideChordId}
                          onChange={(e) => setOverrideChordId(e.target.value)}
                          className="studio-input w-full px-2.5 py-1.5 text-xs font-mono"
                        >
                          <option value="">None</option>
                          {analysis.harmony.map((ch) => (
                            <option key={ch.id} value={ch.id}>
                              m.{ch.measure} ({ch.symbol})
                            </option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <label htmlFor="override-chord-sym" className="block text-xs font-medium mb-1">
                          New Chord
                        </label>
                        <input
                          id="override-chord-sym"
                          value={overrideChordSymbol}
                          onChange={(e) => setOverrideChordSymbol(e.target.value)}
                          placeholder="e.g. B7#11"
                          className="studio-input w-full px-3 py-1.5 text-sm font-mono"
                        />
                      </div>
                      <button
                        id="btn-apply-overrides"
                        type="submit"
                        disabled={busyAction === "overrides"}
                        className="studio-btn-primary px-4 py-2 text-xs flex items-center justify-center gap-1.5 cursor-pointer"
                      >
                        <RefreshCw className="w-3.5 h-3.5" />
                        {busyAction === "overrides" ? "Re-deriving…" : "Apply & Re-derive"}
                      </button>
                    </div>
                  </form>
                </div>
              )}

              {/* TAB 2: GROUNDED THEORY & VOCAL ESSAY */}
              {activeTab === "essay" && (
                <div className="space-y-5">
                  {analysis?.vocal_analysis.present && analysis.vocal_analysis.overall_summary && (
                    <div className="studio-card p-5 grid grid-cols-1 sm:grid-cols-3 gap-4">
                      <div>
                        <span className="text-xs text-[var(--ink-muted)]">Vocal Range</span>
                        <div className="font-mono text-lg font-semibold">
                          {analysis.vocal_analysis.range?.low} – {analysis.vocal_analysis.range?.high}
                        </div>
                        <span className="text-xs text-[var(--ink-muted)]">
                          Tessitura {analysis.vocal_analysis.range?.tessitura}
                        </span>
                      </div>
                      <div>
                        <span className="text-xs text-[var(--ink-muted)]">Pitch Accuracy</span>
                        <div className="font-mono text-lg font-semibold text-[var(--sage)]">
                          {Math.round(
                            analysis.vocal_analysis.overall_summary.pitch_accuracy_score * 100
                          )}
                          %
                        </div>
                        <span className="text-xs text-[var(--ink-muted)]">
                          Vibrato {analysis.vocal_analysis.overall_summary.vibrato_avg_rate_hz.toFixed(1)} Hz
                        </span>
                      </div>
                      <div>
                        <span className="text-xs text-[var(--ink-muted)]">Dynamic Range</span>
                        <div className="font-mono text-lg font-semibold">
                          {analysis.vocal_analysis.overall_summary.dynamic_range_db.toFixed(1)} dB
                        </div>
                        <span className="text-xs text-[var(--ink-muted)]">
                          Backend: {analysis.vocal_analysis.overall_summary.critic_backend}
                        </span>
                      </div>
                    </div>
                  )}

                  <div className="studio-card p-6 space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-[var(--border)]">
                      <div className="flex flex-wrap items-center gap-2">
                        <select
                          id="select-essay-depth"
                          value={essayDepth}
                          onChange={(e) => setEssayDepth(e.target.value)}
                          className="studio-input px-3 py-1.5 text-xs"
                        >
                          <option value="accessible">Accessible</option>
                          <option value="intermediate">Intermediate</option>
                          <option value="advanced">Deep Theory / Conservatory</option>
                        </select>
                        <input
                          id="input-essay-focus"
                          value={essayFocus}
                          onChange={(e) => setEssayFocus(e.target.value)}
                          placeholder="Optional focus (e.g., vocal phrasing & modal borrowing)"
                          className="studio-input px-3 py-1.5 text-xs w-64"
                        />
                      </div>
                      <button
                        id="btn-regenerate-essay"
                        type="button"
                        onClick={handleRegenerateEssay}
                        disabled={busyAction === "essay"}
                        className="studio-btn-secondary px-3 py-1.5 text-xs flex items-center gap-1.5 cursor-pointer"
                      >
                        <RefreshCw className="w-3.5 h-3.5" />
                        {busyAction === "essay" ? "Generating…" : "Regenerate Essay"}
                      </button>
                    </div>

                    <article className="whitespace-pre-wrap text-sm leading-relaxed text-[var(--ink)] font-sans">
                      {essay || "Essay will appear once analysis completes."}
                    </article>
                  </div>
                </div>
              )}

              {/* TAB 3: HUMAN-READABLE 4K VIDEO DRAFT, TIMELINE & Q&A STUDIO */}
              {activeTab === "video" && draft && (
                <div className="space-y-5">
                  {/* Video Settings Bar */}
                  <div className="studio-card p-5 flex flex-wrap items-center justify-between gap-4">
                    <div className="flex flex-wrap items-center gap-4">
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
                            setDraft({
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
                          htmlFor="select-video-theme"
                          className="block text-[11px] uppercase tracking-wider font-semibold text-[var(--ink-muted)] mb-1"
                        >
                          Visual Theme
                        </label>
                        <select
                          id="select-video-theme"
                          value={draft.video_config.theme}
                          onChange={(e) =>
                            setDraft({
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
                          <option value="midnight_studio">Midnight Studio</option>
                          <option value="concert_ivory">Concert Ivory</option>
                        </select>
                      </div>
                    </div>

                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => setShowRawJson((v) => !v)}
                        className="studio-btn-secondary px-3 py-1.5 text-xs cursor-pointer"
                      >
                        {showRawJson ? "Hide JSON" : "Developer JSON"}
                      </button>
                      <button
                        id="btn-save-draft"
                        type="button"
                        onClick={handleSaveDraft}
                        disabled={busyAction === "save_draft"}
                        className="studio-btn-primary px-4 py-2 text-xs flex items-center gap-1.5 cursor-pointer"
                      >
                        <Save className="w-3.5 h-3.5" />
                        {busyAction === "save_draft" ? "Saving…" : "Save Visual Draft"}
                      </button>
                    </div>
                  </div>

                  {/* Human-Readable Scene Cards & Focus Visualizers */}
                  <div className="studio-card p-5 space-y-4">
                    <div>
                      <h3 className="text-lg font-semibold">
                        Visual Storyboard &amp; Dynamic Focus Timeline
                      </h3>
                      <p className="text-xs text-[var(--ink-muted)]">
                        Choose what each section highlights in the 4K play-through video—melody ribbon, chord keyboard/fretboard, groove wheel, vocal pitch/vibrato, or featured instrument.
                      </p>
                    </div>

                    <div className="space-y-3">
                      {draft.scenes.map((scene, idx) => (
                        <div
                          key={scene.id}
                          className="studio-surface p-4 grid grid-cols-1 md:grid-cols-12 gap-3 items-center"
                        >
                          <div className="md:col-span-4">
                            <div className="font-semibold text-sm">{scene.title}</div>
                            <div className="text-xs font-mono text-[var(--ink-muted)]">
                              m.{scene.start_measure}–{scene.end_measure} ·{" "}
                              {scene.start_sec.toFixed(1)}s–{scene.end_sec.toFixed(1)}s
                            </div>
                            {scene.progression_label && (
                              <div className="mt-1 text-xs text-[var(--accent)]">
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
                                setDraft({ ...draft, scenes: updated });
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
                                setDraft({ ...draft, scenes: updated });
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
                  </div>

                  {/* Interactive Draft Q&A ("What-If" A/B Comparison Inserts) */}
                  <div className="studio-card p-5 space-y-4">
                    <div>
                      <h3 className="text-lg font-semibold">
                        Draft Q&amp;A — &ldquo;What-If&rdquo; Audio-Visual Comparisons
                      </h3>
                      <p className="text-xs text-[var(--ink-muted)]">
                        Ask why a specific chord or progression choice works—the video pauses at that measure, compares Original (A) vs. Alternative (B) side-by-side with synthesized audio, then resumes.
                      </p>
                    </div>

                    <form onSubmit={handleAskQA} className="grid grid-cols-1 sm:grid-cols-12 gap-3 items-end">
                      <div className="sm:col-span-2">
                        <label htmlFor="qa-measure" className="block text-xs font-medium mb-1">
                          Measure
                        </label>
                        <input
                          id="qa-measure"
                          type="number"
                          min={1}
                          value={qaMeasure}
                          onChange={(e) => setQaMeasure(e.target.value)}
                          className="studio-input w-full px-3 py-1.5 text-sm font-mono"
                        />
                      </div>
                      <div className="sm:col-span-3">
                        <label htmlFor="qa-alt-chord" className="block text-xs font-medium mb-1">
                          Compare vs. Chord
                        </label>
                        <input
                          id="qa-alt-chord"
                          value={qaAltChord}
                          onChange={(e) => setQaAltChord(e.target.value)}
                          placeholder="e.g., F7 or C"
                          className="studio-input w-full px-3 py-1.5 text-sm font-mono"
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
                          className="studio-input w-full px-3 py-1.5 text-sm"
                        />
                      </div>
                      <div className="sm:col-span-2">
                        <button
                          id="btn-ask-qa"
                          type="submit"
                          disabled={!qaQuestion.trim() || busyAction === "qa"}
                          className="studio-btn-primary w-full px-3 py-2 text-xs cursor-pointer"
                        >
                          {busyAction === "qa" ? "Adding…" : "Add Insert"}
                        </button>
                      </div>
                    </form>

                    {draft.qa_comparisons.length > 0 && (
                      <div className="space-y-3 pt-2">
                        {draft.qa_comparisons.map((qa) => (
                          <div
                            key={qa.id}
                            className="rounded-xl border border-[var(--border)] bg-[var(--surface-warm)] p-4 space-y-2.5"
                          >
                            <div className="flex items-center justify-between gap-2 text-xs">
                              <span className="font-mono font-semibold text-[var(--accent)]">
                                Pause &amp; Compare @ m.{qa.anchor_measure} ({qa.trigger_sec.toFixed(1)}s)
                              </span>
                              <span className="font-mono text-[var(--ink-muted)]">
                                +{qa.duration_sec}s insert
                              </span>
                            </div>
                            <p className="text-sm font-semibold">{qa.question}</p>
                            <p className="text-xs text-[var(--ink-muted)] leading-relaxed">
                              {qa.explanation}
                            </p>
                            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs font-mono">
                              <div className="rounded-lg bg-[var(--surface)] border border-[var(--border)] px-3 py-2">
                                {qa.original.label}
                              </div>
                              <div className="rounded-lg bg-[var(--surface)] border border-[var(--border)] px-3 py-2">
                                {qa.alternative.label}
                              </div>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  {showRawJson && (
                    <pre className="studio-card p-4 text-xs font-mono overflow-x-auto max-h-80">
                      {JSON.stringify(draft, null, 2)}
                    </pre>
                  )}
                </div>
              )}
            </>
          )}
        </section>
      </main>
    </div>
  );
}
