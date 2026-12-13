#!/usr/bin/env python3
"""Rebrand ArtCraft Launcher into Werdens Kantoor (Werdens Media).

Run from the repository root:  python3 tools/rebrand.py

The machine id is hyphen-free (`werdenskantoor`), not `werdens-kantoor`: the
hyphen breaks Rust crate paths (`artcraft_launcher_core` -> `werdens_kantoor_core`
is not what a hyphenated package name produces) and the i18n word-id syntax
(`module.camelCase`). The GitHub repo keeps the hyphen.

What it does, in order:
 1. protects the third-party names that must stay: the git dependencies under
    storytold/ (craft-libs, craft-ai-integrations, the egui / winit forks);
 2. points every upstream-owned URL at the fork's own repository;
 3. renames the brand: ArtCraft Launcher -> Werdens Kantoor, artcraft-launcher ->
    werdenskantoor, ArtCraft -> Werdens Media, ai.storyteller.<id> ->
    nl.werdensmedia.<id>, storytold -> Theberas04;
 4. restores the protected names;
 5. renames every file and directory whose name carries the brand;
 6. deletes the upstream ArtCraft artwork (the mark, the wordmark, the tray PNGs,
    the macOS DMG background) and upstream's catalog signing key;
 7. applies the post-patches: the app identity borrowed from craft-libs
    (`craft_update::suite::LAUNCHER`) becomes Werdens Media's own.

Idempotent: a second run reports 0 rewritten files and fails loud if any
upstream word survives outside a protected dependency.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SELF = Path(__file__).resolve()

OUR_REPO = "https://github.com/Theberas04/werdens-kantoor"
OUR_SLUG = "Theberas04/werdens-kantoor"

TEXT_SUFFIXES = {
    ".rs", ".toml", ".json", ".yml", ".yaml", ".md", ".html", ".css", ".rc",
    ".xml", ".ps1", ".sh", ".py", ".plist", ".entitlements", ".txt", ".in",
    ".gitattributes", ".gitignore", ".svg", ".mjs", ".js", ".ts", ".cfg",
    ".wxs", ".wxi", ".desktop", ".rev", ".nix", ".tmpl", ".tsv",
}

SKIP_DIRS = {".git", "target", "node_modules", ".cargo", "vendor"}

# These files name upstream on purpose and must NOT go through the replacement:
# the provenance and licence note has to keep the original author and repo.
# Hand-maintained.
SKIP_FILES = {
    SELF,
    ROOT / "ATTRIBUTION.md",
    ROOT / "NOTICE",
    ROOT / "LICENSE-MIT",
    ROOT / "LICENSE-APACHE",
    ROOT / "README.md",
}

# Third-party names that belong to somebody else and must survive untouched.
# Matches only the `storytold/` prefix when the repo behind it is NOT ours.
PROTECT_RE = re.compile(r"storytold/(?!craft-launcher\b)")
PROTECT_TOKEN = "\x01ST\x01"

# External package names that carry the brand but live in somebody else's repo.
# craft-libs' crates are all plain `craft-*` (none carries "artcraft"), so there
# is nothing to protect by name here — the storytold/ rule covers their origin.
PROTECT_EXACT: list[tuple[str, str]] = []

# Upstream's own addresses -> ours. Longest first.
URLS = [
    ("https://github.com/storytold/craft-launcher", OUR_REPO),
    ("https://getartcraft.com/apps/craft-launcher", OUR_REPO),
    ("https://getartcraft.com/launcher-catalog.toml", f"{OUR_REPO}/blob/main/crates/core/assets/werdens-catalog.toml"),
    ("https://getartcraft.com", OUR_REPO),
    ("https://discord.gg/artcraft", OUR_REPO),
    ("https://x.com/get_artcraft", OUR_REPO),
    ("https://www.instagram.com/officialartcraftstudios", OUR_REPO),
    ("https://www.linkedin.com/company/artcraft-ai", OUR_REPO),
    ("https://www.youtube.com/@OfficialArtcraftStudios", OUR_REPO),
    ("https://www.tiktok.com/@artcraft.studios", OUR_REPO),
    ("getartcraft.com", "github.com/Theberas04/werdens-kantoor"),
]

# A brand followed by an identifier continuation (`ArtCraftApi`) must not get a
# space in it: `Werdens MediaApi` is not a Rust enum variant. These run before
# RENAME, and only for the capitalised spellings — lowercase `artcraft_launcher`
# is handled by its own rule.
CAMEL_RES = [
    (re.compile(r"ArtCraft(?=[A-Za-z0-9_])"), "Werdensmedia"),
    (re.compile(r"Artcraft(?=[A-Za-z0-9_])"), "Werdensmedia"),
    # De zuster-apps waar de hub naar verwijst (`PdfCraftLinuxV1`, een afgeleide
    # enum-naam): ook daar mag geen spatie in vallen.
    (re.compile(r"WordCraft(?=[A-Za-z0-9_])"), "Werdenstekst"),
    (re.compile(r"GridCraft(?=[A-Za-z0-9_])"), "Werdensreken"),
    (re.compile(r"DeckCraft(?=[A-Za-z0-9_])"), "Werdenspresentatie"),
    (re.compile(r"PdfCraft(?=[A-Za-z0-9_])"), "Werdenspdf"),
]

RENAME = [
    # The hub's own name first: it contains the suite brand.
    ("ArtCraft Launcher", "Werdens Kantoor"),
    ("artcraft-launcher", "werdenskantoor"),
    ("artcraft_launcher", "werdenskantoor"),
    ("ARTCRAFT_LAUNCHER", "WERDENSKANTOOR"),
    # Bare `craft-launcher`: upstream's repo, directory and package names (CI
    # fixtures, the winget spec, an issue reference). After the three above, so
    # it never eats the tail of `artcraft-launcher`.
    ("craft-launcher", "werdens-kantoor"),
    ("ARTCRAFT", "WERDENSMEDIA"),
    ("ArtCraft", "Werdens Media"),
    # Identifier-shaped uses (`Artcraft` in a winget id, a local path).
    ("Artcraft", "WerdensMedia"),
    ("artcraft", "werdensmedia"),
    # De apps waar de hub naar verwijst: dezelfde vier die wij uitbrengen.
    ("WordCraft", "Werdens Tekst"),
    ("GridCraft", "Werdens Reken"),
    ("DeckCraft", "Werdens Presentatie"),
    ("PdfCraft", "Werdens PDF"),
    ("Craft App Suite", "Werdens Media-suite"),
    # Escaped form (`ai\\.storyteller\\.`) first, then the plain one.
    (r"ai\.storyteller\.", r"nl\.werdensmedia\."),
    ("ai.storyteller.", "nl.werdensmedia."),
    ("storyteller.ai", "werdens.nl"),
    ("storyteller", "werdensmedia"),
    # Upstream's own repo, before the bare `storytold` rule.
    ("storytold/craft-launcher", OUR_SLUG),
    # Upstream's company name and its signing identity (a different brand from
    # ArtCraft, so the rules above missed it). The full X.509 subject first.
    ("CN=Learning Machines Inc, O=Learning Machines Inc, L=Atlanta, S=Georgia, C=US",
     "CN=Werdens Media, O=Werdens Media, C=NL"),
    ("L=Atlanta, S=Georgia, C=US", "C=NL"),
    ("Learning Machines LLC", "Werdens Media"),
    ("Learning Machines Inc", "Werdens Media"),
    ("Learning Machines", "Werdens Media"),
    ("LearningMachinesInc", "WerdensMedia"),
    ("learningmachines", "werdensmedia"),
    ("storytold", "Theberas04"),
]

# Upstream's own artwork: gone from the fork. The three SVGs and the two tray
# PNGs the app embeds by path are regenerated by `tools/make_brand.py` (the guard
# below never deletes a file that already carries our mark).
DELETE = [
    "docs/brand/LICENSE-brand.txt",
    "docs/brand/werdensmedia-mark.svg",
    "docs/brand/werdensmedia-mark.png",
    "docs/brand/werdensmedia-mark-black.svg",
    "docs/brand/werdensmedia-mark-black.png",
    "docs/brand/werdensmedia-mark-64.png",
    "docs/brand/werdensmedia-mark-black-44.png",
    "docs/brand/werdensmedia-logo.svg",
    "docs/brand/werdensmedia-logo.png",
    "docs/brand/werdensmedia-logo-white.svg",
    "docs/brand/werdensmedia-logo-white.png",
    "docs/images",
    ".github/FUNDING.yml",
    # Upstream's app icon: every file of it, ours is regenerated.
    "assets/app-icon/werdenskantoor.icns",
    "assets/app-icon/werdenskantoor.ico",
    "assets/app-icon/werdenskantoor.svg",
    "assets/app-icon/werdenskantoor-1024.png",
    "assets/app-icon/LICENSE.txt",
    # Upstream's catalog trust anchor is NOT deleted: `tools/catalog.py` overwrites
    # it with Werdens Media's own public key (keeping the path means build.rs and
    # hosted_catalog.rs need no change there).
    # Upstream's macOS DMG artwork carries the ArtCraft mark.
    "packaging/macos/dmg",
]

# `tools/make_brand.py` stamps every file it writes with this sentinel (an SVG
# comment, a PNG text chunk). Anything carrying it is ours and must survive a
# re-run; a plain "Werdens Media" would not do, because the rename above puts
# that string into upstream's own files too.
OUR_MARKERS = (b"werdens-media-artwork",)


def _is_ours(p: Path) -> bool:
    try:
        raw = p.read_bytes()
    except OSError:
        return False
    return any(marker in raw for marker in OUR_MARKERS)


# Code that reaches into craft-libs for the upstream app identity cannot be
# renamed (craft-libs knows only the upstream apps): Werdens Media declares its
# own. Applied after the rename, so the "old" text is the already-renamed form.
POST_PATCHES = [
    (
        "pub use craft_update::self_update::{FINISH_FLAG, Install, PRETEND_VAR};",
        """pub use craft_update::self_update::{FINISH_FLAG, Install, PRETEND_VAR};

