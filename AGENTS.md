# AGENTS.md — Arbeitsregeln für dieses Repository

Zweck: Musikstücke als MusicXML pflegen und als PDF im Marschbuchformat
(A5 quer, 210 × 148 mm) bauen. Sprache des Projekts (Doku, Kommentare,
Commit-Subjects): **Deutsch**.

## Kommandos

```sh
.venv/bin/python scripts/build.py              # alle Stücke
.venv/bin/python scripts/build.py <slug>       # ein Stück
.venv/bin/python scripts/build.py --format a4-hoch   # Format wechseln
```

Ohne `.venv` nicht bauen: Abhängigkeiten stehen in `requirements.txt`
(verovio, cairosvg, pypdf), System-Pakete werden nicht angefasst.

## Layout und Regeln

- `noten/<slug>/quelle.musicxml` — kuratierte Quelle (MusicXML, partwise).
  Änderungen an der Quelle nur mit Begründung im Commit-Body (z. B. Entfernen
  von Transkriptions-Artefakten); Quell-URL und Rights-Hinweis in
  `README.md` bzw. `stueck.toml` dokumentieren.
- `noten/<slug>/stueck.toml` — `[stueck]` (titel Pflicht; untertitel,
  komponist, text, hinweis optional) und `[[stimmen]]` (id = part-id der
  Quelle, name = Anzeige im Notentext/Deckblatt, datei = Ausgabebasismname).
- `scripts/build.py` — einzige Pipeline; keine parallelen Build-Skripte.
- Formate via `--format`: das Defaultformat `a5-quer` schreibt auf die
  historischen Pfade; weitere Formate (z. B. `a4-quer`) nutzen dieselben
  Namen mit Suffix `-<format>` daneben.
- `.venv/` ist generiert und läuft über `.gitignore`; die Artefakte unter
  `build/` (PDF/PNG) sind Teil des Repos und werden mit committen.

## Pipeline (scripts/build.py)

1. `extrahiere_stimme` — Einzel-Stimm-MusicXML: part-list auf eine Stimme
   reduziert; `part-name`, `part-abbreviation`, work-/movement-title und
   Songtext-Silben (`note/lyric`) entfallen — keine Überschrift und kein
   Instrumententext im Notentext (das Deckblatt trägt die Titel).
2. `renderiere_seiten` — Verovio; Seitenmaß in **0.1 mm** (`pageWidth` 2100,
   `pageHeight` 1480), Ränder 2/2/5.5/4.5 mm (volle Blatbreite),
   `scale: 90`, `spacingSystem: 2` (engerer Abstand zwischen den
   Notenzeilen), `spacingLinear: 0.05` / `spacingNonLinear: 0.3`
   (verdichteter Satz: mehr Takte pro voller Zeile),
   `svgTextAsPaths: True` (Leipzig-Schrift fehlt auf Zielsystemen),
   `footer: "none"`.
3. `svg_seiten_zu_pdf` — CairoSVG; `output_width/height` **numerisch in
   CSS-Pixel** (mm / 25.4 * 96), keine Einheiten-Strings; Seiten werden mit
   pypdf zusammengeführt.
4. `heft_bauen` — Deckblatt (`deckblatt_svg`) vor die Stimm-Seiten.
5. `svg_seiten_zu_png` — dieselben Seiten-SVGs zusätzlich als PNG nach
   `build/<slug>/png/` (`<datei>-seite-NN.png`, eine Datei pro Seite;
   Auflösung via `--dpi`, Standard 200).

## Verifizieren (nach jeder Änderung an Quelle oder build.py)

1. `rm -rf build && .venv/bin/python scripts/build.py` läuft fehlerfrei.
   Verovio-Warnungen „Justification is highly compressed“ sind hinnehmbar.
2. Seitenmaß und Seitenzahl: `pdfinfo build/<slug>/<datei>.pdf` →
   595.276 × 419.528 pt (A5 quer) bei `a5-quer`; Booklet = Deckblatt + Seiten.
3. Sichtprobe: `pdftoppm -png -r 80 build/<slug>/marschbuch-….pdf /tmp/x` und
   erste + letzte Seite ansehen: Notentext lesbar, keine überlappenden
   Texte, keine Silben/Artefakte, letzte Seite mit Endbarlinie.

## Fallstricke (schon einmal teuer bezahlt)

- `verovio.renderToSVG(n)` rendert **eine** Seite — immer über
  `getPageCount()` schleifen.
- `cairosvg.svg2pdf(..., output_width="210mm")` explodiert mit
  „can't multiply sequence by non-int“; numerische Pixelwerte verwenden.
- Verovio-Optionen `header`/`footer` sind **Strings** (`"auto"`, `"none"`),
  keine Booleans.
- `tomllib`: `[[stimmen]]` landet als Schlüssel `"stimmen"` im Dict.
- MuseScore.com-Downloads und ScoreFlip-API nur mit Browser-Session bzw.
  `api.scoreflip.roovemusic.com` (nicht `scoreflip.…`) funktionieren.
- Verovio ≥ 6.5: `scale` verändert nur die Zeichenfläche, nicht das Layout —
  die Seitenzahl bleibt gleich. Auch verdichteter Satz kommt unter der
  Systemhöhen-Grenze nicht unter zwei Seiten A5-quer hinaus.

## Neues Stück

Checkliste: Ordner + `quelle.musicxml` + `stueck.toml` anlegen → bauen →
Verifizieren (siehe oben) → Commit mit slug im Subject (inkl. der
`build/`-Artefakte), z. B. `Neues Stück: Radetzky-Marsch`.