"""Western Staff SVG engraver powered by Verovio with measure sync IDs and geometry extraction."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from music_vibe.notation.models import MeasureBox, ScoreGeometry, SheetMusicResult
from music_vibe.notation.musicxml import export_musicxml_bytes
from music_vibe.theory.ir import MusicalIR

SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NS)


def _extract_coords_from_elem(elem: ET.Element) -> list[tuple[float, float]]:
    """Collect representative SVG coordinates inside a Verovio measure group."""
    pts: list[tuple[float, float]] = []
    for node in elem.iter():
        tag = node.tag.split("}")[-1]
        if tag in {"use", "rect", "text"}:
            x_s = node.attrib.get("x")
            y_s = node.attrib.get("y")
            if x_s and y_s:
                try:
                    pts.append((float(x_s), float(y_s)))
                except ValueError:
                    pass
        elif tag == "path" and "d" in node.attrib:
            # Parse M/L coordinate pairs from Verovio staff/barline paths
            for mx, my in re.findall(r"[ML]\s*(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)", node.attrib["d"]):
                pts.append((float(mx), float(my)))
    return pts


def _annotate_verovio_svg(svg_text: str, ir: MusicalIR) -> tuple[str, ScoreGeometry]:
    """Attach `data-measure-id`, click hitboxes, and compute MeasureBox sync geometry."""
    root = ET.fromstring(svg_text)

    viewbox = root.attrib.get("viewBox", "0 0 2100 1000").split()
    vb_w = float(viewbox[2]) if len(viewbox) == 4 else 2100.0
    vb_h = float(viewbox[3]) if len(viewbox) == 4 else 1000.0

    # Make SVG fluidly responsive inside Web UI & 4K Remotion containers
    root.attrib["width"] = "100%"
    root.attrib.pop("height", None)
    root.attrib["class"] = "mv-score-svg mv-western-svg"

    measure_by_num = {m.number: m for m in ir.timeline.measures}
    measure_boxes: list[MeasureBox] = []

    # Locate every <g class="measure ..."> emitted by Verovio in document order
    from music_vibe.notation.bars import bar_numbers

    bar_order = bar_numbers(ir)
    order_idx = 0
    for parent in root.iter():
        for child in list(parent):
            tag = child.tag.split("}")[-1]
            cls = child.attrib.get("class", "")
            if tag == "g" and "measure" in cls.split():
                measure_idx = (
                    bar_order[order_idx] if order_idx < len(bar_order) else order_idx + 1
                )
                system_idx = order_idx // 4
                order_idx += 1
                m_info = measure_by_num.get(measure_idx)
                start_sec = m_info.start_sec if m_info else 0.0
                end_sec = m_info.end_sec if m_info else start_sec + 2.0

                child.attrib["data-measure-id"] = f"m_{measure_idx}"
                child.attrib["data-measure-num"] = str(measure_idx)
                child.attrib["data-start-sec"] = str(start_sec)
                child.attrib["data-end-sec"] = str(end_sec)
                child.attrib["class"] = f"{cls} mv-measure"

                pts = _extract_coords_from_elem(child)
                if pts:
                    xs = [p[0] for p in pts]
                    ys = [p[1] for p in pts]
                    x0, x1 = min(xs), max(xs)
                    y0, y1 = min(ys) - 180.0, max(ys) + 180.0
                    w = max(x1 - x0, 120.0)
                    h = max(y1 - y0, 420.0)

                    # Insert a translucent interactive highlight rect at the back of the measure group
                    hit_rect = ET.Element(
                        f"{{{SVG_NS}}}rect",
                        {
                            "class": "mv-measure-bg",
                            "x": f"{x0:.1f}",
                            "y": f"{y0:.1f}",
                            "width": f"{w:.1f}",
                            "height": f"{h:.1f}",
                            "rx": "48",
                            "fill": "transparent",
                        },
                    )
                    child.insert(0, hit_rect)

                    measure_boxes.append(
                        MeasureBox(
                            measure=measure_idx,
                            start_sec=start_sec,
                            end_sec=end_sec,
                            x=round(x0, 1),
                            y=round(y0, 1),
                            width=round(w, 1),
                            height=round(h, 1),
                            system_index=system_idx,
                        )
                    )

    annotated_svg = ET.tostring(root, encoding="unicode")
    return annotated_svg, ScoreGeometry(width=vb_w, height=vb_h, measures=measure_boxes)


def render_western_svg(ir: MusicalIR, *, include_roman: bool = True) -> SheetMusicResult:
    """Engrave Western staff notation via Verovio with measure sync geometry."""
    from pathlib import Path

    import verovio

    xml_bytes = export_musicxml_bytes(ir, include_roman=include_roman)
    data_dir = str(Path(verovio.__file__).parent / "data")
    tk = verovio.toolkit(False)
    tk.setResourcePath(data_dir)
    tk.setOptions(
        {
            "pageWidth": 2100,
            "pageHeight": 6000,
            "adjustPageHeight": True,
            "scale": 42,
            "svgViewBox": True,
            "footer": "none",
            "header": "auto",
            "spacingSystem": 14,
            "spacingStaff": 10,
        }
    )
    tk.loadData(xml_bytes.decode("utf-8"))
    raw_svg = tk.renderToSVG(1)
    annotated_svg, geometry = _annotate_verovio_svg(raw_svg, ir)

    return SheetMusicResult(
        format="western",
        engine=f"verovio:{tk.getVersion()}",
        svg=annotated_svg,
        geometry=geometry,
    )
