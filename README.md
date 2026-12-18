<img src="app/assets/logo-256.png" alt="VoxNote logo" width="128" align="right">

# VoxNote — Local audio & video notes

A desktop app (Python + PySide6) that keeps notes for audio and video files on
the local machine. Transcription, translation, and optional speaker diarization
are the tools that help you write those notes, and they all run locally: media
files are never uploaded. It uses faster-whisper for transcription, Argos
Translate for translation, and optional PyAnnote for speaker diarization.
Optionally, **Generar notas de IA** turns a transcription into organized notes
through Google's Gemini API — the only step that goes online, and only when you
press the button. Validated on Windows with Python 3.14 and NVIDIA CUDA.

## Quick path

1. Clone the repository.
2. Create and activate a virtual environment:
   ```bash
   python -m venv .venv
   .venv\Scripts\activate        # Windows
   source .venv/bin/activate     # Linux / macOS
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Copy the configuration template (optional, most defaults work out of the box):
   ```bash
   copy .env.example .env        # Windows
   cp .env.example .env          # Linux / macOS
   ```
5. Run the app:
   ```bash
   python -m app.main
   ```
   On Windows you can also double-click `VoxNote.bat` (opens without a console window).

## Features

- Drag & drop media files (mp4, mkv, webm, mov, avi, m4v, mp3, wav, m4a, flac, ogg, aac, opus, wma)
- Transcribe (original language) or translate (default target: Spanish — configurable)
- Set a single slice on the timeslider to transcribe or translate only a fragment of a long file; it persists, and a run never consumes it
- Playback is bound to the slice: play enters it, the `⟳` control loops it or stops at its end, and seeking stays free anywhere on the line
- Optional speaker diarization with `[Hablante N]` labels; it must be explicitly enabled and requires `HF_TOKEN`
- Dual panes: original transcription + translation, persisted per file
- Freely editable multiline notes in both panes, autosaved per media file
- An always-visible **Notas** panel right of the file list: selecting a file shows its note and editing autosaves; the list is again a one-column registry, and the old popup editor is gone
- **Generar notas de IA** extracts, with Google's Gemini API (free tier for personal use; the base text is sent to Google), organized notes of **what the lead/interlocutor asks**: tasks, instructions, corrections, deadlines and expectations, ignoring background audio, and keeps them as a distinct `— Notas de IA —` block at the top of its notes
- Opt-in proportional `Sincronizar scroll` checkbox, enabled when the selected file has both transcription and translation
- Audio playback in the main window; video playback in a dedicated window with a video surface, play/pause, seek, and time display
- Per-file aliases, annotations, original/translated text, and timestamped segments
- Save results as TXT + SRT with timestamps
- Dark / light theme toggle; the preference persists across launches

## Using the app

### Add and organize files

Drag and drop supported media anywhere on the window. Each dropped file or folder
becomes a collapsible section: a single file opens its own section named after
the file, and a folder becomes one section named after the folder with every
supported media file inside (including nested folders). Drag files or folders
onto an existing section to add them there instead (the section expands so the
new files are visible). Every drop is reported in the status line. The
**＋ Añadir** button in the header offers `Añadir archivos…` and `Añadir carpeta…`
for when dragging is not handy. Sections are bold, can be collapsed and expanded,
and double-clicking one (or right-click → `Renombrar sección…`) renames it.
Removing the last file of a section removes the section as well.

Inside a section, double-click a file name, or use its context menu, to edit the
alias. The list keeps a single **Archivo** column: the play/pause icon on the
left, the alias next to it, and the per-file note lives in the **Notas** panel to
the right of the list. Right-click a file for `Cambiar alias…`, `Copiar ruta`,
and `Eliminar de la lista`.

Every pane in the workspace can be resized by dragging the dividers: list vs.
notes, transcription vs. translation, and the vertical divider that trades
height between the upper block (list, notes and run controls) and the text
panes below. Each divider shows a centered double arrow in its drag direction
(left/right on the vertical dividers, up/down on the horizontal one). No pane
can be collapsed to zero.

### Take notes and let the AI annotate

Select a row and the file's note appears in the **Notas** panel, right of the
list. It is a normal multiline editor: typing autosaves that file's annotation
(including a deliberate clear), and switching files swaps the content. There is
no popup window anymore — the panel is always on screen.

With a transcription (or translation) available, **Generar notas de IA** asks
Google's Gemini to extract, from the selected file's base text, organized notes
of **what the lead or interlocutor asks of you**: tasks, instructions,
corrections, deadlines and expectations — ignoring background audio and other
voices — and inserts them at the top of its note as a `— Notas de IA —` block.
The notes stream into the pane as they are written, so there is no blind wait.
The rest of the note lives under a `— Tus notas —` block and is never touched by
regenerating the AI notes. The feature needs a free API key from Google AI
Studio; without one it shows clear setup steps. The base text is sent to Google
(see [Privacy](#privacy)).

### Transcribe, translate, and diarize

Use **Transcribe** for the original language or **Translate** to fill both
panes. `Separar hablantes` is unchecked by default (`DIARIZE_SPEAKERS=false`).
Diarization is opt-in: enable it explicitly and set `HF_TOKEN`. When enabled,
grouped output uses the `[Hablante N]` label.

### Compare results and play media

The original transcription and translation remain in separate panes. The
unchecked-by-default `Sincronizar scroll` checkbox synchronizes their vertical
positions proportionally; it is available only when the selected file has both
transcription and translation.

Audio playback uses the main window, with a seek bar and elapsed/total time.
Video files open a dedicated window with a video surface, play/pause, seek, and
elapsed/total time controls; double-clicking the video image toggles play/pause.

### Mark a slice to transcribe or translate

Long recordings often only need a fragment. A media has **one slice**, drawn as a
shaded band over the seek bar of the audio player and of the video window, with a
`■>` start handle and a `<■` end handle. Drag either handle to set its edge. Drag
both back to the extremes and the slice is gone again, which is the same as never
having set one.

A run processes only that slice and timestamps the result against the **original**
file, so the generated SRT lines up with the full media. Translation uses the slice
the same way. With no slice the whole file is processed and behavior is unchanged.

A slice belongs to the media **currently loaded** — the one you hear — and persists
across restarts. **A run does not consume it.** The slice is your standing intent
for that media, not a one-shot ticket for a single execution: transcribe the same
slice twice and both runs cover the same fragment, instead of the second one
quietly widening to the whole file. That also applies to a failed run.

Playback is bound to the same slice. Pressing play enters it from its start, and
at the end playback either loops or returns to the start and pauses, depending on
the `⟳` control in the control row (audio) or in the video window. The loop is a
listening preference for this session and is never stored, so reopening a media
never plays it bounded. Seeking stays free: you can park the cursor anywhere on
the line, anywhere outside the slice.

The run itself follows the **selected** row in the list, while the slice geometry
follows the loaded media's duration. If those two differ — media A is loaded and
has a slice, but you have selected row B — the run falls back to the whole file
and the status bar names both files, instead of quietly processing a different
file than the one you sliced.

### Edit and export notes

Both result panes are freely editable multiline documents. Changes autosave per
selected media file, including an intentional empty pane, and are restored when
you switch media or reopen the app. The original inference text and timestamped
segments remain unchanged underneath the edited documents. If a new inference
would replace edited text, the app asks for confirmation; a failed run keeps the
notes.

Use **Guardar texto editado…** to export the current documents as UTF-8 TXT with
stable `TRANSCRIPCIÓN` and `TRADUCCIÓN` sections. **Guardar TXT + SRT…** remains
the separate export for the original timestamped base output.

### Persist and export

For each file, `data/items.json` stores its alias, annotation, original and
translated text, language metadata, timestamped segments with start/end times,
text, and optional speaker labels. Sections live in `data/media_groups.json`
(name and collapsed state), while each item points at its section by id; legacy
`items.json` files without sections migrate automatically, giving each existing
entry its own one-file section. It also stores optional edited transcript
and translation documents separately: a missing field means no edit, while an
empty string records a deliberate clear. Selecting a file restores the edited
panes when present, otherwise the original text. **Guardar TXT + SRT…** writes
timestamped TXT and SRT files; **Guardar texto editado…** writes only the current
edited documents. The dark/light theme choice is persisted through Qt settings
and restored on the next launch.

## Hardware notes

| Setup | What to do |
| --- | --- |
| **Windows + NVIDIA GPU (recommended)** | Install as-is. `requirements.txt` pins CUDA 13 wheels (`torch==2.14.0+cu130`); diarization runs on the GPU. |
| **CPU only / other platforms** | Edit `requirements.txt`: replace `+cu130` with `+cpu` on the three `torch*` lines and remove the `--extra-index-url` line. Transcriptions still work, just slower. |

`WHISPER_DEVICE=auto` uses CUDA when available and falls back to CPU otherwise.

## Configuration (`.env`)

| Variable | Default | Meaning |
| --- | --- | --- |
| `WHISPER_MODEL` | `large-v3-turbo` | Model size (`tiny`, `base`, `small`, `medium`, `large-v3`, `large-v3-turbo`) or a HF repo id |
| `WHISPER_DEVICE` | `auto` | `auto` \| `cpu` \| `cuda` |
| `WHISPER_COMPUTE_TYPE` | `auto` | `auto` \| `int8` \| `float16` \| `float32` |
| `WHISPER_BEAM_SIZE` | `5` | Beam search width |
| `TRANSLATE_TARGET_LANG` | `es` | Argos output language code |
| `HF_TOKEN` | *(empty)* | Hugging Face token required when speaker diarization is enabled |
| `DIARIZE_SPEAKERS` | `false` | Default state of the "Separar hablantes" checkbox; diarization is opt-in and requires `HF_TOKEN` when enabled |
| `GEMINI_API_KEY` | *(empty)* | Key from Google AI Studio used by **Generar notas de IA**; without it the button is disabled |
| `GEMINI_MODEL` | `gemini-flash-lite-latest` | Gemini model for **Generar notas de IA**. The default alias tracks the cheapest Flash-Lite release and fits the free tier; a stronger model (e.g. `gemini-flash-latest`) gives better notes for a few cents. A pinned version (e.g. `gemini-3.5-flash-lite`) works too, but Google retires old versions for new accounts |
| `GEMINI_TIMEOUT` | `120` | Per-call timeout (seconds) for the Gemini request |

An existing value in `.env` takes precedence over the code default.

## Speaker diarization (opt-in)

Speaker diarization is disabled by default: `DIARIZE_SPEAKERS` is `false`, and
the **Separar hablantes** checkbox must be enabled explicitly. Enabling it
requires `HF_TOKEN`.

The PyAnnote model is **gated** and requires a free Hugging Face account:

1. Create an account at <https://huggingface.co>.
2. Accept the model license: <https://huggingface.co/pyannote/speaker-diarization-3.1>.
3. Create a token at <https://huggingface.co/settings/tokens>.
4. Add it to your `.env`: `HF_TOKEN=hf_...`

When enabled, grouped output uses the `[Hablante N]` label. Without a token the
rest of the app works normally; enabling diarization shows a clear error with
these steps.

## First run notes

The first use may require internet access to download resources that are not
already cached:

- faster-whisper may download the configured Whisper model (`large-v3-turbo`,
  ~1.6 GB by default).
- Argos may update its package index and download the requested source-to-target
  language pair.
- PyAnnote may download its gated diarization model when diarization is enabled.

After the required resources are cached, transcription, translation, and
diarization run locally. **Generar notas de IA** is the exception: it needs
internet and a `GEMINI_API_KEY` each time it runs. `data/` (your media list) and
`.env` (your HF token and API key) stay local and are git-ignored — nothing is
shared with the repository.

## Privacy

Processing and media files stay local. Transcription, translation, and
diarization run on the machine, and media files are never uploaded. Network
access is limited to first-use resource retrieval (the faster-whisper model,
Argos's package index and language pair, and the PyAnnote model when diarization
is enabled) plus **Generar notas de IA**.

That one feature is online: pressing it sends the selected file's base text (the
translation, or the transcript when there is none) to Google's Gemini API, over
HTTPS, using your `GEMINI_API_KEY`. It does not send the media file. On the
**free tier Google may use the prompts to improve its products**; if the source
text is sensitive, do not use AI notes, or use a paid Gemini tier (paid-tier
data is not used for training). Without a key, the button is disabled and
everything else works exactly as before.

## Troubleshooting

- **CUDA wheels fail to install**: your Python must match the pinned torch
  build; see the instructions inside `requirements.txt` for the CPU fallback.
- **FFmpeg not found (PyAnnote)**: `app/main.py` adds Scoop's
  `ffmpeg-shared` to the path automatically; install it with
  `scoop install ffmpeg-shared` if missing.
- **Diarization errors**: check that `HF_TOKEN` is set and the license was
  accepted (steps above).