import type {
  GenreProfileInfo,
  HealthInfo,
  HydratedEssay,
  MusicalIR,
  NotationFormat,
  ProjectRecord,
  QAComparisonSegment,
  SheetMusicResult,
  StoryboardDraft,
  StoryboardValidationReport,
  VideoRenderStatus,
} from "./types";

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "";

async function apiJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, init);
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `Request failed with status ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => apiJson<HealthInfo>("/api/health"),
  profiles: () => apiJson<GenreProfileInfo[]>("/api/profiles"),
  projects: () => apiJson<ProjectRecord[]>("/api/projects"),
  project: (id: string) => apiJson<ProjectRecord>(`/api/projects/${id}`),

  uploadProject: async (params: {
    audioFile?: File | null;
    scoreFile?: File | null;
    title: string;
    genreProfile: string;
    aiMode: string;
    language?: "en" | "zh";
  }): Promise<ProjectRecord> => {
    const fd = new FormData();
    if (params.audioFile && params.scoreFile) {
      fd.append("file", params.audioFile);
      fd.append("score_file", params.scoreFile);
    } else if (params.audioFile) {
      fd.append("file", params.audioFile);
    } else if (params.scoreFile) {
      fd.append("file", params.scoreFile);
    } else {
      throw new Error("Please select an audio file and/or a MusicXML/MIDI score file.");
    }
    if (params.title.trim()) fd.append("title", params.title.trim());
    fd.append("genre_profile", params.genreProfile);
    fd.append("ai_mode", params.aiMode);
    if (params.language) fd.append("language", params.language);
    fd.append("auto_analyze", "true");
    return apiJson<ProjectRecord>("/api/projects", { method: "POST", body: fd });
  },

  attachScore: async (
    id: string,
    file: File,
    reanalyze = true
  ): Promise<ProjectRecord> => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("reanalyze", String(reanalyze));
    return apiJson<ProjectRecord>(`/api/projects/${id}/score`, {
      method: "POST",
      body: fd,
    });
  },

  importBundle: async (file: File): Promise<ProjectRecord> => {
    const fd = new FormData();
    fd.append("file", file);
    return apiJson<ProjectRecord>("/api/projects/import", { method: "POST", body: fd });
  },

  bundleUrl: (id: string, includeAudio = true) =>
    `${API_BASE}/api/projects/${id}/bundle?include_audio=${includeAudio}`,

  audioUrl: (id: string) => `${API_BASE}/api/projects/${id}/audio`,

  sheetMusic: (id: string, format: NotationFormat) =>
    apiJson<SheetMusicResult>(
      `/api/projects/${id}/sheet-music?format=${encodeURIComponent(format)}`
    ),

  sheetMusicExportUrl: (
    id: string,
    exportType: "svg" | "musicxml" | "midi" | "print_html",
    format: NotationFormat,
    language?: "en" | "zh"
  ) =>
    `${API_BASE}/api/projects/${id}/sheet-music/export?export_type=${encodeURIComponent(
      exportType
    )}&format=${encodeURIComponent(format)}${
      language ? `&language=${encodeURIComponent(language)}` : ""
    }`,

  analysis: (id: string) => apiJson<MusicalIR>(`/api/projects/${id}/analysis`),

  patchOverrides: (
    id: string,
    body: {
      global_key?: { tonic: string; mode: string };
      bpm_global?: number;
      chords?: Array<{ chord_id: string; symbol?: string; roman_numeral?: string }>;
    }
  ) =>
    apiJson<MusicalIR>(`/api/projects/${id}/overrides`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),

  essay: (id: string, excerptFormat: NotationFormat = "jianpu") =>
    apiJson<HydratedEssay>(
      `/api/projects/${id}/essay?excerpt_format=${encodeURIComponent(excerptFormat)}`
    ),

  regenerateEssay: (
    id: string,
    params: {
      depth: string;
      customFocus: string;
      aiMode?: string;
      excerptFormat?: NotationFormat;
      language?: "en" | "zh";
    }
  ) =>
    apiJson<HydratedEssay>(`/api/projects/${id}/essay/regenerate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        depth: params.depth,
        custom_focus: params.customFocus || null,
        ai_mode: params.aiMode || null,
        excerpt_format: params.excerptFormat || "jianpu",
        language: params.language || null,
      }),
    }),

  essayExportUrl: (
    id: string,
    exportType: "markdown" | "print_html",
    excerptFormat: NotationFormat = "jianpu",
    language?: "en" | "zh"
  ) =>
    `${API_BASE}/api/projects/${id}/essay/export?export_type=${encodeURIComponent(
      exportType
    )}&excerpt_format=${encodeURIComponent(excerptFormat)}${
      language ? `&language=${encodeURIComponent(language)}` : ""
    }`,

  videoDraft: (id: string) => apiJson<StoryboardDraft>(`/api/projects/${id}/video/draft`),

  videoDraftValidation: (id: string) =>
    apiJson<StoryboardValidationReport>(`/api/projects/${id}/video/draft/validation`),

  autoRebuildVideoDraft: (id: string, resetQa = false, language?: "en" | "zh") =>
    apiJson<StoryboardDraft>(`/api/projects/${id}/video/draft/auto`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ reset_qa: resetQa, language: language ?? null }),
    }),

  saveVideoDraft: (id: string, draft: StoryboardDraft) =>
    apiJson<StoryboardDraft>(`/api/projects/${id}/video/draft`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(draft),
    }),

  askDraftQA: (
    id: string,
    payload: {
      anchor_measure: number;
      question: string;
      alternative_chord?: string;
      language?: "en" | "zh";
    }
  ) =>
    apiJson<QAComparisonSegment>(`/api/projects/${id}/video/draft/qa`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  deleteDraftQA: (id: string, qaId: string) =>
    apiJson<StoryboardDraft>(`/api/projects/${id}/video/draft/qa/${encodeURIComponent(qaId)}`, {
      method: "DELETE",
    }),

  qaAudioUrl: (id: string, qaId: string, variant: "a" | "b") =>
    `${API_BASE}/api/projects/${id}/video/qa-audio/${encodeURIComponent(qaId)}/${variant}`,

  triggerVideoRender: (
    id: string,
    payload?: { resolution?: "3840x2160" | "1920x1080"; fps?: 30 | 60 }
  ) =>
    apiJson<VideoRenderStatus>(`/api/projects/${id}/video/render`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload ?? {}),
    }),

  videoRenderStatus: (id: string) =>
    apiJson<VideoRenderStatus>(`/api/projects/${id}/video/render/status`),

  videoDownloadUrl: (id: string) => `${API_BASE}/api/projects/${id}/video/download`,

  subscribeEvents: (
    id: string,
    onMessage: (evt: {
      event: string;
      status?: string;
      stage?: string;
      progress?: number;
      message?: string;
      completed_stages?: string[];
      resolution?: string;
      encoder?: string;
      output_filename?: string | null;
      file_size_bytes?: number | null;
      error?: string | null;
    }) => void
  ): (() => void) => {
    const source = new EventSource(`${API_BASE}/api/projects/${id}/events`);
    source.onmessage = (e) => {
      try {
        onMessage(JSON.parse(e.data));
      } catch {
        // Ignore malformed heartbeat frames
      }
    };
    source.onerror = () => {
      source.close();
    };
    return () => source.close();
  },
};
