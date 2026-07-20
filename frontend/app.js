const POLL_INTERVAL_MS = 1200;
const NOTE_NAMES = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"];
const BLACK_PITCH_CLASSES = new Set([1, 3, 6, 8, 10]);
const PIANO_ROW_HEIGHT = 14;
// Extra width the per-frame highlight canvas keeps beyond the viewport, so fast
// scrolling can't outrun it between two frames.
const HIGHLIGHT_MARGIN = 200;
// Listening mode: seconds of upcoming notes visible above the keyboard.
const LISTEN_LOOKAHEAD_S = 3;
// Wheel scrub while a key-press is held: curtain pixels moved per scrolled
// pixel — below 1 so the song pulls through at half the scroll speed.
const LISTEN_SCRUB_GAIN = 0.5;
const SUPPORTED_EXTENSIONS = new Set([".m4a", ".mp3", ".wav"]);
const SECTION_COLORS = [
  { bg: "rgba(46, 166, 146, 0.26)", border: "#2ea692", text: "#eafff9" },
  { bg: "rgba(238, 176, 78, 0.28)", border: "#eeb04e", text: "#fff5dc" },
  { bg: "rgba(222, 95, 92, 0.26)", border: "#de5f5c", text: "#ffe9e7" },
  { bg: "rgba(103, 145, 219, 0.28)", border: "#6791db", text: "#edf3ff" },
  { bg: "rgba(139, 196, 91, 0.24)", border: "#8bc45b", text: "#f0ffe8" },
  { bg: "rgba(198, 121, 186, 0.24)", border: "#c679ba", text: "#ffeefa" },
];

const CHORD_STRIP_HEIGHT = 34;
const MIN_CHORD_LENGTH_S = 0.1;
// Root spellings accepted by the chord inspector; covers both enharmonic spellings so
// detected labels (PC_NAMES uses C#/Eb/F#/Ab/Bb) and hand-typed ones keep their spelling.
const CHORD_ROOTS = ["C", "C#", "Db", "D", "D#", "Eb", "E", "F", "F#", "Gb", "G", "G#", "Ab", "A", "A#", "Bb", "B"];
// value = suffix appended to the root when building a label; the detected vocabulary
// (maj, m, dim, aug, 6, m6, 7, maj7, m7, m7b5) comes first, then common extensions.
const CHORD_QUALITIES = [
  { value: "maj", text: "maj" },
  { value: "m", text: "min" },
  { value: "7", text: "7" },
  { value: "maj7", text: "maj7" },
  { value: "m7", text: "m7" },
  { value: "m7b5", text: "m7b5" },
  { value: "dim", text: "dim" },
  { value: "dim7", text: "dim7" },
  { value: "aug", text: "aug" },
  { value: "6", text: "6" },
  { value: "m6", text: "m6" },
  { value: "9", text: "9" },
  { value: "maj9", text: "maj9" },
  { value: "m9", text: "m9" },
  { value: "11", text: "11" },
  { value: "13", text: "13" },
  { value: "sus2", text: "sus2" },
  { value: "sus4", text: "sus4" },
  { value: "7sus4", text: "7sus4" },
  { value: "add9", text: "add9" },
  { value: "mMaj7", text: "minMaj7" },
  { value: "7b9", text: "7b9" },
  { value: "7#9", text: "7#9" },
  { value: "7#11", text: "7#11" },
  { value: "alt", text: "alt" },
  { value: "5", text: "5" },
];
// Scale kinds as the engine spells them in labels ("E minor pentatonic").
const SCALE_KINDS = [
  { value: "major", text: "major" },
  { value: "natural_minor", text: "natural minor" },
  { value: "major_pentatonic", text: "major pentatonic" },
  { value: "minor_pentatonic", text: "minor pentatonic" },
  { value: "blues", text: "blues" },
  { value: "dorian", text: "dorian" },
  { value: "mixolydian", text: "mixolydian" },
];

// Spellings people actually type, mapped onto the canonical suffixes above. Checked
// case-sensitively first (M7 = maj7, m7 = minor 7), then lowercased.
const CHORD_QUALITY_ALIASES = {
  "": "maj",
  "maj": "maj",
  "major": "maj",
  "M": "maj",
  "M7": "maj7",
  "M9": "maj9",
  "Δ": "maj7",
  "Δ7": "maj7",
  "m": "m",
  "min": "m",
  "minor": "m",
  "-": "m",
  "7": "7",
  "dom7": "7",
  "maj7": "maj7",
  "ma7": "maj7",
  "maj9": "maj9",
  "m7": "m7",
  "min7": "m7",
  "-7": "m7",
  "m7b5": "m7b5",
  "min7b5": "m7b5",
  "ø": "m7b5",
  "ø7": "m7b5",
  "dim": "dim",
  "°": "dim",
  "o": "dim",
  "dim7": "dim7",
  "°7": "dim7",
  "o7": "dim7",
  "aug": "aug",
  "+": "aug",
  "6": "6",
  "maj6": "6",
  "m6": "m6",
  "min6": "m6",
  "9": "9",
  "m9": "m9",
  "min9": "m9",
  "11": "11",
  "13": "13",
  "sus2": "sus2",
  "sus4": "sus4",
  "sus": "sus4",
  "7sus4": "7sus4",
  "add9": "add9",
  "mmaj7": "mMaj7",
  "minmaj7": "mMaj7",
  "7b9": "7b9",
  "7#9": "7#9",
  "7#11": "7#11",
  "alt": "alt",
  "7alt": "alt",
  "5": "5",
};

const state = {
  analysisId: null,
  audioUrl: null,
  canPersist: false,
  detectedTimelines: null,
  dirty: false,
  duration: 0,
  pollTimer: null,
  playheadTime: 0,
  requestToken: 0,
  result: null,
  selectedPill: null,
  multiSelection: null,
  pillClipboard: null,
  pillDrag: null,
  snapTimes: [],
  displayedPitches: [],
  rollGeometry: null,
  undoStack: [],
  lastSnapshot: null,
  suppressUndoCapture: false,
  pixelsPerSecond: 24,
  pinchBasePps: null,
  zoomRenderFrame: null,
  playheadFrame: null,
  playheadLoopActive: false,
  smoothClock: null,
  listeningMode: false,
  listeningGeometry: null,
  playKeysMode: false,
  syncWatchdog: null,
  annotateMode: false,
  noteEditMode: false,
  selectedNoteIndex: null,
  noteDrag: null,
  annotationDraft: null,
  annotationDrag: null,
  selectedAnnotationIndex: null,
  waveSurfer: null,
};

// One config per editable pill row under the piano roll.
const PILL_TRACKS = {
  chord: {
    field: "chord_track",
    strip: () => el.pianoChordStrip,
    rowLabel: "chords",
    noun: "Chord",
    defaultLength: 2,
    defaultLabel: "Chord",
  },
  scale: {
    field: "scale_track",
    strip: () => el.pianoScaleStrip,
    rowLabel: "scales",
    noun: "Scale",
    defaultLength: 4,
    defaultLabel: "Scale",
  },
  section: {
    field: "form_sections",
    strip: () => el.pianoSectionStrip,
    rowLabel: "sections",
    noun: "Section",
    defaultLength: 8,
    defaultLabel: "Section",
  },
};

const el = {
  addChordButton: document.querySelector("#addChordButton"),
  addScaleButton: document.querySelector("#addScaleButton"),
  addSectionButton: document.querySelector("#addSectionButton"),
  annotateToggle: document.querySelector("#annotateToggle"),
  noteEditToggle: document.querySelector("#noteEditToggle"),
  analysisFileInput: document.querySelector("#analysisFileInput"),
  annotationStatus: document.querySelector("#annotationStatus"),
  chooseButton: document.querySelector("#chooseButton"),
  compactToggle: document.querySelector("#compactToggle"),
  dropZone: document.querySelector("#dropZone"),
  engineHelp: document.querySelector("#engineHelp"),
  engineSelect: document.querySelector("#engineSelect"),
  hintsInput: document.querySelector("#hintsInput"),
  listenToggle: document.querySelector("#listenToggle"),
  listeningCanvas: document.querySelector("#listeningCanvas"),
  listeningChord: document.querySelector("#listeningChord"),
  listeningChordBox: document.querySelector("#listeningChordBox"),
  listeningScale: document.querySelector("#listeningScale"),
  listeningScaleBox: document.querySelector("#listeningScaleBox"),
  listeningView: document.querySelector("#listeningView"),
  playKeysToggle: document.querySelector("#playKeysToggle"),
  referenceSelect: document.querySelector("#referenceSelect"),
  fileInput: document.querySelector("#fileInput"),
  formInput: document.querySelector("#formInput"),
  noPianoState: document.querySelector("#noPianoState"),
  openAnalysisButton: document.querySelector("#openAnalysisButton"),
  overallKeyInput: document.querySelector("#overallKeyInput"),
  overallNotesInput: document.querySelector("#overallNotesInput"),
  playPauseButton: document.querySelector("#playPauseButton"),
  pianoKeys: document.querySelector("#pianoKeys"),
  pillRowRail: document.querySelector("#pillRowRail"),
  pianoRollCanvas: document.querySelector("#pianoRollCanvas"),
  pianoRollPanel: document.querySelector(".piano-roll-panel"),
  pianoRollHighlight: document.querySelector("#pianoRollHighlight"),
  dragGuideStart: document.querySelector("#dragGuideStart"),
  dragGuideEnd: document.querySelector("#dragGuideEnd"),
  pianoRollPlayhead: document.querySelector("#pianoRollPlayhead"),
  pianoRollScroll: document.querySelector("#pianoRollScroll"),
  pianoRollStage: document.querySelector("#pianoRollStage"),
  progressFill: document.querySelector("#progressFill"),
  results: document.querySelector("#results"),
  refreshSavedButton: document.querySelector("#refreshSavedButton"),
  saveCorrectionsButton: document.querySelector("#saveCorrectionsButton"),
  savedAnalysisList: document.querySelector("#savedAnalysisList"),
  selectedFileName: document.querySelector("#selectedFileName"),
  statusDetail: document.querySelector("#statusDetail"),
  statusPanel: document.querySelector("#statusPanel"),
  statusTitle: document.querySelector("#statusTitle"),
  timeReadout: document.querySelector("#timeReadout"),
  uploadPanel: document.querySelector("#uploadPanel"),
  uploadPanelBody: document.querySelector("#uploadPanelBody"),
  uploadToggle: document.querySelector("#uploadToggle"),
  uploadToggleLabel: document.querySelector("#uploadToggleLabel"),
  waveform: document.querySelector("#waveform"),
  exportAnalysisButton: document.querySelector("#exportAnalysisButton"),
  pianoChordStrip: document.querySelector("#pianoChordStrip"),
  pianoScaleStrip: document.querySelector("#pianoScaleStrip"),
  pianoSectionStrip: document.querySelector("#pianoSectionStrip"),
  chordInspector: document.querySelector("#chordInspector"),
  chordInspectorTitle: document.querySelector("#chordInspectorTitle"),
  chordRootSelect: document.querySelector("#chordRootSelect"),
  chordQualitySelect: document.querySelector("#chordQualitySelect"),
  chordLabelInput: document.querySelector("#chordLabelInput"),
  chordDeleteButton: document.querySelector("#chordDeleteButton"),
  rootField: document.querySelector("#rootField"),
  qualityField: document.querySelector("#qualityField"),
  scaleKindField: document.querySelector("#scaleKindField"),
  scaleKindSelect: document.querySelector("#scaleKindSelect"),
  undoButton: document.querySelector("#undoButton"),
};

// Everything the user can edit, captured for undo.
const UNDO_FIELDS = ["chord_track", "melody_track", "scale_track", "form_sections", "roll_annotations", "overall_key", "form", "overall_notes", "notes", "note_events"];
const UNDO_STACK_LIMIT = 50;

function editSnapshot() {
  if (!state.result) {
    return null;
  }
  const snapshot = {};
  for (const field of UNDO_FIELDS) {
    snapshot[field] = JSON.parse(JSON.stringify(state.result[field] ?? null));
  }
  return snapshot;
}

function resetUndoHistory() {
  state.undoStack = [];
  state.lastSnapshot = editSnapshot();
  updateUndoButton();
}

function updateUndoButton() {
  el.undoButton.disabled = state.undoStack.length === 0;
}

function undoLastEdit() {
  if (!state.undoStack.length || !state.result) {
    return;
  }
  const previous = state.undoStack.pop();
  state.suppressUndoCapture = true;
  for (const field of UNDO_FIELDS) {
    state.result[field] = JSON.parse(JSON.stringify(previous[field]));
  }
  state.selectedPill = null;
  state.selectedAnnotationIndex = null;
  el.chordInspector.hidden = true;
  renderSummary(state.result);
  markAnnotationsDirty("Undid last edit.");
  state.suppressUndoCapture = false;
  updateUndoButton();
}

function init() {
  bindUploadControls();
  bindPlaybackControls();
  bindWorkspaceControls();
  bindChordInspector();
  bindSummaryInputs();
  exposeDebugSurface();
  loadTranscriptionEngines();
  loadSavedAnalyses();
  resumeAnalysisFromUrl();
}

async function loadTranscriptionEngines() {
  try {
    const catalog = await requestJson("/api/transcription-engines");
    const previous = el.engineSelect.value;
    el.engineSelect.replaceChildren();
    for (const engine of catalog.engines || []) {
      const option = document.createElement("option");
      option.value = exactText(engine.id);
      option.textContent = engine.available
        ? exactText(engine.label)
        : `${exactText(engine.label)} (download required)`;
      option.disabled = !engine.available;
      el.engineSelect.append(option);
    }
    const options = Array.from(el.engineSelect.options);
    const selectable = options.find((option) => !option.disabled && option.value === previous);
    const defaultOption = options.find((option) => !option.disabled && option.value === exactText(catalog.default));
    const firstAvailable = options.find((option) => !option.disabled);
    el.engineSelect.value = selectable ? previous : (defaultOption || firstAvailable || options[0])?.value || "";
    const selected = (catalog.engines || []).find((engine) => engine.id === el.engineSelect.value);
    el.engineHelp.textContent = selected?.description || "Choose the transcription model for new uploads.";
    el.engineSelect.addEventListener("change", () => {
      const item = (catalog.engines || []).find((engine) => engine.id === el.engineSelect.value);
      el.engineHelp.textContent = item?.description || "Choose the transcription model for new uploads.";
    });
  } catch (_error) {
    el.engineHelp.textContent = "Using the default transcription model.";
  }
}

function resumeAnalysisFromUrl() {
  const analysisId = new URLSearchParams(window.location.search).get("analysis");
  if (!analysisId || !/^[a-f0-9]{32}$/i.test(analysisId)) {
    return;
  }
  openSavedAnalysis(analysisId, { updateUrl: false });
}

function openSavedAnalysis(analysisId, { updateUrl = true } = {}) {
  clearPollTimer();
  state.requestToken += 1;
  state.analysisId = analysisId;
  state.audioUrl = `/api/analyses/${analysisId}/audio`;
  state.canPersist = true;
  state.result = null;
  state.duration = 0;
  state.playheadTime = 0;
  el.results.hidden = true;
  if (updateUrl) {
    window.history.replaceState({}, "", `?analysis=${analysisId}`);
  }
  setStatus("processing", "Opening analysis", analysisId.slice(0, 8), 0.1);
  pollAnalysis(state.requestToken);
}

function bindUploadControls() {
  el.chooseButton.addEventListener("click", () => el.fileInput.click());
  el.fileInput.addEventListener("change", () => {
    const file = el.fileInput.files?.[0];
    if (file) {
      startUpload(file);
    }
    el.fileInput.value = "";
  });

  el.dropZone.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      el.fileInput.click();
    }
  });

  ["dragenter", "dragover"].forEach((eventName) => {
    el.dropZone.addEventListener(eventName, (event) => {
      event.preventDefault();
      el.dropZone.classList.add("is-dragging");
    });
  });

  ["dragleave", "dragend"].forEach((eventName) => {
    el.dropZone.addEventListener(eventName, () => {
      el.dropZone.classList.remove("is-dragging");
    });
  });

  el.dropZone.addEventListener("drop", (event) => {
    event.preventDefault();
    el.dropZone.classList.remove("is-dragging");
    const file = event.dataTransfer?.files?.[0];
    if (file) {
      startUpload(file);
    }
  });
}

