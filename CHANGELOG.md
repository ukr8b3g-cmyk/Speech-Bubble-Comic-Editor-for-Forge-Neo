# Changelog

## [1.3.1] - 2026-12-06

- Keep closely overlapping bubbles merged when enabling merge for a large bubble in another panel. The editor and Pillow export use a separate sampling grid for each merge scope.

## [1.3.0] - 2026-12-06

- Merge flagged overlapping bubbles on the same panel or page, with one outer outline and uniform opacity.
- Use the same bubble overlap rules in the editor and Pillow export.
- Draw page-scoped elements above panel borders in Comic Layout and select the front layer on click.
- Clear the stale preview on background removal model switch while preserving edited masks and offer confirmed setup of missing ONNX Runtime from the local Forge UI.
- Incorporate the work in #3 and #4 from @Blezigen.

## [1.2.0] - 2026-11-27

- Use InSPyReNet by default or select the existing isnet-anime model in the Background Removal dialog.
- Confirm a missing model's download on first use. Both models run locally and are available individually in Forge Settings.
- Clear the previous model's preview on switch so Apply uses the result from the selected model.

## [1.1.0] - 2026-10-24

### Added

- Manga Finish CPU processing with six presets, full-resolution preview/cache, three-workspace application, undo/redo and project persistence. Preserve original images and existing conversion modes. Use the Forge host libraries without new mandatory runtime packages.
- Verified installable release ZIP built with 7-Zip, SHA256SUMS.txt and a per-file RELEASE_BUILD.json manifest. Preserve previous releases and tags.

### Fixed

- Block saves, imports and cleanup until project initialization and image restoration succeed; provide retry after load failures.
- Fetch paired folder exports before mutation, preserve previous outputs and backup history, roll back ordinary I/O errors, and keep recovery paths visible on incomplete restoration.
- Add root-specific output URLs and reject ambiguous legacy paths to avoid opening a same-named file from another output root.
- Restore the saved image list and shared/separate trays when discarding edits; block discard during saves and include tray changes in dirty tracking.
- Preserve missing image references as placeholders through save/reload and allow re-uploading original content to restore files/registry entries.
- Align UI, API, diagnostic and changed browser asset versions to 1.1.0.

### Validation scope

- Exact-source Linux, Windows and Chromium CI is required before Release publication. Live Forge UI/GPU acceptance and crash/power-loss atomicity remain separate limits.

## [1.0.1] - 2026-10-19

### Fixed

- Stage composite and optional overlay outputs before touching existing files or backup generations. Retain original primary snapshots and roll back when backup rotation or installation fails; previous files remain untouched when encoding fails.
- Allocate sequential export filenames under the save lock to avoid concurrent collisions.
- Reject saved legacy layout documents whose outer JSON is not an object with HTTP 400; never overwrite a corrupt document during read.

### Included from post-v1.0 main

- Protect concurrent project saves and autosave retries against lost edits.
- Respect Forge Neo overlay and output directory settings in the project editor.
- Resolve custom SFX/stamp image URLs relative to the active Forge Neo origin.
- Maintain API/UI versions as 1.0.1, preserve existing project formats and legacy URLs.

### Validation scope

- Automated Linux/Windows Python, JavaScript and Chromium regression checks are the publication gate.
- This release does not assert completed on-device Windows Forge Neo acceptance or GPU/background-removal inference tests.
- Two separate filesystem outputs cannot be committed atomically under crashes or power loss; in-process failures use best-effort snapshot restoration.

## [1.0] - 2026-10-09

### Changed

- Use display version 1.0 and machine-readable API/build version 1.0.0.
- Localize SFX/stamp cards, tooltips, accessibility labels, favorites and default asset layer names by stable ID. The standard browser shows 190 SFX and 94 stamps.
- Preserve Japanese and English catalog names for search, and sort names using the selected UI language.
- Localize the empty Speech Bubbles My Presets help and save/export, image/font loading, discard/restore and Forge launcher notifications.
- Keep font-loading failures visible in the selected language until retry succeeds.
- Document installation, updates, project persistence, image export and the distinction between UI language and lettering in bundled artwork.

