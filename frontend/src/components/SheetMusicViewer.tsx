"use client";

import React, { useEffect, useRef, useState } from "react";
import { Download, Printer, Table2 } from "lucide-react";

import { api } from "@/lib/api";
import type { MusicalIR, NotationFormat, SheetMusicResult } from "@/lib/types";

interface SheetMusicViewerProps {
  projectId: string;
  analysis: MusicalIR;
  notationFormat: NotationFormat;
  onNotationFormatChange: (fmt: NotationFormat) => void;
  activeMeasure: number;
  currentTimeSec: number;
  onSeekToMeasure: (measureNum: number, startSec: number) => void;
  refreshNonce: number;
}

const FORMAT_OPTIONS: Array<{ id: NotationFormat; label: string }> = [
  { id: "western", label: "Western" },
  { id: "jianpu", label: "Jianpu (简谱)" },
  { id: "guitar_tab", label: "Guitar TAB" },
  { id: "dual_western_jianpu", label: "Dual: Western + Jianpu" },
  { id: "dual_western_tab", label: "Dual: Western + TAB" },
];

export default function SheetMusicViewer({
  projectId,
  analysis,
  notationFormat,
  onNotationFormatChange,
  activeMeasure,
  currentTimeSec,
  onSeekToMeasure,
  refreshNonce,
}: SheetMusicViewerProps) {
  const [sheet, setSheet] = useState<SheetMusicResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [showMeasureTable, setShowMeasureTable] = useState(false);
  const svgContainerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      setLoading(true);
      setErr(null);
      try {
        const res = await api.sheetMusic(projectId, notationFormat);
        if (!cancelled) setSheet(res);
      } catch (e) {
        if (!cancelled) {
          setErr(e instanceof Error ? e.message : "Unable to render sheet music");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [projectId, notationFormat, refreshNonce]);

  // Synchronize `.mv-active` classes directly on SVG measure & note elements for smooth 60fps feedback
  useEffect(() => {
    const container = svgContainerRef.current;
    if (!container || !sheet) return;

    const measures = container.querySelectorAll<SVGGElement>(".mv-measure");
    measures.forEach((el) => {
      const mNum = Number(el.getAttribute("data-measure-num"));
      if (mNum === activeMeasure) {
        el.classList.add("mv-active");
      } else {
        el.classList.remove("mv-active");
      }
    });

    const notes = container.querySelectorAll<SVGGElement>(".mv-note");
    notes.forEach((el) => {
      const t0 = Number(el.getAttribute("data-start-sec"));
      const t1 = Number(el.getAttribute("data-end-sec"));
      if (currentTimeSec >= t0 && currentTimeSec <= t1 && currentTimeSec > 0) {
        el.classList.add("mv-active");
      } else {
        el.classList.remove("mv-active");
      }
    });
  }, [sheet, activeMeasure, currentTimeSec]);

  const handleSvgClick = (e: React.MouseEvent<HTMLDivElement>) => {
    const target = e.target as Element | null;
    const measureGroup = target?.closest?.(".mv-measure");
    if (!measureGroup) return;
    const mNum = Number(measureGroup.getAttribute("data-measure-num"));
    const startSec = Number(measureGroup.getAttribute("data-start-sec"));
    if (!Number.isNaN(mNum) && !Number.isNaN(startSec)) {
      onSeekToMeasure(mNum, startSec);
    }
  };

  return (
    <div className="studio-card p-5 space-y-4">
      {/* Switcher + Exports Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-1.5" role="tablist" aria-label="Sheet music format">
          {FORMAT_OPTIONS.map((opt) => {
            const selected = opt.id === notationFormat;
            return (
              <button
                key={opt.id}
                id={`notation-btn-${opt.id}`}
                type="button"
                role="tab"
                aria-selected={selected}
                onClick={() => onNotationFormatChange(opt.id)}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors cursor-pointer ${
                  selected
                    ? "bg-[var(--ink)] text-[#faf7f2]"
                    : "bg-[var(--surface-warm)] text-[var(--ink)] border border-[var(--border)] hover:border-[var(--border-strong)]"
                }`}
              >
                {opt.label}
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          <a
            href={api.sheetMusicExportUrl(projectId, "print_html", notationFormat)}
            target="_blank"
            rel="noreferrer"
            className="studio-btn-secondary px-2.5 py-1.5 flex items-center gap-1.5"
            title="Open print-ready view to save PDF"
          >
            <Printer className="w-3.5 h-3.5" />
            PDF / Print
          </a>
          <a
            href={api.sheetMusicExportUrl(projectId, "svg", notationFormat)}
            className="studio-btn-secondary px-2.5 py-1.5 flex items-center gap-1"
          >
            <Download className="w-3.5 h-3.5" />
            SVG
          </a>
          <a
            href={api.sheetMusicExportUrl(projectId, "musicxml", notationFormat)}
            className="studio-btn-secondary px-2.5 py-1.5 flex items-center gap-1"
          >
            <Download className="w-3.5 h-3.5" />
            MusicXML
          </a>
          <a
            href={api.sheetMusicExportUrl(projectId, "midi", notationFormat)}
            className="studio-btn-secondary px-2.5 py-1.5 flex items-center gap-1"
          >
            <Download className="w-3.5 h-3.5" />
            MIDI
          </a>
        </div>
      </div>

      {/* Engraved Vector Score Canvas */}
      {err ? (
        <div className="rounded-lg border border-[#e3b5a4] bg-[var(--accent-soft)] px-4 py-3 text-xs text-[#7c2d12]">
          {err}
        </div>
      ) : loading && !sheet ? (
        <div className="studio-surface p-10 text-center text-sm text-[var(--ink-muted)]">
          Engraving vector score…
        </div>
      ) : sheet ? (
        <div className="space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[var(--ink-muted)]">
            <span>
              Click any measure to seek audio playback · Active:{" "}
              <strong className="font-mono text-[var(--accent)]">m.{activeMeasure}</strong>
            </span>
            <span className="font-mono">
              Engine: {sheet.engine}
              {sheet.chord_diagrams_count > 0
                ? ` · ${sheet.chord_diagrams_count} guitar chord diagrams`
                : ""}
            </span>
          </div>
          <div
            ref={svgContainerRef}
            onClick={handleSvgClick}
            className="rounded-xl border border-[var(--border)] bg-white p-3 sm:p-4 overflow-x-auto"
            dangerouslySetInnerHTML={{ __html: sheet.svg }}
          />
        </div>
      ) : null}

      {/* Optional Measure-by-Measure Reference Table */}
      <div className="pt-1 border-t border-[var(--border)]">
        <button
          type="button"
          onClick={() => setShowMeasureTable((v) => !v)}
          className="text-xs text-[var(--ink-muted)] hover:text-[var(--ink)] flex items-center gap-1.5 cursor-pointer"
        >
          <Table2 className="w-3.5 h-3.5" />
          {showMeasureTable ? "Hide bar-by-bar data table" : "Show bar-by-bar data table"}
        </button>

        {showMeasureTable && (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-[var(--border)] text-[var(--ink-muted)]">
                  <th className="py-2 pr-3 font-medium">Bar</th>
                  <th className="py-2 pr-3 font-medium">Time</th>
                  <th className="py-2 pr-3 font-medium">Chord</th>
                  <th className="py-2 pr-3 font-medium">Roman</th>
                  <th className="py-2 pr-3 font-medium">Western</th>
                  <th className="py-2 pr-3 font-medium">Jianpu</th>
                  <th className="py-2 font-medium">Guitar TAB</th>
                </tr>
              </thead>
              <tbody>
                {analysis.harmony.map((ch) => {
                  const note = analysis.tracks[0]?.notes.find((n) => n.measure === ch.measure);
                  const isActive = ch.measure === activeMeasure;
                  return (
                    <tr
                      key={ch.id}
                      onClick={() => onSeekToMeasure(ch.measure, ch.start_sec)}
                      className={`border-b border-[var(--border)] last:border-0 cursor-pointer ${
                        isActive ? "bg-[var(--accent-soft)]" : "hover:bg-[var(--surface-warm)]"
                      }`}
                    >
                      <td className="py-2 pr-3 font-mono font-medium">m.{ch.measure}</td>
                      <td className="py-2 pr-3 font-mono text-[var(--ink-muted)]">
                        {ch.start_sec.toFixed(1)}s
                      </td>
                      <td className="py-2 pr-3 font-mono font-semibold">{ch.symbol}</td>
                      <td className="py-2 pr-3 font-mono text-[var(--accent)]">
                        {ch.roman_numeral}
                      </td>
                      <td className="py-2 pr-3 font-mono">{note?.pitch_name ?? "—"}</td>
                      <td className="py-2 pr-3 font-mono">
                        {note?.jianpu ? `${note.jianpu.accidental}${note.jianpu.degree}` : "—"}
                      </td>
                      <td className="py-2 font-mono">
                        {note?.guitar_tab
                          ? `Str ${note.guitar_tab.string} · Fret ${note.guitar_tab.fret}`
                          : "—"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
