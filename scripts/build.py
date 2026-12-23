#!/usr/bin/env python3
"""Baut Marschbuch-Noten (PDF + PNG, A5 quer) aus MusicXML-Quellen.

Aufruf:
    python scripts/build.py [--format a5-quer|a4-hoch|a4-quer] [--dpi 200] [--mehrere-seiten] [slug ...]

Ohne slug werden alle Stücke unter noten/ gebaut. Pro Stimme entsteht
einerseits ein reiner Stimm-PDF-Output, andererseits ein Booklet mit
Deckblatt (Drucksorte Marschbuchformat). Zusätzlich werden die Notenseiten
jeder Stimme als PNG nach build/<slug>/png/ geschrieben. Standardmäßig
werden alle Seiten verkleinert auf ein Blatt gesetzt (Notenblatt-Übersicht);
--mehrere-seiten liefert die Seiten einzeln.
"""

from __future__ import annotations

import argparse
import io
import math
import re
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
}


def lade_stueck(stueck_dir: Path) -> dict:
    with (stueck_dir / "stueck.toml").open("rb") as fh:
        return tomllib.load(fh)


def extrahiere_stimme(quelle: Path, stimme_id: str, titel: str, stimmen_name: str, ziel: Path) -> None:
    """Schreibt eine Einzel-Stimm-MusicXML-Datei (part-list nur mit dieser Stimme)."""
    src = ET.parse(quelle).getroot()
    out = ET.Element("score-partwise", {"version": src.get("version", "3.1")})
    work = ET.SubElement(out, "work")
    ET.SubElement(work, "work-title").text = titel
    ET.SubElement(out, "movement-title").text = f"{titel} — {stimmen_name}"
    ident = ET.SubElement(out, "identification")
    enc = ET.SubElement(ident, "encoding")
    ET.SubElement(enc, "software").text = "Noten/scripts/build.py"
    ET.SubElement(enc, "encoding-date").text = date.today().isoformat()
    part_list = ET.SubElement(out, "part-list")
    for sp in src.find("part-list").findall("score-part"):
        if sp.get("id") == stimme_id:
            # eigener Stimm-Name für den Notentext, Abkürzung entfällt
            sp.find("part-name").text = stimmen_name
            abbr = sp.find("part-abbreviation")
            if abbr is not None:
                sp.remove(abbr)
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


def komposit_eine_seite(seiten: list[str], format_name: str) -> str:
    """Setzt alle Seiten verkleinert auf ein Blatt (Übersichts-Notenblatt).

    Verovio 6.5 bringt kein Ein-Seiten-Layout (scale wirkt nur auf die
    Zeichenfläche); daher werden die Seiten-SVGs als verschachtelte
    <svg>-Elemente mit eigenem viewBox auf ein gemeinsames Blatt gesetzt.
    """
    breite, hoehe = FORMATE[format_name]
    w0, h0 = breite * 10, hoehe * 10  # Blattmaß in Verovio-Einheiten (0.1 mm)
    m = re.search(r'width="(\d+)px"\s+height="(\d+)px"', seiten[0])
    if not m:
        raise SystemExit(f"Seitenmaß nicht in der ersten Seite gefunden: {m}")
    w, h = int(m.group(1)), int(m.group(2))
    n = len(seiten)
    spalten = math.ceil(math.sqrt(n))
    zeilen = math.ceil(n / spalten)
    faktor = min(1 / spalten, 1 / zeilen)
    pw, ph = w * faktor, h * faktor
    # Raster mittig auf dem Blatt platzieren
    off_x = (w0 - spalten * pw) / 2
    off_y = (h0 - zeilen * ph) / 2
    teile = []
    for i, svg in enumerate(seiten):
        spalte, zeile = i % spalten, i // spalten
        x = off_x + spalte * pw
        y = off_y + zeile * ph
        kopf = re.sub(
            r'<svg\s+width="[^"]*"\s+height="[^"]*"',
            f'<svg x="{x:g}" y="{y:g}" width="{pw:g}" height="{ph:g}" '
            f'viewBox="0 0 {w} {h}"',
            svg,
            count=1,
        )
        teile.append(kopf)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{breite}mm" height="{hoehe}mm" '
        f'viewBox="0 0 {w0:g} {h0:g}">'
        f'<rect x="0" y="0" width="{w0:g}" height="{h0:g}" fill="white"/>'
        + "".join(teile)
        + "</svg>"
    )


