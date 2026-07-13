const POLL_INTERVAL_MS = 1200;
const NOTE_NAMES = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"];
const BLACK_PITCH_CLASSES = new Set([1, 3, 6, 8, 10]);
const PIANO_ROW_HEIGHT = 14;
const SUPPORTED_EXTENSIONS = new Set([".m4a", ".mp3", ".wav"]);
const SECTION_COLORS = [
  { bg: "rgba(46, 166, 146, 0.26)", border: "#2ea692", text: "#eafff9" },
  { bg: "rgba(238, 176, 78, 0.28)", border: "#eeb04e", text: "#fff5dc" },
  { bg: "rgba(222, 95, 92, 0.26)", border: "#de5f5c", text: "#ffe9e7" },
  { bg: "rgba(103, 145, 219, 0.28)", border: "#6791db", text: "#edf3ff" },
  { bg: "rgba(139, 196, 91, 0.24)", border: "#8bc45b", text: "#f0ffe8" },
  { bg: "rgba(198, 121, 186, 0.24)", border: "#c679ba", text: "#ffeefa" },
];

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
  selectedSectionIndex: null,
  selectedFormIndex: null,
  waveSurfer: null,
};

const el = {
  addChordButton: document.querySelector("#addChordButton"),
  addSectionButton: document.querySelector("#addSectionButton"),
  analysisFileInput: document.querySelector("#analysisFileInput"),
  annotationStatus: document.querySelector("#annotationStatus"),
  chooseButton: document.querySelector("#chooseButton"),
  chordEditorList: document.querySelector("#chordEditorList"),
  confidenceValue: document.querySelector("#confidenceValue"),
  detailChordCount: document.querySelector("#detailChordCount"),
  detailKey: document.querySelector("#detailKey"),
  detailScaleCount: document.querySelector("#detailScaleCount"),
  detailTime: document.querySelector("#detailTime"),
  detailTitle: document.querySelector("#detailTitle"),
  dropZone: document.querySelector("#dropZone"),
  engineHelp: document.querySelector("#engineHelp"),
  engineSelect: document.querySelector("#engineSelect"),
  evidenceJson: document.querySelector("#evidenceJson"),
  fileInput: document.querySelector("#fileInput"),
  formValue: document.querySelector("#formValue"),
  histogram: document.querySelector("#histogram"),
  lanePlayhead: document.querySelector("#lanePlayhead"),
  noPianoState: document.querySelector("#noPianoState"),
  openAnalysisButton: document.querySelector("#openAnalysisButton"),
  overallKeyValue: document.querySelector("#overallKeyValue"),
  playPauseButton: document.querySelector("#playPauseButton"),
  pianoKeys: document.querySelector("#pianoKeys"),
  pianoRollCanvas: document.querySelector("#pianoRollCanvas"),
  pianoRollHelp: document.querySelector("#pianoRollHelp"),
  pianoRollPlayhead: document.querySelector("#pianoRollPlayhead"),
  pianoRollScroll: document.querySelector("#pianoRollScroll"),
  pianoRollStage: document.querySelector("#pianoRollStage"),
  pianoRollZoom: document.querySelector("#pianoRollZoom"),
  progressFill: document.querySelector("#progressFill"),
  results: document.querySelector("#results"),
  resetAnnotationsButton: document.querySelector("#resetAnnotationsButton"),
  refreshSavedButton: document.querySelector("#refreshSavedButton"),
  scaleList: document.querySelector("#scaleList"),
  saveCorrectionsButton: document.querySelector("#saveCorrectionsButton"),
  savedAnalysisList: document.querySelector("#savedAnalysisList"),
  sectionJson: document.querySelector("#sectionJson"),
  sectionLane: document.querySelector("#sectionLane"),
  sectionEditorList: document.querySelector("#sectionEditorList"),
  sectionsTrack: document.querySelector("#sectionsTrack"),
  selectedFileName: document.querySelector("#selectedFileName"),
  serverBadge: document.querySelector("#serverBadge"),
  statusDetail: document.querySelector("#statusDetail"),
  statusPanel: document.querySelector("#statusPanel"),
  statusTitle: document.querySelector("#statusTitle"),
  timeReadout: document.querySelector("#timeReadout"),
  timelineRuler: document.querySelector("#timelineRuler"),
  transcriberValue: document.querySelector("#transcriberValue"),
  tuningValue: document.querySelector("#tuningValue"),
  waveform: document.querySelector("#waveform"),
  exportAnalysisButton: document.querySelector("#exportAnalysisButton"),
  chordList: document.querySelector("#chordList"),
  chordSegmentList: document.querySelector("#chordSegmentList"),
  chordLane: document.querySelector("#chordLane"),
  chordsTrack: document.querySelector("#chordsTrack"),
  chordLanePlayhead: document.querySelector("#chordLanePlayhead"),
};

