# Design notes

Reading this as: a local audio workbench for people transcribing recordings, in a dark utility style, dial ENERGY 2 / RHYTHM 2 / MOTION 1.

- Dark theme: audio editing and waveform reading need low glare and clear contrast. The dark background is a working condition, not a decorative tech choice.
- Palette: neutral navy surfaces, teal for the active playhead and selection, indigo for secondary actions, pink for the playback marker. Status colors (green, amber, red) are used only for state.
- Type: Segoe UI Variable on Windows, with system fallbacks, because it is already installed and keeps the app offline. A monospace face is limited to timestamps, file codes and language codes.
- Layout: a two-column workbench. The left column holds upload, library and privacy notes. The right column keeps the media preview, waveform and transcript visible together so a selected range can be checked against the text.
- Elevation: shadows mark the main panels and the model dialog. They are not applied to every control.
- Motion: hover and progress transitions only. The progress bar moves only while work is active, and `prefers-reduced-motion` disables all motion.
- Controls: native buttons, selects and checkboxes, visible labels, keyboard focus outlines and 44 px touch targets on narrow screens.
- Empty, loading and error states: each panel has its own text for no media, no transcript, running work and failed work.
- Icons: hand-written SVG symbols for upload, audio, video, delete, play and models. No generic sparkle, star or robot icons.
