#!/usr/bin/env python3
"""Baut Marschbuch-Noten (PDF + PNG, A5 quer) aus MusicXML-Quellen.

Aufruf:
    python scripts/build.py [--format a5-quer|a4-hoch|a4-quer|230x190.9] [--dpi 200] [slug ...]

Ohne slug werden alle Stücke unter noten/ gebaut. Pro Stimme entsteht
einerseits ein reiner Stimm-PDF-Output, andererseits ein Booklet mit
Deckblatt (Drucksorte Marschbuchformat). Zusätzlich werden die Notenseiten
jeder Stimme als PNG nach build/<slug>/png/ geschrieben. Der Satz ist
verdichtet (spacingLinear/spacingNonLinear, volle Blatbreite), damit die
Notenzeilen so viele Takte wie nötig auf einer Zeile tragen.
"""

from __future__ import annotations

import argparse
import io
import sys
import tomllib
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

import cairosvg
import verovio
from pypdf import PdfReader, PdfWriter

REPO = Path(__file__).resolve().parent.parent
NOTEN = REPO / "noten"
BUILD = REPO / "build"

# Formate in mm (Breite, Höhe)
FORMATE = {
    "a5-quer": (210.0, 148.0),  # Marschbuchformat
    "a4-hoch": (210.0, 297.0),
    "a4-quer": (297.0, 210.0),
    # Ein-Blatt-Format mit Seitenverhältnis 0,83 (Höhe/Breite, quer):
    # Breite in 0,5-mm-Schritten gesucht (229,5 mm -> noch zwei Seiten)
    "230x190.9": (230.0, 190.9),
}


def lade_stueck(stueck_dir: Path) -> dict:
    with (stueck_dir / "stueck.toml").open("rb") as fh:
        return tomllib.load(fh)


def extrahiere_stimme(quelle: Path, stimme_id: str, ziel: Path) -> None:
    """Schreibt eine Einzel-Stimm-MusicXML-Datei (part-list nur mit dieser Stimme).

    Ohne Überschrift und ohne Instrumententext im Notentext: work-/
    movement-title und part-name entfallen; das Deckblatt trägt die Titel.
    """
    src = ET.parse(quelle).getroot()
    out = ET.Element("score-partwise", {"version": src.get("version", "3.1")})
    ident = ET.SubElement(out, "identification")
    enc = ET.SubElement(ident, "encoding")
    ET.SubElement(enc, "software").text = "Noten/scripts/build.py"
    ET.SubElement(enc, "encoding-date").text = date.today().isoformat()
    part_list = ET.SubElement(out, "part-list")
    for sp in src.find("part-list").findall("score-part"):
        if sp.get("id") == stimme_id:
            # kein Instrumententext im Notentext: Name und Abkürzung entfallen
            for tag in ("part-name", "part-abbreviation"):
                el = sp.find(tag)
                if el is not None:
                    sp.remove(el)
            part_list.append(sp)
            break
    else:
        raise SystemExit(f"Stimme {stimme_id!r} nicht in {quelle}")
    for part in src.findall("part"):
        if part.get("id") == stimme_id:
            # Instrumental-Stimme: Textsilben der Quelle entfallen
            for note in part.iter("note"):
                for lyric in note.findall("lyric"):
                    note.remove(lyric)
            out.append(part)
            break
    ET.indent(out, space="  ")
    ziel.write_bytes(ET.tostring(out, encoding="utf-8", xml_declaration=True))


def renderiere_seiten(musicxml: Path, format_name: str) -> list[str]:
    """Ein SVG pro Seite (Verovio rechnet in 0.1 mm)."""
    breite, hoehe = FORMATE[format_name]
    tk = verovio.toolkit()
    tk.setOptions(
        {
            "pageWidth": int(breite * 10),
            "pageHeight": int(hoehe * 10),
            "pageMarginLeft": 20,  # volle Blatbreite für die Notenzeilen
            "pageMarginRight": 20,
            "pageMarginTop": 55,
            "pageMarginBottom": 45,
            "scale": 90,  # kompaktere Notengröße fürs Marschbuch
            "spacingSystem": 2,  # engerer Abstand zwischen den Notenzeilen
            "spacingLinear": 0.05,  # verdichteter Satz: volle Zeile, mehr Takte
            "spacingNonLinear": 0.3,
            "adjustPageHeight": False,
            "svgTextAsPaths": True,  # Leipzig-Schrift ist nicht auf jedem System installiert
            "footer": "none",
        }
    )
    tk.loadData(musicxml.read_text(encoding="utf-8"))
    return [tk.renderToSVG(seite) for seite in range(1, tk.getPageCount() + 1)]


def svg_seiten_zu_pdf(seiten: list[str], pdf: Path, format_name: str) -> None:
    breite, hoehe = FORMATE[format_name]
    pdf.parent.mkdir(parents=True, exist_ok=True)
    # cairosvg rechnet in CSS-Pixel (96 px = 1 inch), keine Einheiten-Strings
    writer = PdfWriter()
    for svg in seiten:
        puffer = cairosvg.svg2pdf(
            bytestring=svg.encode("utf-8"),
            output_width=breite / 25.4 * 96,
            output_height=hoehe / 25.4 * 96,
        )
        writer.append(io.BytesIO(puffer))
    with pdf.open("wb") as fh:
        writer.write(fh)