function bindWorkspaceControls() {
  el.openAnalysisButton.addEventListener("click", () => el.analysisFileInput.click());
  el.analysisFileInput.addEventListener("change", async () => {
    const file = el.analysisFileInput.files?.[0];
    el.analysisFileInput.value = "";
    if (!file) {
      return;
    }
    try {
      const parsed = JSON.parse(await file.text());
      const result = normalizeImportedAnalysis(parsed);
      renderImportedResult(result, file.name);
    } catch (error) {
      showError("Could not open analysis JSON", exactText(error?.message || error));
    }
  });

  el.exportAnalysisButton.addEventListener("click", exportAnalysisJson);
  el.undoButton.addEventListener("click", undoLastEdit);
  window.addEventListener("keydown", (event) => {
    if ((event.metaKey || event.ctrlKey) && !event.shiftKey && event.key.toLowerCase() === "z") {
      const target = event.target instanceof HTMLElement ? event.target : null;
      // Text fields keep the browser's own undo.
      if (target?.closest("input, textarea, [contenteditable]")) {
        return;
      }
      event.preventDefault();
      undoLastEdit();
    }
  });
  el.saveCorrectionsButton.addEventListener("click", saveCorrectionsToLibrary);
  el.refreshSavedButton.addEventListener("click", loadSavedAnalyses);
  el.addChordButton.addEventListener("click", () => addPillAt("chord", currentTime()));
  el.addScaleButton.addEventListener("click", () => addPillAt("scale", currentTime()));
  el.addSectionButton.addEventListener("click", () => addPillAt("section", currentTime()));
  el.annotateToggle.addEventListener("click", () => setAnnotateMode(!state.annotateMode));
  el.noteEditToggle.addEventListener("click", () => setNoteEditMode(!state.noteEditMode));
  el.listenToggle.addEventListener("click", () => setListeningMode(!state.listeningMode));
  el.playKeysToggle.addEventListener("click", () => setPlayKeysMode(!state.playKeysMode));
  el.listeningCanvas.addEventListener("pointerdown", beginKeyPress);
  el.listeningCanvas.addEventListener("pointermove", moveKeyPress);
  el.listeningCanvas.addEventListener("pointerup", endKeyPress);
  el.listeningCanvas.addEventListener("pointercancel", endKeyPress);
  el.listeningCanvas.addEventListener("wheel", handleListeningWheel, { passive: false });
  window.addEventListener("blur", releaseAllPlayedKeys);
  el.uploadToggle.addEventListener("click", () => setUploadCollapsed(!el.uploadPanel.classList.contains("is-collapsed")));
  el.compactToggle.addEventListener("change", renderPianoRoll);
  el.pianoRollScroll.addEventListener("scroll", () => {
    el.pianoKeys.style.transform = `translateY(${-el.pianoRollScroll.scrollTop}px)`;
    maybeShiftRollWindow();
  });
  // Pinch-to-zoom the timeline. Chromium/Firefox deliver trackpad pinches as wheel
  // events with ctrlKey set; Safari uses gesture events with a scale factor. Both
  // anchor the zoom on the pointer so the music under the fingers stays put.
  el.pianoRollScroll.addEventListener(
    "wheel",
    (event) => {
      if (!event.ctrlKey || !state.rollGeometry) {
        return;
      }
      event.preventDefault();
      // Scale from the effective (displayed) zoom so a pinch always bites, even when
      // the internal value sits below the fit floor.
      zoomTimeline(state.rollGeometry.pixelsPerSecond * Math.exp(-event.deltaY * 0.012), event.clientX);
    },
    { passive: false },
  );
  el.pianoRollScroll.addEventListener("gesturestart", (event) => {
    event.preventDefault();
    state.pinchBasePps = state.rollGeometry?.pixelsPerSecond ?? state.pixelsPerSecond;
  });
  el.pianoRollScroll.addEventListener("gesturechange", (event) => {
    if (state.pinchBasePps === null || !state.rollGeometry) {
      return;
    }
    event.preventDefault();
    zoomTimeline(state.pinchBasePps * event.scale, event.clientX);
  });
  el.pianoRollScroll.addEventListener("gestureend", (event) => {
    event.preventDefault();
    state.pinchBasePps = null;
  });
  el.pianoRollCanvas.addEventListener("click", (event) => {
    const geometry = state.rollGeometry;
    if (!geometry || state.annotateMode || state.noteEditMode) {
      return;
    }
    if (state.selectedAnnotationIndex !== null) {
      selectAnnotation(null);
    }
    // Stage rect, not canvas rect: the canvas is a translated window inside the
    // full-width stage, so only stage-relative x maps straight to time.
    const rect = el.pianoRollStage.getBoundingClientRect();
    seekToTime((event.clientX - rect.left) / geometry.pixelsPerSecond);
  });
  el.pianoRollCanvas.addEventListener("pointerdown", (event) => {
    if (state.noteEditMode) {
      beginNoteInteraction(event);
      return;
    }
    beginAnnotationDraw(event);
  });
  el.pianoRollCanvas.addEventListener("pointermove", updateNoteEditCursor);
  window.addEventListener(
    "resize",
    debounce(() => {
      renderPianoRoll();
      if (state.listeningMode) {
        renderListeningView();
        paintListeningFrame(state.playheadTime);
      }
    }, 120),
  );
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) {
      renderPianoRoll();
    }
  });
  window.addEventListener("keydown", (event) => {
    if (event.key !== "Delete" && event.key !== "Backspace" && event.key !== "Escape") {
      return;
    }
    const target = event.target instanceof HTMLElement ? event.target : null;
    if (target?.closest("input, select, textarea, [contenteditable]")) {
      return;
    }
    if (event.key === "Escape") {
      selectPill(null);
      selectAnnotation(null);
      setAnnotateMode(false);
      setNoteEditMode(false);
      return;
    }
    if (state.noteEditMode && state.selectedNoteIndex !== null) {
      event.preventDefault();
      deleteSelectedNote();
      return;
    }
    if (state.selectedAnnotationIndex !== null) {
      event.preventDefault();
      deleteAnnotation(state.selectedAnnotationIndex);
      return;
    }
    if (state.selectedPill || state.multiSelection) {
      event.preventDefault();
      deleteSelectedPills();
    }
  });
  window.addEventListener("keydown", (event) => {
    if (!(event.metaKey || event.ctrlKey) || event.shiftKey || event.altKey) {
      return;
    }
    const key = event.key.toLowerCase();
    if (key !== "c" && key !== "v") {
      return;
    }
    const target = event.target instanceof HTMLElement ? event.target : null;
    // Text fields keep native copy/paste, and copying selected page text stays native.
    if (target?.closest("input, textarea, [contenteditable]")) {
      return;
    }
    if (key === "c" && !window.getSelection()?.toString()) {
      if (copySelectedPills()) {
        event.preventDefault();
      }
    } else if (key === "v") {
      if (pasteClipboardPills()) {
        event.preventDefault();
      }
    }
  });
}

function setAnnotateMode(active) {
  state.annotateMode = active;
  if (active) {
    setNoteEditMode(false);
  }
  el.annotateToggle.classList.toggle("is-active", active);
  el.annotateToggle.setAttribute("aria-pressed", active ? "true" : "false");
  el.pianoRollCanvas.style.cursor = active ? "cell" : state.noteEditMode ? "crosshair" : "";
}

function setNoteEditMode(active) {
  state.noteEditMode = active;
  if (active) {
    setAnnotateMode(false);
  }
  if (!active) {
    state.selectedNoteIndex = null;
    paintActiveNotes(state.playheadTime);
  }
  el.noteEditToggle.classList.toggle("is-active", active);
  el.noteEditToggle.setAttribute("aria-pressed", active ? "true" : "false");
  el.pianoRollCanvas.style.cursor = active ? "crosshair" : state.annotateMode ? "cell" : "";
}

// Listening mode swaps the editable roll for a performance view: a horizontal
// keyboard with the detected notes falling onto it, and a HUD showing only the
// chord and scale sounding right now.
function setListeningMode(active) {
  state.listeningMode = active;
  if (active) {
    setAnnotateMode(false);
    setNoteEditMode(false);
  }
  el.pianoRollPanel.classList.toggle("is-listening", active);
  el.listeningView.hidden = !active;
  el.listenToggle.classList.toggle("is-active", active);
  el.listenToggle.setAttribute("aria-pressed", active ? "true" : "false");
  if (active) {
    updatePlayKeysTitle();
    renderListeningView();
    paintListeningFrame(state.playheadTime);
  } else {
    releaseAllPlayedKeys();
    state.listeningGeometry = null;
    // The roll skipped rendering while hidden (zero-width viewport guard);
    // rebuild it now that it is measurable again.
    renderLanes();
  }
}

// Play-keys mode makes the listening keyboard playable: presses synthesize a
// piano-like tone at the pitch this recording actually uses, so a played key can
// be checked by ear against the audio and the transcribed MIDI.
function setPlayKeysMode(active) {
  state.playKeysMode = active;
  if (!active) {
    releaseAllPlayedKeys();
  }
  el.playKeysToggle.classList.toggle("is-active", active);
  el.playKeysToggle.setAttribute("aria-pressed", active ? "true" : "false");
  el.listeningCanvas.style.cursor = active ? "pointer" : "";
  updatePlayKeysTitle();
}

function updatePlayKeysTitle() {
  const cents = keyTuningCents();
  const tuned = cents ? ` (tuned ${cents > 0 ? "+" : ""}${cents.toFixed(1)}¢ to match this recording)` : "";
  el.playKeysToggle.title = `Click or sweep across the on-screen keys and falling notes to hear them${tuned}; hold a press and scroll to move through the song`;
}

function canvasNoteAt(x, y) {
  const geometry = state.rollGeometry;
  const pitch = state.displayedPitches[Math.floor(y / PIANO_ROW_HEIGHT)];
  if (pitch === undefined) {
    return -1;
  }
  const time = x / geometry.pixelsPerSecond;
  const notes = getArray(state.result.notes);
  for (let index = notes.length - 1; index >= 0; index -= 1) {
    const note = notes[index];
    if (Math.round(numeric(note.pitch, -1)) === pitch && numeric(note.onset_s, 0) <= time && time <= numeric(note.offset_s, 0)) {
      return index;
    }
  }
  return -1;
}

// Which drag a press at x would start on a note: edge zones scale with the
// note's width (a third of it, capped) so narrow notes keep a movable middle
// and wide notes get comfortably grabbable ends.
function noteDragZone(note, x, geometry) {
  const onsetX = numeric(note.onset_s, 0) * geometry.pixelsPerSecond;
  const offsetX = numeric(note.offset_s, 0) * geometry.pixelsPerSecond;
  const zone = clamp((offsetX - onsetX) / 3, 2, 9);
  if (offsetX - x <= zone) {
    return "resize-end";
  }
  if (x - onsetX <= zone) {
    return "resize-start";
  }
  return "move";
}

// Hovering in note-edit mode telegraphs what a press would do: resize arrows
// over a note's ends, a move cursor over its middle, crosshair elsewhere.
function updateNoteEditCursor(event) {
  if (!state.noteEditMode || state.noteDrag || !state.rollGeometry || !state.result) {
    return;
  }
  const rect = el.pianoRollStage.getBoundingClientRect();
  const x = event.clientX - rect.left;
  const index = canvasNoteAt(x, event.clientY - rect.top);
  let cursor = "crosshair";
  if (index >= 0) {
    const zone = noteDragZone(getArray(state.result.notes)[index], x, state.rollGeometry);
    cursor = zone === "move" ? "move" : "ew-resize";
  }
  if (el.pianoRollCanvas.style.cursor !== cursor) {
    el.pianoRollCanvas.style.cursor = cursor;
  }
}

// Note editing: drag empty space to draw a note, drag a note to move it (vertical
// drag re-pitches), drag its edge to resize, Delete removes the selected note.
function beginNoteInteraction(event) {
  if (event.button !== 0 || !state.result || !state.rollGeometry || state.noteDrag) {
    return;
  }
  event.preventDefault();
  const geometry = state.rollGeometry;
  // Stage rect, not canvas rect — the canvas is a translated window in the stage.
  const rect = el.pianoRollStage.getBoundingClientRect();
  const x = event.clientX - rect.left;
  const y = event.clientY - rect.top;
  const index = canvasNoteAt(x, y);
  const notes = getArray(state.result.notes);
  let drag;
  if (index >= 0) {
    const note = notes[index];
    const mode = noteDragZone(note, x, geometry);
    state.selectedNoteIndex = index;
    drag = {
      mode,
      index,
      originX: x,
      originY: y,
      origin: { ...note },
      pending: { ...note },
      moved: false,
    };
  } else {
    const pitch = state.displayedPitches[Math.floor(y / PIANO_ROW_HEIGHT)];
    if (pitch === undefined) {
      return;
    }
    const onset = roundTime(Math.max(0, x / geometry.pixelsPerSecond));
    drag = {
      mode: "create",
      originX: x,
      originY: y,
      pending: { pitch, onset_s: onset, offset_s: onset + 0.05, velocity: 80 },
      moved: false,
    };
  }
  state.noteDrag = drag;
  paintActiveNotes(state.playheadTime);
  const onMove = (moveEvent) => {
    const mx = moveEvent.clientX - rect.left;
    const my = moveEvent.clientY - rect.top;
    if (Math.abs(mx - drag.originX) > 3 || Math.abs(my - drag.originY) > 3) {
      drag.moved = true;
    }
    const timeDelta = (mx - drag.originX) / geometry.pixelsPerSecond;
    if (drag.mode === "move") {
      const rowDelta = Math.round((my - drag.originY) / PIANO_ROW_HEIGHT);
      const originRow = state.displayedPitches.indexOf(Math.round(numeric(drag.origin.pitch, 60)));
      const newRow = clamp(originRow + rowDelta, 0, state.displayedPitches.length - 1);
      drag.pending.pitch = state.displayedPitches[newRow];
      const length = drag.origin.offset_s - drag.origin.onset_s;
      drag.pending.onset_s = Math.max(0, drag.origin.onset_s + timeDelta);
      drag.pending.offset_s = drag.pending.onset_s + length;
    } else if (drag.mode === "resize-end") {
      drag.pending.offset_s = Math.max(drag.origin.onset_s + 0.05, drag.origin.offset_s + timeDelta);
    } else if (drag.mode === "resize-start") {
      drag.pending.onset_s = clamp(drag.origin.onset_s + timeDelta, 0, drag.origin.offset_s - 0.05);
    } else {
      drag.pending.offset_s = Math.max(drag.pending.onset_s + 0.05, mx / geometry.pixelsPerSecond);
    }
    paintActiveNotes(state.playheadTime);
  };
  const onUp = () => {
    window.removeEventListener("pointermove", onMove);
    window.removeEventListener("pointerup", onUp);
    const finished = state.noteDrag;
    state.noteDrag = null;
    if (!finished) {
      return;
    }
    if (finished.mode === "create") {
      if (!finished.moved) {
        state.selectedNoteIndex = null;
        paintActiveNotes(state.playheadTime);
        return;
      }
      commitNoteEdit(null, {
        pitch: finished.pending.pitch,
        onset_s: roundTime(finished.pending.onset_s),
        offset_s: roundTime(finished.pending.offset_s),
        velocity: 80,
      }, "Note added.");
      return;
    }
    if (!finished.moved) {
      paintActiveNotes(state.playheadTime);
      return;
    }
    commitNoteEdit(finished.index, {
      ...notes[finished.index],
      pitch: finished.pending.pitch,
      onset_s: roundTime(finished.pending.onset_s),
      offset_s: roundTime(finished.pending.offset_s),
    }, "Note updated.");
  };
  window.addEventListener("pointermove", onMove);
  window.addEventListener("pointerup", onUp);
}

function commitNoteEdit(index, note, message) {
  const notes = getArray(state.result.notes);
  if (index === null) {
    notes.push(note);
  } else {
    notes[index] = note;
  }
  notes.sort((left, right) => left.onset_s - right.onset_s || left.pitch - right.pitch);
  state.result.notes = notes;
  state.result.note_events = notes;
  state.selectedNoteIndex = notes.indexOf(note);
  markAnnotationsDirty(message);
}

function deleteSelectedNote() {
  const notes = getArray(state.result.notes);
  if (state.selectedNoteIndex === null || !notes[state.selectedNoteIndex]) {
    return;
  }
  notes.splice(state.selectedNoteIndex, 1);
  state.result.note_events = notes;
  state.selectedNoteIndex = null;
  markAnnotationsDirty("Note deleted.");
}

// Zoom the roll to targetPps, keeping the time under clientX stationary. Renders are
// coalesced to one per animation frame so a fast pinch stream stays smooth.
function zoomTimeline(targetPps, clientX) {
  const scroll = el.pianoRollScroll;
  const geometry = state.rollGeometry;
  const rect = scroll.getBoundingClientRect();
  const cursorX = clamp(clientX - rect.left, 0, rect.width);
  const anchorTime = (scroll.scrollLeft + cursorX) / geometry.pixelsPerSecond;
  state.pixelsPerSecond = clamp(targetPps, 2, 300);
  if (state.zoomRenderFrame !== null) {
    return;
  }
  state.zoomRenderFrame = window.setTimeout(() => {
    state.zoomRenderFrame = null;
    renderPianoRoll();
    const fresh = state.rollGeometry;
    scroll.scrollLeft = clamp(anchorTime * fresh.pixelsPerSecond - cursorX, 0, Math.max(0, fresh.width - scroll.clientWidth));
  }, 16);
}

function seekToTime(time) {
  const geometry = state.rollGeometry;
  const clamped = clamp(time, 0, geometry ? geometry.duration : time);
  if (state.waveSurfer) {
    state.waveSurfer.setTime(clamped);
  }
  resetSmoothClock();
  updatePlaybackPosition(clamped);
}

function setUploadCollapsed(collapsed) {
  el.uploadPanel.classList.toggle("is-collapsed", collapsed);
  el.uploadPanelBody.hidden = collapsed;
  el.uploadToggle.hidden = false;
  el.uploadToggleLabel.textContent = collapsed
    ? `Audio file & library · ${el.selectedFileName.textContent}`
    : "Audio file & library";
}

function bindSummaryInputs() {
  const bind = (input, field, message) => {
    input.addEventListener("change", () => {
      if (!state.result) {
        return;
      }
      state.result[field] = input.value.trim() || null;
      markAnnotationsDirty(message);
    });
  };
  bind(el.overallKeyInput, "overall_key", "Overall key updated.");
  bind(el.formInput, "form", "Form updated.");
  bind(el.overallNotesInput, "overall_notes", "Notes updated.");
}

function bindPlaybackControls() {
  window.addEventListener("keydown", (event) => {
    if (event.code !== "Space" || event.repeat) {
      return;
    }
    const target = event.target instanceof HTMLElement ? event.target : null;
    // Let form fields and focused controls keep their native spacebar behavior.
    if (target?.closest("input, select, textarea, button, a, summary, [contenteditable], [role='button']")) {
      return;
    }
    if (!state.waveSurfer || el.playPauseButton.disabled) {
      return;
    }
    event.preventDefault();
    el.playPauseButton.click();
  });

  el.playPauseButton.addEventListener("click", async () => {
    const waveSurfer = state.waveSurfer;
    if (!waveSurfer) {
      return;
    }
    try {
      if (waveSurfer.isPlaying() && playbackPipelineStalled()) {
        // The media element claims to be playing but its clock has been frozen
        // for over a second — a wedged pipeline (e.g. a seek raced a starting
        // play()). A plain toggle would "pause" dead air and look like a broken
        // button; restart playback cleanly instead.
        waveSurfer.pause();
        await waveSurfer.play();
      } else {
        await waveSurfer.playPause();
      }
      syncPlaybackUi();
    } catch (error) {
      showError("Playback error", exactText(error?.message || error));
    }
  });

}

async function startUpload(file) {
  const token = state.requestToken + 1;
  state.requestToken = token;
  clearPollTimer();
  resetWaveform();
  state.analysisId = null;
  state.audioUrl = null;
  state.canPersist = false;
  state.detectedTimelines = null;
  state.dirty = false;
  state.duration = 0;
  state.playheadTime = 0;
  state.result = null;
  state.selectedPill = null;
  state.selectedAnnotationIndex = null;
  state.selectedNoteIndex = null;
  setAnnotateMode(false);
  setNoteEditMode(false);
  el.chordInspector.hidden = true;
  window.history.replaceState({}, "", window.location.pathname);

  el.selectedFileName.textContent = file.name;
  el.results.hidden = true;
  el.noPianoState.hidden = true;

  const extension = fileExtension(file.name);
  if (!SUPPORTED_EXTENSIONS.has(extension)) {
    setStatus(
      "error",
      "Upload rejected",
      `unsupported audio extension '${extension || "<none>"}'; supported: .m4a, .mp3, .wav`,
      1,
    );
    return;
  }

  setStatus("processing", "Uploading", file.name, 0.04);

  const formData = new FormData();
  formData.append("file", file, file.name);
  formData.append("engine", el.engineSelect.value);
  if (el.hintsInput.value.trim()) {
    formData.append("hints", el.hintsInput.value.trim());
  }
  if (el.referenceSelect.value) {
    formData.append("reference_analysis_id", el.referenceSelect.value);
  }

  try {
    const upload = await requestJson("/api/analyses", {
      method: "POST",
      body: formData,
    });
    if (!isCurrentRequest(token)) {
      return;
    }
    state.analysisId = upload.analysis_id;
    state.audioUrl = upload.audio_url || `/api/analyses/${state.analysisId}/audio`;
    renderJobStatus(upload);
    pollAnalysis(token);
  } catch (error) {
    if (!isCurrentRequest(token)) {
      return;
    }
    showError("Upload rejected", exactText(error.message || error));
  }
}

