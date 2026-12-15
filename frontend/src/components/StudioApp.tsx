"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  Archive,
  BookOpen,
  CheckCircle2,
  Download,
  FileAudio,
  FileMusic,
  Film,
  FolderOpen,
  Globe,
  Layers,
  Mic,
  Music2,
  Pause,
  Play,
  Plus,
  RefreshCw,
  Sliders,
  Sparkles,
  Upload,
  Volume2,
  X,
} from "lucide-react";

import EssayReader from "@/components/EssayReader";
import SheetMusicViewer from "@/components/SheetMusicViewer";
import { VideoStudio } from "@/components/VideoStudio";
import { api } from "@/lib/api";
import {
  type Language,
  translateFindingType,
  translateGenreDesc,
  translateGenreName,
  translateStage,
  translateStatus,
  useLanguage,
} from "@/lib/i18n";
import type {
  GenreProfileInfo,
  HealthInfo,
  HydratedEssay,
  MusicalIR,
  NotationFormat,
  ProjectRecord,
  StoryboardDraft,
  VideoRenderStatus,
} from "@/lib/types";

type StudioTab = "sheet" | "essay" | "video";

const PIPELINE_STAGE_IDS = ["mir", "theory", "essay", "storyboard"] as const;
const SYMBOLIC_EXT_RE = /\.(musicxml|xml|mxl|mid|midi)$/i;

function isSymbolicFilename(name: string): boolean {
  return SYMBOLIC_EXT_RE.test(name);
}

function formatFileSize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function formatClock(sec: number): string {
  const safe = Number.isFinite(sec) && sec > 0 ? sec : 0;
  const m = Math.floor(safe / 60);
  const s = Math.floor(safe % 60);
  return `${m}:${s.toString().padStart(2, "0")}`;
}