/// Werdens Kantoor's identity for the self-update check and the installed menu entries.
/// Werdens Media declares its own app here instead of borrowing a suite constant from the
/// external craft-libs, which only knows the upstream apps.
pub const UPDATE_APP: craft_update::app::App = craft_update::app::App {
    id: "werdenskantoor",
    name: "Werdens Kantoor",
    tagline: "Installeert en werkt de Werdens Media-apps bij",
    repo: "Theberas04/werdens-kantoor",
    former_ids: &[],
    former_names: &[],
    icon_png: None,
    accent: Some([0x41, 0xdb, 0xe9]),
    developer: "Werdens Media",
    bundle_id_override: Some("nl.werdensmedia.werdenskantoor"),
};""",
    ),
    ("craft_update::suite::LAUNCHER", "UPDATE_APP"),
    # De catalogus bevat onze vier apps; tests die `photocraft` opzochten vielen
    # om op een `None`. Ze gebruiken nu de eerste app die er wél is.
    ('CraftApp::by_id("photocraft").unwrap()', 'CraftApp::by_id("werdenstekst").unwrap()'),
    ('"photocraft.png"', '"werdenstekst.png"'),
]


def text_files() -> list[Path]:
    out = []
    for p in ROOT.rglob("*"):
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        if not p.is_file() or p in SKIP_FILES:
            continue
        if p.suffix.lower() in TEXT_SUFFIXES or p.name in {".gitattributes", ".gitignore"}:
            out.append(p)
    return out


def rewrite(text: str) -> str:
    text = PROTECT_RE.sub(PROTECT_TOKEN, text)
    for old, token in PROTECT_EXACT:
        text = text.replace(old, token)
    for old, new in URLS:
        text = text.replace(old, new)
    for pattern, repl in CAMEL_RES:
        text = pattern.sub(repl, text)
    for old, new in RENAME:
        text = text.replace(old, new)
    for old, token in PROTECT_EXACT:
        text = text.replace(token, old)
    text = text.replace(PROTECT_TOKEN, "storytold/")
    for old, new in POST_PATCHES:
        # Idempotent: a patch whose replacement is already there is done. Without
        # this the insert would land again on every run (the anchor line stays).
        if new in text:
            continue
        text = text.replace(old, new)
    return text


def rename_paths() -> int:
    renamed = 0
    paths = sorted((p for p in ROOT.rglob("*") if not any(x in SKIP_DIRS for x in p.parts)),
                   key=lambda p: len(p.parts), reverse=True)
    for p in paths:
        new = rewrite(p.name)
        if new == p.name:
            continue
        target = p.with_name(new)
        if target.exists():
            continue
        p.rename(target)
        renamed += 1
    return renamed


def main() -> None:
    changed = 0
    for path in text_files():
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raw = path.read_bytes()
            new = rewrite(raw.decode("latin-1")).encode("latin-1")
            if new != raw:
                path.write_bytes(new)
                changed += 1
            continue
        except OSError:
            continue
        new = rewrite(text)
        if new != text:
            path.write_text(new, encoding="utf-8")
            changed += 1

    renamed = rename_paths()

    removed = 0
    for rel in DELETE:
        p = ROOT / rel
        if not p.exists() or (p.is_file() and _is_ours(p)):
            continue
        shutil.rmtree(p) if p.is_dir() else p.unlink()
        removed += 1

    print(f"{changed} bestanden herschreven, {renamed} paden hernoemd, {removed} paden verwijderd")
    check()


UPSTREAM_WORDS = ("artcraft", "storyteller", "getartcraft", "craft-launcher", "learning machines", "learningmachines")
SOURCE_SUFFIXES = (".rs", ".toml", ".json", ".rc", ".md", ".yml", ".wxs", ".desktop", ".xml", ".py", ".sh", ".tsv")


def check() -> None:
    """Meldt wat de rebrand heeft laten liggen. Faalt met een melding, niet stil."""
    leftovers: list[str] = []
    for path in ROOT.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in SOURCE_SUFFIXES:
            continue
        posix = path.as_posix()
        if "/.git/" in posix or "/target/" in posix or "/vendor/" in posix or path in SKIP_FILES:
            continue
        if path.name == "rebrand.py":
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        # Protected dependency names (`storytold/craft-libs`, …) are allowed.
        cleaned = PROTECT_RE.sub("storytold/", text)
        low = cleaned.lower()
        for word in UPSTREAM_WORDS:
            if word in low:
                leftovers.append(f"{path.relative_to(ROOT)}: {word}")

    print(f"controle — nog upstream-woorden: {len(leftovers)}")
    for hit in leftovers[:25]:
        print(f"  {hit}")
    if leftovers:
        raise SystemExit("rebrand: upstream-woorden blijven staan; los ze op en draai opnieuw")


if __name__ == "__main__":
    main()
