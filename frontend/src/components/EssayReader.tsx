"use client";

import React, { useMemo, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  Play,
  Printer,
  RefreshCw,
} from "lucide-react";

import { api } from "@/lib/api";
import { type Language, useLanguage } from "@/lib/i18n";
import type {
  CitationRef,
  HydratedEssay,
  MusicalIR,
  NotationFormat,
} from "@/lib/types";

interface EssayReaderProps {
  projectId: string;
  analysis: MusicalIR | null;
  essay: HydratedEssay | null;
  defaultAiMode: string;
  onEssayUpdated: (updated: HydratedEssay) => void;
  onSeekToMeasure: (measureNum: number, startSec: number) => void;
}

function fmtClock(sec: number): string {
  const s = Math.max(0, Math.round(sec));
  return `${Math.floor(s / 60)}:${(s % 60).toString().padStart(2, "0")}`;
}

function renderInlineMarkdown(
  text: string,
  citeMap: Map<string, CitationRef>,
  onSeekToMeasure: (m: number, t: number) => void,
  labels: { unverified: string; jumpTo: string }
): React.ReactNode[] {
  // Split on citation tokens [[m.X]] / [[m.X-Y]] first
  const parts = text.split(/(\[\[m\.\d+(?:\s*[-–]\s*\d+)?\]\])/g);
  return parts.map((chunk, idx) => {
    const ref = citeMap.get(chunk);
    if (ref) {
      if (!ref.valid) {
        return (
          <span
            key={idx}
            title={ref.reason || labels.unverified}
            className="inline-flex items-center gap-1 mx-0.5 px-1.5 py-0.5 rounded bg-[var(--brass-soft)] text-[var(--brass)] font-mono text-[11px]"
          >
            {chunk}
          </span>
        );
      }
      const barLabel =
        ref.end_measure > ref.start_measure
          ? `m.${ref.start_measure}–${ref.end_measure}`
          : `m.${ref.start_measure}`;
      return (
        <button
          key={idx}
          type="button"
          onClick={() => onSeekToMeasure(ref.start_measure, ref.start_sec)}
          title={
            ref.chords.length > 0
              ? `${labels.jumpTo} ${barLabel} (${ref.chords.join(" → ")})`
              : `${labels.jumpTo} ${barLabel}`
          }
          className="inline-flex items-center gap-1 mx-0.5 px-1.5 py-0.5 rounded-md bg-[var(--accent-soft)] text-[var(--accent)] hover:bg-[var(--accent)] hover:text-white font-mono text-[11px] font-semibold transition-colors cursor-pointer align-baseline"
        >
          <Play className="w-2.5 h-2.5 fill-current" />
          {barLabel} · {fmtClock(ref.start_sec)}
        </button>
      );
    }

    // Inline bold / code / italic formatting
    const formatted = chunk.split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g);
    return (
      <React.Fragment key={idx}>
        {formatted.map((tok, j) => {
          if (tok.startsWith("**") && tok.endsWith("**")) {
            return (
              <strong key={j} className="font-semibold text-[var(--ink)]">
                {tok.slice(2, -2)}
              </strong>
            );
          }
          if (tok.startsWith("`") && tok.endsWith("`")) {
            return (
              <code
                key={j}
                className="px-1.5 py-0.5 rounded bg-[var(--surface-warm)] text-[var(--ink)] font-mono text-[12px]"
              >
                {tok.slice(1, -1)}
              </code>
            );
          }
          if (tok.startsWith("*") && tok.endsWith("*") && tok.length > 2) {
            return (
              <em key={j} className="italic text-[var(--ink-muted)]">
                {tok.slice(1, -1)}
              </em>
            );
          }
          return <React.Fragment key={j}>{tok}</React.Fragment>;
        })}
      </React.Fragment>
    );
  });
}

