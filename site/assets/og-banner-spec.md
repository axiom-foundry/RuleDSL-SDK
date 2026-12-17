# RuleDSL OpenGraph banner specification

The committed `og-banner.png` is exported from the editable, repository-native
[`og-banner.svg`](og-banner.svg). The SVG contains all shapes, colors and copy; it
does not load fonts, images or other resources from the network.

## Canvas and export

- Canvas: 1200 × 630 px, RGB using sRGB CSS colors, opaque PNG; an embedded ICC profile is not required.
- Keep all text inside a 96 px safe margin on every edge.
- Export at the exact canvas size; do not upscale a smaller raster.
- Verify legibility in a 600 × 315 px preview and with a centered 1.91:1 crop.

## Copy

Use exactly these three content lines, with no additional product or version claims.
The middle line may wrap at the documented canvas size:

```text
RuleDSL
Executable Business Policies
Deterministic · Versioned · Replayable
```

`RuleDSL` is the product identity. Do not use `SDK` as the dominant label.

## Visual direction

- Preserve the site's restrained dark identity.
- Background: `#0f1117`, with the source's subtle radial glows below 18% opacity.
- Primary text: `#eef0f6`.
- Pen and left rule: `#02aea6`. The light half of the pen uses `#79e3d5`.
- Supporting accent: `#5ddbd1`.
- Use the system `Segoe UI, Arial, sans-serif` stack without external fonts. The system fallback depends on the renderer.
- Left-align the copy on the source's simple grid. Use high contrast and generous spacing.
- Avoid diagrams, screenshots, tiny version text, performance claims, stock imagery,
  third-party logos and decorative elements that compete with the wording.

## Hierarchy

- `RuleDSL`: 52 px, bold, primary text next to the two-tone pen.
- `Executable Business Policies`: 78 px, bold, primary text, wrapped to two visual lines.
- `Deterministic · Versioned · Replayable`: 34 px, semibold, supporting accent.

## Export procedure

This version was exported on Linux with Inkscape 1.4 (e7c3feb100). Run the following from the repository root.

```sh
inkscape site/assets/og-banner.svg --export-width=1200 --export-filename=site/assets/og-banner.png
```

SHA-256 for the exported file in this environment

```text
0f650c477d80fed69ed7b82bf9a4bf4acdd645c117b0e31ed6311b7274bb31de
```

PNG bytes can differ with fonts, renderer and operating system. Verify the dimensions, opacity and safe area after export.

## Regeneration checklist

1. Edit `site/assets/og-banner.svg`; do not edit the PNG directly.
2. Export `site/assets/og-banner.png` at 1200 × 630 px with the documented command.
3. Confirm the raster is opaque and its copy matches the SVG.
4. Confirm the metadata URL in `site/index.html` still resolves under
   `https://ruledsl.com/assets/og-banner.png`.
5. Preview the export at 1200 × 630 and 600 × 315; check legibility and the 96 px
   source-canvas safe margin.
6. Record the renderer version and resulting SHA-256 in the pull request.