def svg_seiten_zu_png(seiten: list[str], ziel_dir: Path, prefix: str, format_name: str, dpi: int) -> list[Path]:
    """Rasterisiert die Seiten-SVGs als PNG (eine Datei pro Seite)."""
    breite, hoehe = FORMATE[format_name]
    # cairosvg rechnet in CSS-Pixel; dpi = Pixel pro Zoll (25,4 mm)
    breite_px = breite / 25.4 * dpi
    hoehe_px = hoehe / 25.4 * dpi
    ziel_dir.mkdir(parents=True, exist_ok=True)
    erstellt: list[Path] = []
    for nr, svg in enumerate(seiten, start=1):
        png = ziel_dir / f"{prefix}-seite-{nr:02d}.png"
        cairosvg.svg2png(
            bytestring=svg.encode("utf-8"),
            output_width=breite_px,
            output_height=hoehe_px,
            write_to=str(png),
        )
        erstellt.append(png)
    return erstellt


def deckblatt_svg(stueck: dict, stimmen_name: str, format_name: str) -> str:
    breite, hoehe = FORMATE[format_name]
    s = stueck["stueck"]
    y = hoehe * 0.38
    texte = [
        (s.get("titel", ""), 11, y),
        (s.get("untertitel", ""), 6.5, y + 12),
        (stimmen_name, 6, hoehe * 0.62),
        (" · ".join(filter(None, [s.get("komponist"), s.get("text") and f"Text: {s['text']}"])), 5, hoehe * 0.72),
        (f"Marschbuchformat · {FORMATE[format_name][0]:.0f} × {FORMATE[format_name][1]:.0f} mm", 4, hoehe * 0.90),
    ]
    ts = "".join(
        f'<text x="{breite/2}" y="{y}" font-family="DejaVu Sans, sans-serif" '
        f'font-size="{groesse}" font-weight="{"bold" if groesse >= 10 else "normal"}" '
        f'text-anchor="middle">{escape(t)}</text>'
        for t, groesse, y in texte if t
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{breite}mm" height="{hoehe}mm" '
        f'viewBox="0 0 {breite} {hoehe}">'
        f'<rect x="0" y="0" width="{breite}" height="{hoehe}" fill="white"/>'
        f"{ts}</svg>"
    )


def escape(t: str) -> str:
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def heft_bauen(teile: list[Path], ziel: Path) -> None:
    writer = PdfWriter()
    for teil in teile:
        for page in PdfReader(teil).pages:
            writer.add_page(page)
    ziel.parent.mkdir(parents=True, exist_ok=True)
    with ziel.open("wb") as fh:
        writer.write(fh)


def baue_stueck(stueck_dir: Path, format_name: str, dpi: int) -> list[Path]:
    stueck = lade_stueck(stueck_dir)
    slug = stueck_dir.name
    s = stueck["stueck"]
    out_dir = BUILD / slug
    # Defaultformat bleibt auf den historischen Pfaden; weitere Formate
    # schreiben mit Suffix daneben
    suffix = "" if format_name == "a5-quer" else f"-{format_name}"
    erstellt: list[Path] = []
    tmp_dir = out_dir / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    booklet_teile: list[Path] = []
    for stimme in stueck["stimmen"]:
        name = stimme["name"]
        datei = stimme.get("datei", stimme["id"])
        single = tmp_dir / f"{datei}.musicxml"
        extrahiere_stimme(stueck_dir / "quelle.musicxml", stimme["id"], single)
        seiten = renderiere_seiten(single, format_name)
        single.unlink()
        part_pdf = out_dir / f"{datei}{suffix}.pdf"
        svg_seiten_zu_pdf(seiten, part_pdf, format_name)
        erstellt.append(part_pdf)
        seiten_png = svg_seiten_zu_png(seiten, out_dir / "png", f"{datei}{suffix}", format_name, dpi)
        erstellt.extend(seiten_png)
        cover_svg = deckblatt_svg(stueck, name, format_name)
        cover_pdf = tmp_dir / f"{datei}-deckblatt.pdf"
        svg_seiten_zu_pdf([cover_svg], cover_pdf, format_name)
        booklet = out_dir / f"marschbuch-{slug}-{datei}{suffix}.pdf"
        heft_bauen([cover_pdf, part_pdf], booklet)
        erstellt.append(booklet)
        booklet_teile.append(part_pdf)
    if len(booklet_teile) > 1:
        sammlung = out_dir / f"marschbuch-{slug}-alle-stimmen{suffix}.pdf"
        heft_bauen(booklet_teile, sammlung)
        erstellt.append(sammlung)
    return erstellt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--format", default="a5-quer", choices=sorted(FORMATE))
    parser.add_argument("--dpi", type=int, default=200, help="Auflösung der PNG-Ausgabe in dpi (Standard: 200)")
    parser.add_argument("slug", nargs="*", help="nur diese Stücke bauen (Standard: alle)")
    args = parser.parse_args()

    stuecke = sorted(d for d in NOTEN.iterdir() if d.is_dir())
    if args.slug:
        stuecke = [d for d in stuecke if d.name in args.slug]
        fehlt = set(args.slug) - {d.name for d in stuecke}
        if fehlt:
            parser.error(f"unbekannte slug(s): {', '.join(sorted(fehlt))}")
    if not stuecke:
        parser.error("keine Stücke gefunden")

    for stueck_dir in stuecke:
        for pdf in baue_stueck(stueck_dir, args.format, args.dpi):
            print(f"erbaut: {pdf.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())