function init() {
  bindUploadControls();
  bindPlaybackControls();
  bindWorkspaceControls();
  resetDetails();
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
    const selectable = Array.from(el.engineSelect.options).find(
      (option) => !option.disabled && option.value === previous,
    );
    el.engineSelect.value = selectable ? previous : exactText(catalog.default);
    const selected = (catalog.engines || []).find((engine) => engine.id === el.engineSelect.value);
    el.engineHelp.textContent = selected?.description || "Choose the transcription model for new uploads.";
    el.engineSelect.addEventListener("change", () => {
      const item = (catalog.engines || []).find((engine) => engine.id === el.engineSelect.value);
      el.engineHelp.textContent = item?.description || "Choose the transcription model for new uploads.";
    });
  } catch (_error) {
    el.engineHelp.textContent = "Using the current piano-specific transcription model.";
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
  el.serverBadge.textContent = "Loading";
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
  el.saveCorrectionsButton.addEventListener("click", saveCorrectionsToLibrary);
  el.resetAnnotationsButton.addEventListener("click", resetDetectedTimelines);
  el.refreshSavedButton.addEventListener("click", loadSavedAnalyses);
  el.addSectionButton.addEventListener("click", () => addTimelineItem("section"));
  el.addChordButton.addEventListener("click", () => addTimelineItem("chord"));
  el.pianoRollZoom.addEventListener("change", renderPianoRoll);
  el.pianoRollScroll.addEventListener("scroll", () => {
    el.pianoKeys.style.transform = `translateY(${-el.pianoRollScroll.scrollTop}px)`;
  });
  el.pianoRollCanvas.addEventListener("click", (event) => {
    if (!state.duration) {
      return;
    }
    const rect = el.pianoRollCanvas.getBoundingClientRect();
    const time = clamp((event.clientX - rect.left) / rect.width, 0, 1) * state.duration;
    if (state.waveSurfer) {
      state.waveSurfer.setTime(time);
    }
    updatePlaybackPosition(time);
    const formIndex = findFormIndexAt(time);
    if (formIndex !== null) {
      selectFormRegion(formIndex);
    }
  });
  window.addEventListener("resize", debounce(renderPianoRoll, 120));
}

