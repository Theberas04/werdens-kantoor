#!/usr/bin/env python3
"""Build Werdens Kantoor's own app catalog.

Writes, all committed:

  crates/core/assets/werdens-catalog.toml              the four Werdens Media apps
  crates/core/assets/werdens-catalog.toml.sig          detached Ed25519 signature (base64)
  crates/core/assets/launcher-catalog-public-key.pem   Werdens Media's public key
  crates/core/assets/werdens-app-icons/<id>.png        each app's 128 px icon

Upstream's launcher fetched its catalog from github.com/Theberas04/werdens-kantoor and verified it
against Werdens Media's key. The fork has no hosted service, so the catalog is a
committed file instead — and it is signed with Werdens Media's own key, whose
private half lives OUTSIDE the repository (`~/.werdens-kantoor-catalog-key.pem`).
Only the public key is committed, so nothing in the fork trusts upstream.

Run:  python3 tools/catalog.py
"""

from __future__ import annotations

import base64
import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "crates" / "core" / "assets"
ICONS = ASSETS / "werdens-app-icons"
KEY = Path.home() / ".werdens-kantoor-catalog-key.pem"
PUB = ASSETS / "launcher-catalog-public-key.pem"
CATALOG = ASSETS / "werdens-catalog.toml"
SIG = ASSETS / "werdens-catalog.toml.sig"

# The catalog's records must satisfy `valid_record` in `hosted_catalog.rs`, which
# wants a non-empty `startup_wm_class` (the desktop entry's, `nl.werdensmedia.<id>`)
# and identifier-shaped `desktop_categories`.
DESKTOP_CATEGORIES = {
    "werdenstekst": ["Office", "WordProcessor"],
    "werdensreken": ["Office", "Spreadsheet"],
    "werdenspresentatie": ["Office", "Presentation"],
    "werdenspdf": ["Office", "Graphics"],
}

PUBLISHER = "Werdens Media"
# Werdens Media's brand colour, the same accent the apps carry.
COLOR = (46, 107, 255)
INK_LIGHT = (26, 91, 196)
INK_DARK = (127, 176, 255)

# (id, display name, tagline, headline, about, features)
APPS = [
    (
        "werdenstekst",
        "Werdens Tekst",
        "Tekstverwerking en documenten",
        "Het tekstprogramma dat je al kent.",
        "Opent en bewaart Word-documenten (.docx), met stijlen, tabellen, afbeeldingen en "
        "voetnoten, en exporteert naar PDF. Native, offline en van jou.",
        [
            ("Native venster", "Geen Electron en geen webbrowser: een snel native venster."),
            ("Echte Word-bestanden", "Leest en schrijft .docx zoals Word dat doet."),
            ("Nederlandstalig", "De hele interface is in het Nederlands."),
        ],
    ),
    (
        "werdensreken",
        "Werdens Reken",
        "Rekenbladen en gegevens",
        "Rekenbladen zonder gedoe.",
        "Opent en bewaart Excel-werkboeken (.xlsx), rekent met formules en functies, maakt "
        "draaitabellen en grafieken. Native, offline en van jou.",
        [
            ("Native venster", "Geen Electron en geen webbrowser: een snel native venster."),
            ("Echte Excel-bestanden", "Leest en schrijft .xlsx zoals Excel dat doet."),
            ("Nederlandstalig", "De hele interface is in het Nederlands."),
        ],
    ),
    (
        "werdenspresentatie",
        "Werdens Presentatie",
        "Presentaties en diavoorstellingen",
        "Presentaties die er meteen goed uitzien.",
        "Opent en bewaart PowerPoint-presentaties (.pptx), met dia's, notities, overgangen en "
        "een diavoorstelling op een tweede scherm. Native, offline en van jou.",
        [
            ("Native venster", "Geen Electron en geen webbrowser: een snel native venster."),
            ("Echte PowerPoint-bestanden", "Leest en schrijft .pptx zoals PowerPoint dat doet."),
            ("Nederlandstalig", "De hele interface is in het Nederlands."),
        ],
    ),
    (
        "werdenspdf",
        "Werdens PDF",
        "PDF lezen en bewerken",
        "PDF's lezen, invullen en ondertekenen.",
        "Leest, bewerkt, vult, ondertekent, vergelijkt en optimaliseert PDF-bestanden, haalt "
        "tekst eruit met OCR en exporteert naar andere formaten. Native, offline en van jou.",
        [
            ("Native venster", "Geen Electron en geen webbrowser: een snel native venster."),
            ("Bewerken en ondertekenen", "Vult formulieren in, zet een handtekening en vergelijkt versies."),
            ("OCR", "Haalt tekst uit scans, zonder het document te versturen."),
        ],
    ),
]