def renderiere_seiten(musicxml: Path, format_name: str, eine_seite: bool = True) -> list[str]:
    """Ein SVG pro Seite (Verovio rechnet in 0.1 mm); mit eine_seite
    alle Seiten verkleinert auf einem Blatt."""
    breite, hoehe = FORMATE[format_name]
    tk = verovio.toolkit()
    tk.setOptions(
        {
            "pageWidth": int(breite * 10),
            "pageHeight": int(hoehe * 10),
            "pageMarginLeft": 60,
            "pageMarginRight": 60,
            "pageMarginTop": 55,
            "pageMarginBottom": 45,
            "scale": 90,  # kompaktere Notengröße fürs Marschbuch
            "spacingSystem": 2,  # engerer Abstand zwischen den Notenzeilen
            "adjustPageHeight": False,
            "svgTextAsPaths": True,  # Leipzig-Schrift ist nicht auf jedem System installiert
            "footer": "none",
        }
    )
    tk.loadData(musicxml.read_text(encoding="utf-8"))
    seiten = [tk.renderToSVG(seite) for seite in range(1, tk.getPageCount() + 1)]
    if eine_seite and len(seiten) > 1:
        return [komposit_eine_seite(seiten, format_name)]
    return seiten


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


def baue_stueck(stueck_dir: Path, format_name: str, dpi: int, mehrere_seiten: bool = False) -> list[Path]:
    stueck = lade_stueck(stueck_dir)
    slug = stueck_dir.name
    s = stueck["stueck"]
    out_dir = BUILD / slug
    erstellt: list[Path] = []
    tmp_dir = out_dir / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    booklet_teile: list[Path] = []
    for stimme in stueck["stimmen"]:
        name = stimme["name"]
        datei = stimme.get("datei", stimme["id"])
        single = tmp_dir / f"{datei}.musicxml"
        extrahiere_stimme(stueck_dir / "quelle.musicxml", stimme["id"], s["titel"], name, single)
        seiten = renderiere_seiten(single, format_name, eine_seite=not mehrere_seiten)
        single.unlink()
        part_pdf = out_dir / f"{datei}.pdf"
        svg_seiten_zu_pdf(seiten, part_pdf, format_name)
        erstellt.append(part_pdf)
        seiten_png = svg_seiten_zu_png(seiten, out_dir / "png", datei, format_name, dpi)
        erstellt.extend(seiten_png)
        cover_svg = deckblatt_svg(stueck, name, format_name)
        cover_pdf = tmp_dir / f"{datei}-deckblatt.pdf"
        svg_seiten_zu_pdf([cover_svg], cover_pdf, format_name)
        booklet = out_dir / f"marschbuch-{slug}-{datei}.pdf"
        heft_bauen([cover_pdf, part_pdf], booklet)
        erstellt.append(booklet)
        booklet_teile.append(part_pdf)
    if len(booklet_teile) > 1:
        sammlung = out_dir / f"marschbuch-{slug}-alle-stimmen.pdf"
        heft_bauen(booklet_teile, sammlung)
        erstellt.append(sammlung)
    return erstellt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--format", default="a5-quer", choices=sorted(FORMATE))
    parser.add_argument("--dpi", type=int, default=200, help="Auflösung der PNG-Ausgabe in dpi (Standard: 200)")
    parser.add_argument("--mehrere-seiten", action="store_true", help="Stück über mehrere Seiten verteilen (Standard: alles auf eine Seite)")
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
        for pdf in baue_stueck(stueck_dir, args.format, args.dpi, args.mehrere_seiten):
            print(f"erbaut: {pdf.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())