async function pollAnalysis(token) {
  if (!isCurrentRequest(token) || !state.analysisId) {
    return;
  }
  try {
    const job = await requestJson(`/api/analyses/${state.analysisId}`);
    if (!isCurrentRequest(token)) {
      return;
    }
    renderJobStatus(job);

    if (job.status === "completed") {
      const result = await requestJson(job.result_url || `/api/analyses/${state.analysisId}/result`);
      if (!isCurrentRequest(token)) {
        return;
      }
      renderResult(result, job);
      return;
    }

    if (job.status === "failed") {
      showError("Analysis failed", job.error || "The analysis job failed.");
      return;
    }

    state.pollTimer = window.setTimeout(() => pollAnalysis(token), POLL_INTERVAL_MS);
  } catch (error) {
    if (!isCurrentRequest(token)) {
      return;
    }
    showError("Status error", exactText(error.message || error));
  }
}

async function requestJson(url, options = {}) {
  const response = await fetch(url, options);
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const message = payload?.error || payload?.detail || `${response.status} ${response.statusText}`;
    throw new Error(message);
  }
  return payload;
}

async function loadSavedAnalyses() {
  el.refreshSavedButton.disabled = true;
  try {
    const payload = await requestJson("/api/analyses");
    renderSavedAnalyses(getArray(payload.analyses));
  } catch (error) {
    el.savedAnalysisList.innerHTML = '<p class="saved-library-empty">Saved analyses could not be loaded.</p>';
  } finally {
    el.refreshSavedButton.disabled = false;
  }
}

function renderSavedAnalyses(analyses) {
  const previousReference = el.referenceSelect.value;
  el.referenceSelect.replaceChildren();
  const none = document.createElement("option");
  none.value = "";
  none.textContent = "None";
  el.referenceSelect.append(none);
  analyses.slice(0, 50).forEach((analysis) => {
    const option = document.createElement("option");
    option.value = exactText(analysis.analysis_id);
    option.textContent = analysis.original_filename || exactText(analysis.analysis_id).slice(0, 8);
    el.referenceSelect.append(option);
  });
  el.referenceSelect.value = [...el.referenceSelect.options].some((option) => option.value === previousReference)
    ? previousReference
    : "";

  el.savedAnalysisList.textContent = "";
  if (!analyses.length) {
    el.savedAnalysisList.innerHTML = '<p class="saved-library-empty">No saved analyses yet.</p>';
    return;
  }
  analyses.slice(0, 50).forEach((analysis) => {
    const analysisId = exactText(analysis.analysis_id);
    const displayName = analysis.original_filename || `Analysis ${analysisId.slice(0, 8)}`;
    const row = document.createElement("div");
    row.className = "saved-analysis-row";
    row.dataset.analysisId = analysisId;
    row.dataset.testid = `saved-analysis-${analysisId}`;

    const openButton = document.createElement("button");
    openButton.type = "button";
    openButton.className = "saved-analysis-open-area";
    openButton.setAttribute("aria-label", `Open saved analysis ${displayName}`);
    const name = document.createElement("span");
    name.className = "saved-analysis-name";
    name.textContent = displayName;
    const details = [
      analysis.overall_key || "Unknown key",
      `${exactText(analysis.note_count || 0)} notes`,
      formatTime(numeric(analysis.duration_s, 0)),
      formatSavedDate(analysis.updated_at),
    ];
    const meta = document.createElement("span");
    meta.className = "saved-analysis-meta";
    meta.textContent = details.join(" · ");
    openButton.append(name, meta);
    openButton.addEventListener("click", () => openSavedAnalysis(analysisId));

    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "saved-analysis-delete";
    remove.textContent = "×";
    remove.title = `Delete ${displayName}`;
    remove.dataset.testid = `delete-analysis-${analysisId}`;
    remove.setAttribute("aria-label", `Delete saved analysis ${displayName}`);
    remove.addEventListener("click", () => deleteSavedAnalysis(analysisId, displayName));

    row.append(openButton, remove);
    el.savedAnalysisList.appendChild(row);
  });
}

async function deleteSavedAnalysis(analysisId, displayName) {
  if (!window.confirm(`Delete "${displayName}" and its audio from this computer? This cannot be undone.`)) {
    return;
  }
  try {
    await requestJson(`/api/analyses/${analysisId}`, { method: "DELETE" });
  } catch (error) {
    setAnnotationStatus(`Could not delete analysis: ${exactText(error?.message || error)}`, "error");
    return;
  }
  if (state.analysisId === analysisId) {
    clearPollTimer();
    resetWaveform();
    state.requestToken += 1;
    state.analysisId = null;
    state.result = null;
    state.canPersist = false;
    state.selectedPill = null;
    el.chordInspector.hidden = true;
    el.results.hidden = true;
    setUploadCollapsed(false);
    window.history.replaceState({}, "", window.location.pathname);
  }
  loadSavedAnalyses();
}

function formatSavedDate(timestampSeconds) {
  const timestamp = numeric(timestampSeconds, 0) * 1000;
  if (!timestamp) {
    return "Saved locally";
  }
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(timestamp));
}

function renderJobStatus(job) {
  const progress = Number.isFinite(job.progress) ? job.progress : 0;
  const statusLabel = statusText(job.status);
  const detail = job.analysis_id ? `Analysis ${job.analysis_id.slice(0, 8)}` : "Queued";
  setStatus("processing", statusLabel, detail, progress);
}

function renderResult(result, job) {
  ensureEditableTimelines(result);
  state.result = result;
  state.analysisId = job.analysis_id || state.analysisId || result.analysis_id;
  state.audioUrl = job.audio_url || state.audioUrl || `/api/analyses/${state.analysisId}/audio`;
  state.canPersist = true;
  state.duration = estimateDuration(result);
  state.selectedPill = null;
  state.selectedAnnotationIndex = null;
  state.selectedNoteIndex = null;
  setAnnotateMode(false);
  setNoteEditMode(false);
  el.chordInspector.hidden = true;
  captureDetectedTimelines();
  resetUndoHistory();
  window.history.replaceState({}, "", `?analysis=${state.analysisId}`);

  if (job.original_filename) {
    el.selectedFileName.textContent = exactText(job.original_filename);
  }
  el.results.hidden = false;
  // The results themselves are the completion signal; keep the chrome quiet.
  el.statusPanel.hidden = true;
  setUploadCollapsed(true);
  renderSummary(result);
  renderLanes();

  const hasNoPiano = Boolean(result.no_piano) || getFormSections().length === 0;
  el.noPianoState.hidden = !hasNoPiano;

  loadWaveform(state.audioUrl);
  loadSavedAnalyses();
}

function renderImportedResult(result, filename) {
  clearPollTimer();
  resetWaveform();
  state.requestToken += 1;
  state.analysisId = result.analysis_id;
  state.audioUrl = null;
  state.canPersist = false;
  state.result = result;
  state.duration = estimateDuration(result);
  state.selectedPill = null;
  state.selectedAnnotationIndex = null;
  state.selectedNoteIndex = null;
  setAnnotateMode(false);
  setNoteEditMode(false);
  el.chordInspector.hidden = true;
  captureDetectedTimelines();
  resetUndoHistory();

  el.selectedFileName.textContent = filename;
  el.results.hidden = false;
  el.statusPanel.hidden = true;
  setUploadCollapsed(true);
  renderSummary(result);
  renderLanes();

  const hasNoPiano = Boolean(result.no_piano) || getArray(result.notes).length === 0;
  el.noPianoState.hidden = !hasNoPiano;
  el.waveform.innerHTML = '<p class="waveform-message">Saved JSON reopened. Audio is not embedded, so playback is unavailable in this saved workspace.</p>';
  setTimeReadout(0, state.duration);
}

function ensureEditableTimelines(result) {
  if (!Array.isArray(result.form_sections) || result.form_sections.length === 0) {
    result.form_sections = getArray(result.sections).map((section, index) => ({
      start_s: numeric(section.start_s, 0),
      end_s: numeric(section.end_s, numeric(section.start_s, 0)),
      label: section.label || section.key || `Section ${index + 1}`,
    }));
  }
  if (!Array.isArray(result.chord_track)) {
    result.chord_track = getArray(result.chords).map((chord) => ({ ...chord }));
  }
  if (!Array.isArray(result.melody_track)) {
    result.melody_track = [];
  }
  if (!Array.isArray(result.scale_track)) {
    result.scale_track = [];
  }
  if (!Array.isArray(result.roll_annotations)) {
    result.roll_annotations = [];
  }
}

function normalizeImportedAnalysis(value) {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    throw new Error("The JSON root must be an analysis object.");
  }
  if (!Array.isArray(value.notes)) {
    throw new Error("The analysis must contain a notes array.");
  }
  const result = JSON.parse(JSON.stringify(value));
  result.analysis_id = typeof result.analysis_id === "string" && result.analysis_id ? result.analysis_id : "saved-analysis";
  result.status = "complete";
  result.error = null;
  result.notes = result.notes.map((note, index) => {
    const pitch = Number(note?.pitch);
    const onset = Number(note?.onset_s);
    const offset = Number(note?.offset_s);
    if (!Number.isInteger(pitch) || pitch < 0 || pitch > 127 || !Number.isFinite(onset) || !Number.isFinite(offset) || offset <= onset) {
      throw new Error(`Invalid note event at index ${index}.`);
    }
    return {
      ...note,
      pitch,
      onset_s: Math.max(0, onset),
      offset_s: offset,
      velocity: clamp(Math.round(numeric(note.velocity, 64)), 0, 127),
    };
  });
  result.note_events = result.notes;
  result.sections = getArray(result.sections);
  result.no_piano = Boolean(result.no_piano);
  result.confidence = clamp(numeric(result.confidence, 0), 0, 1);
  ensureEditableTimelines(result);
  result.form_sections = normalizeTimeline(result.form_sections, "section");
  result.chord_track = normalizeTimeline(result.chord_track, "chord");
  result.melody_track = normalizeTimeline(result.melody_track, "melody");
  result.scale_track = normalizeTimeline(result.scale_track, "scale");
  result.roll_annotations = getArray(result.roll_annotations).filter(
    (item) =>
      Number.isFinite(Number(item?.start_s)) &&
      Number.isFinite(Number(item?.end_s)) &&
      Number(item.end_s) > Number(item.start_s) &&
      Number.isInteger(item?.low_pitch) &&
      Number.isInteger(item?.high_pitch),
  );
  return result;
}

function normalizeTimeline(items, kind) {
  return getArray(items)
    .map((item, index) => {
      const start = Number(item?.start_s);
      const end = Number(item?.end_s);
      if (!Number.isFinite(start) || !Number.isFinite(end) || start < 0 || end <= start) {
        throw new Error(`Invalid ${kind} time range at index ${index}.`);
      }
      const fallback =
        kind === "chord" ? "?" : kind === "melody" ? "♪" : kind === "scale" ? "Scale" : `Section ${index + 1}`;
      return { ...item, start_s: start, end_s: end, label: exactText(item?.label || fallback) };
    })
    .sort((left, right) => left.start_s - right.start_s || left.end_s - right.end_s);
}

function captureDetectedTimelines() {
  const detected = state.result?.detected_timelines;
  state.detectedTimelines = {
    chord_track: JSON.parse(JSON.stringify(getArray(detected?.chord_track).length ? detected.chord_track : getChordTrack())),
    form_sections: JSON.parse(
      JSON.stringify(getArray(detected?.form_sections).length ? detected.form_sections : getFormSections()),
    ),
    melody_track: JSON.parse(JSON.stringify(getArray(detected?.melody_track))),
    scale_track: JSON.parse(JSON.stringify(getArray(detected?.scale_track).length ? detected.scale_track : getScaleTrack())),
  };
  state.dirty = false;
  setAnnotationStatus(state.result?.annotation_metadata?.saved_at ? "Saved corrections loaded." : "No edits yet.");
  updateSaveControls();
}

function timelineForKind(kind) {
  const track = PILL_TRACKS[kind];
  const items = state.result?.[track.field];
  return Array.isArray(items) ? items : [];
}

function sortTimeline(timeline) {
  timeline.sort((left, right) => left.start_s - right.start_s || left.end_s - right.end_s);
}

function deletePill(kind, index) {
  const timeline = timelineForKind(kind);
  if (!timeline[index]) {
    return;
  }
  timeline.splice(index, 1);
  if (state.selectedPill?.kind === kind) {
    if (state.selectedPill.index === index) {
      state.selectedPill = null;
      el.chordInspector.hidden = true;
    } else if (state.selectedPill.index > index) {
      state.selectedPill.index -= 1;
    }
  }
  markAnnotationsDirty(`${PILL_TRACKS[kind].noun} deleted.`);
}

function addPillAt(kind, time) {
  if (!state.result) {
    return;
  }
  const track = PILL_TRACKS[kind];
  const timeline = timelineForKind(kind);
  const duration = Math.max(state.duration, estimateDuration(state.result), track.defaultLength);
  let start = clamp(numeric(time, 0), 0, Math.max(0, duration - MIN_CHORD_LENGTH_S));
  start = clamp(snapToNoteEdge(start, 0.25), 0, Math.max(0, duration - MIN_CHORD_LENGTH_S));
  if (start >= duration - MIN_CHORD_LENGTH_S) {
    start = Math.max(0, duration - track.defaultLength);
  }
  let end;
  const range = nonOverlappingRange(timeline, start, duration, track.defaultLength);
  if (!range) {
    const noun = track.noun.toLowerCase();
    setAnnotationStatus(`No room for a new ${noun} here — the surrounding ${noun}s leave no gap.`, "dirty");
    return;
  }
  ({ start, end } = range);
  const label = kind === "section" ? `Section ${timeline.length + 1}` : track.defaultLabel;
  const item = { start_s: roundTime(start), end_s: roundTime(end), label };
  timeline.push(item);
  sortTimeline(timeline);
  state.selectedPill = { kind, index: timeline.indexOf(item) };
  markAnnotationsDirty(`${track.noun} added at ${formatTime(start)}.`);
  selectPillByRef(kind, item);
  startPillLabelEdit(kind, timeline.indexOf(item));
}

// A new pill claims free time only in its own track: its start slides past any
// pill covering the anchor point, and its end truncates to the next pill's start
// instead of overlapping it. Returns null when the neighbors leave no usable gap.
function nonOverlappingRange(timeline, start, duration, defaultLength) {
  const covering = timeline.find((item) => numeric(item.start_s, 0) <= start && start < numeric(item.end_s, 0));
  if (covering) {
    start = numeric(covering.end_s, 0);
  }
  let nextStart = duration;
  for (const item of timeline) {
    const itemStart = numeric(item.start_s, 0);
    if (itemStart >= start && itemStart < nextStart) {
      nextStart = itemStart;
    }
  }
  const end = Math.min(start + defaultLength, nextStart, duration);
  if (end - start < MIN_CHORD_LENGTH_S) {
    return null;
  }
  return { start, end };
}

function markAnnotationsDirty(message) {
  // Every edit funnels through here, so the undo history cannot miss one: push the
  // state as it was before this edit, then remember the new state for next time.
  if (!state.suppressUndoCapture && state.lastSnapshot) {
    state.undoStack.push(state.lastSnapshot);
    if (state.undoStack.length > UNDO_STACK_LIMIT) {
      state.undoStack.shift();
    }
  }
  state.lastSnapshot = editSnapshot();
  updateUndoButton();
  state.dirty = true;
  state.duration = estimateDuration(state.result);
  setAnnotationStatus(`${message} Save changes or export JSON to keep this correction.`, "dirty");
  updateSaveControls();
  renderLanes();
}

function exportAnalysisJson() {
  if (!state.result) {
    return;
  }
  let sections;
  let chords;
  let melody;
  let scales;
  try {
    sections = normalizeTimeline(getFormSections(), "section");
    chords = normalizeTimeline(getChordTrack(), "chord");
    melody = normalizeTimeline(getMelodyTrack(), "melody");
    scales = normalizeTimeline(getScaleTrack(), "scale");
  } catch (error) {
    setAnnotationStatus(exactText(error?.message || error), "error");
    return;
  }
  const exported = JSON.parse(JSON.stringify(state.result));
  exported.form_sections = sections;
  exported.chord_track = chords;
  exported.melody_track = melody;
  exported.scale_track = scales;
  exported.annotation_metadata = {
    format: "piano-reader-analysis",
    version: 1,
    exported_at: new Date().toISOString(),
    notes_read_only: true,
  };
  const blob = new Blob([`${JSON.stringify(exported, null, 2)}\n`], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `${safeFileStem(state.analysisId || "piano-analysis")}.analysis.json`;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 0);
  setAnnotationStatus(`Exported ${anchor.download}.${state.dirty && state.canPersist ? " Save changes to update the local library too." : ""}`);
}

async function saveCorrectionsToLibrary() {
  if (!state.result || !state.canPersist || !state.analysisId) {
    setAnnotationStatus("This imported JSON is not linked to the local library. Export JSON to keep changes.", "error");
    return;
  }
  let formSections;
  let chordTrack;
  let melodyTrack;
  let scaleTrack;
  try {
    formSections = normalizeTimeline(getFormSections(), "section");
    chordTrack = normalizeTimeline(getChordTrack(), "chord");
    melodyTrack = normalizeTimeline(getMelodyTrack(), "melody");
    scaleTrack = normalizeTimeline(getScaleTrack(), "scale");
  } catch (error) {
    setAnnotationStatus(exactText(error?.message || error), "error");
    return;
  }
  el.saveCorrectionsButton.disabled = true;
  setAnnotationStatus("Saving corrections…");
  try {
    const payload = await requestJson(`/api/analyses/${state.analysisId}/annotations`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        chord_track: chordTrack,
        form_sections: formSections,
        melody_track: melodyTrack,
        scale_track: scaleTrack,
        roll_annotations: getRollAnnotations(),
        notes: getArray(state.result.notes),
        overall_key: state.result.overall_key ?? null,
        form: state.result.form ?? null,
        overall_notes: state.result.overall_notes ?? null,
      }),
    });
    if (payload.result) {
      state.result = payload.result;
      ensureEditableTimelines(state.result);
    }
    state.dirty = false;
    setAnnotationStatus("Changes saved to the local library.");
    renderSummary(state.result);
    renderLanes();
    await loadSavedAnalyses();
  } catch (error) {
    setAnnotationStatus(`Could not save changes: ${exactText(error?.message || error)}`, "error");
  } finally {
    updateSaveControls();
  }
}