### Preserved and limits

- Existing asset images, IDs, user-entered text, custom names and saved project formats are unchanged. Most bundled SFX/stamp artwork contains Japanese lettering; English-language artwork production has not started.
- No mandatory runtime dependency was added. Quick Retouch, project storage and the Forge host integration retain their existing structure.
- Product validation: 85 Python tests, 23 Node core scripts and three browser smokes pass, including save/reload and PNG export. Actual Forge Neo host operation and GPU/background-removal inference were not revalidated for this release.

## Maintenance - 2026-09-24

- Share bounded request readers across JSON, image upload and multipart endpoints; oversized input returns 413, invalid JSON roots return 400.
- Stage new project metadata and publish a complete directory; clean up failed attempts without deleting an existing project.
- Accept the CR/LF permitted by image Data URL grammars while retaining strict Base64 validation. Check pixel limits before image allocation.
- Restore unreachable overlap/radiant bubble decoration drawing in the Pillow compatibility renderer.
- Separate shared asset catalogs from the lazy Pillow rendering path.
- Isolate legacy standalone assets under `web/legacy/`, retain historical HTTP URLs, and remove unused legacy launcher UI factories.
- Extract the current editor shell CSS/JavaScript without changing script order or project schemas.
- Add portable validation and Ubuntu/Windows/Chromium CI, expand API/storage/render regressions, and archive superseded documentation.
- This is a maintenance commit, not a new tagged release; the packaged version remains 0.7.10.

## [0.7.10] - 2026-08-09 (repository release commit)

### Added

- Four-Panel Manga panel images now expose non-destructive Edit Crop / Reset Crop controls in image Properties.
- Comic Layout panel images expose the same crop controls and persist crop rectangles per panel image.
- A shared crop overlay provides eight edge/corner handles, crop-box dragging, Reset, Apply, Cancel, Enter, and Escape without increasing the editor dock height.
- Four-Panel Manga and Comic Layout support crop entry from the Properties button, C key, and image double-click.

### Changed

- Cropped panel images are rendered from the selected source rectangle and then use the existing Cover / Contain, scale, and offset behavior.
- Assigning a new image to a panel resets that panel image crop to the full source image.
- The Single Image C-key route now requires the selected editor object itself to be an image instead of falling back to another visible image layer.
- Comic panel core files are now recorded as Forge-adapted files because panel crop state is persisted there.

### Fixed

- Crop editing is no longer limited to Single Image mode; Four-Panel Manga and Comic Layout panel images now retain and render non-destructive crop state.

## [0.7.9] - Included in 0.7.10

### Added

- Comic Panel Editor image layers now support non-destructive crop data, with Edit Crop / Reset Crop controls in image Properties.
- Crop mode can also be entered by double-clicking a selected image or pressing C, and shows a temporary Confirm / Cancel / Reset toolbar over the canvas.
- Multi-selection Properties now provides icon-only alignment and distribution controls for normal movable objects, including text, bubbles, SFX, stamps, and image layers.
- Alignment reference can be Selection Objects, the common Panel, or the Page. Alignment is available for 2+ editable objects; distribution for 3+.

### Changed

- Single Image replacement paths now use shared replacement behavior instead of keeping the dimensions of the first loaded image.
- When replacing the primary Single Image, an otherwise empty page automatically adopts the new image dimensions; an edited page asks whether to resize the canvas or preserve the current canvas.
- Explicit +Image remains an additive image-layer action while direct replacement, local drop/file replacement, and Forge source replacement use the replacement path.

### Fixed

- Replacing a portrait Single Image with a landscape image (or the reverse) no longer leaves the page canvas stuck at the previous aspect ratio when resize is selected or safe to perform automatically.
- Crop confirmation/reset and alignment/distribution are recorded as editor history operations for Undo / Redo.