function bindPlaybackControls() {
  el.playPauseButton.addEventListener("click", async () => {
    if (!state.waveSurfer) {
      return;
    }
    try {
      await state.waveSurfer.playPause();
      syncPlaybackUi();
    } catch (error) {
      showError("Playback error", exactText(error?.message || error));
    }
  });

  el.sectionLane.addEventListener("click", (event) => {
    if (!state.waveSurfer || !state.duration) {
      return;
    }
    const region = event.target.closest(".section-region");
    if (region) {
      return;
    }
    const rect = el.sectionLane.getBoundingClientRect();
    const ratio = clamp((event.clientX - rect.left) / rect.width, 0, 1);
    const time = ratio * state.duration;
    state.waveSurfer.setTime(time);
    updatePlaybackPosition(time);
    const formIndex = findFormIndexAt(time);
    if (formIndex !== null) {
      selectFormRegion(formIndex);
    }
  });

  el.chordLane.addEventListener("click", (event) => {
    if (!state.waveSurfer || !state.duration) {
      return;
    }
    const rect = el.chordLane.getBoundingClientRect();
    const ratio = rect.width ? clamp((event.clientX - rect.left) / rect.width, 0, 1) : 0;
    const time = ratio * state.duration;
    state.waveSurfer.setTime(time);
    updatePlaybackPosition(time);
    const formIndex = findFormIndexAt(time);
    if (formIndex !== null) {
      selectFormRegion(formIndex);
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
  state.selectedSectionIndex = null;
  window.history.replaceState({}, "", window.location.pathname);

  el.selectedFileName.textContent = file.name;
  el.serverBadge.textContent = "Uploading";
  el.results.hidden = true;
  el.noPianoState.hidden = true;
  resetDetails();

  const extension = fileExtension(file.name);
  if (!SUPPORTED_EXTENSIONS.has(extension)) {
    el.serverBadge.textContent = "Error";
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
  el.savedAnalysisList.textContent = "";
  if (!analyses.length) {
    el.savedAnalysisList.innerHTML = '<p class="saved-library-empty">No saved analyses yet.</p>';
    return;
  }
  analyses.slice(0, 50).forEach((analysis) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "saved-analysis-row";
    button.dataset.analysisId = exactText(analysis.analysis_id);
    button.dataset.testid = `saved-analysis-${analysis.analysis_id}`;
    button.setAttribute("aria-label", `Open saved analysis ${analysis.original_filename || analysis.analysis_id}`);

    const copy = document.createElement("span");
    copy.style.minWidth = "0";
    const name = document.createElement("span");
    name.className = "saved-analysis-name";
    name.textContent = analysis.original_filename || `Analysis ${exactText(analysis.analysis_id).slice(0, 8)}`;
    const details = [
      analysis.overall_key || "Unknown key",
      analysis.transcription_engine?.name || "Unknown transcriber",
      `${exactText(analysis.note_count || 0)} notes`,
      formatTime(numeric(analysis.duration_s, 0)),
      formatSavedDate(analysis.updated_at),
    ];
    const meta = document.createElement("span");
    meta.className = "saved-analysis-meta";
    meta.textContent = details.join(" · ");
    copy.append(name, meta);

    const open = document.createElement("span");
    open.className = "saved-analysis-open";
    open.textContent = "Open";
    button.append(copy, open);
    button.addEventListener("click", () => openSavedAnalysis(exactText(analysis.analysis_id)));
    el.savedAnalysisList.appendChild(button);
  });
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
  el.serverBadge.textContent = statusLabel;
  setStatus("processing", statusLabel, detail, progress);
}

function renderResult(result, job) {
  ensureEditableTimelines(result);
  state.result = result;
  state.analysisId = job.analysis_id || state.analysisId || result.analysis_id;
  state.audioUrl = job.audio_url || state.audioUrl || `/api/analyses/${state.analysisId}/audio`;
  state.canPersist = true;
  state.duration = estimateDuration(result);
  captureDetectedTimelines();
  window.history.replaceState({}, "", `?analysis=${state.analysisId}`);

  el.results.hidden = false;
  el.serverBadge.textContent = "Completed";
  setStatus("complete", "Complete", `Analysis ${state.analysisId.slice(0, 8)}`, 1);
  renderSummary(result);
  renderLanes();
  renderEditors();

  const hasNoPiano = Boolean(result.no_piano) || getFormSections().length === 0;
  el.noPianoState.hidden = !hasNoPiano;
  if (hasNoPiano) {
    resetDetails("No confident sections");
  } else {
    selectFormRegion(0);
  }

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
  state.selectedSectionIndex = null;
  state.selectedFormIndex = null;
  captureDetectedTimelines();

  el.selectedFileName.textContent = filename;
  el.results.hidden = false;
  el.serverBadge.textContent = "JSON loaded";
  setStatus("complete", "Analysis opened", `${filename} · audio is not embedded`, 1);
  renderSummary(result);
  renderLanes();
  renderEditors();

  const hasNoPiano = Boolean(result.no_piano) || getArray(result.notes).length === 0;
  el.noPianoState.hidden = !hasNoPiano;
  if (getFormSections().length) {
    selectFormRegion(0);
  } else {
    resetDetails("No sections in saved analysis");
  }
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
      return { ...item, start_s: start, end_s: end, label: exactText(item?.label || (kind === "chord" ? "?" : `Section ${index + 1}`)) };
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
  };
  state.dirty = false;
  setAnnotationStatus(state.result?.annotation_metadata?.saved_at ? "Saved corrections loaded." : "No edits yet.");
  updateSaveControls();
}

function renderEditors() {
  renderTimelineEditor(el.sectionEditorList, getFormSections(), "section");
  renderTimelineEditor(el.chordEditorList, getChordTrack(), "chord");
}

function renderTimelineEditor(container, items, kind) {
  container.textContent = "";
  if (!items.length) {
    const empty = document.createElement("p");
    empty.className = "editor-empty";
    empty.textContent = kind === "chord" ? "No chord segments. Add one at the playhead." : "No sections. Add one at the playhead.";
    container.appendChild(empty);
    return;
  }

  items.forEach((item, index) => {
    const form = document.createElement("form");
    form.className = "editor-row";
    form.dataset.kind = kind;
    form.dataset.index = String(index);
    form.dataset.testid = `${kind}-editor-row-${index}`;

    const labelField = editorField("Label", "text", item.label || "");
    const startField = editorField("Start", "number", numeric(item.start_s, 0));
    const endField = editorField("End", "number", numeric(item.end_s, 0));
    startField.input.step = "0.01";
    startField.input.min = "0";
    endField.input.step = "0.01";
    endField.input.min = "0.01";

    const apply = document.createElement("button");
    apply.type = "submit";
    apply.className = "editor-apply";
    apply.textContent = "✓";
    apply.title = `Apply ${kind} changes`;
    apply.setAttribute("aria-label", `Apply ${kind} ${index + 1} changes`);

    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "editor-delete";
    remove.textContent = "×";
    remove.title = `Delete ${kind}`;
    remove.setAttribute("aria-label", `Delete ${kind} ${index + 1}`);
    remove.addEventListener("click", () => deleteTimelineItem(kind, index));

    form.addEventListener("submit", (event) => {
      event.preventDefault();
      applyTimelineEdit(kind, index, labelField.input.value, startField.input.value, endField.input.value);
    });
    form.append(labelField.label, startField.label, endField.label, apply, remove);
    container.appendChild(form);
  });
}

function editorField(caption, type, value) {
  const label = document.createElement("label");
  label.className = "editor-field";
  label.append(document.createTextNode(caption));
  const input = document.createElement("input");
  input.type = type;
  input.value = exactText(value);
  input.required = true;
  label.appendChild(input);
  return { label, input };
}

function timelineForKind(kind) {
  return kind === "section" ? getFormSections() : getChordTrack();
}

function applyTimelineEdit(kind, index, labelValue, startValue, endValue) {
  const label = labelValue.trim();
  const start = Number(startValue);
  const end = Number(endValue);
  if (!label) {
    setAnnotationStatus("Labels cannot be empty.", "error");
    return;
  }
  if (!Number.isFinite(start) || !Number.isFinite(end) || start < 0 || end <= start) {
    setAnnotationStatus("Start and end must be valid, with end later than start.", "error");
    return;
  }
  const timeline = timelineForKind(kind);
  if (!timeline[index]) {
    return;
  }
  timeline[index] = { ...timeline[index], label, start_s: roundTime(start), end_s: roundTime(end) };
  timeline.sort((left, right) => left.start_s - right.start_s || left.end_s - right.end_s);
  markAnnotationsDirty(`${kind === "section" ? "Section" : "Chord"} updated.`);
}

function deleteTimelineItem(kind, index) {
  const timeline = timelineForKind(kind);
  if (!timeline[index]) {
    return;
  }
  timeline.splice(index, 1);
  markAnnotationsDirty(`${kind === "section" ? "Section" : "Chord"} deleted.`);
}

function addTimelineItem(kind) {
  if (!state.result) {
    return;
  }
  const timeline = timelineForKind(kind);
  const defaultLength = kind === "section" ? 8 : 2;
  const duration = Math.max(state.duration, defaultLength);
  let start = clamp(currentTime(), 0, Math.max(0, duration - 0.1));
  if (start >= duration - 0.1) {
    start = Math.max(0, duration - defaultLength);
  }
  const end = Math.min(duration, start + defaultLength);
  timeline.push({
    start_s: roundTime(start),
    end_s: roundTime(Math.max(start + 0.1, end)),
    label: kind === "section" ? `Section ${timeline.length + 1}` : "Chord",
  });
  timeline.sort((left, right) => left.start_s - right.start_s || left.end_s - right.end_s);
  markAnnotationsDirty(`${kind === "section" ? "Section" : "Chord"} added at ${formatTime(start)}.`);
}

function markAnnotationsDirty(message) {
  state.dirty = true;
  state.duration = estimateDuration(state.result);
  setAnnotationStatus(`${message} Save changes or export JSON to keep this correction.`, "dirty");
  updateSaveControls();
  renderLanes();
  renderEditors();
  const selected = findFormIndexAt(currentTime());
  if (selected !== null) {
    selectFormRegion(selected);
  }
}

function resetDetectedTimelines() {
  if (!state.result || !state.detectedTimelines) {
    return;
  }
  state.result.form_sections = JSON.parse(JSON.stringify(state.detectedTimelines.form_sections));
  state.result.chord_track = JSON.parse(JSON.stringify(state.detectedTimelines.chord_track));
  state.dirty = true;
  setAnnotationStatus("Detected chords and sections restored. Save changes to keep this version.", "dirty");
  updateSaveControls();
  renderLanes();
  renderEditors();
  if (getFormSections().length) {
    selectFormRegion(0);
  } else {
    resetDetails();
  }
}

function exportAnalysisJson() {
  if (!state.result) {
    return;
  }
  let sections;
  let chords;
  try {
    sections = normalizeTimeline(getFormSections(), "section");
    chords = normalizeTimeline(getChordTrack(), "chord");
  } catch (error) {
    setAnnotationStatus(exactText(error?.message || error), "error");
    return;
  }
  const exported = JSON.parse(JSON.stringify(state.result));
  exported.form_sections = sections;
  exported.chord_track = chords;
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
  try {
    formSections = normalizeTimeline(getFormSections(), "section");
    chordTrack = normalizeTimeline(getChordTrack(), "chord");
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
      body: JSON.stringify({ chord_track: chordTrack, form_sections: formSections }),
    });
    if (payload.result) {
      state.result = payload.result;
      ensureEditableTimelines(state.result);
    }
    state.dirty = false;
    setAnnotationStatus("Changes saved to the local library.");
    renderLanes();
    renderEditors();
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
      ? "Save chord and section corrections to this Mac"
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
  setExactValue(el.overallKeyValue, result.overall_key, "Unknown");
  setExactValue(
    el.tuningValue,
    result.tuning_offset_cents === null || result.tuning_offset_cents === undefined
      ? null
      : `${exactText(result.tuning_offset_cents)} cents`,
    "Unknown",
  );
  setExactValue(el.formValue, result.form, "Unknown form");
  setExactValue(el.confidenceValue, result.confidence, "Unknown");
  setExactValue(el.transcriberValue, result.transcription_engine?.name, "Unknown");
}

function renderLanes() {
  renderFormLane();
  renderChordLane();
  renderPianoRoll();
  markSelectedSection();
  updatePlaybackPosition(currentTime());
}

function renderFormLane() {
  const formSections = getFormSections();
  const duration = Math.max(state.duration, estimateDuration(state.result), 0.001);
  el.sectionsTrack.textContent = "";
  el.timelineRuler.textContent = "";
  renderRuler(duration);

  if (formSections.length === 0) {
    const empty = document.createElement("div");
    empty.className = "section-empty";
    empty.textContent = "No confident sections";
    el.sectionsTrack.appendChild(empty);
    return;
  }

  formSections.forEach((section, index) => {
    const start = numeric(section.start_s, 0);
    const end = Math.max(numeric(section.end_s, start), start);
    const left = clamp(start / duration, 0, 1) * 100;
    const right = clamp(end / duration, 0, 1) * 100;
    const width = Math.max(right - left, 1.6);
    const label = section.label || `Section ${index + 1}`;
    const color = colorForSection({ key: label }, index);
    const button = document.createElement("button");
    button.type = "button";
    button.className = "section-region";
    button.dataset.sectionIndex = String(index);
    button.dataset.testid = `section-${index}`;
    button.style.left = `${left}%`;
    button.style.width = `${Math.min(width, 100 - left)}%`;
    button.style.setProperty("--section-bg", color.bg);
    button.style.setProperty("--section-border", color.border);
    button.style.setProperty("--section-text", color.text);
    button.setAttribute("aria-label", `${label} ${formatRange(start, end)}`);
    button.title = `${label} ${formatRange(start, end)}`;

    const key = document.createElement("span");
    key.className = "section-key";
    key.textContent = label;
    button.appendChild(key);

    const time = document.createElement("span");
    time.className = "section-time";
    time.textContent = formatRange(start, end);
    button.appendChild(time);

    button.addEventListener("click", (event) => {
      event.stopPropagation();
      const rect = el.sectionLane.getBoundingClientRect();
      const ratio = rect.width ? clamp((event.clientX - rect.left) / rect.width, 0, 1) : 0;
      const targetTime = ratio * duration;
      if (state.waveSurfer) {
        state.waveSurfer.setTime(targetTime);
        updatePlaybackPosition(targetTime);
      }
      selectFormRegion(index);
    });

    el.sectionsTrack.appendChild(button);
  });
}

function renderChordLane() {
  const chords = getChordTrack();
  const duration = Math.max(state.duration, estimateDuration(state.result), 0.001);
  el.chordsTrack.textContent = "";

  chords.forEach((chord, index) => {
    const start = numeric(chord.start_s, 0);
    const end = Math.max(numeric(chord.end_s, start), start);
    const left = clamp(start / duration, 0, 1) * 100;
    const right = clamp(end / duration, 0, 1) * 100;
    const width = Math.max(right - left, 0.3);
    const label = chord.label || "";
    const button = document.createElement("button");
    button.type = "button";
    button.className = "chord-segment";
    button.dataset.chordIndex = String(index);
    button.dataset.testid = `chord-segment-${index}`;
    button.style.left = `${left}%`;
    button.style.width = `${Math.min(width, 100 - left)}%`;
    button.title = `${label} ${formatRange(start, end)}`;
    button.setAttribute("aria-label", `${label} ${formatRange(start, end)}`);
    // Hide the label for very short segments so it does not overflow neighbors.
    if (width >= 2.2) {
      button.textContent = label;
    } else {
      button.classList.add("is-tiny");
    }

    button.addEventListener("click", (event) => {
      event.stopPropagation();
      if (state.waveSurfer) {
        state.waveSurfer.setTime(start);
        updatePlaybackPosition(start);
      }
      const formIndex = findFormIndexAt(start);
      if (formIndex !== null) {
        selectFormRegion(formIndex);
      }
    });

    el.chordsTrack.appendChild(button);
  });
}

function renderRuler(duration) {
  const tickCount = duration >= 120 ? 6 : 4;
  for (let index = 0; index <= tickCount; index += 1) {
    const time = (duration / tickCount) * index;
    const tick = document.createElement("span");
    tick.className = "ruler-tick";
    tick.style.left = `${(index / tickCount) * 100}%`;
    tick.textContent = formatTime(time);
    el.timelineRuler.appendChild(tick);
  }
}

function renderPianoRoll() {
  if (!el.pianoRollCanvas || !state.result) {
    return;
  }
  const notes = getArray(state.result.notes);
  const duration = Math.max(state.duration, estimateDuration(state.result), 0.001);
  const viewportWidth = Math.max(el.pianoRollScroll.clientWidth, 480);
  const zoomValue = el.pianoRollZoom.value;
  const requestedPixelsPerSecond = zoomValue === "fit" ? viewportWidth / duration : numeric(zoomValue, 24);
  const width = Math.max(viewportWidth, Math.ceil(duration * requestedPixelsPerSecond));
  const pixelsPerSecond = width / duration;
  const { minPitch, maxPitch } = pianoPitchRange(notes);
  const rowCount = maxPitch - minPitch + 1;
  const height = Math.max(240, rowCount * PIANO_ROW_HEIGHT);
  const ratio = Math.max(1, window.devicePixelRatio || 1);
  const canvas = el.pianoRollCanvas;
  const previousScrollLeft = el.pianoRollScroll.scrollLeft;
  const previousScrollTop = el.pianoRollScroll.scrollTop;

  canvas.width = Math.ceil(width * ratio);
  canvas.height = Math.ceil(height * ratio);
  canvas.style.width = `${width}px`;
  canvas.style.height = `${height}px`;
  el.pianoRollStage.style.width = `${width}px`;
  el.pianoRollStage.style.height = `${height}px`;
  const context = canvas.getContext("2d");
  context.setTransform(ratio, 0, 0, ratio, 0, 0);
  context.clearRect(0, 0, width, height);

  for (let pitch = minPitch; pitch <= maxPitch; pitch += 1) {
    const y = (maxPitch - pitch) * PIANO_ROW_HEIGHT;
    context.fillStyle = BLACK_PITCH_CLASSES.has(pitch % 12) ? "#121514" : "#181c1a";
    context.fillRect(0, y, width, PIANO_ROW_HEIGHT);
    context.strokeStyle = pitch % 12 === 0 ? "rgba(128, 145, 138, 0.48)" : "rgba(70, 79, 75, 0.38)";
    context.lineWidth = pitch % 12 === 0 ? 1.2 : 0.6;
    context.beginPath();
    context.moveTo(0, y + PIANO_ROW_HEIGHT);
    context.lineTo(width, y + PIANO_ROW_HEIGHT);
    context.stroke();
  }

  getFormSections().forEach((section, index) => {
    const start = clamp(numeric(section.start_s, 0), 0, duration);
    const end = clamp(numeric(section.end_s, start), start, duration);
    const x = start * pixelsPerSecond;
    const sectionWidth = Math.max(1, (end - start) * pixelsPerSecond);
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

  const guideSeconds = pianoGuideInterval(pixelsPerSecond);
  const majorEvery = 5;
  let guideIndex = 0;
  for (let time = 0; time <= duration + 0.0001; time += guideSeconds) {
    const x = time * pixelsPerSecond;
    const major = guideIndex % majorEvery === 0;
    context.strokeStyle = major ? "rgba(226, 234, 230, 0.25)" : "rgba(226, 234, 230, 0.09)";
    context.lineWidth = major ? 1 : 0.5;
    context.beginPath();
    context.moveTo(x, 0);
    context.lineTo(x, height);
    context.stroke();
    guideIndex += 1;
  }

  notes.forEach((note) => {
    const pitch = Math.round(numeric(note.pitch, 60));
    if (pitch < minPitch || pitch > maxPitch) {
      return;
    }
    const start = clamp(numeric(note.onset_s, 0), 0, duration);
    const end = clamp(numeric(note.offset_s, start + 0.01), start + 0.01, duration);
    const x = start * pixelsPerSecond;
    const noteWidth = Math.max(2, (end - start) * pixelsPerSecond);
    const y = (maxPitch - pitch) * PIANO_ROW_HEIGHT + 2;
    const velocity = clamp(numeric(note.velocity, 64) / 127, 0, 1);
    context.fillStyle = `rgba(238, 176, 78, ${0.58 + velocity * 0.38})`;
    context.fillRect(x, y, noteWidth, PIANO_ROW_HEIGHT - 4);
    context.strokeStyle = "rgba(255, 231, 181, 0.72)";
    context.lineWidth = 0.7;
    context.strokeRect(x, y, noteWidth, PIANO_ROW_HEIGHT - 4);
  });

  renderPianoKeys(minPitch, maxPitch, height);
  el.pianoRollHelp.textContent = `${notes.length} detected notes · ${noteName(maxPitch)}–${noteName(minPitch)} · guide lines are visual only; no snapping or quantization.`;
  el.pianoRollScroll.scrollLeft = Math.min(previousScrollLeft, Math.max(0, width - viewportWidth));
  el.pianoRollScroll.scrollTop = previousScrollTop;
  el.pianoKeys.style.transform = `translateY(${-el.pianoRollScroll.scrollTop}px)`;
  positionPianoPlayhead(currentTime());
}

function pianoPitchRange(notes) {
  if (!notes.length) {
    return { minPitch: 48, maxPitch: 72 };
  }
  let minPitch = Math.max(21, Math.min(...notes.map((note) => Math.round(numeric(note.pitch, 60)))) - 2);
  let maxPitch = Math.min(108, Math.max(...notes.map((note) => Math.round(numeric(note.pitch, 60)))) + 2);
  const missingRows = 24 - (maxPitch - minPitch + 1);
  if (missingRows > 0) {
    minPitch = Math.max(21, minPitch - Math.ceil(missingRows / 2));
    maxPitch = Math.min(108, maxPitch + Math.floor(missingRows / 2));
  }
  return { minPitch, maxPitch };
}

function renderPianoKeys(minPitch, maxPitch, height) {
  el.pianoKeys.textContent = "";
  el.pianoKeys.style.height = `${height}px`;
  for (let pitch = maxPitch; pitch >= minPitch; pitch -= 1) {
    const key = document.createElement("span");
    key.className = "piano-key";
    if (BLACK_PITCH_CLASSES.has(pitch % 12)) {
      key.classList.add("is-black");
    }
    key.style.top = `${(maxPitch - pitch) * PIANO_ROW_HEIGHT}px`;
    key.style.height = `${PIANO_ROW_HEIGHT}px`;
    if (pitch % 12 === 0 || pitch === maxPitch || pitch === minPitch) {
      key.textContent = noteName(pitch);
    }
    el.pianoKeys.appendChild(key);
  }
}

function pianoGuideInterval(pixelsPerSecond) {
  if (pixelsPerSecond >= 32) {
    return 1;
  }
  if (pixelsPerSecond >= 16) {
    return 2;
  }
  if (pixelsPerSecond >= 7) {
    return 5;
  }
  return 10;
}

function noteName(pitch) {
  const rounded = Math.round(pitch);
  return `${NOTE_NAMES[((rounded % 12) + 12) % 12]}${Math.floor(rounded / 12) - 1}`;
}

function positionPianoPlayhead(time) {
  const duration = Math.max(state.duration, estimateDuration(state.result), 0.001);
  const canvasWidth = el.pianoRollCanvas?.getBoundingClientRect().width || 0;
  el.pianoRollPlayhead.style.left = `${clamp(time / duration, 0, 1) * canvasWidth}px`;
}

function selectFormRegion(index) {
  const formSections = getFormSections();
  if (index < 0 || index >= formSections.length) {
    resetDetails();
    return;
  }
  const form = formSections[index];
  const start = numeric(form.start_s, 0);
  const end = Math.max(numeric(form.end_s, start), start);
  state.selectedFormIndex = index;

  // The rich detail (key/scales/histogram) comes from the harmonic section covering the
  // start of this form region; a chorus may span several harmonic sections.
  const harmonicIndex = findSectionIndexAt(start);
  const section = harmonicIndex === null ? null : getSections()[harmonicIndex];
  state.selectedSectionIndex = harmonicIndex;

  const chords = Array.isArray(section?.chords) ? section.chords : [];
  const scales = Array.isArray(section?.scales) ? section.scales : [];
  const segments = chordSegmentsWithin(start, end);

  el.detailTitle.textContent = form.label || `Section ${index + 1}`;
  el.detailTime.textContent = formatRange(start, end);
  setExactValue(el.detailKey, section?.key, "Unknown");
  el.detailChordCount.textContent = exactText(segments.length);
  el.detailScaleCount.textContent = exactText(scales.length);
  renderTokens(el.chordSegmentList, segments, chordSegmentText);
  renderTokens(el.chordList, chords, chordText);
  renderTokens(el.scaleList, scales, scaleText);
  renderHistogram(section?.evidence?.pitch_class_histogram || []);
  el.evidenceJson.textContent = JSON.stringify(section?.evidence || {}, null, 2);
  el.sectionJson.textContent = JSON.stringify({ form_section: form, harmonic_section: section }, null, 2);
  markSelectedSection();
}

function chordSegmentsWithin(start, end) {
  return getChordTrack().filter((chord) => {
    const chordStart = numeric(chord.start_s, 0);
    const chordEnd = numeric(chord.end_s, chordStart);
    return chordEnd > start && chordStart < end;
  });
}

function chordSegmentText(chord) {
  const label = chord?.label ?? JSON.stringify(chord);
  return `${exactText(label)} | ${formatRange(numeric(chord?.start_s, 0), numeric(chord?.end_s, 0))}`;
}

function resetDetails(title = "No section selected") {
  el.detailTitle.textContent = title;
  el.detailTime.textContent = "--";
  el.detailKey.textContent = "Unknown";
  el.detailKey.dataset.jsonValue = "";
  el.detailChordCount.textContent = "0";
  el.detailScaleCount.textContent = "0";
  el.chordSegmentList.innerHTML = '<span class="empty-token">None</span>';
  el.chordList.innerHTML = '<span class="empty-token">None</span>';
  el.scaleList.innerHTML = '<span class="empty-token">None</span>';
  el.histogram.innerHTML = '<span class="empty-token">No histogram</span>';
  el.evidenceJson.textContent = "{}";
  el.sectionJson.textContent = "{}";
  state.selectedSectionIndex = null;
  state.selectedFormIndex = null;
  markSelectedSection();
}

function renderTokens(container, items, textForItem) {
  container.textContent = "";
  if (!items.length) {
    const empty = document.createElement("span");
    empty.className = "empty-token";
    empty.textContent = "None";
    container.appendChild(empty);
    return;
  }

  items.forEach((item) => {
    const token = document.createElement("span");
    token.className = "token";
    token.textContent = textForItem(item);
    token.dataset.jsonValue = JSON.stringify(item);
    container.appendChild(token);
  });
}

function renderHistogram(values) {
  el.histogram.textContent = "";
  if (!Array.isArray(values) || values.length === 0) {
    const empty = document.createElement("span");
    empty.className = "empty-token";
    empty.textContent = "No histogram";
    el.histogram.appendChild(empty);
    return;
  }

  const maxValue = Math.max(...values.map((value) => numeric(value, 0)), 0.001);
  values.slice(0, 12).forEach((value, index) => {
    const numericValue = numeric(value, 0);
    const column = document.createElement("div");
    column.className = "histogram-column";
    column.dataset.jsonValue = exactText(value);

    const bar = document.createElement("span");
    bar.className = "histogram-bar";
    bar.style.height = `${Math.max(5, (numericValue / maxValue) * 100)}%`;
    column.appendChild(bar);

    const label = document.createElement("span");
    label.className = "histogram-label";
    label.textContent = NOTE_NAMES[index] || exactText(index);
    column.appendChild(label);

    const exact = document.createElement("span");
    exact.className = "histogram-value";
    exact.textContent = exactText(value);
    column.appendChild(exact);

    el.histogram.appendChild(column);
  });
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
    dragToSeek: true,
    height: 156,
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
  waveSurfer.on("timeupdate", syncPlaybackUi);
  waveSurfer.on("audioprocess", syncPlaybackUi);
  waveSurfer.on("seeking", syncPlaybackUi);
  waveSurfer.on("interaction", syncPlaybackUi);
  waveSurfer.on("play", syncPlaybackUi);
  waveSurfer.on("pause", syncPlaybackUi);
  waveSurfer.on("finish", () => {
    el.playPauseButton.textContent = "Play";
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
  const time = state.waveSurfer.getCurrentTime();
  const duration = state.waveSurfer.getDuration() || state.duration;
  state.duration = duration || state.duration;
  el.playPauseButton.textContent = state.waveSurfer.isPlaying() ? "Pause" : "Play";
  setTimeReadout(time, state.duration);
  updatePlaybackPosition(time);
}

function updatePlaybackPosition(time) {
  state.playheadTime = time;
  const duration = Math.max(state.duration, estimateDuration(state.result), 0.001);
  const left = clamp(time / duration, 0, 1) * 100;
  el.lanePlayhead.style.left = `${left}%`;
  el.chordLanePlayhead.style.left = `${left}%`;
  positionPianoPlayhead(time);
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
  el.serverBadge.textContent = "Error";
  setStatus("error", title, detail, 1);
}

function resetWaveform() {
  if (state.waveSurfer) {
    state.waveSurfer.destroy();
    state.waveSurfer = null;
  }
  el.playPauseButton.disabled = true;
  el.playPauseButton.textContent = "Play";
  el.waveform.textContent = "";
  state.playheadTime = 0;
  el.lanePlayhead.style.left = "0%";
  setTimeReadout(0, 0);
}

function clearPollTimer() {
  if (state.pollTimer) {
    window.clearTimeout(state.pollTimer);
    state.pollTimer = null;
  }
}

function markSelectedSection() {
  el.sectionsTrack.querySelectorAll(".section-region").forEach((region) => {
    region.classList.toggle("is-selected", Number(region.dataset.sectionIndex) === state.selectedFormIndex);
  });
}

function getSections() {
  return Array.isArray(state.result?.sections) ? state.result.sections : [];
}

function getFormSections() {
  return Array.isArray(state.result?.form_sections) ? state.result.form_sections : [];
}

function getChordTrack() {
  return Array.isArray(state.result?.chord_track) ? state.result.chord_track : [];
}

function findFormIndexAt(time) {
  const formSections = getFormSections();
  for (let index = 0; index < formSections.length; index += 1) {
    const start = numeric(formSections[index].start_s, 0);
    const end = numeric(formSections[index].end_s, start);
    if (time >= start && time <= end) {
      return index;
    }
  }
  return formSections.length ? 0 : null;
}

function estimateDuration(result) {
  if (!result) {
    return 0;
  }
  const sectionEnd = Math.max(0, ...getArray(result.sections).map((section) => numeric(section.end_s, 0)));
  const formEnd = Math.max(0, ...getArray(result.form_sections).map((section) => numeric(section.end_s, 0)));
  const noteEnd = Math.max(0, ...getArray(result.notes).map((note) => numeric(note.offset_s, 0)));
  const chordEnd = Math.max(0, ...getArray(result.chords).map((chord) => numeric(chord.end_s, 0)));
  const chordTrackEnd = Math.max(0, ...getArray(result.chord_track).map((chord) => numeric(chord.end_s, 0)));
  return Math.max(sectionEnd, formEnd, noteEnd, chordEnd, chordTrackEnd);
}

function getArray(value) {
  return Array.isArray(value) ? value : [];
}

function findSectionIndexAt(time) {
  const sections = getSections();
  for (let index = 0; index < sections.length; index += 1) {
    const section = sections[index];
    const start = numeric(section.start_s, 0);
    const end = numeric(section.end_s, start);
    if (time >= start && time <= end) {
      return index;
    }
  }
  return sections.length ? 0 : null;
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

function setExactValue(node, value, fallback) {
  const text = value === null || value === undefined || value === "" ? fallback : exactText(value);
  node.textContent = text;
  node.dataset.jsonValue = value === null || value === undefined ? "" : exactText(value);
}

function chordText(chord) {
  if (typeof chord === "string") {
    return chord;
  }
  const label = chord?.label ?? JSON.stringify(chord);
  const parts = [exactText(label)];
  if (chord?.start_s !== undefined && chord?.end_s !== undefined) {
    parts.push(formatRange(numeric(chord.start_s, 0), numeric(chord.end_s, 0)));
  }
  if (chord?.quality !== undefined) {
    parts.push(`quality ${exactText(chord.quality)}`);
  }
  if (chord?.score !== undefined) {
    parts.push(`score ${exactText(chord.score)}`);
  }
  return parts.join(" | ");
}

function scaleText(scale) {
  if (typeof scale === "string") {
    return scale;
  }
  const label = scale?.label ?? JSON.stringify(scale);
  const parts = [exactText(label)];
  if (scale?.kind !== undefined) {
    parts.push(`kind ${exactText(scale.kind)}`);
  }
  if (scale?.score !== undefined) {
    parts.push(`score ${exactText(scale.score)}`);
  }
  return parts.join(" | ");
}

function formatRange(start, end) {
  return `${formatTime(start)}-${formatTime(end)}`;
}

function formatTime(seconds) {
  const safeSeconds = Math.max(0, numeric(seconds, 0));
  const minutes = Math.floor(safeSeconds / 60);
  const remaining = safeSeconds - minutes * 60;
  const wholeSeconds = Math.floor(remaining);
  const tenths = Math.floor((remaining - wholeSeconds) * 10);
  return `${String(minutes).padStart(2, "0")}:${String(wholeSeconds).padStart(2, "0")}.${tenths}`;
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
      sections: getFormSections(),
    }),
    getCurrentTime: () => currentTime(),
    getDisplayedSummary: () => ({
      confidence: el.confidenceValue.textContent,
      form: el.formValue.textContent,
      overall_key: el.overallKeyValue.textContent,
      tuning_offset_cents: el.tuningValue.textContent,
    }),
    getResult: () => state.result,
    getSelectedSection: () =>
      state.selectedSectionIndex === null ? null : getSections()[state.selectedSectionIndex],
    getSelectedSectionIndex: () => state.selectedSectionIndex,
    getStatus: () => ({
      detail: el.statusDetail.textContent,
      state: el.statusPanel.dataset.state,
      title: el.statusTitle.textContent,
    }),
    getWaveformReady: () => Boolean(state.waveSurfer && state.duration),
    renderPianoRoll,
  };
}

init();
