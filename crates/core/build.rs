#![deny(clippy::unwrap_used, clippy::expect_used, clippy::panic, clippy::unimplemented, clippy::todo, clippy::unreachable)]

//! Werdens Kantoor's own app catalog.
//!
//! Upstream fetched the catalog from github.com/Theberas04/werdens-kantoor at build time and verified it against
//! Werdens Media's Ed25519 key. The fork has no hosted service: the catalog is a committed file,
//! signed with Werdens Media's own key. Nothing here touches the network, and nothing trusts a
//! key Werdens Media does not own. `tools/catalog.py` writes every file this reads.

use std::error::Error;
use std::fmt::Write as _;
use std::path::{Path, PathBuf};
use std::{env, fs};

use base64::{Engine as _, engine::general_purpose::STANDARD};
use ed25519_dalek::{Signature, VerifyingKey, pkcs8::DecodePublicKey};
use serde::Deserialize;
use sha2::{Digest as _, Sha256};

const CATALOG_TOML: &str = include_str!("assets/werdens-catalog.toml");
const CATALOG_SIG: &str = include_str!("assets/werdens-catalog.toml.sig");
const PUBLIC_KEY_PEM: &str = include_str!("assets/launcher-catalog-public-key.pem");
/// The catalog's icons, committed beside it. Keyed by app id.
const ICONS_DIR: &str = "assets/werdens-app-icons";
const MAX_CATALOG_BYTES: usize = 1 << 20;
const MAX_SIGNATURE_BYTES: usize = 128;
const MAX_ICON_BYTES: usize = 256 << 10;

#[derive(Deserialize)]
struct Manifest {
    apps: Vec<App>,
}

#[derive(Deserialize)]
struct App {
    id: String,
    name: String,
    tagline: String,
    color: [u8; 3],
    ink_light: [u8; 3],
    ink_dark: [u8; 3],
    repo: String,
    former_repo: Option<String>,
    #[serde(default)]
    former_ids: Vec<String>,
    #[serde(default)]
    former_names: Vec<String>,
    kind: String,
    publisher: String,
    msi_publisher: Option<String>,
    bundle: Option<String>,
    #[serde(default)]
    former_bundles: Vec<String>,
    site: Option<String>,
    mac_team: Option<String>,
    mac_bundle_name: Option<String>,
    icon_url: String,
    icon_sha256: String,
    details: Option<Details>,
}

#[derive(Deserialize)]
struct Details {
    headline: String,
    about: String,
    platforms: String,
    #[serde(default)]
    features: Vec<Feature>,
    #[serde(default)]
    shots: Vec<Shot>,
}

#[derive(Deserialize)]
struct Feature {
    title: String,
    text: String,
}

#[derive(Deserialize)]
struct Shot {
    key: String,
    caption: String,
}

fn optional(s: &Option<String>) -> String {
    s.as_ref().map_or_else(|| "None".to_owned(), |v| format!("Some({v:?})"))
}

fn slice(items: &[String]) -> String {
    format!("&{items:?}")
}

fn verify_signature(bytes: &[u8], signature: &[u8], key: &VerifyingKey) -> Result<(), String> {
    if bytes.len() > MAX_CATALOG_BYTES || signature.len() > MAX_SIGNATURE_BYTES {
        return Err("catalog or signature exceeds byte limit".into());
    }
    let encoded = std::str::from_utf8(signature).map_err(|_| "signature is not UTF-8")?.trim();
    let decoded = STANDARD.decode(encoded).map_err(|_| "invalid base64 signature")?;
    let sig = Signature::from_slice(&decoded).map_err(|_| "invalid Ed25519 signature length")?;
    key.verify_strict(bytes, &sig).map_err(|_| "catalog signature does not match the pinned key".into())
}

fn sha256_hex(bytes: &[u8]) -> String {
    let digest = Sha256::digest(bytes);
    let mut out = String::with_capacity(64);
    for b in digest {
        let _ = write!(out, "{b:02x}");
    }
    out
}

/// The app's icon from the committed catalog assets, checked against its digest.
fn load_icon(app: &App) -> Result<Vec<u8>, Box<dyn Error>> {
    let path = Path::new(ICONS_DIR).join(format!("{}.png", app.id));
    let bytes = fs::read(&path).map_err(|e| format!("read {}: {e}", path.display()))?;
    if bytes.len() > MAX_ICON_BYTES {
        return Err(format!("{} exceeds {MAX_ICON_BYTES} bytes", path.display()).into());
    }
    if sha256_hex(&bytes) != app.icon_sha256 {
        return Err(format!("icon SHA-256 mismatch for {} in {}", app.id, path.display()).into());
    }
    Ok(bytes)
}