function setAnnotationStatus(message, kind = "") {
  el.annotationStatus.textContent = message;
  el.annotationStatus.classList.toggle("is-dirty", kind === "dirty");
  el.annotationStatus.classList.toggle("is-error", kind === "error");
}

function updateSaveControls() {
  el.saveCorrectionsButton.disabled = !state.canPersist || !state.dirty;
  el.saveCorrectionsButton.title = state.canPersist
    ? state.dirty
      ? "Save chord and section corrections to this computer"
      : "No unsaved corrections"
    : "Imported JSON files can be kept with Export JSON";
}

function safeFileStem(value) {
  return exactText(value).replace(/[^a-z0-9._-]+/gi, "-").replace(/^-+|-+$/g, "") || "piano-analysis";
}

function roundTime(value) {
  return Math.round(value * 1000) / 1000;
}

function renderSummary(result) {
  el.overallKeyInput.value = exactText(result.overall_key || "");
  el.formInput.value = exactText(result.form || "");
  el.overallNotesInput.value = exactText(result.overall_notes || "");
}

// Resize a canvas only when its size actually changed. Assigning canvas.width
// always reallocates the backing store (tens of MB at retina, freed lazily by
// the browser), so unconditional assignment on every edit/zoom/mode-switch
// churns native memory hard enough to crash the tab in long editing sessions.
function sizeCanvas(canvas, cssWidth, cssHeight, ratio) {
  const deviceWidth = Math.ceil(cssWidth * ratio);
  const deviceHeight = Math.ceil(cssHeight * ratio);
  if (canvas.width !== deviceWidth) {
    canvas.width = deviceWidth;
  }
  if (canvas.height !== deviceHeight) {
    canvas.height = deviceHeight;
  }
  const styleWidth = `${cssWidth}px`;
  const styleHeight = `${cssHeight}px`;
  if (canvas.style.width !== styleWidth) {
    canvas.style.width = styleWidth;
  }
  if (canvas.style.height !== styleHeight) {
    canvas.style.height = styleHeight;
  }
}

function renderLanes() {
  renderPianoRoll();
  // Keep the listening layout in step with the data (a reload or a note edit
  // can change the sounding pitch range and the tracks the HUD reads).
  if (state.listeningMode) {
    renderListeningView();
  }
  updatePlaybackPosition(currentTime());
}

function renderPianoRoll() {
  if (!el.pianoRollCanvas || !state.result) {
    return;
  }
  const notes = getArray(state.result.notes);
  const compact = el.compactToggle.checked;
  const duration = Math.max(state.duration, estimateDuration(state.result), 0.001);
  // A hidden or zero-sized window measures a degenerate viewport; keep the last good
  // geometry instead of rendering into it, and re-render on visibilitychange.
  if (!el.pianoRollScroll.clientWidth && state.rollGeometry) {
    return;
  }
  const viewportWidth = Math.max(el.pianoRollScroll.clientWidth, 480);
  // Pinch-zoomable scale; the fit width is the natural floor, scrolling covers the
  // rest. The stage may grow arbitrarily wide — only the windowed canvases below
  // allocate pixels, so zoom is no longer capped by canvas size limits.
  const width = Math.max(viewportWidth, Math.ceil(duration * state.pixelsPerSecond));
  const pixelsPerSecond = width / duration;
  // Top-to-bottom list of displayed pitches. Compact keeps only pitches that actually
  // sound; full mode shows the padded contiguous range.
  const pitches = displayedPitches(notes, compact);
  const rowIndexByPitch = new Map(pitches.map((pitch, index) => [pitch, index]));
  const height = Math.max(240, pitches.length * PIANO_ROW_HEIGHT);
  const ratio = Math.max(1, window.devicePixelRatio || 1);
  const canvas = el.pianoRollCanvas;
  const previousScrollLeft = el.pianoRollScroll.scrollLeft;
  const previousScrollTop = el.pianoRollScroll.scrollTop;

  // The canvases back only the neighborhood of the viewport, translated into
  // place inside the full-width stage. Full-width backing stores at high zoom
  // cost hundreds of megabytes, and clearing one every frame stalls rendering
  // hard enough to judder every animation on the page (roll and waveform both).
  const windowWidth = Math.min(width, viewportWidth * 3);
  const windowStart = clamp(previousScrollLeft - viewportWidth, 0, Math.max(0, width - windowWidth));
  const highlightWidth = Math.min(width, viewportWidth + HIGHLIGHT_MARGIN * 2);
  sizeCanvas(canvas, windowWidth, height, ratio);
  canvas.style.transform = `translate3d(${windowStart}px, 0, 0)`;
  sizeCanvas(el.pianoRollHighlight, highlightWidth, height, ratio);
  el.pianoRollStage.style.width = `${width}px`;
  el.pianoRollStage.style.height = `${height}px`;

  // Snap targets for pill drags: every detected note onset and offset. There is no
  // grid — the only meaningful time references are the notes themselves.
  state.snapTimes = [...new Set(notes.flatMap((note) => [numeric(note.onset_s, 0), numeric(note.offset_s, 0)]))].sort(
    (left, right) => left - right,
  );
  state.displayedPitches = pitches;
  state.rollGeometry = {
    pixelsPerSecond,
    duration,
    rowIndexByPitch,
    ratio,
    width,
    height,
    windowStart,
    windowWidth,
    highlightWidth,
    viewportWidth,
  };
  drawRollWindow();
  renderRollAnnotations(pixelsPerSecond, rowIndexByPitch);
  const stripHeights = {};
  Object.keys(PILL_TRACKS).forEach((kind) => {
    stripHeights[kind] = renderPillStrip(kind, pixelsPerSecond, duration, width);
  });
  // Chip lanes can make a strip taller than its 34px default, so the sticky
  // offsets stack bottom-up from the measured heights, and the rail tags
  // stretch to keep their row labels aligned.
  el.pianoSectionStrip.style.bottom = "0px";
  el.pianoScaleStrip.style.bottom = `${stripHeights.section}px`;
  el.pianoChordStrip.style.bottom = `${stripHeights.section + stripHeights.scale}px`;
  const railTags = { chord: ".rail-chord", scale: ".rail-scale", section: ".rail-section" };
  for (const [kind, selector] of Object.entries(railTags)) {
    const tag = el.pillRowRail.querySelector(selector);
    if (tag) {
      tag.style.height = `${stripHeights[kind]}px`;
    }
  }
  renderPianoKeys(pitches, compact, height);
  // The row-label rail sits in the left gutter, aligned with the sticky strips:
  // pinned to the bottom when the roll scrolls, or right under the stage when not.
  const stripsPinned = height + stripHeights.chord + stripHeights.scale + stripHeights.section > el.pianoRollScroll.clientHeight;
  el.pillRowRail.style.bottom = stripsPinned ? "0" : "";
  el.pillRowRail.style.top = stripsPinned ? "" : `${height}px`;
  el.pianoRollScroll.scrollLeft = Math.min(previousScrollLeft, Math.max(0, width - viewportWidth));
  el.pianoRollScroll.scrollTop = previousScrollTop;
  el.pianoKeys.style.transform = `translateY(${-el.pianoRollScroll.scrollTop}px)`;
  positionPianoPlayhead(currentTime());
}

// Paint the static roll (row shading, section washes, notes) into the windowed
// canvas. The context is translated so all drawing stays in full-timeline
// coordinates; anything outside the window is culled or clipped by the canvas.
function drawRollWindow() {
  const geometry = state.rollGeometry;
  if (!geometry || !state.result) {
    return;
  }
  const { pixelsPerSecond, duration, rowIndexByPitch, ratio, height, windowStart, windowWidth } = geometry;
  const windowEnd = windowStart + windowWidth;
  const context = el.pianoRollCanvas.getContext("2d");
  context.setTransform(ratio, 0, 0, ratio, -windowStart * ratio, 0);
  context.clearRect(windowStart, 0, windowWidth, height);

  state.displayedPitches.forEach((pitch, rowIndex) => {
    const y = rowIndex * PIANO_ROW_HEIGHT;
    context.fillStyle = BLACK_PITCH_CLASSES.has(pitch % 12) ? "#121514" : "#181c1a";
    context.fillRect(windowStart, y, windowWidth, PIANO_ROW_HEIGHT);
    context.strokeStyle = pitch % 12 === 0 ? "rgba(128, 145, 138, 0.48)" : "rgba(70, 79, 75, 0.38)";
    context.lineWidth = pitch % 12 === 0 ? 1.2 : 0.6;
    context.beginPath();
    context.moveTo(windowStart, y + PIANO_ROW_HEIGHT);
    context.lineTo(windowEnd, y + PIANO_ROW_HEIGHT);
    context.stroke();
  });

  getFormSections().forEach((section, index) => {
    const start = clamp(numeric(section.start_s, 0), 0, duration);
    const end = clamp(numeric(section.end_s, start), start, duration);
    const x = start * pixelsPerSecond;
    const sectionWidth = Math.max(1, (end - start) * pixelsPerSecond);
    if (x > windowEnd || x + sectionWidth < windowStart) {
      return;
    }
    const color = colorForSection({ key: section.label }, index);
    context.fillStyle = color.bg.replace(/0\.\d+\)/, "0.11)");
    context.fillRect(x, 0, sectionWidth, height);
    context.strokeStyle = color.border;
    context.lineWidth = 1.5;
    context.beginPath();
    context.moveTo(x, 0);
    context.lineTo(x, height);
    context.stroke();
  });

  getArray(state.result.notes).forEach((note) => {
    const pitch = Math.round(numeric(note.pitch, 60));
    const rowIndex = rowIndexByPitch.get(pitch);
    if (rowIndex === undefined) {
      return;
    }
    const start = clamp(numeric(note.onset_s, 0), 0, duration);
    const end = clamp(numeric(note.offset_s, start + 0.01), start + 0.01, duration);
    const x = start * pixelsPerSecond;
    const noteWidth = Math.max(2, (end - start) * pixelsPerSecond);
    if (x > windowEnd || x + noteWidth < windowStart) {
      return;
    }
    const y = rowIndex * PIANO_ROW_HEIGHT + 2;
    const velocity = clamp(numeric(note.velocity, 64) / 127, 0, 1);
    context.fillStyle = `rgba(238, 176, 78, ${0.58 + velocity * 0.38})`;
    context.fillRect(x, y, noteWidth, PIANO_ROW_HEIGHT - 4);
    context.strokeStyle = "rgba(255, 231, 181, 0.72)";
    context.lineWidth = 0.7;
    context.strokeRect(x, y, noteWidth, PIANO_ROW_HEIGHT - 4);
  });
}

// Re-anchor the windowed canvas when the viewport nears its edge. Runs on every
// scroll; the bounds check keeps it a no-op until half a viewport of slack is
// left, so redraws happen every few hundred scrolled pixels, never per frame.
function maybeShiftRollWindow() {
  const geometry = state.rollGeometry;
  if (!geometry || geometry.windowWidth >= geometry.width) {
    return;
  }
  const scrollLeft = el.pianoRollScroll.scrollLeft;
  const view = geometry.viewportWidth;
  const windowEnd = geometry.windowStart + geometry.windowWidth;
  const needLeft = geometry.windowStart > 0 && scrollLeft - geometry.windowStart < view * 0.5;
  const needRight = windowEnd < geometry.width && windowEnd - (scrollLeft + view) < view * 0.5;
  if (!needLeft && !needRight) {
    return;
  }
  geometry.windowStart = clamp(scrollLeft - view, 0, geometry.width - geometry.windowWidth);
  el.pianoRollCanvas.style.transform = `translate3d(${geometry.windowStart}px, 0, 0)`;
  drawRollWindow();
}

// Size the listening view's canvas and lay out its horizontal keyboard: whole
// octaves spanning every pitch that actually sounds, white keys sharing the
// full width, black keys centered on the boundaries between their neighbors.
function renderListeningView() {
  if (!state.result || el.listeningView.hidden) {
    state.listeningGeometry = null;
    return;
  }
  const width = Math.max(el.listeningView.clientWidth, 320);
  const height = Math.max(el.listeningView.clientHeight, 260);
  const ratio = Math.max(1, window.devicePixelRatio || 1);
  sizeCanvas(el.listeningCanvas, width, height, ratio);
  const pitches = getArray(state.result.notes).map((note) => Math.round(numeric(note.pitch, 60)));
  let low = pitches.length ? Math.min(...pitches) : 48;
  let high = pitches.length ? Math.max(...pitches) : 83;
  low = Math.max(21, Math.floor(low / 12) * 12);
  high = Math.min(108, Math.floor(high / 12) * 12 + 11);
  if (high - low < 24) {
    high = Math.min(108, low + 24);
  }
  let whiteCount = 0;
  for (let pitch = low; pitch <= high; pitch += 1) {
    if (!BLACK_PITCH_CLASSES.has(pitch % 12)) {
      whiteCount += 1;
    }
  }
  const whiteWidth = width / Math.max(whiteCount, 1);
  const keys = new Map();
  let whiteIndex = 0;
  for (let pitch = low; pitch <= high; pitch += 1) {
    if (BLACK_PITCH_CLASSES.has(pitch % 12)) {
      const blackWidth = whiteWidth * 0.62;
      keys.set(pitch, { x: whiteIndex * whiteWidth - blackWidth / 2, width: blackWidth, black: true });
    } else {
      keys.set(pitch, { x: whiteIndex * whiteWidth, width: whiteWidth, black: false });
      whiteIndex += 1;
    }
  }
  const keyboardHeight = clamp(height * 0.2, 64, 110);
  const strikeY = height - keyboardHeight;
  // Falling bars take the color of the section containing their onset — the
  // same palette the section pills and roll washes use. Precomputed here so
  // the per-frame paint never searches the section list.
  const sections = getFormSections().map((section, index) => ({
    start: numeric(section.start_s, 0),
    end: numeric(section.end_s, 0),
    channels: hexToRgbChannels(colorForSection({ key: section.label }, index).border),
  }));
  const noteColors = getArray(state.result.notes).map((note) => {
    const onset = numeric(note.onset_s, 0);
    const section = sections.find((candidate) => candidate.start <= onset && onset < candidate.end);
    return section ? section.channels : null;
  });
  state.listeningGeometry = {
    width,
    height,
    ratio,
    keys,
    keyboardHeight,
    blackHeight: keyboardHeight * 0.62,
    strikeY,
    noteColors,
    fallSpeed: strikeY / LISTEN_LOOKAHEAD_S,
  };
}

function hexToRgbChannels(hex) {
  let value = String(hex).replace("#", "");
  if (value.length === 3) {
    value = value.split("").map((char) => char + char).join("");
  }
  const number = parseInt(value, 16);
  if (Number.isNaN(number)) {
    return null;
  }
  return `${(number >> 16) & 255}, ${(number >> 8) & 255}, ${number & 255}`;
}

function traceRoundedRect(context, x, y, rectWidth, rectHeight, radius) {
  context.beginPath();
  if (context.roundRect) {
    context.roundRect(x, y, rectWidth, rectHeight, Math.min(radius, rectWidth / 2, rectHeight / 2));
  } else {
    context.rect(x, y, rectWidth, rectHeight);
  }
}

// One frame of the falling-notes view: bars rain down so that their bottom edge
// meets the keyboard exactly when the note sounds, sounding keys light up, and
// the HUD flips to whichever chord/scale pill covers the current time.
function paintListeningFrame(time) {
  const geometry = state.listeningGeometry;
  if (!geometry || !state.result) {
    return;
  }
  const context = el.listeningCanvas.getContext("2d");
  context.setTransform(geometry.ratio, 0, 0, geometry.ratio, 0, 0);
  context.clearRect(0, 0, geometry.width, geometry.height);

  // Faint lane guides on every C keep octaves readable while notes fall.
  context.strokeStyle = "rgba(70, 79, 75, 0.35)";
  context.lineWidth = 1;
  for (const [pitch, key] of geometry.keys) {
    if (pitch % 12 === 0) {
      context.beginPath();
      context.moveTo(key.x + 0.5, 0);
      context.lineTo(key.x + 0.5, geometry.strikeY);
      context.stroke();
    }
  }

  const activePitches = new Set();
  const horizon = time + LISTEN_LOOKAHEAD_S;

  // Box notes descend framing their passage: boxes go under the bars so the
  // notes stay crisp, the label chips go on top afterward so they stay legible.
  const annotationRects = listeningAnnotationRects(geometry, time, horizon);
  context.setLineDash([6, 4]);
  context.strokeStyle = "rgba(240, 198, 108, 0.75)";
  context.fillStyle = "rgba(238, 176, 78, 0.08)";
  context.lineWidth = 1.5;
  for (const box of annotationRects) {
    traceRoundedRect(context, box.left, box.top, box.right - box.left, box.bottom - box.top, 4);
    context.fill();
    context.stroke();
  }
  context.setLineDash([]);

  for (const [index, note] of getArray(state.result.notes).entries()) {
    const onset = numeric(note.onset_s, 0);
    const offset = Math.max(numeric(note.offset_s, onset), onset + 0.05);
    if (offset <= time || onset >= horizon) {
      continue;
    }
    const pitch = Math.round(numeric(note.pitch, 60));
    const key = geometry.keys.get(pitch);
    const sounding = onset <= time && time < offset;
    if (sounding) {
      activePitches.add(pitch);
    }
    if (!key) {
      continue;
    }
    const bottom = geometry.strikeY - (onset - time) * geometry.fallSpeed;
    const top = geometry.strikeY - (offset - time) * geometry.fallSpeed;
    const y = Math.max(0, top);
    const barHeight = Math.min(geometry.strikeY, bottom) - y;
    if (barHeight <= 0) {
      continue;
    }
    const velocity = clamp(numeric(note.velocity, 64) / 127, 0, 1);
    const inset = key.black ? 1 : 2;
    const barWidth = Math.max(1, key.width - inset * 2);
    const channels = geometry.noteColors[index] || "238, 176, 78";
    traceRoundedRect(context, key.x + inset, y, barWidth, barHeight, 3);
    context.fillStyle = sounding ? `rgba(${channels}, 1)` : `rgba(${channels}, ${0.55 + velocity * 0.4})`;
    context.fill();
    context.strokeStyle = sounding ? "rgba(255, 250, 230, 0.95)" : "rgba(255, 255, 255, 0.35)";
    context.lineWidth = sounding ? 1.4 : 0.7;
    context.stroke();
  }

  for (const box of annotationRects) {
    drawAnnotationChip(context, geometry, box);
  }

  // Keyboard: whites first, then blacks on top, then the strike line.
  context.fillStyle = "#0c0e0d";
  context.fillRect(0, geometry.strikeY, geometry.width, geometry.keyboardHeight);
  for (const [pitch, key] of geometry.keys) {
    if (key.black) {
      continue;
    }
    context.fillStyle = keySynth.voices.has(pitch) ? "#ef7a6d" : activePitches.has(pitch) ? "#eeb04e" : "#e8ece8";
    context.fillRect(key.x + 0.5, geometry.strikeY, key.width - 1, geometry.keyboardHeight);
  }
  context.fillStyle = "#202421";
  context.font = "10px ui-sans-serif, system-ui, sans-serif";
  context.textAlign = "center";
  context.textBaseline = "bottom";
  for (const [pitch, key] of geometry.keys) {
    if (!key.black && pitch % 12 === 0) {
      context.fillText(noteName(pitch), key.x + key.width / 2, geometry.height - 4);
    }
  }
  for (const [pitch, key] of geometry.keys) {
    if (!key.black) {
      continue;
    }
    context.fillStyle = keySynth.voices.has(pitch) ? "#b8544f" : activePitches.has(pitch) ? "#c98f2e" : "#17191b";
    context.fillRect(key.x, geometry.strikeY, key.width, geometry.blackHeight);
  }
  context.fillStyle = "#f05d5e";
  context.fillRect(0, geometry.strikeY - 1.5, geometry.width, 2);

  updateListeningHud(time);
}