# Where each app's committed 128 px icon lives in its own fork, and the GitHub
# repo the launcher downloads its releases from (the repo keeps the hyphen; the
# machine id does not).
ICON_SOURCES = {
    "werdenstekst": Path("/home/hermes/werdens-tekst"),
    "werdensreken": Path("/home/hermes/werdens-reken"),
    "werdenspresentatie": Path("/home/hermes/werdens-presentatie"),
    "werdenspdf": Path("/home/hermes/werdens-pdf"),
}

REPOS = {
    "werdenstekst": "Theberas04/werdens-tekst",
    "werdensreken": "Theberas04/werdens-reken",
    "werdenspresentatie": "Theberas04/werdens-presentatie",
    "werdenspdf": "Theberas04/werdens-pdf",
}


def ensure_key() -> None:
    if KEY.exists():
        return
    subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519", "-out", str(KEY)], check=True)
    print(f"generated a new catalog signing key at {KEY} (keep it out of the repository)")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def toml_string(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def sync_icons() -> None:
    ICONS.mkdir(parents=True, exist_ok=True)
    for app_id, source in ICON_SOURCES.items():
        target = ICONS / f"{app_id}.png"
        origin = source / "assets" / "app-icon" / "hicolor" / "128x128" / "apps" / f"nl.werdensmedia.{app_id}.png"
        if origin.exists():
            target.write_bytes(origin.read_bytes())
        elif not target.exists():
            raise SystemExit(f"catalog: no icon for {app_id} (looked in {origin})")


def build_catalog() -> str:
    lines = [
        "# Werdens Kantoor catalog: the Werdens Media apps this launcher installs and updates.",
        "# Written by tools/catalog.py; signed with Werdens Media's key. Do not edit by hand.",
        "",
    ]
    for app_id, name, tagline, headline, about, features in APPS:
        icon = ICONS / f"{app_id}.png"
        lines += [
            "[[apps]]",
            f"id = {toml_string(app_id)}",
            f"name = {toml_string(name)}",
            f"tagline = {toml_string(tagline)}",
            f"color = [{COLOR[0]}, {COLOR[1]}, {COLOR[2]}]",
            f"ink_light = [{INK_LIGHT[0]}, {INK_LIGHT[1]}, {INK_LIGHT[2]}]",
            f"ink_dark = [{INK_DARK[0]}, {INK_DARK[1]}, {INK_DARK[2]}]",
            f"repo = {toml_string(REPOS[app_id])}",
            'former_ids = []',
            'former_names = []',
            'former_bundles = []',
            f'kind = "official"',
            f"publisher = {toml_string(PUBLISHER)}",
            f'bundle = "nl.werdensmedia.{app_id}"',
            # `valid_record` in hosted_catalog.rs pins this exact shape.
            f"icon_url = {toml_string(f'https://github.com/Theberas04/werdens-kantoor/launcher-app-icons/{app_id}-{sha256(icon)}.png')}",
            f"icon_sha256 = {toml_string(sha256(icon))}",
            f"startup_wm_class = {toml_string(f'nl.werdensmedia.{app_id}')}",
            "desktop_categories = [" + ", ".join(toml_string(c) for c in DESKTOP_CATEGORIES[app_id]) + "]",
            "",
            "[apps.details]",
            f"headline = {toml_string(headline)}",
            f"about = {toml_string(about)}",
            'platforms = "Linux"',
        ]
        for title, text in features:
            lines += ["[[apps.details.features]]", f"title = {toml_string(title)}", f"text = {toml_string(text)}"]
        lines.append("")
    return "\n".join(lines)


def write_build_rs() -> None:
    """Install the local-only catalog loader as `crates/core/build.rs`.

    Upstream's build script fetched a signed catalog over the network; the fork's reads the
    committed one. Keeping it in a template means re-running this script restores it, so an
    upstream merge can never quietly bring the fetch back.
    """
    template = ROOT / "tools" / "build_catalog.rs.tmpl"
    target = ROOT / "crates" / "core" / "build.rs"
    target.write_text(template.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")


def main() -> None:
    ensure_key()
    sync_icons()
    text = build_catalog()
    CATALOG.write_text(text, encoding="utf-8", newline="\n")
    write_build_rs()

    subprocess.run(
        ["openssl", "pkeyutl", "-sign", "-rawin", "-inkey", str(KEY), "-in", str(CATALOG), "-out", "/tmp/werdens-catalog.sig"],
        check=True,
    )
    signature = base64.b64encode(Path("/tmp/werdens-catalog.sig").read_bytes()).decode("ascii")
    SIG.write_text(signature + "\n", encoding="utf-8", newline="\n")

    subprocess.run(["openssl", "pkey", "-in", str(KEY), "-pubout", "-out", str(PUB)], check=True)
    print(f"catalog: {len(APPS)} apps, {len(text)} bytes, signature {len(signature)} chars")
    for app_id, name, *_ in APPS:
        print(f"  {app_id:20} {name:22} icon {sha256(ICONS / f'{app_id}.png')[:12]}")


if __name__ == "__main__":
    sys.exit(main())