## [0.7.8] - Included in 0.7.10

### Changed

- Quick Retouch checkboxes are visually standardized to 16 × 16 px while their label rows remain easy to click.
- Brush drawing color is kept inline with Size / Hardness / Opacity; Eraser hides the unused drawing-color control.
- Compare view is now a direct three-button control: None / Left-Right / Top-Bottom.
- Zoom controls are compact: Fit, minus, a narrow percentage selector, and plus.
- Magic Wand labels are shortened to Contiguous / Merged / AA with explanatory tooltips.
- Color Range uses clearer Set / + Add / − Exclude sampling and the actions “Confirm Selection” / “Clear Preview”.
- The permanently disabled Blend selector is removed from Layers until blend modes are implemented; layer opacity remains available.
- Forge selected-image import yields to the UI between acquisition, upload, and placement, prevents double clicks while busy, and batches image-tray/canvas refreshes to reduce stalls.

### Fixed

- Repeated image decoding during Comic / Comic Layout imports no longer triggers a tray render and full canvas render for every intermediate image; refresh happens after the batch.
- Quick Retouch cache/build identifiers are updated for 0.7.8.


## [0.7.7] - Included in 0.7.10

### Changed

- Quick Retouch now uses one current Selection Mask; the separate global Protection Range UI has been removed.
- The Selection panel is compact and Photoshop-like, with Select All, Deselect, Invert, Boundary / Mask / Hidden, feather, expand / contract, and Quick Mask.
- Quick Mask is toggled with Q; red overlay means outside the current selection, while Brush adds and Eraser subtracts.
- Selection tools are ordered Lasso, Rectangle, Magic Wand, Color Range and share New / Add / Subtract / Intersect options.
- Paint and Base Image no longer use a dedicated Properties panel; layer opacity is controlled in the Layers panel. Properties is reserved for adjustment layers and masks.
- Hue / Saturation, Saturation, Lightness, Brightness, and Contrast controls use visual gradient sliders; advanced H/S target sampling is collapsed by default.
- Quick Retouch image input now uses the same expandable source-picker pattern as Background Removal and Comic Conversion, including page/image candidates, drag and drop, and file selection.
- Selection history no longer stores the removed Protection mask and the history budget is raised to 32 steps / 512 MiB while retaining one history entry per stroke or completed control drag.

### Fixed

- Inverting the current selection now feeds the inverted mask directly into newly created adjustment layer masks without subtracting a second protection mask.
- Deselect and Color Range cancellation operate on the single current selection model, reducing cases where a hidden secondary mask made H/S scope appear reversed.

## [0.7.6] - Included in 0.7.10

### Fixed

- Undo and Redo snapshots now include selection display state, previous selection, Color Range preview/samples, Hue/Saturation sampler mode, brush colors, zoom, free pan, and comparison state
- Deselect and Ctrl+D now clear both the confirmed selection and any Color Range preview/samples, while Protection remains independent
- Escape cancels an active Color Range preview without destroying the previously confirmed selection
- Return to Start now restores a single immutable document snapshot instead of rebuilding only some canvases and layers
- Return to Start is undoable, so Undo restores the state immediately before the reset
- Inverting a selection before creating an adjustment layer copies the current inverted selection minus Protection into the new layer mask

### Changed

- “Hold for Original” is renamed to “Hold to View Before”
- Comparison is now selectable as none, left/right split, or top/bottom split
- The reset action is renamed to “Return to Start” and asks for confirmation before discarding edits
- History capacity is increased to 24 steps and 384 MiB while retaining bounded memory behavior
- Project Editor and Quick Retouch cache identifiers are updated for 0.7.6

## [0.7.5] - Included in 0.7.10

### Added

