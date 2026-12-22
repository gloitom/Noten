# Noten — Marschbuch-Noten in Eigenregie

Notensatz-Repositorium: Musikstücke als MusicXML ablegen und als PDF im
**Marschbuchformat** (DIN A5 quer, 210 × 148 mm) setzen — kompakt, lesefreundlich
und druck-/heftfertig für den mobilen Einsatz (Marschbuch, Zug, Probe).

## Schnellstart

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/build.py            # alle Stücke
.venv/bin/python scripts/build.py <slug>     # nur ein Stück
```

Ergebnis liegt unter `build/<slug>/`:

| Datei | Inhalt |
| --- | --- |
| `<stimme>.pdf` | reine Stimm-Ausgabe, A5 quer |
| `marschbuch-<slug>-<stimme>.pdf` | Deckblatt + Stimm, A5 quer (Druck-/Heftsorte) |
| `marschbuch-<slug>-alle-stimmen.pdf` | alle Stimm-Ausgaben in einem Heft (nur ab 2 Stimmen) |

Format bei Bedarf wechseln: `--format a4-hoch` oder `a4-quer`
(Standard: `a5-quer` = Marschbuchformat).

## Druck

- **A5**: direkt drucken, Skalierung 100 % („tatsächliche Größe“).
- **A4 als Booklet**: 2 Seiten pro Seite spiegeln/duplex drucken und heften —
  die Ränder (6 mm) lassen sich mit dem Drucker zentrieren.
- Für Marschbuchhüllen (A5 quer) ohne Beschnitt ausgeben.

## Neues Stück anlegen

1. Ordner `noten/<slug>/` anlegen (slug = dateinamenfähig, kleingeschrieben).
2. Quelle als MusicXML-Datei `noten/<slug>/quelle.musicxml` ablegen
   (partweise, z. B. aus MuseScore exportiert: *Datei → Exportieren → MusicXML*).
3. `noten/<slug>/stueck.toml` schreiben:

```toml
[stueck]
titel = "Stücktitel"
untertitel = "Marsch"          # optional
komponist = "Name"             # optional
text = "Name"                  # optional
hinweis = "Rights-Hinweis"     # optional

[[stimmen]]
id = "P1"                      # part-id aus quelle.musicxml
name = "Flügelhorn / Trompete in B"   # Erscheint im Notenkopf und auf dem Deckblatt
datei = "tpt-flgh"             # Basisname der Ausgabedateien
```

4. Bauen: `.venv/bin/python scripts/build.py <slug>`
5. Ausgabe prüfen (siehe `AGENTS.md`, Abschnitt „Verifizieren“).

## Aufbau

```
noten/<slug>/          Quelle (MusicXML) + Stück-Konfiguration (TOML)
scripts/build.py       Extraktion, Satz (Verovio), PDF (cairosvg), Heft (pypdf)
build/                 Ausgabe — wird nicht committet
```

## Werkzeugkette

- [Verovio](https://verovio.humdrum.org/) — MusicXML → SVG (Notensatz)
- [CairoSVG](https://cairosvg.org/) — SVG → PDF in exakter Seitengröße
- [pypdf](https://pypdf.readthedocs.io/) — Deckblatt + Stimmen zum Heft zusammenfügen

## Quellen und Rechte

Erstes Stück: **„Dem Land Tirol die Treue“** (Florian Pedarnig, Text Sepp Pedarnig,
Mitte der 1950er; © 1985 EDiT). Quelle ist eine MusicXML-Edition von
[ScoreFlip/Roove Music](https://www.roovemusic.com/scoreflip/scores/dem-land-tirol-die-treue-florian-pedarnig),
gegen Struktur und Taktzahlen der offiziellen Fassung abgeglichen
(107 Takte, Trio-Modulation ab Takt 58). Die Transkription dient ausschließlich
dem privaten Gebrauch; eine kommerzielle oder öffentliche Verbreitung der Quelle
ist nicht zulässig.