export default function StudioApp() {
  const { lang, toggleLang, t } = useLanguage();
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [profiles, setProfiles] = useState<GenreProfileInfo[]>([]);
  const [projects, setProjects] = useState<ProjectRecord[]>([]);
  const [activeProjectId, setActiveProjectId] = useState<string | null>(null);

  // Active workspace data
  const [activeProject, setActiveProject] = useState<ProjectRecord | null>(null);
  const [analysis, setAnalysis] = useState<MusicalIR | null>(null);
  const [essay, setEssay] = useState<HydratedEssay | null>(null);
  const [draft, setDraft] = useState<StoryboardDraft | null>(null);
  const [videoRenderStatus, setVideoRenderStatus] = useState<VideoRenderStatus | null>(null);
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

  // Upload form
  const [titleInput, setTitleInput] = useState("");
  const [genreInput, setGenreInput] = useState("modern_pop");
  const [aiModeInput, setAiModeInput] = useState("antigravity");
  const [outputLangOverride, setOutputLangOverride] = useState<Language | null>(null);
  const [selectedAudioFile, setSelectedAudioFile] = useState<File | null>(null);
  const [selectedScoreFile, setSelectedScoreFile] = useState<File | null>(null);
  const [selectedBundleFile, setSelectedBundleFile] = useState<File | null>(null);
  const [dragTarget, setDragTarget] = useState<"audio" | "score" | "bundle" | null>(null);
  const [projectWatchNonce, setProjectWatchNonce] = useState(0);
  const audioFileInputRef = useRef<HTMLInputElement | null>(null);
  const scoreFileInputRef = useRef<HTMLInputElement | null>(null);
  const bundleFileInputRef = useRef<HTMLInputElement | null>(null);
  const attachScoreInputRef = useRef<HTMLInputElement | null>(null);
  const effectiveUploadLang: Language = outputLangOverride ?? lang;

  // Overrides form
  const [overrideTonic, setOverrideTonic] = useState("G");
  const [overrideMode, setOverrideMode] = useState("major");
  const [overrideBpm, setOverrideBpm] = useState("118");
  const [overrideChordId, setOverrideChordId] = useState("");
  const [overrideChordSymbol, setOverrideChordSymbol] = useState("");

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
      const hydrated = await api.essay(projectId);
      setEssay(hydrated);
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
    setVideoRenderStatus(null);
    setLiveMessage("");
  }, []);

  useEffect(() => {
    if (!activeProjectId) {
      return;
    }

    let unsubscribe: (() => void) | null = null;
    let pollTimer: ReturnType<typeof setInterval> | null = null;
    (async () => {
      try {
        await loadProjectArtifacts(activeProjectId);
        pollTimer = setInterval(async () => {
          try {
            const latest = await api.project(activeProjectId);
            setActiveProject(latest);
            if (latest.status === "draft_ready" || latest.status === "completed") {
              await loadProjectArtifacts(activeProjectId);
              await refreshProjects();
              setSheetRefreshNonce((n) => n + 1);
              if (pollTimer) {
                clearInterval(pollTimer);
                pollTimer = null;
              }
            } else if (latest.status === "failed") {
              if (pollTimer) {
                clearInterval(pollTimer);
                pollTimer = null;
              }
            }
          } catch {
            // Keep SSE primary if transient poll error occurs
          }
        }, 2500);
        unsubscribe = api.subscribeEvents(activeProjectId, (evt) => {
          if (evt.event === "video_render") {
            setVideoRenderStatus((prev) => ({
              status: (evt.status as VideoRenderStatus["status"]) ?? prev?.status ?? "rendering",
              resolution:
                (evt.resolution as VideoRenderStatus["resolution"]) ??
                prev?.resolution ??
                "3840x2160",
              fps: prev?.fps ?? 30,
              encoder: evt.encoder ?? prev?.encoder ?? "libx264",
              engine: prev?.engine ?? "remotion_cli",
              progress: evt.progress ?? prev?.progress ?? 0,
              message: evt.message ?? prev?.message ?? "Rendering…",
              output_filename: evt.output_filename ?? prev?.output_filename ?? null,
              file_size_bytes: evt.file_size_bytes ?? prev?.file_size_bytes ?? null,
              error: evt.error ?? null,
            }));
            return;
          }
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
        setErrorBanner(err instanceof Error ? err.message : t.failedLoadProject);
      }
    })();

    return () => {
      if (unsubscribe) unsubscribe();
      if (pollTimer) clearInterval(pollTimer);
    };
  }, [activeProjectId, projectWatchNonce, loadProjectArtifacts, refreshProjects, t.failedLoadProject]);

  const assignMediaFiles = useCallback((files: FileList | File[]) => {
    setErrorBanner(null);
    for (const f of Array.from(files)) {
      if (isSymbolicFilename(f.name)) {
        setSelectedScoreFile(f);
      } else {
        setSelectedAudioFile(f);
      }
    }
  }, []);

  const handleAudioFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files || files.length === 0) return;
    assignMediaFiles(files);
  };

  const handleScoreFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!isSymbolicFilename(file.name)) {
      setErrorBanner(t.invalidScoreFile);
      e.target.value = "";
      return;
    }
    setErrorBanner(null);
    setSelectedScoreFile(file);
  };

  const handleClearAudioFile = (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setSelectedAudioFile(null);
    if (audioFileInputRef.current) audioFileInputRef.current.value = "";
  };

  const handleClearScoreFile = (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setSelectedScoreFile(null);
    if (scoreFileInputRef.current) scoreFileInputRef.current.value = "";
  };

  const handleClearBundleFile = (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setSelectedBundleFile(null);
    if (bundleFileInputRef.current) bundleFileInputRef.current.value = "";
  };

  const handleDropZoneDrop = (
    e: React.DragEvent<HTMLElement>,
    target: "audio" | "score" | "bundle"
  ) => {
    e.preventDefault();
    setDragTarget(null);
    const files = e.dataTransfer.files;
    if (!files || files.length === 0) return;
    if (target === "bundle") {
      setErrorBanner(null);
      setSelectedBundleFile(files[0]);
      return;
    }
    assignMediaFiles(files);
  };

  const handleUploadSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (uploadMode === "audio" && !selectedAudioFile && !selectedScoreFile) {
      setErrorBanner(t.selectFileFirst);
      return;
    }
    if (uploadMode === "bundle" && !selectedBundleFile) {
      setErrorBanner(t.selectBundleFirst);
      return;
    }
    setErrorBanner(null);
    setBusyAction("upload");
    try {
      const primaryForTitle = selectedAudioFile ?? selectedScoreFile;
      const created =
        uploadMode === "audio"
          ? await api.uploadProject({
              audioFile: selectedAudioFile,
              scoreFile: selectedScoreFile,
              title: titleInput || (primaryForTitle?.name.replace(/\.[^.]+$/, "") ?? ""),
              genreProfile: genreInput,
              aiMode: aiModeInput,
              language: effectiveUploadLang,
            })
          : await api.importBundle(selectedBundleFile!);

      setTitleInput("");
      setSelectedAudioFile(null);
      setSelectedScoreFile(null);
      setSelectedBundleFile(null);
      if (audioFileInputRef.current) audioFileInputRef.current.value = "";
      if (scoreFileInputRef.current) scoreFileInputRef.current.value = "";
      if (bundleFileInputRef.current) bundleFileInputRef.current.value = "";
      await refreshProjects();
      setActiveProjectId(created.id);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : t.uploadFailed);
    } finally {
      setBusyAction(null);
    }
  };

  const handleAttachScoreFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file || !activeProjectId) return;
    if (!isSymbolicFilename(file.name)) {
      setErrorBanner(t.invalidScoreFile);
      return;
    }
    setBusyAction("attach-score");
    setErrorBanner(null);
    try {
      const updated = await api.attachScore(activeProjectId, file, true);
      setActiveProject(updated);
      setLiveMessage("");
      await refreshProjects();
      setProjectWatchNonce((n) => n + 1);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : t.failedAttachScore);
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
      setErrorBanner(err instanceof Error ? err.message : t.failedApplyOverrides);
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
              <span className="text-xs text-[var(--ink-muted)]">{t.appSubtitle}</span>
            </div>
          </div>

          <div className="flex items-center gap-2.5 text-xs">
            {health ? (
              <div className="hidden sm:flex items-center gap-2 px-3 py-1.5 rounded-full bg-[var(--surface-warm)] border border-[var(--border)] text-[var(--ink-muted)]">
                <span className="w-2 h-2 rounded-full bg-[var(--sage)]" />
                <span>{t.laptopMode}</span>
                <span className="text-[var(--border-strong)]">·</span>
                <span className="font-mono text-[var(--ink)]">{health.ai_mode}</span>
                <span className="text-[var(--border-strong)]">·</span>
                <span>
                  {health.registered_profiles.length} {t.profilesCount}
                </span>
              </div>
            ) : (
              <span className="text-[var(--ink-muted)]">{t.connectingApi}</span>
            )}
            <button
              id="btn-toggle-language"
              type="button"
              onClick={toggleLang}
              className="studio-btn-secondary px-2.5 py-1.5 text-xs flex items-center gap-1.5 cursor-pointer"
              title="Switch interface language (English / 简体中文)"
            >
              <Globe className="w-3.5 h-3.5 text-[var(--accent)]" />
              <span>{lang === "en" ? "中文" : "EN"}</span>
            </button>
            <button
              id="btn-new-analysis"
              type="button"
              onClick={handleClearSelection}
              className="studio-btn-secondary px-3 py-1.5 text-xs flex items-center gap-1.5 cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5" />
              {t.newOrImport}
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
              {t.dismiss}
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
              <h2 className="text-base font-semibold">{t.studioSessions}</h2>
              <span className="text-xs font-mono text-[var(--ink-muted)]">{projects.length}</span>
            </div>

            {projects.length === 0 ? (
              <p className="text-xs text-[var(--ink-muted)] leading-relaxed">
                {t.emptySessionsPrefix}{" "}
                <code className="text-[var(--ink)]">.mvibe.zip</code> {t.emptySessionsSuffix}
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
                              className={`text-[10px] font-mono px-1.5 py-0.5 rounded shrink-0 ${
                                p.status === "draft_ready"
                                  ? "bg-[var(--sage-soft)] text-[var(--sage)]"
                                  : "bg-[var(--brass-soft)] text-[var(--brass)]"
                              }`}
                            >
                              {translateStatus(p.status, lang)}
                            </span>
                          </div>
                          <div className="mt-1 flex items-center gap-2 text-xs text-[var(--ink-muted)]">
                            <span className="truncate">
                              {translateGenreName(p.genre_profile, p.genre_profile.replace("_", " "), lang)}
                            </span>
                            <span>·</span>
                            <span className="font-mono shrink-0">
                              {p.completed_stages.length}/4 {t.stagesUnit}
                            </span>
                          </div>
                        </button>
                        <div className="mt-2 pt-2 border-t border-[var(--border)] flex items-center justify-between gap-2">
                          <div className="flex items-center gap-1 min-w-0">
                            {p.audio_filename && p.score_filename ? (
                              <span className="inline-flex items-center gap-1 text-[10px] font-mono px-1.5 py-0.5 rounded bg-[var(--sage-soft)] text-[var(--sage)]">
                                <Layers className="w-2.5 h-2.5" />
                                {t.sourceHybridBadge}
                              </span>
                            ) : p.score_filename ? (
                              <span className="inline-flex items-center gap-1 text-[10px] font-mono px-1.5 py-0.5 rounded bg-[var(--surface-warm)] text-[var(--ink-muted)] border border-[var(--border)]">
                                <FileMusic className="w-2.5 h-2.5" />
                                {t.sourceScoreLabel}
                              </span>
                            ) : null}
                          </div>
                          <a
                            href={api.bundleUrl(p.id, true)}
                            className="text-[11px] text-[var(--ink-muted)] hover:text-[var(--accent)] flex items-center gap-1 shrink-0"
                            title={t.exportBundleTitle}
                          >
                            <Download className="w-3 h-3" />
                            {t.exportBundle}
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
              {t.portableCaches}
            </div>
            <p>
              {t.portableCachesDesc1}{" "}
              <code className="text-[var(--ink)]">.mvibe.zip</code> {t.portableCachesDesc2}
            </p>
          </div>
        </aside>

        {/* Right Primary Workspace */}
        <section className="lg:col-span-9 space-y-6">
          {!activeProject ? (
            /* Upload / Import Workspace */
            <div className="studio-card p-6 sm:p-8">
              <div className="max-w-2xl">
                <h1 className="text-3xl font-semibold text-[var(--ink)]">{t.analyzeHeadline}</h1>
                <p className="mt-2 text-sm text-[var(--ink-muted)]">{t.analyzeSubhead}</p>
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
                  {t.uploadAudioTab}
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
                  {t.importBundleTab}
                </button>
              </div>

              <form onSubmit={handleUploadSubmit} className="mt-6 space-y-5">
                {uploadMode === "audio" ? (
                  <div className="space-y-3">
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                      {/* Slot 1: Audio Track */}
                      <div
                        onDragOver={(e) => {
                          e.preventDefault();
                          setDragTarget("audio");
                        }}
                        onDragLeave={() => setDragTarget((cur) => (cur === "audio" ? null : cur))}
                        onDrop={(e) => handleDropZoneDrop(e, "audio")}
                        className={`rounded-xl p-4 border-2 border-dashed transition-colors flex flex-col justify-between gap-3 ${
                          dragTarget === "audio"
                            ? "border-[var(--accent)] bg-[var(--accent-soft)]"
                            : selectedAudioFile
                              ? "border-[var(--sage)] bg-[var(--sage-soft)]/50"
                              : "border-[var(--border-strong)] bg-[var(--surface-warm)]"
                        }`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="flex items-center gap-2.5 min-w-0">
                            <div
                              className={`w-8 h-8 rounded-lg flex items-center justify-center shrink-0 ${
                                selectedAudioFile
                                  ? "bg-[var(--sage)] text-white"
                                  : "bg-[var(--surface)] border border-[var(--border)] text-[var(--accent)]"
                              }`}
                            >
                              <FileAudio className="w-4 h-4" />
                            </div>
                            <div className="min-w-0">
                              <div className="text-sm font-semibold text-[var(--ink)]">
                                {t.audioSlotTitle}
                              </div>
                              <div className="text-[11px] text-[var(--ink-muted)]">
                                .wav, .mp3, .flac, .m4a
                              </div>
                            </div>
                          </div>
                          <span
                            className={`text-[10px] font-mono px-2 py-0.5 rounded-full shrink-0 ${
                              selectedAudioFile
                                ? "bg-[var(--sage-soft)] text-[var(--sage)] border border-[#c6e3d4]"
                                : "bg-[var(--surface)] text-[var(--ink-muted)] border border-[var(--border)]"
                            }`}
                          >
                            {selectedAudioFile ? t.selectedBadge : t.optionalWithScore}
                          </span>
                        </div>

                        {selectedAudioFile ? (
                          <div className="rounded-lg bg-[var(--surface)] border border-[var(--border)] px-3 py-2 flex items-center justify-between gap-2">
                            <div className="min-w-0">
                              <div
                                className="text-xs font-mono font-semibold text-[var(--ink)] truncate"
                                title={selectedAudioFile.name}
                              >
                                {selectedAudioFile.name}
                              </div>
                              <div className="text-[11px] text-[var(--ink-muted)]">
                                {formatFileSize(selectedAudioFile.size)}
                              </div>
                            </div>
                            <button
                              id="btn-clear-audio-file"
                              type="button"
                              onClick={handleClearAudioFile}
                              className="p-1 rounded-md text-[var(--ink-muted)] hover:text-[var(--accent)] hover:bg-[var(--surface-warm)] cursor-pointer shrink-0"
                              aria-label={t.clearFile}
                              title={t.clearFile}
                            >
                              <X className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        ) : (
                          <p className="text-xs text-[var(--ink-muted)] leading-relaxed">
                            {t.uploadAudioHint}
                          </p>
                        )}

                        <div className="flex items-center justify-end">
                          <label
                            htmlFor="input-audio-file"
                            className="studio-btn-secondary px-3 py-1.5 text-xs inline-flex items-center gap-1.5 cursor-pointer"
                          >
                            <Upload className="w-3.5 h-3.5" />
                            {selectedAudioFile ? t.replaceFile : t.browseAudio}
                          </label>
                          <input
                            ref={audioFileInputRef}
                            id="input-audio-file"
                            type="file"
                            accept="audio/*,.wav,.mp3,.flac,.m4a,.ogg"
                            className="sr-only"
                            onChange={handleAudioFileChange}
                          />
                        </div>
                      </div>

                      {/* Slot 2: MusicXML / MIDI Score */}
                      <div
                        onDragOver={(e) => {
                          e.preventDefault();
                          setDragTarget("score");
                        }}
                        onDragLeave={() => setDragTarget((cur) => (cur === "score" ? null : cur))}
                        onDrop={(e) => handleDropZoneDrop(e, "score")}
                        className={`rounded-xl p-4 border-2 border-dashed transition-colors flex flex-col justify-between gap-3 ${
                          dragTarget === "score"
                            ? "border-[var(--accent)] bg-[var(--accent-soft)]"
                            : selectedScoreFile
                              ? "border-[var(--sage)] bg-[var(--sage-soft)]/50"
                              : "border-[var(--border-strong)] bg-[var(--surface-warm)]"
                        }`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="flex items-center gap-2.5 min-w-0">
                            <div
                              className={`w-8 h-8 rounded-lg flex items-center justify-center shrink-0 ${
                                selectedScoreFile
                                  ? "bg-[var(--sage)] text-white"
                                  : "bg-[var(--surface)] border border-[var(--border)] text-[var(--accent)]"
                              }`}
                            >
                              <FileMusic className="w-4 h-4" />
                            </div>
                            <div className="min-w-0">
                              <div className="text-sm font-semibold text-[var(--ink)]">
                                {t.scoreSlotTitle}
                              </div>
                              <div className="text-[11px] text-[var(--ink-muted)]">
                                .musicxml, .xml, .mxl, .mid, .midi
                              </div>
                            </div>
                          </div>
                          <span
                            className={`text-[10px] font-mono px-2 py-0.5 rounded-full shrink-0 ${
                              selectedScoreFile
                                ? "bg-[var(--sage-soft)] text-[var(--sage)] border border-[#c6e3d4]"
                                : "bg-[var(--surface)] text-[var(--ink-muted)] border border-[var(--border)]"
                            }`}
                          >
                            {selectedScoreFile ? t.selectedBadge : t.optionalWithAudio}
                          </span>
                        </div>

                        {selectedScoreFile ? (
                          <div className="rounded-lg bg-[var(--surface)] border border-[var(--border)] px-3 py-2 flex items-center justify-between gap-2">
                            <div className="min-w-0">
                              <div
                                className="text-xs font-mono font-semibold text-[var(--ink)] truncate"
                                title={selectedScoreFile.name}
                              >
                                {selectedScoreFile.name}
                              </div>
                              <div className="text-[11px] text-[var(--ink-muted)]">
                                {formatFileSize(selectedScoreFile.size)}
                              </div>
                            </div>
                            <button
                              id="btn-clear-score-file"
                              type="button"
                              onClick={handleClearScoreFile}
                              className="p-1 rounded-md text-[var(--ink-muted)] hover:text-[var(--accent)] hover:bg-[var(--surface-warm)] cursor-pointer shrink-0"
                              aria-label={t.clearFile}
                              title={t.clearFile}
                            >
                              <X className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        ) : (
                          <p className="text-xs text-[var(--ink-muted)] leading-relaxed">
                            {t.uploadScoreHint}
                          </p>
                        )}

                        <div className="flex items-center justify-end">
                          <label
                            htmlFor="input-score-file"
                            className="studio-btn-secondary px-3 py-1.5 text-xs inline-flex items-center gap-1.5 cursor-pointer"
                          >
                            <Upload className="w-3.5 h-3.5" />
                            {selectedScoreFile ? t.replaceFile : t.browseScore}
                          </label>
                          <input
                            ref={scoreFileInputRef}
                            id="input-score-file"
                            type="file"
                            accept=".musicxml,.xml,.mxl,.mid,.midi"
                            className="sr-only"
                            onChange={handleScoreFileChange}
                          />
                        </div>
                      </div>
                    </div>

                    {/* Live Input Mode Summary Banner */}
                    {selectedAudioFile && selectedScoreFile ? (
                      <div
                        id="upload-mode-banner"
                        className="rounded-xl border border-[#c6e3d4] bg-[var(--sage-soft)] px-4 py-3 text-xs text-[var(--sage)] flex items-start gap-2.5"
                      >
                        <Layers className="w-4 h-4 shrink-0 mt-0.5" />
                        <div>
                          <span className="font-semibold">{t.hybridModeTitle}: </span>
                          <span>{t.hybridModeDesc}</span>
                        </div>
                      </div>
                    ) : selectedAudioFile ? (
                      <div
                        id="upload-mode-banner"
                        className="rounded-xl border border-[var(--border)] bg-[var(--surface-warm)] px-4 py-2.5 text-xs text-[var(--ink-muted)] flex items-start gap-2.5"
                      >
                        <FileAudio className="w-4 h-4 shrink-0 mt-0.5 text-[var(--accent)]" />
                        <div>
                          <span className="font-semibold text-[var(--ink)]">
                            {t.audioOnlyModeTitle}:{" "}
                          </span>
                          <span>{t.audioOnlyModeDesc}</span>
                        </div>
                      </div>
                    ) : selectedScoreFile ? (
                      <div
                        id="upload-mode-banner"
                        className="rounded-xl border border-[var(--border)] bg-[var(--surface-warm)] px-4 py-2.5 text-xs text-[var(--ink-muted)] flex items-start gap-2.5"
                      >
                        <FileMusic className="w-4 h-4 shrink-0 mt-0.5 text-[var(--accent)]" />
                        <div>
                          <span className="font-semibold text-[var(--ink)]">
                            {t.scoreOnlyModeTitle}:{" "}
                          </span>
                          <span>{t.scoreOnlyModeDesc}</span>
                        </div>
                      </div>
                    ) : (
                      <p className="text-xs text-[var(--ink-muted)]">{t.uploadAnyHint}</p>
                    )}
                  </div>
                ) : (
                  <div
                    onDragOver={(e) => {
                      e.preventDefault();
                      setDragTarget("bundle");
                    }}
                    onDragLeave={() => setDragTarget((cur) => (cur === "bundle" ? null : cur))}
                    onDrop={(e) => handleDropZoneDrop(e, "bundle")}
                    className={`rounded-xl p-5 border-2 border-dashed transition-colors ${
                      dragTarget === "bundle"
                        ? "border-[var(--accent)] bg-[var(--accent-soft)]"
                        : "border-[var(--border-strong)] bg-[var(--surface-warm)]"
                    }`}
                  >
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                      <div className="flex items-center gap-3 min-w-0">
                        <Upload className="w-5 h-5 text-[var(--accent)] shrink-0" />
                        <div className="min-w-0">
                          <div className="text-sm font-semibold truncate">
                            {selectedBundleFile ? selectedBundleFile.name : t.chooseBundleFile}
                          </div>
                          <div className="text-xs text-[var(--ink-muted)]">
                            {selectedBundleFile
                              ? formatFileSize(selectedBundleFile.size)
                              : t.importBundleHint}
                          </div>
                        </div>
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        {selectedBundleFile && (
                          <button
                            type="button"
                            onClick={handleClearBundleFile}
                            className="p-1.5 rounded-lg text-[var(--ink-muted)] hover:text-[var(--accent)] hover:bg-[var(--surface)] cursor-pointer"
                            aria-label={t.clearFile}
                            title={t.clearFile}
                          >
                            <X className="w-4 h-4" />
                          </button>
                        )}
                        <label
                          htmlFor="input-bundle-file"
                          className="studio-btn-secondary px-3 py-1.5 text-xs text-center cursor-pointer"
                        >
                          {selectedBundleFile ? t.replaceFile : t.browseFile}
                        </label>
                        <input
                          ref={bundleFileInputRef}
                          id="input-bundle-file"
                          type="file"
                          accept=".zip,.mvibe.zip"
                          className="sr-only"
                          onChange={(e) => setSelectedBundleFile(e.target.files?.[0] ?? null)}
                        />
                      </div>
                    </div>
                  </div>
                )}

                {uploadMode === "audio" && (
                  <>
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                      <div>
                        <label htmlFor="input-title" className="block text-xs font-semibold mb-1.5">
                          {t.trackTitleLabel}
                        </label>
                        <input
                          id="input-title"
                          type="text"
                          value={titleInput}
                          onChange={(e) => setTitleInput(e.target.value)}
                          placeholder={t.trackTitlePlaceholder}
                          className="studio-input w-full px-3 py-2 text-sm"
                        />
                      </div>

                      <div>
                        <label htmlFor="select-ai-mode" className="block text-xs font-semibold mb-1.5">
                          {t.aiModeLabel}
                        </label>
                        <select
                          id="select-ai-mode"
                          value={aiModeInput}
                          onChange={(e) => setAiModeInput(e.target.value)}
                          className="studio-input w-full px-3 py-2 text-sm"
                        >
                          <option value="antigravity">{t.aiModeAntigravity}</option>
                          <option value="gemini">{t.aiModeGemini}</option>
                          <option value="claude">{t.aiModeClaude}</option>
                        </select>
                      </div>

                      <div>
                        <label htmlFor="select-output-lang" className="block text-xs font-semibold mb-1.5">
                          {t.outputLanguageLabel}
                        </label>
                        <select
                          id="select-output-lang"
                          value={effectiveUploadLang}
                          onChange={(e) => setOutputLangOverride(e.target.value as Language)}
                          className="studio-input w-full px-3 py-2 text-sm"
                        >
                          <option value="en">{t.langEnOption}</option>
                          <option value="zh">{t.langZhOption}</option>
                        </select>
                      </div>
                    </div>

                    <div>
                      <span className="block text-xs font-semibold mb-2">{t.genreProfileLabel}</span>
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
                              <div className="flex items-center justify-between gap-2">
                                <span className="font-semibold text-sm">
                                  {translateGenreName(prof.id, prof.display_name, lang)}
                                </span>
                                <span className="text-[11px] font-mono text-[var(--ink-muted)] shrink-0">
                                  {t.gridLabel} {prof.quantize_grid} · {t.vocalLabel}:{prof.vocal_analysis_mode}
                                </span>
                              </div>
                              <p className="mt-1.5 text-xs text-[var(--ink-muted)] leading-relaxed">
                                {translateGenreDesc(prof.id, prof.description, lang)}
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
                    disabled={
                      busyAction === "upload" ||
                      (uploadMode === "audio"
                        ? !selectedAudioFile && !selectedScoreFile
                        : !selectedBundleFile)
                    }
                    className="studio-btn-primary px-5 py-2.5 text-sm flex items-center gap-2 cursor-pointer"
                  >
                    <Sparkles className="w-4 h-4" />
                    {busyAction === "upload"
                      ? t.processing
                      : uploadMode === "audio"
                        ? selectedAudioFile && selectedScoreFile
                          ? t.startHybridPipeline
                          : t.startPipeline
                        : t.importRestore}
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
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <h1 className="text-2xl font-semibold">{activeProject.title}</h1>
                      {activeProject.audio_filename && activeProject.score_filename && (
                        <span className="inline-flex items-center gap-1 text-[11px] font-mono px-2 py-0.5 rounded-full bg-[var(--sage-soft)] text-[var(--sage)] border border-[#c6e3d4]">
                          <Layers className="w-3 h-3" />
                          {t.sourceHybridBadge}
                        </span>
                      )}
                    </div>
                    <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-[var(--ink-muted)]">
                      <span className="font-mono text-[var(--ink)]">
                        {analysis
                          ? `${analysis.metadata.global_key.tonic} ${analysis.metadata.global_key.mode}`
                          : translateGenreName(activeProject.genre_profile, activeProject.genre_profile, lang)}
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
                                <Mic className="w-3 h-3" /> {t.vocalAnalysisActive}
                              </span>
                            </>
                          )}
                        </>
                      )}
                    </div>
                    {(activeProject.audio_filename || activeProject.score_filename) && (
                      <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[11px] font-mono text-[var(--ink-muted)]">
                        {activeProject.audio_filename && (
                          <span
                            className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-[var(--surface-warm)] border border-[var(--border)] max-w-[260px]"
                            title={activeProject.audio_filename}
                          >
                            <FileAudio className="w-3 h-3 text-[var(--accent)] shrink-0" />
                            <span className="shrink-0">{t.sourceAudioLabel}:</span>
                            <span className="truncate text-[var(--ink)]">
                              {activeProject.audio_filename}
                            </span>
                          </span>
                        )}
                        {activeProject.score_filename && (
                          <span
                            className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-[var(--surface-warm)] border border-[var(--border)] max-w-[260px]"
                            title={activeProject.score_filename}
                          >
                            <FileMusic className="w-3 h-3 text-[var(--sage)] shrink-0" />
                            <span className="shrink-0">{t.sourceScoreLabel}:</span>
                            <span className="truncate text-[var(--ink)]">
                              {activeProject.score_filename}
                            </span>
                          </span>
                        )}
                      </div>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <label
                      htmlFor="input-attach-score"
                      className={`studio-btn-secondary px-3 py-1.5 text-xs flex items-center gap-1.5 cursor-pointer ${
                        busyAction === "attach-score" ? "opacity-60 pointer-events-none" : ""
                      }`}
                    >
                      <FileMusic className="w-3.5 h-3.5 text-[var(--accent)]" />
                      {busyAction === "attach-score"
                        ? t.attachingScore
                        : activeProject.score_filename
                          ? t.replaceScore
                          : t.attachScore}
                    </label>
                    <input
                      ref={attachScoreInputRef}
                      id="input-attach-score"
                      type="file"
                      accept=".musicxml,.xml,.mxl,.mid,.midi"
                      className="sr-only"
                      disabled={busyAction === "attach-score"}
                      onChange={handleAttachScoreFile}
                    />
                    <a
                      href={api.bundleUrl(activeProject.id, true)}
                      className="studio-btn-secondary px-3 py-1.5 text-xs flex items-center gap-1.5"
                    >
                      <Download className="w-3.5 h-3.5" />
                      {t.downloadBundle}
                    </a>
                  </div>
                </div>

                {/* Stage Progress Stepper */}
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-1">
                  {PIPELINE_STAGE_IDS.map((stageId) => {
                    const done = activeProject.completed_stages.includes(stageId);
                    const running = activeProject.current_stage === stageId && !done;
                    return (
                      <div
                        key={stageId}
                        className={`rounded-lg px-3 py-2 border text-xs flex items-center gap-2 ${
                          done
                            ? "bg-[var(--sage-soft)] border-[#c6e3d4] text-[var(--sage)]"
                            : running
                              ? "bg-[var(--brass-soft)] border-[#e5d3a3] text-[var(--brass)]"
                              : "bg-[var(--surface-warm)] border-[var(--border)] text-[var(--ink-muted)]"
                        }`}
                      >
                        <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
                        <span className="font-medium truncate">{translateStage(stageId, lang)}</span>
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
                      aria-label={isPlaying ? t.pauseAudio : t.playAudio}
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
                          const tSec = Number(e.target.value);
                          setCurrentTimeSec(tSec);
                          if (audioRef.current) audioRef.current.currentTime = tSec;
                          const m = analysis?.harmony.find((c) => tSec >= c.start_sec && tSec < c.end_sec);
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
                  {t.tabSheet}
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
                  {t.tabEssay}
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
                  {t.tabVideo}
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
                          {t.recognizedProgression}
                        </span>
                        <h3 className="text-lg font-semibold">
                          {activeProgression ? activeProgression.label : t.harmonicSequence}
                        </h3>
                      </div>
                      {activeChord?.recommended_scale && (
                        <span className="text-xs font-mono px-2.5 py-1 rounded-md bg-[var(--surface-warm)] border border-[var(--border)] text-[var(--ink-muted)]">
                          {t.scaleLabel}: <strong className="text-[var(--ink)]">{activeChord.recommended_scale}</strong>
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
                      <h3 className="text-base font-semibold">{t.detectedHighlights}</h3>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                        {analysis.theory_findings.map((finding) => (
                          <div
                            key={finding.id}
                            className="studio-surface p-3.5 space-y-1 text-xs"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-semibold text-[var(--ink)] capitalize">
                                {translateFindingType(finding.type, lang)}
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
                      <h3 className="text-base font-semibold">{t.quickFixOverrides}</h3>
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-6 gap-3 items-end">
                      <div>
                        <label htmlFor="override-tonic" className="block text-xs font-medium mb-1">
                          {t.keyTonic}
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
                          {t.mode}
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
                          {t.globalBpm}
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
                          {t.fixBarOpt}
                        </label>
                        <select
                          id="override-chord-bar"
                          value={overrideChordId}
                          onChange={(e) => setOverrideChordId(e.target.value)}
                          className="studio-input w-full px-2.5 py-1.5 text-xs font-mono"
                        >
                          <option value="">{t.noneOption}</option>
                          {analysis.harmony.map((ch) => (
                            <option key={ch.id} value={ch.id}>
                              m.{ch.measure} ({ch.symbol})
                            </option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <label htmlFor="override-chord-sym" className="block text-xs font-medium mb-1">
                          {t.newChord}
                        </label>
                        <input
                          id="override-chord-sym"
                          value={overrideChordSymbol}
                          onChange={(e) => setOverrideChordSymbol(e.target.value)}
                          placeholder={t.newChordPlaceholder}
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
                        {busyAction === "overrides" ? t.rederiving : t.applyRederive}
                      </button>
                    </div>
                  </form>
                </div>
              )}

              {/* TAB 2: GROUNDED THEORY & VOCAL ESSAY */}
              {activeTab === "essay" && (
                <EssayReader
                  projectId={activeProject.id}
                  analysis={analysis}
                  essay={essay}
                  defaultAiMode={activeProject.ai_mode}
                  onEssayUpdated={setEssay}
                  onSeekToMeasure={handleSeekToMeasure}
                />
              )}

              {/* TAB 3: HUMAN-READABLE 4K VIDEO DRAFT, TIMELINE & Q&A STUDIO */}
              {activeTab === "video" && draft && analysis && (
                <VideoStudio
                  projectId={activeProject.id}
                  hasAudio={Boolean(activeProject.audio_filename)}
                  analysis={analysis}
                  draft={draft}
                  renderStatus={videoRenderStatus}
                  onDraftChange={setDraft}
                  onRenderStatusChange={setVideoRenderStatus}
                  onError={setErrorBanner}
                />
              )}
            </>
          )}
        </section>
      </main>
    </div>
  );
}