// Where each box note sits in the falling view right now: the same time->y
// fall as the bars, x spanning the annotated pitch range's key lanes, so a
// framed passage reaches the keyboard exactly when its notes do.
function listeningAnnotationRects(geometry, time, horizon) {
  const rects = [];
  for (const annotation of getRollAnnotations()) {
    const start = numeric(annotation.start_s, 0);
    const end = Math.max(numeric(annotation.end_s, start), start + 0.05);
    if (end <= time || start >= horizon) {
      continue;
    }
    let left = null;
    let right = null;
    for (const [pitch, key] of geometry.keys) {
      if (pitch < annotation.low_pitch || pitch > annotation.high_pitch) {
        continue;
      }
      left = left === null ? key.x : Math.min(left, key.x);
      right = right === null ? key.x + key.width : Math.max(right, key.x + key.width);
    }
    if (left === null) {
      continue;
    }
    const bottom = Math.min(geometry.strikeY, geometry.strikeY - (start - time) * geometry.fallSpeed);
    const top = Math.max(0, geometry.strikeY - (end - time) * geometry.fallSpeed);
    if (bottom - top < 2) {
      continue;
    }
    rects.push({ left, right, top, bottom, label: exactText(annotation.label) });
  }
  return rects;
}

// The label rides the box's bottom-left corner — the edge that meets the
// keyboard when the passage begins — clamped on-canvas while the box is
// sliding through the strike line.
function drawAnnotationChip(context, geometry, box) {
  const chipHeight = 16;
  // No label until the box's bottom edge has descended past chip height, so
  // an entering chip rides the edge down instead of pinning to the top corner
  // (where it would collide with the HUD).
  if (!box.label || box.bottom < chipHeight + 8) {
    return;
  }
  context.save();
  context.font = "700 10px ui-sans-serif, system-ui, sans-serif";
  context.textAlign = "left";
  context.textBaseline = "middle";
  const chipWidth = Math.min(context.measureText(box.label).width + 12, geometry.width - 8);
  const chipX = clamp(box.left, 2, geometry.width - chipWidth - 2);
  const chipY = clamp(box.bottom - chipHeight - 3, 2, geometry.strikeY - chipHeight - 2);
  traceRoundedRect(context, chipX, chipY, chipWidth, chipHeight, 3);
  context.fillStyle = "#221a0d";
  context.fill();
  context.strokeStyle = "rgba(240, 198, 108, 0.85)";
  context.lineWidth = 1;
  context.stroke();
  context.beginPath();
  context.rect(chipX + 2, chipY, chipWidth - 8, chipHeight);
  context.clip();
  context.fillStyle = "#f0c66c";
  context.fillText(box.label, chipX + 6, chipY + chipHeight / 2 + 0.5);
  context.restore();
}

// The HUD boxes exist only while something is labeled at the current time; an
// unlabeled stretch hides the box rather than showing a placeholder.
function updateListeningHud(time) {
  const within = (item) => numeric(item.start_s, 0) <= time && time < numeric(item.end_s, 0);
  const chord = timelineForKind("chord").find(within);
  const scale = timelineForKind("scale").find(within);
  const chordText = chord ? exactText(chord.label) : "";
  const scaleText = scale ? exactText(scale.label) : "";
  el.listeningChordBox.hidden = !chordText;
  el.listeningScaleBox.hidden = !scaleText;
  if (chordText && el.listeningChord.textContent !== chordText) {
    el.listeningChord.textContent = chordText;
  }
  if (scaleText && el.listeningScale.textContent !== scaleText) {
    el.listeningScale.textContent = scaleText;
  }
}

// ---------------------------------------------------------------------------
// Play-keys synth: Web Audio voices for the listening keyboard. Lives outside
// `state` because these are audio-graph handles, not renderable UI state.
const keySynth = {
  context: null,
  master: null,
  wave: null,
  voices: new Map(), // pitch -> { oscillator, gain }
  pointers: new Map(), // pointerId -> { clientX, clientY, pitch } while held
};
const PLAY_KEYS_MAX_VOICES = 16;

function ensureKeySynth() {
  // A closed context can never make sound again (output device torn down,
  // OS-level audio reset); throw the whole graph away and rebuild fresh.
  if (keySynth.context && keySynth.context.state === "closed") {
    discardKeySynth();
  }
  if (!keySynth.context) {
    const Context = window.AudioContext || window.webkitAudioContext;
    if (!Context) {
      return null;
    }
    const context = new Context();
    const master = context.createGain();
    master.gain.value = 0.6;
    // Soft limiter so a handful of held keys sums without clipping.
    const limiter = context.createDynamicsCompressor();
    limiter.threshold.value = -12;
    limiter.knee.value = 24;
    limiter.ratio.value = 12;
    limiter.attack.value = 0.002;
    limiter.release.value = 0.18;
    master.connect(limiter);
    limiter.connect(context.destination);
    // Harmonic recipe for a struck string: dominant fundamental with quickly
    // fading upper partials — bright enough to place by ear, no synth buzz.
    const partials = [0, 1, 0.5, 0.32, 0.18, 0.09, 0.06, 0.035, 0.02];
    keySynth.wave = context.createPeriodicWave(new Float32Array(partials.length), Float32Array.from(partials));
    keySynth.context = context;
    keySynth.master = master;
  }
  if (keySynth.context.state !== "running") {
    // "suspended" (autoplay policy) or "interrupted" (Safari): resume inside
    // this user gesture. If the browser refuses — usually a stale output route
    // after switching audio devices — discard so the next press rebuilds
    // against the current device instead of staying silent forever.
    const context = keySynth.context;
    context.resume().catch(() => {
      if (keySynth.context === context) {
        discardKeySynth();
      }
      context.close().catch(() => {});
    });
  }
  return keySynth.context;
}

function discardKeySynth() {
  keySynth.context = null;
  keySynth.master = null;
  keySynth.wave = null;
  keySynth.voices.clear();
}

// The pipeline stores librosa's estimate of how far the recording sits from
// A440 (positive = sharp), so shifting the synth by the same signed amount
// lands played keys on the recording's actual pitch.
function keyTuningCents() {
  const cents = Number(state.result?.tuning_offset_cents);
  return Number.isFinite(cents) ? clamp(cents, -100, 100) : 0;
}

function keyFrequency(pitch) {
  return 440 * 2 ** ((pitch - 69) / 12 + keyTuningCents() / 1200);
}

function startKeyVoice(pitch) {
  const context = ensureKeySynth();
  if (!context) {
    return;
  }
  stopKeyVoice(pitch, true);
  if (keySynth.voices.size >= PLAY_KEYS_MAX_VOICES) {
    stopKeyVoice(keySynth.voices.keys().next().value, true);
  }
  const now = context.currentTime;
  const frequency = keyFrequency(pitch);
  const oscillator = context.createOscillator();
  oscillator.setPeriodicWave(keySynth.wave);
  oscillator.frequency.value = frequency;
  // Hammer brightness fades as the note rings, like felt on string.
  const filter = context.createBiquadFilter();
  filter.type = "lowpass";
  filter.Q.value = 0.5;
  filter.frequency.setValueAtTime(clamp(frequency * 9, 900, 9000), now);
  filter.frequency.exponentialRampToValueAtTime(clamp(frequency * 2.5, 700, 9000), now + 1.6);
  const gain = context.createGain();
  // Treble keys slightly softer, and shorter, the way shorter strings ring.
  const peak = 0.45 * (1 - clamp((pitch - 21) / 174, 0, 0.35));
  const decay = clamp(6 - (pitch - 21) * 0.045, 1.5, 6);
  gain.gain.setValueAtTime(0.0001, now);
  gain.gain.exponentialRampToValueAtTime(peak, now + 0.004);
  gain.gain.exponentialRampToValueAtTime(peak * 0.28, now + 0.55);
  gain.gain.exponentialRampToValueAtTime(0.0008, now + decay);
  oscillator.connect(filter);
  filter.connect(gain);
  gain.connect(keySynth.master);
  oscillator.start(now);
  oscillator.stop(now + decay + 0.1);
  const voice = { oscillator, gain };
  oscillator.onended = () => {
    gain.disconnect();
    if (keySynth.voices.get(pitch) === voice) {
      keySynth.voices.delete(pitch);
      paintListeningFrame(state.playheadTime);
    }
  };
  keySynth.voices.set(pitch, voice);
}

function stopKeyVoice(pitch, immediate = false) {
  const voice = keySynth.voices.get(pitch);
  if (!voice) {
    return;
  }
  keySynth.voices.delete(pitch);
  const now = keySynth.context.currentTime;
  const release = immediate ? 0.02 : 0.18; // damper settling onto the string
  voice.gain.gain.cancelScheduledValues(now);
  voice.gain.gain.setValueAtTime(Math.max(voice.gain.gain.value, 0.0001), now);
  voice.gain.gain.exponentialRampToValueAtTime(0.0001, now + release);
  voice.oscillator.onended = () => voice.gain.disconnect();
  voice.oscillator.stop(now + release + 0.05);
}

function releaseAllPlayedKeys() {
  keySynth.pointers.clear();
  for (const pitch of [...keySynth.voices.keys()]) {
    stopKeyVoice(pitch);
  }
  if (state.listeningGeometry) {
    paintListeningFrame(state.playheadTime);
  }
}

// Map a pointer position to a playable pitch: a keyboard key, or a falling
// note bar above it. Black keys sit on top of the whites, so they win while
// the press is within their shorter height.
function keyPitchAtPoint(event) {
  const geometry = state.listeningGeometry;
  if (!geometry) {
    return null;
  }
  const rect = el.listeningCanvas.getBoundingClientRect();
  const x = event.clientX - rect.left;
  const y = event.clientY - rect.top;
  if (y > geometry.height) {
    return null;
  }
  if (y < geometry.strikeY) {
    return fallingNotePitchAt(geometry, x, y);
  }
  if (y <= geometry.strikeY + geometry.blackHeight) {
    for (const [pitch, key] of geometry.keys) {
      if (key.black && x >= key.x && x <= key.x + key.width) {
        return pitch;
      }
    }
  }
  for (const [pitch, key] of geometry.keys) {
    if (!key.black && x >= key.x && x < key.x + key.width) {
      return pitch;
    }
  }
  return null;
}

// A falling note bar is playable too: pressing it sounds the same synthesized
// pitch its key would, so a paused frame can be auditioned note by note. The
// rects mirror paintListeningFrame's bar math at the current playhead time.
function fallingNotePitchAt(geometry, x, y) {
  const time = state.playheadTime;
  const horizon = time + LISTEN_LOOKAHEAD_S;
  let hit = null;
  for (const note of getArray(state.result?.notes)) {
    const onset = numeric(note.onset_s, 0);
    const offset = Math.max(numeric(note.offset_s, onset), onset + 0.05);
    if (offset <= time || onset >= horizon) {
      continue;
    }
    const pitch = Math.round(numeric(note.pitch, 60));
    const key = geometry.keys.get(pitch);
    if (!key) {
      continue;
    }
    const inset = key.black ? 1 : 2;
    if (x < key.x + inset || x > key.x + inset + Math.max(1, key.width - inset * 2)) {
      continue;
    }
    const bottom = Math.min(geometry.strikeY, geometry.strikeY - (onset - time) * geometry.fallSpeed);
    const top = Math.max(0, geometry.strikeY - (offset - time) * geometry.fallSpeed);
    if (y >= top && y <= bottom) {
      hit = pitch; // later notes draw on top, so the last match wins
    }
  }
  return hit;
}

// A press anywhere on the canvas starts a sweep, even over empty space: the
// held pointer then sounds whatever key or bar it crosses and releases each
// note as it moves past.
function beginKeyPress(event) {
  if (!state.playKeysMode || event.button > 0 || !state.listeningGeometry) {
    return;
  }
  event.preventDefault();
  try {
    el.listeningCanvas.setPointerCapture(event.pointerId);
  } catch {
    // A pointer that is no longer active cannot be captured; the sweep still
    // tracks it through the move/up events that follow.
  }
  keySynth.pointers.set(event.pointerId, { clientX: event.clientX, clientY: event.clientY, pitch: null });
  sweepPointerTo(event.pointerId, keyPitchAtPoint(event));
  paintListeningFrame(state.playheadTime);
}

function moveKeyPress(event) {
  const held = keySynth.pointers.get(event.pointerId);
  if (!held) {
    return;
  }
  // Coalesced samples keep a fast sweep from skipping the narrow bars that
  // fall between two frames' pointer positions.
  const samples = event.getCoalescedEvents?.() ?? [];
  let changed = false;
  for (const sample of samples.length ? samples : [event]) {
    held.clientX = sample.clientX;
    held.clientY = sample.clientY;
    changed = sweepPointerTo(event.pointerId, keyPitchAtPoint(sample)) || changed;
  }
  if (changed) {
    paintListeningFrame(state.playheadTime);
  }
}

function endKeyPress(event) {
  if (!keySynth.pointers.has(event.pointerId)) {
    return;
  }
  sweepPointerTo(event.pointerId, null);
  keySynth.pointers.delete(event.pointerId);
  paintListeningFrame(state.playheadTime);
}

// Move a held pointer onto a pitch (or off every pitch with null): the note it
// leaves releases unless another pointer still holds it, the one it enters
// starts. Returns whether anything sounded or released.
function sweepPointerTo(pointerId, pitch) {
  const held = keySynth.pointers.get(pointerId);
  if (!held || held.pitch === pitch) {
    return false;
  }
  const previous = held.pitch;
  held.pitch = pitch;
  if (previous !== null && !isPitchHeld(previous)) {
    stopKeyVoice(previous);
  }
  if (pitch !== null) {
    startKeyVoice(pitch);
  }
  return true;
}

function isPitchHeld(pitch) {
  for (const held of keySynth.pointers.values()) {
    if (held.pitch === pitch) {
      return true;
    }
  }
  return false;
}

// Wheel while a key-press is held scrubs the song silently: playback pauses,
// and the note curtain moves with the scroll so upcoming MIDI can be pulled
// down through the held click and auditioned. Without a held press the wheel
// keeps its normal page-scrolling meaning.
function handleListeningWheel(event) {
  if (!state.playKeysMode || !state.listeningGeometry || !state.result || keySynth.pointers.size === 0) {
    return;
  }
  event.preventDefault();
  if (state.waveSurfer?.isPlaying()) {
    state.waveSurfer.pause();
  }
  const geometry = state.listeningGeometry;
  // deltaMode 1/2 report lines/pages, not pixels; 16px per line is the usual
  // browser equivalence, one viewport per page.
  const pixels = event.deltaMode === 1 ? event.deltaY * 16 : event.deltaMode === 2 ? event.deltaY * geometry.height : event.deltaY;
  const duration = Math.max(state.duration, estimateDuration(state.result), 0.001);
  const target = clamp(state.playheadTime + (pixels * LISTEN_SCRUB_GAIN) / geometry.fallSpeed, 0, duration);
  if (target === state.playheadTime) {
    return;
  }
  seekToTime(target);
  resweepHeldPointers();
}

// After the curtain moves under stationary held pointers, re-test what each
// one now touches so a bar scrolling into a held click sounds and a bar
// scrolling out of it releases.
function resweepHeldPointers() {
  let changed = false;
  for (const [pointerId, held] of keySynth.pointers) {
    changed = sweepPointerTo(pointerId, keyPitchAtPoint(held)) || changed;
  }
  if (changed) {
    paintListeningFrame(state.playheadTime);
  }
}

function displayedPitches(notes, compact) {
  if (compact) {
    const used = [...new Set(notes.map((note) => Math.round(numeric(note.pitch, 60))))]
      .filter((pitch) => pitch >= 0 && pitch <= 127)
      .sort((left, right) => right - left);
    if (used.length) {
      return used;
    }
  }
  let minPitch = 48;
  let maxPitch = 72;
  if (notes.length) {
    minPitch = Math.max(21, Math.min(...notes.map((note) => Math.round(numeric(note.pitch, 60)))) - 2);
    maxPitch = Math.min(108, Math.max(...notes.map((note) => Math.round(numeric(note.pitch, 60)))) + 2);
    const missingRows = 24 - (maxPitch - minPitch + 1);
    if (missingRows > 0) {
      minPitch = Math.max(21, minPitch - Math.ceil(missingRows / 2));
      maxPitch = Math.min(108, maxPitch + Math.floor(missingRows / 2));
    }
  }
  const pitches = [];
  for (let pitch = maxPitch; pitch >= minPitch; pitch -= 1) {
    pitches.push(pitch);
  }
  return pitches;
}

function renderPianoKeys(pitches, compact, height) {
  el.pianoKeys.textContent = "";
  el.pianoKeys.style.height = `${height}px`;
  pitches.forEach((pitch, rowIndex) => {
    const key = document.createElement("span");
    key.className = "piano-key";
    key.dataset.pitch = String(pitch);
    if (BLACK_PITCH_CLASSES.has(pitch % 12)) {
      key.classList.add("is-black");
    }
    key.style.top = `${rowIndex * PIANO_ROW_HEIGHT}px`;
    key.style.height = `${PIANO_ROW_HEIGHT}px`;
    // Compact mode labels every row; full mode labels octaves and the extremes.
    if (compact || pitch % 12 === 0 || rowIndex === 0 || rowIndex === pitches.length - 1) {
      key.textContent = noteName(pitch);
    }
    el.pianoKeys.appendChild(key);
  });
}

