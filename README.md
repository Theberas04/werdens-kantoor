# Werdens Kantoor

> De hub van Werdens OS: installeert, start en werkt de Werdens Media-apps bij.

**Werdens Kantoor** is de centrale app van **Werdens OS**. Vanuit één venster open je
**Werdens Tekst**, **Werdens Reken**, **Werdens Presentatie** en **Werdens PDF**, zie je welke
versies je hebt, en krijg je een melding als er een nieuwe versie van een Werdens-app klaarstaat.

## Wat het is

Een native desktop-app (Rust + egui) met een startscherm met tegels per app en per bestandstype.
Werdens Kantoor:
- opent de juiste Werdens-app bij een `.docx`, `.xlsx`, `.pptx` of `.pdf`;
- **kijkt alleen naar de Werdens-releases op `Theberas04`** voor updates — nooit naar de upstream
  ArtCraft-servers;
- toont per app de versie, het icoon en de status.

Het is een fork van [ArtCraft Launcher](https://github.com/storytold/craft-launcher) (Apache-2.0,
© de Craft-bijdragers), afgetakt van commit `de9c273300c315be39caf2cccabe9d59a9b82e60`. Zie
[ATTRIBUTION.md](ATTRIBUTION.md) voor de volledige herkomst en licenties.

## Status

In ontwikkeling. De eigen app-catalogus (de vier Werdens-apps) en de eigen update-controle zijn de
eerste stap; de launcher haalt zijn catalogus upstream bij de build op van `getartcraft.com` en dat
vervang ik door een eigen, lokale catalogus.

## Bouwen

```bash
cargo build -p werdenskantoor --release
```

Op Debian/Ubuntu zijn `pkg-config`, `libasound2-dev` en een C/C++-compiler nodig.

## Huisstijl

Het icoon en het woordmerk zijn eigen werk van Werdens Media, getraceerd uit het Werdens
Media-logo, en worden gegenereerd met `tools/make_brand.py`. De rebrand zelf is reproduceerbaar
met `tools/rebrand.py` (idempotent).

## Licentie

MIT OR Apache-2.0. De eigen huisstijl is van Werdens Media; de rest van de code en assets komt van
ArtCraft Launcher — zie [ATTRIBUTION.md](ATTRIBUTION.md).