- Quick Retouch now includes an independent red Protection Mask that can be built from the current selection and subtracted from painting, erasing, and adjustment-layer masks
- Magic Wand options now include tolerance, contiguous selection, sampling the visible composite, and anti-aliasing
- Color Range now supports contiguous mode, visible-composite sampling, and distinct set/add/exclude sampler states with a purple preview
- Hue / Saturation adjustments can target Master, Reds, Yellows, Greens, Cyans, Blues, Magentas, or custom sampled hue ranges
- Quick Retouch restores the last active tool, editable target, selection display, floating-panel layout, normal window geometry, and maximized state

### Changed

- The former permanently locked Original layer is now an editable Base Image layer with visibility and lock toggles
- Base Image pixels can be painted or erased directly after unlock, while the source used by Page Images and hold-to-view Original remains available outside the editable layer
- Selection display now defaults to the blue/cyan mask overlay instead of boundary-only display
- New adjustment-layer masks are created from the effective selection after subtracting the Protection Mask
- Base Image can be duplicated into a paint layer, but cannot be deleted or moved out of its base position

### Fixed

- Selection and protection overlays remain visually distinct: confirmed selection is blue/cyan, Color Range preview is purple, and protected pixels are red
- Direct Base Image editing participates in Quick Retouch Undo / Redo snapshots together with visibility, lock state, and Protection Mask data

## [0.7.4] - 2026-08-06 (integration commit)

### Fixed

- Quick Retouch CSS and JavaScript now use a new cache key, and the Project Editor launch URL includes the build version
- Brush and Eraser outline overlay is attached inside the modal dialog top layer so it cannot be hidden behind the dialog
- Hand, Space-drag, and middle-mouse drag now move the canvas even when the fitted image is smaller than the workspace
- Pointer-centered wheel zoom preserves the edited canvas position while using the independent pan offset
- The Quick Retouch title and JavaScript API expose version 0.7.4 for runtime verification

## [0.7.3] - Included in 0.7.4

### Added

- Photoshop-style high-visibility Brush and Eraser outlines with center marks and actual on-canvas diameter
- Dedicated Eyedropper, Magic Wand, and Color Range sampler cursors, including add/exclude badges
- Live Shift / Alt / Shift+Alt feedback in selection mode buttons
- Blue-purple Color Range preview distinct from the normal blue selection overlay

### Changed

- Right-button horizontal brush resizing now updates the outline and nearby pixel-size HUD in real time
- Alt temporarily switches Brush or Eraser to the foreground-color Eyedropper without sharing Color Range sampler state
- Selection visualization can remain hidden while selection data is edited or replaced
- Pointer capture loss, cancellation, window blur, and out-of-window release now terminate brush sizing and painting states safely

## [0.7.2] - Included in 0.7.4

### Added

- Mouse-wheel zoom centered near the pointer in Quick Retouch
- Middle-mouse drag panning, in addition to the Hand tool and Space-drag
- Photoshop-style Quick Retouch shortcuts for Select All, Deselect, Reselect, Invert Selection, layer duplication, Fit, 100%, and zoom
- Tool-specific canvas cursors for Brush, Eraser, Hand, Pan, and Zoom
- High-visibility live brush outline while resizing with right-button horizontal drag

### Changed

- Quick Retouch Brush and Zoom tool icons are more recognizable
- The Hand and Zoom option hints now document wheel and middle-button operation
- The original image remains permanently protected as the non-destructive source layer

## [0.7.1] - Included in 0.7.4

### Added

- Quick Retouch dialog for small post-generation corrections without overwriting the source image
- Independent Selection panel with Select All, Deselect, Invert, Add, Subtract, Intersect, boundary, blue overlay, and hidden display modes
- Rectangle, freehand mouse Lasso, connected/non-contiguous Magic Wand, and sampled Color Range selection tools
- Paint layers with brush, eraser, eyedropper, size, hardness, opacity, and common color swatches
- Non-destructive Hue / Saturation, Brightness / Contrast / Gamma, and RGB channel Curves adjustment layers
- Per-adjustment grayscale masks copied from the current Selection Mask and editable with the mask brush
- Tone Curve control points, numeric Input / Output editing, five presets, histogram backdrop, and 256-value LUT rendering
- Single-canvas editing, hold-to-view Original, draggable split comparison, bounded Undo / Redo history, full-resolution PNG rendering, and Page Images integration
- Photoshop-like tool order, dynamic Tool Options bar, foreground/background color wells, red/blue brush cursor, right-drag brush resizing, Japanese/English UI, and regression tests