// Snap a time to the nearest detected note onset/offset within the threshold; returns
// the input unchanged when nothing is close enough. No grid is ever involved.
function snapToNoteEdge(time, thresholdS) {
  const times = state.snapTimes;
  if (!times.length) {
    return time;
  }
  let low = 0;
  let high = times.length - 1;
  while (low < high) {
    const mid = (low + high) >> 1;
    if (times[mid] < time) {
      low = mid + 1;
    } else {
      high = mid;
    }
  }
  let best = times[low];
  if (low > 0 && Math.abs(times[low - 1] - time) < Math.abs(best - time)) {
    best = times[low - 1];
  }
  return Math.abs(best - time) <= thresholdS ? best : time;
}

function renderPillStrip(kind, pixelsPerSecond, duration, width) {
  const track = PILL_TRACKS[kind];
  const strip = track.strip();
  strip.textContent = "";
  strip.style.width = `${width}px`;
  strip.style.height = `${CHORD_STRIP_HEIGHT}px`;
  strip.dataset.pixelsPerSecond = String(pixelsPerSecond);
  const items = timelineForKind(kind);
  if (state.selectedPill?.kind === kind && state.selectedPill.index >= items.length) {
    state.selectedPill = null;
    el.chordInspector.hidden = true;
  }
  if (state.multiSelection?.kind === kind) {
    state.multiSelection.indices = state.multiSelection.indices.filter((index) => index < items.length);
    if (!state.multiSelection.indices.length) {
      state.multiSelection = null;
    }
  }

  items.forEach((item, index) => {
    const start = clamp(numeric(item.start_s, 0), 0, duration);
    const end = clamp(numeric(item.end_s, start), start, duration);
    const block = document.createElement("div");
    block.className = `pill pill-${kind}`;
    block.dataset.pillIndex = String(index);
    block.dataset.testid = `piano-${kind}-${index}`;
    block.style.left = `${start * pixelsPerSecond}px`;
    block.style.width = `${Math.max(6, (end - start) * pixelsPerSecond)}px`;
    block.title = `${exactText(item.label)} ${formatRange(start, end)} — double-click to rename`;
    if (kind === "section") {
      const color = colorForSection({ key: item.label }, index);
      block.style.setProperty("--pill-bg", color.bg);
      block.style.setProperty("--pill-border", color.border);
      block.style.setProperty("--pill-text", color.text);
    }
    const inMulti = state.multiSelection?.kind === kind && state.multiSelection.indices.includes(index);
    if (inMulti || (state.selectedPill?.kind === kind && state.selectedPill.index === index)) {
      block.classList.add("is-selected");
    }

    const label = document.createElement("span");
    label.className = "pill-label";
    label.textContent = exactText(item.label);
    const startHandle = document.createElement("span");
    startHandle.className = "pill-handle is-start";
    const endHandle = document.createElement("span");
    endHandle.className = "pill-handle is-end";
    block.append(startHandle, label, endHandle);

    block.addEventListener("pointerdown", (event) => beginPillDrag(event, kind, item, block));
    block.addEventListener("dblclick", (event) => {
      event.stopPropagation();
      startPillLabelEdit(kind, timelineForKind(kind).indexOf(item));
    });
    strip.appendChild(block);
  });

  // A label wider than its pill drops below the row as a solid chip on a
  // short leader line. Chips lane-pack left to right — a chip that would
  // overlap the previous one in its lane starts a new lane — so every label
  // reads in full with no overlap, and the strip grows to fit the lanes.
  const lanes = [];
  const overflowing = [];
  for (const block of strip.querySelectorAll(".pill")) {
    const label = block.querySelector(".pill-label");
    if (label && label.scrollWidth > block.clientWidth - 2) {
      overflowing.push({ block, label });
    }
  }
  overflowing.sort((a, b) => parseFloat(a.block.style.left) - parseFloat(b.block.style.left));
  for (const { block, label } of overflowing) {
    block.classList.add("has-long-label");
    const pillLeft = parseFloat(block.style.left);
    const chipWidth = label.offsetWidth;
    const chipLeft = clamp(pillLeft, 0, Math.max(0, width - chipWidth));
    let lane = lanes.findIndex((laneRight) => laneRight + 8 <= chipLeft);
    if (lane === -1) {
      lane = lanes.length;
      lanes.push(0);
    }
    lanes[lane] = chipLeft + chipWidth;
    label.style.left = `${chipLeft - pillLeft}px`;
    label.style.top = `${27 + lane * 18}px`;
  }
  strip.classList.toggle("has-chip-rows", lanes.length > 0);
  const stripHeight = CHORD_STRIP_HEIGHT + lanes.length * 18 + (lanes.length ? 3 : 0);
  strip.style.height = `${stripHeight}px`;
  return stripHeight;
}

function beginPillDrag(event, kind, item, block) {
  if (event.button !== 0 || state.pillDrag || block.querySelector(".pill-edit-input")) {
    return;
  }
  event.preventDefault();
  const duration = Math.max(state.duration, estimateDuration(state.result), 0.001);
  const pixelsPerSecond = numeric(PILL_TRACKS[kind].strip().dataset.pixelsPerSecond, 0);
  if (!pixelsPerSecond) {
    return;
  }
  const mode = event.target.classList?.contains("is-start")
    ? "start"
    : event.target.classList?.contains("is-end")
      ? "end"
      : "move";
  const drag = {
    block,
    duration,
    item,
    kind,
    mode,
    moved: false,
    shiftKey: Boolean(event.shiftKey),
    originClientX: event.clientX,
    originEnd: numeric(item.end_s, 0),
    originStart: numeric(item.start_s, 0),
    pendingEnd: numeric(item.end_s, 0),
    pendingStart: numeric(item.start_s, 0),
    pixelsPerSecond,
    pointerId: event.pointerId,
  };
  state.pillDrag = drag;
  block.classList.add("is-dragging");
  showDragGuides(kind, drag.pendingStart, drag.pendingEnd, pixelsPerSecond);
  try {
    block.setPointerCapture(event.pointerId);
  } catch (_error) {
    // Synthetic pointer events are not backed by a live pointer; dragging still works.
  }
  // Listeners live on window, not the pill: the drag must end even if the pointer is
  // released off-element, capture failed, or the pill node was replaced mid-drag.
  window.addEventListener("pointermove", onPillDragMove);
  window.addEventListener("pointerup", onPillDragEnd);
  window.addEventListener("pointercancel", onPillDragCancel);
}

// Temporary boundary lines through the note area while a pill is dragged, so its
// edges can be placed against the notes; they disappear on release.
const DRAG_GUIDE_COLORS = {
  chord: "rgba(238, 176, 78, 0.9)",
  scale: "rgba(198, 121, 186, 0.9)",
  section: "rgba(226, 234, 230, 0.85)",
};

function showDragGuides(kind, startS, endS, pixelsPerSecond) {
  const color = DRAG_GUIDE_COLORS[kind] || DRAG_GUIDE_COLORS.section;
  for (const guide of [el.dragGuideStart, el.dragGuideEnd]) {
    guide.style.setProperty("--guide-color", color);
    guide.hidden = false;
  }
  updateDragGuides(startS, endS, pixelsPerSecond);
}

function updateDragGuides(startS, endS, pixelsPerSecond) {
  el.dragGuideStart.style.left = `${startS * pixelsPerSecond}px`;
  el.dragGuideEnd.style.left = `${endS * pixelsPerSecond}px`;
}

function hideDragGuides() {
  el.dragGuideStart.hidden = true;
  el.dragGuideEnd.hidden = true;
}

function onPillDragMove(event) {
  const drag = state.pillDrag;
  if (!drag || event.pointerId !== drag.pointerId) {
    return;
  }
  const deltaX = event.clientX - drag.originClientX;
  if (Math.abs(deltaX) > 3) {
    drag.moved = true;
  }
  const deltaTime = deltaX / drag.pixelsPerSecond;
  const length = drag.originEnd - drag.originStart;
  // Snap within 8 screen pixels to detected note starts/ends — never to a grid.
  const snapThreshold = 8 / drag.pixelsPerSecond;
  if (drag.mode === "move") {
    let start = clamp(drag.originStart + deltaTime, 0, Math.max(0, drag.duration - length));
    const snappedStart = snapToNoteEdge(start, snapThreshold);
    if (snappedStart !== start) {
      start = clamp(snappedStart, 0, Math.max(0, drag.duration - length));
    } else {
      const snappedEnd = snapToNoteEdge(start + length, snapThreshold);
      start = clamp(snappedEnd - length, 0, Math.max(0, drag.duration - length));
    }
    drag.pendingStart = start;
    drag.pendingEnd = start + length;
  } else if (drag.mode === "start") {
    const start = snapToNoteEdge(clamp(drag.originStart + deltaTime, 0, drag.originEnd - MIN_CHORD_LENGTH_S), snapThreshold);
    drag.pendingStart = clamp(start, 0, drag.originEnd - MIN_CHORD_LENGTH_S);
    drag.pendingEnd = drag.originEnd;
  } else {
    const end = snapToNoteEdge(clamp(drag.originEnd + deltaTime, drag.originStart + MIN_CHORD_LENGTH_S, drag.duration), snapThreshold);
    drag.pendingStart = drag.originStart;
    drag.pendingEnd = clamp(end, drag.originStart + MIN_CHORD_LENGTH_S, drag.duration);
  }
  drag.block.style.left = `${drag.pendingStart * drag.pixelsPerSecond}px`;
  drag.block.style.width = `${Math.max(6, (drag.pendingEnd - drag.pendingStart) * drag.pixelsPerSecond)}px`;
  drag.block.title = `${exactText(drag.item.label)} ${formatRange(drag.pendingStart, drag.pendingEnd)}`;
  updateDragGuides(drag.pendingStart, drag.pendingEnd, drag.pixelsPerSecond);
}

function onPillDragEnd(event) {
  const drag = state.pillDrag;
  if (!drag || event.pointerId !== drag.pointerId) {
    return;
  }
  releasePillDrag(drag, event);
  if (!drag.moved) {
    const index = timelineForKind(drag.kind).indexOf(drag.item);
    if (drag.shiftKey && index >= 0) {
      extendPillSelection(drag.kind, index);
    } else {
      selectPillByRef(drag.kind, drag.item);
    }
    return;
  }
  drag.item.start_s = roundTime(drag.pendingStart);
  drag.item.end_s = roundTime(drag.pendingEnd);
  const timeline = timelineForKind(drag.kind);
  sortTimeline(timeline);
  state.selectedPill = { kind: drag.kind, index: timeline.indexOf(drag.item) };
  markAnnotationsDirty(`${PILL_TRACKS[drag.kind].noun} timing updated.`);
  selectPillByRef(drag.kind, drag.item);
}

function onPillDragCancel(event) {
  const drag = state.pillDrag;
  if (!drag || event.pointerId !== drag.pointerId) {
    return;
  }
  releasePillDrag(drag, event);
  renderPianoRoll();
}

function releasePillDrag(drag, event) {
  hideDragGuides();
  drag.block.classList.remove("is-dragging");
  window.removeEventListener("pointermove", onPillDragMove);
  window.removeEventListener("pointerup", onPillDragEnd);
  window.removeEventListener("pointercancel", onPillDragCancel);
  if (drag.block.hasPointerCapture?.(event.pointerId)) {
    drag.block.releasePointerCapture(event.pointerId);
  }
  state.pillDrag = null;
}

function selectPillByRef(kind, item) {
  const index = timelineForKind(kind).indexOf(item);
  selectPill(index < 0 ? null : { kind, index });
}

function selectPill(pill) {
  if (!pill || !timelineForKind(pill.kind)[pill.index]) {
    state.selectedPill = null;
    state.multiSelection = null;
    el.chordInspector.hidden = true;
    updatePillSelection();
    return;
  }
  state.selectedPill = pill;
  state.multiSelection = { kind: pill.kind, indices: [pill.index] };
  populateInspector(pill.kind, timelineForKind(pill.kind)[pill.index]);
  el.chordInspector.hidden = false;
  renderPianoRoll();
}

// Shift-click: select the whole range between the primary pill and the clicked one
// (same row only). The inspector keeps editing the primary pill.
function extendPillSelection(kind, index) {
  const primary = state.selectedPill;
  if (!primary || primary.kind !== kind) {
    selectPill({ kind, index });
    return;
  }
  const low = Math.min(primary.index, index);
  const high = Math.max(primary.index, index);
  const indices = [];
  for (let i = low; i <= high; i += 1) {
    indices.push(i);
  }
  state.multiSelection = { kind, indices };
  renderPianoRoll();
}

function selectedPillIndices() {
  if (state.multiSelection?.indices?.length) {
    return { kind: state.multiSelection.kind, indices: [...state.multiSelection.indices].sort((a, b) => a - b) };
  }
  if (state.selectedPill) {
    return { kind: state.selectedPill.kind, indices: [state.selectedPill.index] };
  }
  return null;
}

function deleteSelectedPills() {
  const selection = selectedPillIndices();
  if (!selection) {
    return;
  }
  const timeline = timelineForKind(selection.kind);
  const removable = selection.indices.filter((index) => timeline[index]);
  if (!removable.length) {
    return;
  }
  for (const index of [...removable].sort((a, b) => b - a)) {
    timeline.splice(index, 1);
  }
  state.selectedPill = null;
  state.multiSelection = null;
  el.chordInspector.hidden = true;
  const noun = PILL_TRACKS[selection.kind].noun.toLowerCase();
  markAnnotationsDirty(removable.length === 1 ? `${PILL_TRACKS[selection.kind].noun} deleted.` : `${removable.length} ${noun}s deleted.`);
}

function copySelectedPills() {
  const selection = selectedPillIndices();
  if (!selection) {
    return false;
  }
  const timeline = timelineForKind(selection.kind);
  const items = selection.indices
    .map((index) => timeline[index])
    .filter(Boolean)
    .map((item) => JSON.parse(JSON.stringify(item)))
    .sort((left, right) => left.start_s - right.start_s);
  if (!items.length) {
    return false;
  }
  state.pillClipboard = { kind: selection.kind, items };
  const noun = PILL_TRACKS[selection.kind].noun.toLowerCase();
  setAnnotationStatus(items.length === 1 ? `Copied 1 ${noun}.` : `Copied ${items.length} ${noun}s.`);
  return true;
}

function pasteClipboardPills() {
  const clipboard = state.pillClipboard;
  if (!clipboard || !state.result) {
    return false;
  }
  const timeline = timelineForKind(clipboard.kind);
  const anchor = roundTime(currentTime());
  const offset = anchor - clipboard.items[0].start_s;
  const pasted = clipboard.items.map((item) => ({
    ...JSON.parse(JSON.stringify(item)),
    start_s: roundTime(item.start_s + offset),
    end_s: roundTime(item.end_s + offset),
  }));
  timeline.push(...pasted);
  sortTimeline(timeline);
  state.selectedPill = { kind: clipboard.kind, index: timeline.indexOf(pasted[0]) };
  state.multiSelection = { kind: clipboard.kind, indices: pasted.map((item) => timeline.indexOf(item)) };
  const noun = PILL_TRACKS[clipboard.kind].noun.toLowerCase();
  markAnnotationsDirty(
    pasted.length === 1
      ? `Pasted 1 ${noun} at ${formatTime(anchor)}.`
      : `Pasted ${pasted.length} ${noun}s at ${formatTime(anchor)}.`,
  );
  return true;
}

function updatePillSelection() {
  Object.keys(PILL_TRACKS).forEach((kind) => {
    PILL_TRACKS[kind].strip().querySelectorAll(".pill").forEach((block) => {
      block.classList.toggle(
        "is-selected",
        state.selectedPill?.kind === kind && Number(block.dataset.pillIndex) === state.selectedPill.index,
      );
    });
  });
}

// Swap a pill's label for a text input; Enter/blur commits, Escape cancels.
function startPillLabelEdit(kind, index) {
  const timeline = timelineForKind(kind);
  const item = timeline[index];
  const block = PILL_TRACKS[kind].strip().querySelector(`[data-pill-index="${index}"]`);
  if (!item || !block || block.querySelector(".pill-edit-input")) {
    return;
  }
  const labelSpan = block.querySelector(".pill-label");
  labelSpan.hidden = true;
  const input = document.createElement("input");
  input.type = "text";
  input.className = "pill-edit-input";
  input.value = exactText(item.label);
  input.maxLength = 80;
  input.addEventListener("pointerdown", (event) => event.stopPropagation());
  input.addEventListener("dblclick", (event) => event.stopPropagation());
  let finished = false;
  const finish = (commit) => {
    if (finished) {
      return;
    }
    finished = true;
    const value = input.value.trim();
    input.remove();
    labelSpan.hidden = false;
    if (commit && value && value !== item.label) {
      item.label = value;
      if (state.selectedPill?.kind === kind) {
        populateInspector(kind, item);
      }
      markAnnotationsDirty(`${PILL_TRACKS[kind].noun} renamed to ${value}.`);
    } else {
      renderPianoRoll();
    }
  };
  input.addEventListener("keydown", (event) => {
    event.stopPropagation();
    if (event.key === "Enter") {
      event.preventDefault();
      finish(true);
    } else if (event.key === "Escape") {
      finish(false);
    }
  });
  input.addEventListener("blur", () => finish(true));
  block.appendChild(input);
  input.focus();
  input.select();
}