fn main() -> Result<(), Box<dyn Error>> {
    println!("cargo:rerun-if-changed=assets/werdens-catalog.toml");
    println!("cargo:rerun-if-changed=assets/werdens-catalog.toml.sig");
    println!("cargo:rerun-if-changed=assets/launcher-catalog-public-key.pem");
    println!("cargo:rerun-if-changed={ICONS_DIR}");

    let key = VerifyingKey::from_public_key_pem(PUBLIC_KEY_PEM)?;
    verify_signature(CATALOG_TOML.as_bytes(), CATALOG_SIG.as_bytes(), &key)?;

    let manifest: Manifest = toml::from_str(CATALOG_TOML)?;
    let out = PathBuf::from(env::var_os("OUT_DIR").ok_or("OUT_DIR missing")?);

    // The signed catalog itself, so the runtime can hand out the exact bytes it was built from.
    fs::write(out.join("catalog.toml"), CATALOG_TOML)?;
    fs::write(out.join("catalog.toml.sig"), CATALOG_SIG)?;

    let out_icons = out.join("app-icons");
    fs::create_dir_all(&out_icons)?;

    // Installer artwork uses the catalog's order, with no hard-coded app list.
    let installer_apps = manifest.apps.iter().filter(|app| app.kind == "official").map(|app| app.id.as_str()).collect::<Vec<_>>().join("\n");
    fs::write(out.join("installer-apps.txt"), installer_apps)?;
    let mut apps = format!("pub const SUITE: [CraftApp; {}] = [\n", manifest.apps.len());
    let count = manifest.apps.iter().filter(|a| a.details.is_some()).count();
    let mut details = format!("pub const DETAILS: [AppDetails; {count}] = [\n");
    let mut icons = String::from("fn bundled_app_icon_png(id: &str) -> Option<&'static [u8]> {\n    Some(match id {\n");

    for app in &manifest.apps {
        let kind = match app.kind.as_str() {
            "official" => "Official",
            "community" => "Community",
            _ => return Err(format!("unknown app kind for {}", app.id).into()),
        };
        let icon_bytes = load_icon(app)?;
        let icon_file = format!("{}.png", app.id);
        fs::write(out_icons.join(&icon_file), &icon_bytes)?;
        writeln!(icons, "        {:?} => include_bytes!(concat!(env!(\"OUT_DIR\"), \"/app-icons/{icon_file}\")),", app.id)?;

        writeln!(
            apps,
            "CraftApp {{ id: {:?}, name: {:?}, tagline: {:?}, color: {:?}, ink_light: {:?}, ink_dark: {:?}, repo: {:?}, former_repo: {}, former_ids: {}, former_names: {}, kind: AppKind::{kind}, publisher: {:?}, msi_publisher: {}, bundle: {}, former_bundles: {}, site: {}, mac_team: {}, mac_bundle_name: {} }},",
            app.id,
            app.name,
            app.tagline,
            app.color,
            app.ink_light,
            app.ink_dark,
            app.repo,
            optional(&app.former_repo),
            slice(&app.former_ids),
            slice(&app.former_names),
            app.publisher,
            optional(&app.msi_publisher),
            optional(&app.bundle),
            slice(&app.former_bundles),
            optional(&app.site),
            optional(&app.mac_team),
            optional(&app.mac_bundle_name)
        )?;
        if let Some(d) = &app.details {
            write!(
                details,
                "AppDetails {{ id: {:?}, headline: {:?}, about: {:?}, platforms: {:?}, features: &[",
                app.id, d.headline, d.about, d.platforms
            )?;
            for f in &d.features {
                write!(details, "feature({:?}, {:?}),", f.title, f.text)?;
            }
            write!(details, "], shots: &[")?;
            for s in &d.shots {
                write!(details, "shot({:?}, {:?}),", s.key, s.caption)?;
            }
            writeln!(details, "] }},")?;
        }
    }
    apps.push_str("];\n");
    details.push_str("];\n");
    icons.push_str("        _ => return None,\n    })\n}\n");

    fs::write(out.join("catalog.rs"), apps)?;
    fs::write(out.join("details.rs"), details)?;
    fs::write(out.join("app_icons.rs"), icons)?;
    Ok(())
}