### Changed

- Quick Retouch now starts with Brush and Paint 1 instead of the Selection Mask
- Selection, Layers, and Properties are movable, resizable, collapsible floating panels inside the Editor window
- Paint, erase, and adjustment-mask strokes can be constrained by the current selection
- Processing a standalone external image into an empty Single Image workspace now preserves its source dimensions and aspect ratio
- Project image records now accept the `retouched` source kind
- Project settings are read from the public `/speech-bubble-forge/config` API
- The duplicate Editor-side Forge Settings button remains removed; settings are managed from Forge Neo

### Known initial limitations

- Quick Retouch sessions are flattened into a new project image when applied; editable retouch layers are not yet stored in the project file
- Clone Stamp, Healing Brush, blur/sharpen tools, gradients, and AI inpainting are not included in this initial version
- The injected Chromium harness passes, but full interaction testing must still be completed inside an actual Forge Neo installation

## [0.6.0] - Historical integration (no separate release date recorded)

### Added

- Speech Bubble Comic Editor project window with Single Image, 4-Panel Manga, and Comic workspaces
- Shared or per-workspace Image Tray with Forge gallery and local-file import
- Opt-in isnet-anime background-removal model download and Forge-hosted inference API
- Built-in kawaii and corner stamp assets in the app-style material accordions
- Japanese and English UI switching across the Project Editor, Properties, Layers, asset drawers, and tooltips
- Forge Settings sections for Appearance and the optional AI background-removal model
- Fifteen additional pink built-in SFX assets synchronized with the Desktop editor

### Changed

- Forge launch branding now uses Speech Bubble Comic Editor for Forge Neo, with Comic Panel Editor as the short UI name
- Background-removal and comic-conversion results are stored through the common project image route
- Project settings are managed from Forge Settings > Comic Panel Editor
- Page Images uses the full-width app-style accordion and starts collapsed
- New image layers start unlocked, and each asset drawer remembers its own width and section state
- Settings remain centralized in Forge Neo Settings > Comic Panel Editor

### Fixed

- Properties and Layers use movable floating panels in the Forge project editor
- Page Images changes participate in Undo and Redo
- External processing sources no longer inherit an unrelated image layer transform
- Projects with missing image files open in repair mode instead of failing completely

## [0.5.0] - Historical integration (no separate release date recorded)

### Added

- Layer-based Speech Bubble, Text, SFX, Comic Stamp, Frame, and Emphasis Lines editing
- Standalone local-image editing and per-image layout storage
- User Presets for PNG and static WebP assets
- Comic-page templates, split/merge dividers, a persistent multi-image tray, and dynamic dot halftone
- PNG, JPEG, WebP, and transparent Overlay PNG export
- Local Self Diagnostics

### Changed

- Export uses the Editor Canvas as the visual source and sends multipart binary data
- Settings are organized into User Presets, Export & Saving, Editor & Layout, and Cache & Diagnostics
- Vertical text uses grapheme-aware placement shared by Canvas and Pillow rendering

### Fixed

- Editor window reuse, reconnect, focus, and duplicate-launch handling
- User Preset style previews, replacement, rename, and retained asset references
- Export naming, dated folders, generation backups, and source-image overwrite prevention

The detailed development record is retained in [`docs/CHANGELOG_0.5.0.md`](docs/CHANGELOG_0.5.0.md). The release date remains unset until tag or Release publication is confirmed.