function renderRollAnnotations(pixelsPerSecond, rowIndexByPitch) {
  el.pianoRollStage.querySelectorAll(".roll-annotation").forEach((node) => node.remove());
  const annotations = getRollAnnotations();
  if (state.selectedAnnotationIndex !== null && state.selectedAnnotationIndex >= annotations.length) {
    state.selectedAnnotationIndex = null;
  }
  const pitches = state.displayedPitches;
  annotations.forEach((annotation, index) => {
    let topRow = null;
    let bottomRow = null;
    pitches.forEach((pitch, row) => {
      if (pitch <= annotation.high_pitch && pitch >= annotation.low_pitch) {
        if (topRow === null) {
          topRow = row;
        }
        bottomRow = row;
      }
    });
    if (topRow === null) {
      return;
    }
    const box = document.createElement("div");
    box.className = "roll-annotation";
    box.dataset.annotationIndex = String(index);
    box.dataset.testid = `roll-annotation-${index}`;
    box.style.left = `${numeric(annotation.start_s, 0) * pixelsPerSecond}px`;
    box.style.width = `${Math.max(6, (numeric(annotation.end_s, 0) - numeric(annotation.start_s, 0)) * pixelsPerSecond)}px`;
    box.style.top = `${topRow * PIANO_ROW_HEIGHT}px`;
    box.style.height = `${(bottomRow - topRow + 1) * PIANO_ROW_HEIGHT}px`;
    if (index === state.selectedAnnotationIndex) {
      box.classList.add("is-selected");
    }

    const label = document.createElement("span");
    label.className = "roll-annotation-label";
    label.textContent = exactText(annotation.label);
    box.appendChild(label);

    if (index === state.selectedAnnotationIndex) {
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "roll-annotation-delete";
      remove.textContent = "×";
      remove.title = "Delete this note";
      remove.setAttribute("aria-label", `Delete roll note ${exactText(annotation.label)}`);
      remove.addEventListener("pointerdown", (event) => event.stopPropagation());
      remove.addEventListener("click", (event) => {
        event.stopPropagation();
        deleteAnnotation(index);
      });
      box.appendChild(remove);
    }

    box.addEventListener("pointerdown", (event) => {
      // Only a selected box is grabbable; otherwise the click passes through as a seek.
      if (getRollAnnotations().indexOf(annotation) !== state.selectedAnnotationIndex) {
        return;
      }
      beginAnnotationMove(event, annotation, box, pixelsPerSecond);
    });
    box.addEventListener("click", (event) => {
      const current = getRollAnnotations().indexOf(annotation);
      if (current === state.selectedAnnotationIndex) {
        return;
      }
      event.stopPropagation();
      seekToTime(numeric(annotation.start_s, 0) + (event.clientX - box.getBoundingClientRect().left) / pixelsPerSecond);
    });
    box.addEventListener("dblclick", (event) => {
      event.stopPropagation();
      const current = getRollAnnotations().indexOf(annotation);
      // Straight into text editing; selection (which re-renders the boxes)
      // happens first so the edit input lands on the selected box.
      if (current !== state.selectedAnnotationIndex) {
        selectAnnotation(current);
      }
      startAnnotationLabelEdit(current);
    });
    el.pianoRollStage.appendChild(box);
    placeAnnotationLabel(label, box, pixelsPerSecond, rowIndexByPitch);
  });
}

// Put a box note's label where it hides the least music: try above, below,
// then beside the box, and take the first spot covering zero MIDI notes (or
// the least-covering one). Inside the box is the last resort.
function placeAnnotationLabel(label, box, pixelsPerSecond, rowIndexByPitch) {
  const boxLeft = parseFloat(box.style.left);
  const boxTop = parseFloat(box.style.top);
  const boxWidth = parseFloat(box.style.width);
  const boxHeight = parseFloat(box.style.height);
  const labelWidth = label.offsetWidth || 40;
  const labelHeight = label.offsetHeight || 19;
  const stageWidth = state.rollGeometry?.width ?? el.pianoRollStage.clientWidth;
  const stageHeight = state.rollGeometry?.height ?? el.pianoRollStage.clientHeight;
  const candidates = [
    { left: boxLeft, top: boxTop - labelHeight - 3 },
    { left: boxLeft, top: boxTop + boxHeight + 4 },
    { left: boxLeft + boxWidth + 6, top: boxTop - 1 },
    { left: boxLeft - labelWidth - 6, top: boxTop - 1 },
    { left: boxLeft + 2, top: boxTop + 2 },
  ];
  const notes = getArray(state.result?.notes);
  let best = null;
  for (const spot of candidates) {
    if (spot.left < 0 || spot.top < 0 || spot.left + labelWidth > stageWidth || spot.top + labelHeight > stageHeight) {
      continue;
    }
    let covered = 0;
    for (const note of notes) {
      const row = rowIndexByPitch.get(Math.round(numeric(note.pitch, 60)));
      if (row === undefined) {
        continue;
      }
      const noteTop = row * PIANO_ROW_HEIGHT;
      if (noteTop >= spot.top + labelHeight || noteTop + PIANO_ROW_HEIGHT <= spot.top) {
        continue;
      }
      const noteLeft = numeric(note.onset_s, 0) * pixelsPerSecond;
      const noteRight = numeric(note.offset_s, 0) * pixelsPerSecond;
      if (noteLeft < spot.left + labelWidth && noteRight > spot.left) {
        covered += 1;
      }
    }
    if (!best || covered < best.covered) {
      best = { left: spot.left, top: spot.top, covered };
    }
    if (covered === 0) {
      break;
    }
  }
  if (!best) {
    best = { left: candidates[0].left, top: candidates[0].top };
  }
  label.style.left = `${best.left - boxLeft}px`;
  label.style.top = `${best.top - boxTop}px`;
}

function selectAnnotation(index) {
  const annotations = getRollAnnotations();
  state.selectedAnnotationIndex = index === null || index < 0 || index >= annotations.length ? null : index;
  renderPianoRoll();
}

function deleteAnnotation(index) {
  const annotations = getRollAnnotations();
  if (!annotations[index]) {
    return;
  }
  annotations.splice(index, 1);
  state.selectedAnnotationIndex = null;
  markAnnotationsDirty("Roll note deleted.");
}

function beginAnnotationDraw(event) {
  if (!state.annotateMode || !state.result || event.button !== 0) {
    return;
  }
  event.preventDefault();
  // Stage rect, not canvas rect — the canvas is a translated window in the
  // stage, and the ghost box is positioned in stage coordinates.
  const rect = el.pianoRollStage.getBoundingClientRect();
  const duration = Math.max(state.duration, estimateDuration(state.result), 0.001);
  const pixelsPerSecond = rect.width / duration;
  const originX = event.clientX - rect.left;
  const originY = event.clientY - rect.top;
  const ghost = document.createElement("div");
  ghost.className = "roll-annotation is-draft";
  el.pianoRollStage.appendChild(ghost);
  const update = (moveEvent) => {
    const x = moveEvent.clientX - rect.left;
    const y = moveEvent.clientY - rect.top;
    ghost.style.left = `${Math.min(originX, x)}px`;
    ghost.style.top = `${Math.min(originY, y)}px`;
    ghost.style.width = `${Math.abs(x - originX)}px`;
    ghost.style.height = `${Math.abs(y - originY)}px`;
    return { x, y };
  };
  update(event);
  const onMove = (moveEvent) => update(moveEvent);
  const onUp = (upEvent) => {
    window.removeEventListener("pointermove", onMove);
    window.removeEventListener("pointerup", onUp);
    const { x, y } = update(upEvent);
    ghost.remove();
    const widthPx = Math.abs(x - originX);
    const heightPx = Math.abs(y - originY);
    if (widthPx < 6 || heightPx < PIANO_ROW_HEIGHT / 2) {
      return;
    }
    const pitches = state.displayedPitches;
    if (!pitches.length) {
      return;
    }
    const rowAt = (py) => clamp(Math.floor(py / PIANO_ROW_HEIGHT), 0, pitches.length - 1);
    const topRow = rowAt(Math.min(originY, y));
    const bottomRow = rowAt(Math.max(originY, y));
    const annotation = {
      start_s: roundTime(clamp(Math.min(originX, x) / pixelsPerSecond, 0, duration)),
      end_s: roundTime(clamp(Math.max(originX, x) / pixelsPerSecond, 0, duration)),
      low_pitch: pitches[bottomRow],
      high_pitch: pitches[topRow],
      label: "Note",
    };
    if (annotation.end_s - annotation.start_s < 0.05) {
      return;
    }
    const annotations = getRollAnnotations();
    annotations.push(annotation);
    state.selectedAnnotationIndex = annotations.length - 1;
    markAnnotationsDirty("Roll note added.");
    startAnnotationLabelEdit(annotations.indexOf(annotation));
  };
  window.addEventListener("pointermove", onMove);
  window.addEventListener("pointerup", onUp);
}

function beginAnnotationMove(event, annotation, box, pixelsPerSecond) {
  if (event.button !== 0 || state.annotationDrag || box.querySelector(".pill-edit-input")) {
    return;
  }
  event.preventDefault();
  event.stopPropagation();
  const duration = Math.max(state.duration, estimateDuration(state.result), 0.001);
  const drag = {
    annotation,
    box,
    duration,
    moved: false,
    originClientX: event.clientX,
    originStart: numeric(annotation.start_s, 0),
    originEnd: numeric(annotation.end_s, 0),
    pendingStart: numeric(annotation.start_s, 0),
    pixelsPerSecond,
    pointerId: event.pointerId,
  };
  state.annotationDrag = drag;
  const onMove = (moveEvent) => {
    if (moveEvent.pointerId !== drag.pointerId) {
      return;
    }
    const deltaX = moveEvent.clientX - drag.originClientX;
    if (Math.abs(deltaX) > 3) {
      drag.moved = true;
    }
    const length = drag.originEnd - drag.originStart;
    let start = clamp(drag.originStart + deltaX / drag.pixelsPerSecond, 0, Math.max(0, drag.duration - length));
    const snapped = snapToNoteEdge(start, 8 / drag.pixelsPerSecond);
    start = clamp(snapped, 0, Math.max(0, drag.duration - length));
    drag.pendingStart = start;
    drag.box.style.left = `${start * drag.pixelsPerSecond}px`;
  };
  const onUp = (upEvent) => {
    if (upEvent.pointerId !== drag.pointerId) {
      return;
    }
    window.removeEventListener("pointermove", onMove);
    window.removeEventListener("pointerup", onUp);
    state.annotationDrag = null;
    const annotations = getRollAnnotations();
    if (!drag.moved) {
      selectAnnotation(annotations.indexOf(drag.annotation));
      return;
    }
    const length = drag.originEnd - drag.originStart;
    drag.annotation.start_s = roundTime(drag.pendingStart);
    drag.annotation.end_s = roundTime(drag.pendingStart + length);
    state.selectedAnnotationIndex = annotations.indexOf(drag.annotation);
    markAnnotationsDirty("Roll note moved.");
  };
  window.addEventListener("pointermove", onMove);
  window.addEventListener("pointerup", onUp);
}

function startAnnotationLabelEdit(index) {
  const annotations = getRollAnnotations();
  const annotation = annotations[index];
  const box = el.pianoRollStage.querySelector(`[data-annotation-index="${index}"]`);
  if (!annotation || !box || box.querySelector(".pill-edit-input")) {
    return;
  }
  const input = document.createElement("input");
  input.type = "text";
  input.className = "pill-edit-input";
  input.value = exactText(annotation.label);
  input.maxLength = 80;
  input.addEventListener("pointerdown", (event) => event.stopPropagation());
  input.addEventListener("dblclick", (event) => event.stopPropagation());
  let finished = false;
  const finish = (commit) => {
    if (finished) {
      return;
    }
    finished = true;
    const value = input.value.trim();
    input.remove();
    if (commit && value && value !== annotation.label) {
      annotation.label = value;
      markAnnotationsDirty(`Roll note renamed to ${value}.`);
    } else {
      renderPianoRoll();
    }
  };
  input.addEventListener("keydown", (event) => {
    event.stopPropagation();
    if (event.key === "Enter") {
      event.preventDefault();
      finish(true);
    } else if (event.key === "Escape") {
      finish(false);
    }
  });
  input.addEventListener("blur", () => finish(true));
  box.appendChild(input);
  input.focus();
  input.select();
}

function populateInspector(kind, item) {
  const label = exactText(item.label);
  el.chordInspectorTitle.textContent = label || PILL_TRACKS[kind].noun;
  el.chordLabelInput.value = label;
  el.rootField.hidden = kind !== "chord" && kind !== "scale";
  el.qualityField.hidden = kind !== "chord";
  el.scaleKindField.hidden = kind !== "scale";
  el.chordDeleteButton.title = `Delete ${PILL_TRACKS[kind].noun.toLowerCase()}`;
  syncSelectsFromLabel(kind, label);
}

function syncSelectsFromLabel(kind, label) {
  if (kind === "chord") {
    const parsed = parseChordLabel(label);
    el.chordRootSelect.value = parsed ? parsed.root : "";
    el.chordQualitySelect.value = parsed ? parsed.quality : "";
  } else if (kind === "scale") {
    const parsed = parseScaleLabel(label);
    el.chordRootSelect.value = parsed ? parsed.root : "";
    el.scaleKindSelect.value = parsed ? parsed.kind : "";
  }
}