function renderSectionBody(
  body: string,
  citeMap: Map<string, CitationRef>,
  onSeekToMeasure: (m: number, t: number) => void,
  labels: { unverified: string; jumpTo: string }
) {
  const lines = body.split("\n");
  const blocks: React.ReactNode[] = [];
  let listItems: string[] = [];

  const flushList = (keySeed: number) => {
    if (listItems.length === 0) return;
    const snapshot = [...listItems];
    listItems = [];
    blocks.push(
      <ul key={`ul-${keySeed}`} className="list-disc pl-5 space-y-2 text-sm leading-relaxed">
        {snapshot.map((item, k) => (
          <li key={k}>{renderInlineMarkdown(item, citeMap, onSeekToMeasure, labels)}</li>
        ))}
      </ul>
    );
  };

  lines.forEach((raw, idx) => {
    const line = raw.trim();
    if (!line) {
      flushList(idx);
      return;
    }
    if (line.startsWith("- ") || line.startsWith("* ")) {
      listItems.push(line.slice(2));
      return;
    }
    flushList(idx);
    if (line.startsWith("> ")) {
      blocks.push(
        <blockquote
          key={`bq-${idx}`}
          className="border-l-2 border-[var(--accent)] bg-[var(--accent-soft)] px-3.5 py-2.5 rounded-r-lg text-sm italic text-[var(--ink)]"
        >
          {renderInlineMarkdown(line.slice(2), citeMap, onSeekToMeasure, labels)}
        </blockquote>
      );
    } else {
      blocks.push(
        <p key={`p-${idx}`} className="text-sm leading-relaxed text-[var(--ink)]">
          {renderInlineMarkdown(line, citeMap, onSeekToMeasure, labels)}
        </p>
      );
    }
  });
  flushList(lines.length);
  return blocks;
}