// Parses labels like "E minor pentatonic" into root + scale kind; free-form labels
// ("C pentatonic + b7") intentionally fail and stay text-only.
function parseScaleLabel(label) {
  const match = /^([A-Ga-g][b#♭♯]?)\s+(.+)$/.exec(exactText(label).trim());
  if (!match) {
    return null;
  }
  const accidental = (match[1][1] || "").replace("♭", "b").replace("♯", "#");
  const root = match[1][0].toUpperCase() + accidental;
  if (!CHORD_ROOTS.includes(root)) {
    return null;
  }
  const rest = match[2].trim().toLowerCase();
  const kind = SCALE_KINDS.find((entry) => entry.text === rest || (rest === "minor" && entry.value === "natural_minor"));
  return kind ? { root, kind: kind.value } : null;
}

// Parses labels like "Ebmaj", "Cm7", "F#7", "Bbø" into root + canonical quality.
// Free-form labels ("C pentatonic + b7") intentionally fail here and stay text-only.
function parseChordLabel(label) {
  const text = exactText(label).trim();
  const match = /^([A-Ga-g])([b#♭♯]?)(.*)$/.exec(text);
  if (!match) {
    return null;
  }
  const accidental = match[2] === "♭" ? "b" : match[2] === "♯" ? "#" : match[2];
  const root = match[1].toUpperCase() + accidental;
  if (!CHORD_ROOTS.includes(root)) {
    return null;
  }
  const rawQuality = match[3].trim();
  let quality = null;
  if (Object.prototype.hasOwnProperty.call(CHORD_QUALITY_ALIASES, rawQuality)) {
    quality = CHORD_QUALITY_ALIASES[rawQuality];
  } else if (Object.prototype.hasOwnProperty.call(CHORD_QUALITY_ALIASES, rawQuality.toLowerCase())) {
    quality = CHORD_QUALITY_ALIASES[rawQuality.toLowerCase()];
  }
  return quality ? { root, quality } : null;
}

function bindChordInspector() {
  const rootOption = document.createElement("option");
  rootOption.value = "";
  rootOption.textContent = "—";
  el.chordRootSelect.append(rootOption);
  CHORD_ROOTS.forEach((root) => {
    const option = document.createElement("option");
    option.value = root;
    option.textContent = root;
    el.chordRootSelect.append(option);
  });

  const customOption = document.createElement("option");
  customOption.value = "";
  customOption.textContent = "custom";
  el.chordQualitySelect.append(customOption);
  CHORD_QUALITIES.forEach((quality) => {
    const option = document.createElement("option");
    option.value = quality.value;
    option.textContent = quality.text;
    el.chordQualitySelect.append(option);
  });

  const scaleCustom = document.createElement("option");
  scaleCustom.value = "";
  scaleCustom.textContent = "custom";
  el.scaleKindSelect.append(scaleCustom);
  SCALE_KINDS.forEach((kind) => {
    const option = document.createElement("option");
    option.value = kind.value;
    option.textContent = kind.text;
    el.scaleKindSelect.append(option);
  });

  const applySelects = () => {
    const kind = state.selectedPill?.kind;
    if (kind === "chord" && el.chordRootSelect.value && el.chordQualitySelect.value) {
      el.chordLabelInput.value = `${el.chordRootSelect.value}${el.chordQualitySelect.value}`;
      applyInspector();
    } else if (kind === "scale" && el.chordRootSelect.value && el.scaleKindSelect.value) {
      const kindText = SCALE_KINDS.find((entry) => entry.value === el.scaleKindSelect.value)?.text;
      el.chordLabelInput.value = `${el.chordRootSelect.value} ${kindText}`;
      applyInspector();
    }
  };
  el.chordRootSelect.addEventListener("change", applySelects);
  el.chordQualitySelect.addEventListener("change", applySelects);
  el.scaleKindSelect.addEventListener("change", applySelects);
  el.chordLabelInput.addEventListener("input", () => {
    if (state.selectedPill) {
      syncSelectsFromLabel(state.selectedPill.kind, el.chordLabelInput.value);
    }
  });

  el.chordInspector.addEventListener("submit", (event) => {
    event.preventDefault();
    applyInspector();
  });
  el.chordDeleteButton.addEventListener("click", () => {
    if (!state.selectedPill) {
      return;
    }
    deletePill(state.selectedPill.kind, state.selectedPill.index);
  });

  Object.keys(PILL_TRACKS).forEach((kind) => {
    const strip = PILL_TRACKS[kind].strip();
    strip.addEventListener("click", (event) => {
      if (event.target !== strip || !state.result) {
        return;
      }
      const pixelsPerSecond = numeric(strip.dataset.pixelsPerSecond, 0);
      if (!pixelsPerSecond) {
        return;
      }
      const rect = strip.getBoundingClientRect();
      seekToTime((event.clientX - rect.left) / pixelsPerSecond);
    });
    strip.addEventListener("dblclick", (event) => {
      if (!state.result || event.target.closest(".pill")) {
        return;
      }
      const pixelsPerSecond = numeric(strip.dataset.pixelsPerSecond, 0);
      if (!pixelsPerSecond) {
        return;
      }
      const rect = strip.getBoundingClientRect();
      addPillAt(kind, (event.clientX - rect.left + strip.scrollLeft) / pixelsPerSecond);
    });
  });
}

function applyInspector() {
  const pill = state.selectedPill;
  const item = pill ? timelineForKind(pill.kind)[pill.index] : null;
  if (!item) {
    return;
  }
  const label = el.chordLabelInput.value.trim();
  if (!label) {
    setAnnotationStatus("Labels cannot be empty.", "error");
    return;
  }
  if (label === item.label) {
    return;
  }
  item.label = label;
  el.chordInspectorTitle.textContent = label;
  markAnnotationsDirty(`${PILL_TRACKS[pill.kind].noun} updated to ${label}.`);
  selectPillByRef(pill.kind, item);
}



function noteName(pitch) {
  const rounded = Math.round(pitch);
  return `${NOTE_NAMES[((rounded % 12) + 12) % 12]}${Math.floor(rounded / 12) - 1}`;
}

function positionPianoPlayhead(time) {
  // Use the exact geometry the notes were drawn with — never re-measure or
  // re-derive the duration, or the line can disagree with the notes under it.
  const geometry = state.rollGeometry;
  if (!geometry) {
    return;
  }
  // translate3d instead of `left`: it skips per-frame layout and keeps the
  // line's motion on the compositor with true sub-pixel positioning.
  const x = clamp(time * geometry.pixelsPerSecond, 0, geometry.width);
  el.pianoRollPlayhead.style.transform = `translate3d(${x}px, 0, 0)`;
}

// Light up everything sounding at `time`: note halos on the overlay canvas, the
// piano keys being pressed, and the chord pill currently under the playhead.
function paintActiveNotes(time) {
  const geometry = state.rollGeometry;
  const canvas = el.pianoRollHighlight;
  if (!geometry || !canvas || !state.result) {
    return;
  }
  // Cheap bounds check; keeps the static window fresh even when a programmatic
  // scroll (playhead follow, zoom re-anchor) outruns its scroll event.
  maybeShiftRollWindow();
  // The overlay repaints every animation frame, so it only spans the viewport
  // (plus margin) and rides along with the scroll position — per-frame raster
  // cost stays constant no matter how far the timeline is zoomed.
  const paintStart = clamp(
    el.pianoRollScroll.scrollLeft - HIGHLIGHT_MARGIN,
    0,
    Math.max(0, geometry.width - geometry.highlightWidth),
  );
  const paintEnd = paintStart + geometry.highlightWidth;
  canvas.style.transform = `translate3d(${paintStart}px, 0, 0)`;
  const context = canvas.getContext("2d");
  context.setTransform(geometry.ratio, 0, 0, geometry.ratio, -paintStart * geometry.ratio, 0);
  context.clearRect(paintStart, 0, geometry.highlightWidth, geometry.height);
  const activePitches = new Set();
  for (const note of getArray(state.result.notes)) {
    const onset = numeric(note.onset_s, 0);
    const offset = numeric(note.offset_s, onset);
    if (onset > time || offset < time) {
      continue;
    }
    const pitch = Math.round(numeric(note.pitch, 60));
    activePitches.add(pitch);
    const rowIndex = geometry.rowIndexByPitch.get(pitch);
    if (rowIndex === undefined) {
      continue;
    }
    const x = onset * geometry.pixelsPerSecond;
    const noteWidth = Math.max(2, (offset - onset) * geometry.pixelsPerSecond);
    if (x > paintEnd || x + noteWidth < paintStart) {
      continue;
    }
    const y = rowIndex * PIANO_ROW_HEIGHT + 2;
    context.fillStyle = "rgba(255, 250, 230, 0.4)";
    context.fillRect(x, y, noteWidth, PIANO_ROW_HEIGHT - 4);
    context.strokeStyle = "rgba(255, 255, 255, 0.8)";
    context.lineWidth = 1.2;
    context.strokeRect(x + 0.6, y + 0.6, noteWidth - 1.2, PIANO_ROW_HEIGHT - 5.2);
  }
  animatePressedKeys(activePitches);
  highlightActiveChord(time);
  if (state.noteEditMode) {
    const notes = getArray(state.result.notes);
    const selected = state.selectedNoteIndex !== null ? notes[state.selectedNoteIndex] : null;
    const ghost = state.noteDrag?.pending;
    for (const [target, style] of [[selected, "rgba(255, 255, 255, 0.95)"], [ghost, "rgba(238, 176, 78, 1)"]]) {
      if (!target) {
        continue;
      }
      const rowIndex = geometry.rowIndexByPitch.get(Math.round(numeric(target.pitch, 60)));
      if (rowIndex === undefined) {
        continue;
      }
      const x = numeric(target.onset_s, 0) * geometry.pixelsPerSecond;
      const noteWidth = Math.max(3, (numeric(target.offset_s, 0) - numeric(target.onset_s, 0)) * geometry.pixelsPerSecond);
      const yTop = rowIndex * PIANO_ROW_HEIGHT + 1;
      context.strokeStyle = style;
      context.lineWidth = 1.6;
      context.strokeRect(x - 0.8, yTop, noteWidth + 1.6, PIANO_ROW_HEIGHT - 2);
    }
  }
}

function animatePressedKeys(activePitches) {
  el.pianoKeys.querySelectorAll(".piano-key").forEach((key) => {
    key.classList.toggle("is-pressed", activePitches.has(Number(key.dataset.pitch)));
  });
}

function highlightActiveChord(time) {
  const chords = getChordTrack();
  el.pianoChordStrip.querySelectorAll(".pill").forEach((block) => {
    const chord = chords[Number(block.dataset.pillIndex)];
    const active = chord && numeric(chord.start_s, 0) <= time && time < numeric(chord.end_s, 0);
    block.classList.toggle("is-playing", Boolean(active));
  });
}

// While audio plays, the playhead and highlights are driven straight from the audio
// clock every animation frame, so the roll can never drift from what is heard. The
// loop runs until the pause/finish handlers stop it — it must not gate itself on
// isPlaying(), which can still be false on the frame right after the "play" event.
function startPlayheadLoop() {
  if (state.playheadLoopActive) {
    return;
  }
  state.playheadLoopActive = true;
  resetSmoothClock();
  const step = () => {
    if (!state.playheadLoopActive) {
      return;
    }
    if (state.waveSurfer) {
      const time = smoothedPlaybackTime();
      updatePlaybackPosition(time);
      followPlayhead(time);
    }
    state.playheadFrame = window.requestAnimationFrame(step);
  };
  state.playheadFrame = window.requestAnimationFrame(step);
}

// The media element's currentTime only ticks every few tens of milliseconds
// (audio buffer granularity), so at high zoom the raw clock moves the playhead
// several pixels per tick. Advance a private clock at the playback rate and
// steer it toward the tick-extrapolated audio clock by slewing its *speed* a
// few percent, never stepping its position: ticks are observed at a random
// point within a frame, so position corrections would re-introduce jitter.
function smoothedPlaybackTime() {
  const waveSurfer = state.waveSurfer;
  const raw = waveSurfer.getCurrentTime();
  if (!waveSurfer.isPlaying()) {
    state.smoothClock = null;
    return raw;
  }
  const now = performance.now();
  const rate = waveSurfer.getPlaybackRate?.() || 1;
  let clock = state.smoothClock;
  // A raw jump past any plausible tick interval means a seek — snap to it.
  if (!clock || Math.abs(raw - clock.estimate) > 0.25) {
    // ticking=false: right after play() or a seek the media clock sits still
    // until audio actually reaches the output (device start latency). Hold at
    // the anchor until the first real tick — extrapolating from a stalled
    // clock runs the playhead ahead, then visibly snaps it back on that tick.
    clock = { rawTime: raw, rawAt: now, frameAt: now, estimate: raw, ticking: false };
    state.smoothClock = clock;
    return raw;
  }
  const frameDt = Math.min((now - clock.frameAt) / 1000, 0.25);
  clock.frameAt = now;
  if (raw !== clock.rawTime) {
    clock.rawTime = raw;
    clock.rawAt = now;
    clock.ticking = true;
  }
  if (!clock.ticking) {
    clock.estimate = raw;
    return raw;
  }
  const sinceTick = (now - clock.rawAt) / 1000;
  if (sinceTick > 0.5) {
    // The pipeline stalled mid-play (underrun, output-device switch). Freeze:
    // ticks resume near the frozen position, and the slew below absorbs the
    // residue without a backward step.
    return clock.estimate;
  }
  clock.estimate += frameDt * rate;
  const target = clock.rawTime + sinceTick * rate;
  // Steer at most ±8% of playback speed — enough to absorb clock drift and
  // tick-observation jitter within a few frames, far too gentle to see.
  const maxSlew = frameDt * rate * 0.08;
  clock.estimate += clamp((target - clock.estimate) * 0.12, -maxSlew, maxSlew);
  return clock.estimate;
}

function resetSmoothClock() {
  state.smoothClock = null;
}

// True when the media element claims to be playing but its clock has not moved
// in over a second. Local files never stall that long legitimately, so this
// always means a wedged pipeline that needs a clean pause + play.
function playbackPipelineStalled() {
  const clock = state.smoothClock;
  return Boolean(clock) && performance.now() - clock.rawAt > 1200;
}

function stopPlayheadLoop() {
  state.playheadLoopActive = false;
  if (state.playheadFrame !== null) {
    window.cancelAnimationFrame(state.playheadFrame);
    state.playheadFrame = null;
  }
}

function followPlayhead(time) {
  const geometry = state.rollGeometry;
  if (!geometry || state.listeningMode) {
    return;
  }
  const scroll = el.pianoRollScroll;
  const view = scroll.clientWidth;
  if (geometry.width <= view) {
    return;
  }
  const x = clamp(time / geometry.duration, 0, 1) * geometry.width;
  // Nudge the view only when the playhead leaves the comfortable middle band, so
  // manual browsing while paused is never fought.
  if (x < scroll.scrollLeft + view * 0.1 || x > scroll.scrollLeft + view * 0.8) {
    scroll.scrollLeft = clamp(x - view * 0.3, 0, geometry.width - view);
  }
}

function loadWaveform(audioUrl) {
  resetWaveform();
  if (!window.WaveSurfer) {
    showError("Waveform error", "WaveSurfer did not load from the local vendor file.");
    return;
  }

  const waveSurfer = window.WaveSurfer.create({
    barGap: 1,
    barRadius: 2,
    barWidth: 2,
    container: el.waveform,
    cursorColor: "#f05d5e",
    cursorWidth: 2,
    // Near-immediate: wavesurfer's default 200ms drag-seek debounce leaves a
    // timer that can fire AFTER a quick scrub-then-play, seeking mid-spin-up
    // and wedging the audio pipeline (play "does nothing"). 25ms still
    // coalesces drag moves but always lands before a human reaches Play.
    dragToSeek: { debounceTime: 25 },
    height: 72,
    interact: true,
    normalize: true,
    progressColor: "#eeb04e",
    url: audioUrl,
    waveColor: "#71838a",
  });

  state.waveSurfer = waveSurfer;
  el.playPauseButton.disabled = true;
  setTimeReadout(0, state.duration);

  waveSurfer.on("ready", () => {
    state.duration = waveSurfer.getDuration() || state.duration;
    el.playPauseButton.disabled = false;
    setTimeReadout(waveSurfer.getCurrentTime(), state.duration);
    renderLanes();
  });
  // timeupdate comes from the media element itself and keeps firing when the tab is
  // hidden (rAF pauses there), so the roll can never drift from the audio.
  waveSurfer.on("timeupdate", syncPlaybackUi);
  // Seeks smaller than the snap threshold in smoothedPlaybackTime would be
  // masked by its monotonic clamp — drop the anchor explicitly on every seek.
  const seekSync = () => {
    resetSmoothClock();
    syncPlaybackUi();
  };
  waveSurfer.on("seeking", seekSync);
  waveSurfer.on("interaction", seekSync);
  waveSurfer.on("click", seekSync);
  // While the waveform cursor is being dragged the seek has not landed yet; follow
  // the drag position live so the roll playhead and highlights move with the cursor.
  waveSurfer.on("drag", (relativeX) => {
    const duration = state.waveSurfer?.getDuration() || state.duration;
    if (duration) {
      updatePlaybackPosition(clamp(relativeX, 0, 1) * duration);
    }
  });
  waveSurfer.on("dragend", () => window.setTimeout(syncPlaybackUi, 0));
  // Watchdog: whatever path moved the audio clock, the roll follows within 250 ms.
  state.syncWatchdog = window.setInterval(() => {
    if (state.waveSurfer && Math.abs(state.waveSurfer.getCurrentTime() - state.playheadTime) > 0.05) {
      syncPlaybackUi();
    }
  }, 250);
  waveSurfer.on("play", () => {
    syncPlaybackUi();
    startPlayheadLoop();
  });
  waveSurfer.on("pause", () => {
    stopPlayheadLoop();
    syncPlaybackUi();
  });
  waveSurfer.on("finish", () => {
    stopPlayheadLoop();
    syncPlaybackUi();
  });
  waveSurfer.on("error", (error) => {
    showError("Waveform error", exactText(error?.message || error));
  });
}

function syncPlaybackUi() {
  if (!state.waveSurfer) {
    return;
  }
  // While playing, read through the smoothed clock — the raw media clock lags
  // the extrapolated playhead by up to a tick, and painting the raw value here
  // (timeupdate fires every ~250 ms) would hop the line backwards.
  const time = smoothedPlaybackTime();
  const duration = state.waveSurfer.getDuration() || state.duration;
  state.duration = duration || state.duration;
  const playing = state.waveSurfer.isPlaying();
  el.playPauseButton.textContent = playing ? "❚❚" : "▶";
  el.playPauseButton.setAttribute("aria-label", playing ? "Pause" : "Play");
  setTimeReadout(time, state.duration);
  updatePlaybackPosition(time);
  if (playing) {
    followPlayhead(time);
  }
}

function updatePlaybackPosition(time) {
  state.playheadTime = time;
  const duration = Math.max(state.duration, estimateDuration(state.result), 0.001);
  if (state.listeningMode) {
    paintListeningFrame(time);
  } else {
    positionPianoPlayhead(time);
    paintActiveNotes(time);
  }
  setTimeReadout(time, duration);
}

function setTimeReadout(time, duration) {
  el.timeReadout.textContent = `${formatTime(time)} / ${formatTime(duration)}`;
}

function setStatus(kind, title, detail, progress) {
  el.statusPanel.hidden = false;
  el.statusPanel.dataset.state = kind;
  el.statusTitle.textContent = title;
  el.statusDetail.textContent = detail;
  el.progressFill.style.width = `${clamp(progress, 0, 1) * 100}%`;
}

function showError(title, detail) {
  clearPollTimer();
  setStatus("error", title, detail, 1);
}

function resetWaveform() {
  stopPlayheadLoop();
  releaseAllPlayedKeys();
  if (state.syncWatchdog) {
    window.clearInterval(state.syncWatchdog);
    state.syncWatchdog = null;
  }
  if (state.waveSurfer) {
    state.waveSurfer.destroy();
    state.waveSurfer = null;
  }
  el.playPauseButton.disabled = true;
  el.playPauseButton.textContent = "▶";
  el.waveform.textContent = "";
  state.playheadTime = 0;
  setTimeReadout(0, 0);
}

function clearPollTimer() {
  if (state.pollTimer) {
    window.clearTimeout(state.pollTimer);
    state.pollTimer = null;
  }
}

function getFormSections() {
  return Array.isArray(state.result?.form_sections) ? state.result.form_sections : [];
}

function getChordTrack() {
  return Array.isArray(state.result?.chord_track) ? state.result.chord_track : [];
}

function getMelodyTrack() {
  return Array.isArray(state.result?.melody_track) ? state.result.melody_track : [];
}

function getScaleTrack() {
  return Array.isArray(state.result?.scale_track) ? state.result.scale_track : [];
}

function getRollAnnotations() {
  return Array.isArray(state.result?.roll_annotations) ? state.result.roll_annotations : [];
}

// Called on every playback frame — plain loops, no per-call allocations.
function estimateDuration(result) {
  if (!result) {
    return 0;
  }
  let end = 0;
  for (const section of getArray(result.sections)) {
    end = Math.max(end, numeric(section.end_s, 0));
  }
  for (const section of getArray(result.form_sections)) {
    end = Math.max(end, numeric(section.end_s, 0));
  }
  for (const note of getArray(result.notes)) {
    end = Math.max(end, numeric(note.offset_s, 0));
  }
  for (const chord of getArray(result.chords)) {
    end = Math.max(end, numeric(chord.end_s, 0));
  }
  for (const chord of getArray(result.chord_track)) {
    end = Math.max(end, numeric(chord.end_s, 0));
  }
  for (const item of getArray(result.melody_track)) {
    end = Math.max(end, numeric(item.end_s, 0));
  }
  return end;
}

function getArray(value) {
  return Array.isArray(value) ? value : [];
}

function currentTime() {
  return state.waveSurfer ? state.waveSurfer.getCurrentTime() : state.playheadTime;
}

function statusText(status) {
  if (status === "pending") {
    return "Queued";
  }
  if (status === "processing") {
    return "Processing";
  }
  if (status === "completed") {
    return "Complete";
  }
  if (status === "failed") {
    return "Failed";
  }
  return status || "Processing";
}

function fileExtension(filename) {
  const dotIndex = filename.lastIndexOf(".");
  if (dotIndex < 0) {
    return "";
  }
  return filename.slice(dotIndex).toLowerCase();
}

function formatRange(start, end) {
  return `${formatTime(start)}-${formatTime(end)}`;
}

function formatTime(seconds) {
  const safeSeconds = Math.max(0, numeric(seconds, 0));
  const minutes = Math.floor(safeSeconds / 60);
  const wholeSeconds = Math.floor(safeSeconds - minutes * 60);
  return `${String(minutes).padStart(2, "0")}:${String(wholeSeconds).padStart(2, "0")}`;
}

function colorForSection(section, index) {
  const key = section?.key || `section-${index}`;
  let hash = 0;
  for (let charIndex = 0; charIndex < key.length; charIndex += 1) {
    hash = (hash * 31 + key.charCodeAt(charIndex)) >>> 0;
  }
  return SECTION_COLORS[(hash + index) % SECTION_COLORS.length];
}

function numeric(value, fallback) {
  const number = Number(value);
  return Number.isFinite(number) ? number : fallback;
}

function clamp(value, min, max) {
  return Math.min(max, Math.max(min, value));
}

function exactText(value) {
  if (typeof value === "string") {
    return value;
  }
  if (value === null) {
    return "null";
  }
  if (value === undefined) {
    return "";
  }
  return String(value);
}

function isCurrentRequest(token) {
  return token === state.requestToken;
}

function debounce(callback, waitMs) {
  let timer = null;
  return (...args) => {
    window.clearTimeout(timer);
    timer = window.setTimeout(() => callback(...args), waitMs);
  };
}

function exposeDebugSurface() {
  window.pianoReaderDebug = {
    getAnalysisId: () => state.analysisId,
    getAnnotations: () => ({
      chords: getChordTrack(),
      dirty: state.dirty,
      melody: getMelodyTrack(),
      scales: getScaleTrack(),
      sections: getFormSections(),
      rollNotes: getRollAnnotations(),
    }),
    selectAnnotation,
    startAnnotationLabelEdit,
    getCurrentTime: () => currentTime(),
    getDisplayedSummary: () => ({
      form: el.formInput.value,
      overall_key: el.overallKeyInput.value,
      overall_notes: el.overallNotesInput.value,
    }),
    getResult: () => state.result,
    getSelectedPill: () => state.selectedPill,
    parseChordLabel,
    selectPill,
    startPillLabelEdit,
    addPillAt,
    getStatus: () => ({
      detail: el.statusDetail.textContent,
      state: el.statusPanel.dataset.state,
      title: el.statusTitle.textContent,
    }),
    getWaveformReady: () => Boolean(state.waveSurfer && state.duration),
    renderPianoRoll,
    playKeys: {
      setMode: setPlayKeysMode,
      getMode: () => state.playKeysMode,
      tuningCents: keyTuningCents,
      frequencyForPitch: keyFrequency,
      heldPitches: () => [...keySynth.voices.keys()],
      press: startKeyVoice,
      release: (pitch) => stopKeyVoice(pitch),
    },
  };
}

init();