export default function EssayReader({
  projectId,
  analysis,
  essay,
  defaultAiMode,
  onEssayUpdated,
  onSeekToMeasure,
}: EssayReaderProps) {
  const { lang, t } = useLanguage();
  const [depth, setDepth] = useState(essay?.depth || "intermediate");
  const [aiMode, setAiMode] = useState(defaultAiMode || "antigravity");
  const [excerptFormat, setExcerptFormat] = useState<NotationFormat>("jianpu");
  const [essayLanguage, setEssayLanguage] = useState<Language>(essay?.language || lang);
  const [customFocus, setCustomFocus] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const citeMap = useMemo(() => {
    const m = new Map<string, CitationRef>();
    for (const c of essay?.citations ?? []) {
      m.set(c.token, c);
    }
    return m;
  }, [essay]);

  const excerptMap = useMemo(() => {
    const m = new Map<string, (typeof essay extends null ? never : NonNullable<typeof essay>["excerpts"][number])>();
    for (const ex of essay?.excerpts ?? []) {
      m.set(ex.id, ex);
    }
    return m;
  }, [essay]);

  const handleRegenerate = async () => {
    setBusy(true);
    setErr(null);
    try {
      const updated = await api.regenerateEssay(projectId, {
        depth,
        customFocus,
        aiMode,
        excerptFormat,
        language: essayLanguage,
      });
      onEssayUpdated(updated);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to regenerate essay");
    } finally {
      setBusy(false);
    }
  };

  const handleExcerptFormatChange = async (fmt: NotationFormat) => {
    setExcerptFormat(fmt);
    try {
      const refreshed = await api.essay(projectId, fmt);
      onEssayUpdated(refreshed);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to refresh score excerpts");
    }
  };

  const inlineLabels = useMemo(
    () => ({ unverified: t.unverifiedCitation, jumpTo: t.jumpTo }),
    [t.unverifiedCitation, t.jumpTo]
  );

  return (
    <div className="space-y-5">
      {/* Vocal Performance Summary Strip (shown automatically on vocal tracks) */}
      {analysis?.vocal_analysis.present && analysis.vocal_analysis.overall_summary && (
        <div className="studio-card p-5 grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div>
            <span className="text-xs text-[var(--ink-muted)]">{t.vocalRange}</span>
            <div className="font-mono text-lg font-semibold">
              {analysis.vocal_analysis.range?.low} – {analysis.vocal_analysis.range?.high}
            </div>
            <span className="text-xs text-[var(--ink-muted)]">
              {t.tessitura} {analysis.vocal_analysis.range?.tessitura}
            </span>
          </div>
          <div>
            <span className="text-xs text-[var(--ink-muted)]">{t.intonationAccuracy}</span>
            <div className="font-mono text-lg font-semibold text-[var(--sage)]">
              {Math.round(analysis.vocal_analysis.overall_summary.pitch_accuracy_score * 100)}%
            </div>
            <span className="text-xs text-[var(--ink-muted)]">
              {t.avgVibrato} {analysis.vocal_analysis.overall_summary.vibrato_avg_rate_hz.toFixed(1)} Hz
            </span>
          </div>
          <div>
            <span className="text-xs text-[var(--ink-muted)]">{t.dynamicRange}</span>
            <div className="font-mono text-lg font-semibold">
              {analysis.vocal_analysis.overall_summary.dynamic_range_db.toFixed(1)} dB
            </div>
            <span className="text-xs text-[var(--ink-muted)]">
              {t.criticLabel}: {analysis.vocal_analysis.overall_summary.critic_backend}
            </span>
          </div>
        </div>
      )}

      {/* Controls, Grounding Badge & Exports */}
      <div className="studio-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <select
              id="select-essay-depth"
              value={depth}
              onChange={(e) => setDepth(e.target.value)}
              className="studio-input px-3 py-1.5 text-xs"
            >
              <option value="accessible">{t.depthAccessible}</option>
              <option value="intermediate">{t.depthIntermediate}</option>
              <option value="advanced">{t.depthAdvanced}</option>
            </select>

            <select
              id="select-essay-provider"
              value={aiMode}
              onChange={(e) => setAiMode(e.target.value)}
              className="studio-input px-3 py-1.5 text-xs"
            >
              <option value="antigravity">{t.aiAntigravityShort}</option>
              <option value="gemini">{t.aiGeminiShort}</option>
              <option value="claude">{t.aiClaudeShort}</option>
            </select>

            <select
              id="select-essay-language"
              value={essayLanguage}
              onChange={(e) => setEssayLanguage(e.target.value as Language)}
              className="studio-input px-3 py-1.5 text-xs"
            >
              <option value="en">{t.essayLangEn}</option>
              <option value="zh">{t.essayLangZh}</option>
            </select>

            <select
              id="select-excerpt-format"
              value={excerptFormat}
              onChange={(e) => void handleExcerptFormatChange(e.target.value as NotationFormat)}
              className="studio-input px-3 py-1.5 text-xs"
            >
              <option value="jianpu">{t.excerptsJianpu}</option>
              <option value="western">{t.excerptsWestern}</option>
              <option value="guitar_tab">{t.excerptsGuitarTab}</option>
            </select>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <a
              href={api.essayExportUrl(projectId, "print_html", excerptFormat, essay?.language || lang)}
              target="_blank"
              rel="noreferrer"
              className="studio-btn-secondary px-3 py-1.5 flex items-center gap-1.5"
            >
              <Printer className="w-3.5 h-3.5" />
              {t.printPdf}
            </a>
            <a
              href={api.essayExportUrl(projectId, "markdown", excerptFormat, essay?.language || lang)}
              className="studio-btn-secondary px-3 py-1.5 flex items-center gap-1.5"
            >
              <Download className="w-3.5 h-3.5" />
              Markdown
            </a>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <input
            id="input-essay-focus"
            value={customFocus}
            onChange={(e) => setCustomFocus(e.target.value)}
            placeholder={t.essayFocusPlaceholder}
            className="studio-input flex-1 min-w-[220px] px-3 py-1.5 text-xs"
          />
          <button
            id="btn-regenerate-essay"
            type="button"
            onClick={handleRegenerate}
            disabled={busy}
            className="studio-btn-primary px-4 py-1.5 text-xs flex items-center gap-1.5 cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${busy ? "animate-spin" : ""}`} />
            {busy ? t.generating : t.regenerateEssay}
          </button>
        </div>

        {err && (
          <div className="rounded-lg border border-[#e3b5a4] bg-[var(--accent-soft)] px-3 py-2 text-xs text-[#7c2d12]">
            {err}
          </div>
        )}

        {essay && (
          <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-[var(--border)] text-xs">
            <div className="flex items-center gap-2">
              {essay.validation.invalid_count === 0 ? (
                <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[var(--sage-soft)] text-[var(--sage)] font-medium">
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  {essay.validation.valid_count}/{essay.validation.total_citations} {t.barCitationsVerified}
                </span>
              ) : (
                <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[var(--brass-soft)] text-[var(--brass)] font-medium">
                  <AlertTriangle className="w-3.5 h-3.5" />
                  {essay.validation.valid_count}/{essay.validation.total_citations} {t.verifiedLabel} ({essay.validation.invalid_count} {t.flaggedLabel})
                </span>
              )}
              <span className="text-[var(--ink-muted)] font-mono">
                {essay.provider} · {essay.excerpts.length} {t.scoreExcerpts}
              </span>
            </div>

            {essay.sections.length > 0 && (
              <nav aria-label="Essay sections" className="flex flex-wrap gap-1.5">
                {essay.sections.map((sec) => (
                  <a
                    key={sec.id}
                    href={`#essay-${sec.id}`}
                    className="px-2 py-0.5 rounded bg-[var(--surface-warm)] text-[var(--ink-muted)] hover:text-[var(--ink)] text-[11px]"
                  >
                    {sec.title}
                  </a>
                ))}
              </nav>
            )}
          </div>
        )}
      </div>

      {/* Editorial Essay Sections with Inline SVG Score Excerpts */}
      {essay ? (
        <article className="studio-card p-6 sm:p-8 space-y-7">
          {essay.sections.map((sec) => {
            const excerpt = sec.excerpt_id ? excerptMap.get(sec.excerpt_id) : undefined;
            return (
              <section key={sec.id} id={`essay-${sec.id}`} className="space-y-3 scroll-mt-6">
                <h2 className="text-xl font-semibold text-[var(--ink)] border-b border-[var(--border)] pb-2">
                  {sec.title}
                </h2>
                <div className="space-y-2.5">
                  {renderSectionBody(sec.body_markdown, citeMap, onSeekToMeasure, inlineLabels)}
                </div>

                {excerpt && (
                  <figure className="mt-4 rounded-xl border border-[var(--border)] bg-[var(--surface-warm)] p-3 space-y-2">
                    <div className="flex items-center justify-between gap-2 text-xs px-1">
                      <span className="font-mono font-semibold text-[var(--ink)]">
                        {excerpt.caption}
                      </span>
                      <button
                        type="button"
                        onClick={() => onSeekToMeasure(excerpt.start_measure, excerpt.start_sec)}
                        className="inline-flex items-center gap-1 text-[var(--accent)] hover:underline font-mono cursor-pointer"
                      >
                        <Play className="w-3 h-3 fill-current" />
                        {t.playExcerpt} ({fmtClock(excerpt.start_sec)})
                      </button>
                    </div>
                    <div
                      onClick={() => onSeekToMeasure(excerpt.start_measure, excerpt.start_sec)}
                      className="rounded-lg bg-white border border-[var(--border)] p-2 overflow-x-auto cursor-pointer"
                      dangerouslySetInnerHTML={{ __html: excerpt.svg }}
                    />
                  </figure>
                )}
              </section>
            );
          })}
        </article>
      ) : (
        <div className="studio-card p-6 text-sm text-[var(--ink-muted)]">
          {t.essayWaiting}
        </div>
      )}
    </div>
  );
}
