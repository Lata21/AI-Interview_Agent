const $ = (id) => document.getElementById(id);

const STORAGE_SESSION = "ai_interview_session_id";
const STORAGE_LOCALE = "ai_interview_locale";

let sessionId = null;
let selectedCandidateId = null;
let currentLocale = "en";

let appConfig = {
  transcribe_auto_submit: false,
  tts_enabled: true,
  tts_auto_play_question: true,
  tts_backend: "browser",
  stt_backend: "sensevoice_http",
};
let ttsAudioEl = null;
/** Last question that was auto-read, to avoid repeated playback on polling */
let lastAutoSpokenQuestionKey = "";
let lastWaitingForAnswer = false;
let mediaRecorder = null;
let recordStream = null;
let recordChunks = [];
let recordMime = "audio/webm";
let transcribing = false;

const MESSAGES = {
  en: {
    heroTitle: "AI Interview Assistant",
    heroDesc: "Upload a resume, create a session, and complete the guided questions and technical interview; view the structured report and personality scale when finished.",
    stepCreate: "Create Session",
    stepStart: "Start Interview",
    stepAnswer: "Answer Questions",
    stepReport: "View Report",
    setupTitle: "Interview Setup",
    candidateNameLabel: "Candidate Name",
    candidateEmailLabel: "Candidate Email",
    candidateHint: "Name + email are used to group multiple sessions for the same candidate.",
    reuseSnapshotLabel: "Reuse existing profile/resume snapshot for this candidate (faster cold start)",
    jdLabel: "Job Description (JD)",
    jdPlaceholder: "Paste the job description here; leave blank to use the server-side JD.",
    jdHint: "Optional. Filled content overrides the default config.",
    resumeLabel: "Resume PDF",
    resumeDropLead: "Drop your resume PDF here",
    resumeDropSub: "Or click to choose a file (PDF only)",
    resumeAriaChoose: "Choose resume PDF file",
    resumeSelectedPrefix: "Selected",
    resumePdfOnly: "Please upload a PDF file",
    lblPersonality: "Include personality assessment after the technical interview (supplemental questions on motivation, strengths, goals, salary, etc.)",
    lblLocale: "Interface Language",
    btnCreate: "Create Session",
    interviewTitle: "During the Interview",
    btnStart: "Start Interview",
    btnPoll: "Refresh Status",
    currentQuestion: "Current Question",
    questionEmpty: "Questions will appear here after the interview starts.",
    followUpPrefix: "[Follow-up · Same Question] ",
    btnTts: "Read Aloud",
    yourAnswer: "Your Answer",
    answerHint: "Type or use the microphone: every ~2s (initial) and ~5s thereafter, the full segment from the start of this round is uploaded as WebM. The server returns the full transcription and refreshes it here (not auto-submitted). Requires SenseVoice or similar STT (<code>STT_BACKEND=fake</code> to use a mock).",
    answerPlaceholder: "Type your answer here, then click Send.",
    btnRecStart: "Start Recording",
    btnRecStop: "Stop & Transcribe",
    btnSend: "Send Answer",
    sessionState: "Session Status",
    coldStart: "<strong>Cold start</strong> — if stuck at <code>RESUME_PDF_PARSE</code>: parsing PDF and structuring resume; large files or slow models may take ~30s–2 min. Click 'Start Interview' again to retry.<br /><br /><strong>After the 3rd intro question</strong> (ideal job), the profile merge, gap check, and technical interview planning run synchronously and typically take <strong>1–3 minutes</strong>; please wait patiently.",
    logTitle: "Event Log",
    reportTitle: "Report",
    reportHint: "A report is generated after the interview; the formatted page includes structured sections and the personality scale.",
    reportLink: "Open formatted report in new tab →",
    candidatesTitle: "Candidate Library",
    candidateEntryTitle: "Manage candidates on a dedicated page",
    candidateEntryDesc: "View interview history, score trends, and generate learning/resume advice.",
    btnOpenCandidatePage: "Open Candidate Library",
    // Buttons / titles
    btnSendTitleWait: "Submit current answer",
    btnSendTitleWaitWithRec: "Submit current answer (will stop recording first)",
    btnSendTitleNotWait: "Cannot submit in current state (if you just refreshed, click 'Refresh Status' first)",
    recStartTitleMic: "The browser will ask for microphone permission; please allow access.",
    recStartTitleRecording: "Recording or transcribing in progress, please wait.",
    recStartTitleNoSession: "First create a session and start the interview.",
    recStartTitleWrongState: "The current state is not 'waiting for answer' (cold start may not be complete, or you need to refresh). Click 'Refresh Status' or submit the previous answer first.",
    recStopTitle: "Stop recording and upload for transcription",
    recStopTitleIdle: "Click 'Start Recording' first",
    // Status messages
    statusColdStart: "Cold start: parsing PDF…",
    statusResumeStruct: "Structuring resume… (large files or slow models may still need ~30s–1 min)",
    statusStillProcessing: "Still processing, please wait…",
    statusTakingLong: "Taking longer than expected: you may continue waiting or click 'Refresh Status' to check progress",
    statusReady: "Ready. Please read the current question and answer.",
    statusSubmitting: "Submitting…",
    statusMerging: "Merging profile and experience information…",
    statusGapCheck: "Checking for profile gaps…",
    statusPlanning: "Generating technical interview plan… (usually 1–3 min)",
    statusPlanningStill: "Still generating the plan, please wait…",
    statusPlanningLong: "Taking a while — the server is still processing, please do not close this page…",
    statusProcessing: "Processing…",
    statusGenerating: "Generating…",
    statusUploading: "Uploading audio…",
    statusTranscribing: "Transcribing…",
    statusTranscribingLong: "Still transcribing, long audio may take longer…",
    statusReportBuilding: "Building report…",
    statusReportReady: "Report ready — open the formatted report above or view the JSON below.",
    statusUpdated: "Updated. Please continue to the next question.",
    // Misc
    errorReason: "Reason: ",
    logRestored: "Restored session {id} from page cache — click 'Refresh Status' to sync.",
    errorNoSession: "Cannot send: no session. Create and start an interview first; if you just refreshed, the session will attempt to restore automatically.",
    errorNoAnswer: "Please enter an answer before sending (spaces alone are not enough).",
    logCreated: "created ",
    logStarted: "started",
    logAnswerSent: "answer sent",
    recHintRecording: "Recording — live transcription starts after ~2s (not auto-submitted)…",
    errorCantRecord: "Cannot start recording: ",
  },
};

function isPdfFile(file) {
  if (!file) return false;
  if (file.type === "application/pdf") return true;
  return /\.pdf$/i.test(file.name || "");
}

function refreshResumeFileCaption() {
  const input = $("resume");
  const nameEl = $("resumeFileName");
  const m = MESSAGES[currentLocale];
  if (!input || !nameEl || !m) return;
  const f = input.files && input.files[0];
  if (f) {
    nameEl.textContent = m.resumeSelectedPrefix + " · " + f.name;
    nameEl.classList.remove("is-error");
    nameEl.hidden = false;
  } else {
    nameEl.textContent = "";
    nameEl.hidden = true;
    nameEl.classList.remove("is-error");
  }
}

let resumePdfErrorTimer = null;
function showResumePdfError() {
  const nameEl = $("resumeFileName");
  const m = MESSAGES[currentLocale];
  if (!nameEl || !m) return;
  nameEl.textContent = m.resumePdfOnly;
  nameEl.classList.add("is-error");
  nameEl.hidden = false;
  if (resumePdfErrorTimer) clearTimeout(resumePdfErrorTimer);
  resumePdfErrorTimer = setTimeout(function () {
    resumePdfErrorTimer = null;
    refreshResumeFileCaption();
  }, 2800);
}

function assignResumePdf(file) {
  const input = $("resume");
  if (!input) return;
  if (!isPdfFile(file)) {
    showResumePdfError();
    return;
  }
  try {
    const dt = new DataTransfer();
    dt.items.add(file);
    input.files = dt.files;
  } catch (e) {
    showResumePdfError();
    return;
  }
  refreshResumeFileCaption();
}

function initResumeDropzone() {
  const zone = $("resumeDropzone");
  const input = $("resume");
  if (!zone || !input) return;
  let dragDepth = 0;
  zone.addEventListener("dragenter", function (e) {
    e.preventDefault();
    e.stopPropagation();
    dragDepth++;
    zone.classList.add("is-dragover");
  });
  zone.addEventListener("dragleave", function (e) {
    e.preventDefault();
    e.stopPropagation();
    dragDepth--;
    if (dragDepth <= 0) {
      dragDepth = 0;
      zone.classList.remove("is-dragover");
    }
  });
  zone.addEventListener("dragover", function (e) {
    e.preventDefault();
    e.stopPropagation();
    try {
      e.dataTransfer.dropEffect = "copy";
    } catch (x) {}
  });
  zone.addEventListener("drop", function (e) {
    e.preventDefault();
    e.stopPropagation();
    dragDepth = 0;
    zone.classList.remove("is-dragover");
    const files = e.dataTransfer && e.dataTransfer.files;
    if (files && files.length) assignResumePdf(files[0]);
  });
  input.addEventListener("change", function () {
    const f = input.files && input.files[0];
    if (f && !isPdfFile(f)) {
      input.value = "";
      showResumePdfError();
      return;
    }
    refreshResumeFileCaption();
  });
}

function applyI18n(locale) {
  const m = MESSAGES[locale] || MESSAGES.zh;
  currentLocale = locale;
  document.documentElement.lang = locale === "en" ? "en" : "zh-CN";
  document.documentElement.dataset.locale = locale;
  // Hero
  $("hero-title") && ($("hero-title").textContent = m.heroTitle);
  const heroDesc = $("hero-desc");
  if (heroDesc) {
    heroDesc.innerHTML = m.heroDesc;
  }
  const steps = document.querySelectorAll(".steps li");
  if (steps[0]) steps[0].innerHTML = `<strong>1</strong> ${m.stepCreate}`;
  if (steps[1]) steps[1].innerHTML = `<strong>2</strong> ${m.stepStart}`;
  if (steps[2]) steps[2].innerHTML = `<strong>3</strong> ${m.stepAnswer}`;
  if (steps[3]) steps[3].innerHTML = `<strong>4</strong> ${m.stepReport}`;
  // Setup
  $("setup-title") && ($("setup-title").textContent = m.setupTitle);
  $("lbl-candidate-name") && ($("lbl-candidate-name").textContent = m.candidateNameLabel);
  $("lbl-candidate-email") && ($("lbl-candidate-email").textContent = m.candidateEmailLabel);
  $("candidate-hint") && ($("candidate-hint").textContent = m.candidateHint);
  $("lbl-reuse-snapshot") && ($("lbl-reuse-snapshot").textContent = m.reuseSnapshotLabel);
  $("lbl-jd") && ($("lbl-jd").textContent = m.jdLabel);
  const jdTa = $("jd");
  if (jdTa) jdTa.placeholder = m.jdPlaceholder;
  $("jd-hint") && ($("jd-hint").textContent = m.jdHint);
  $("lbl-resume") && ($("lbl-resume").textContent = m.resumeLabel);
  $("resumeDropLead") && ($("resumeDropLead").textContent = m.resumeDropLead);
  $("resumeDropSub") && ($("resumeDropSub").textContent = m.resumeDropSub);
  const resumeInput = $("resume");
  if (resumeInput) resumeInput.setAttribute("aria-label", m.resumeAriaChoose);
  refreshResumeFileCaption();
  $("lbl-personality") && ($("lbl-personality").textContent = m.lblPersonality);
  const localeAria = $("locale-aria-label");
  if (localeAria) localeAria.textContent = m.lblLocale;
  syncLocaleChrome(locale);
  $("btnCreate") && ($("btnCreate").textContent = m.btnCreate);
  // Interview section
  $("lbl-interview-title") && ($("lbl-interview-title").textContent = m.interviewTitle);
  $("btnStart") && ($("btnStart").textContent = m.btnStart);
  $("btnPoll") && ($("btnPoll").textContent = m.btnPoll);
  // Question section
  $("lbl-current-question") && ($("lbl-current-question").textContent = m.currentQuestion);
  const qEl = $("question");
  if (qEl && qEl.classList.contains("is-empty")) {
    qEl.textContent = m.questionEmpty;
  }
  $("btnTts") && ($("btnTts").textContent = m.btnTts);
  // Answer section
  $("lbl-your-answer") && ($("lbl-your-answer").textContent = m.yourAnswer);
  const ansHint = $("answer-hint");
  if (ansHint) ansHint.innerHTML = m.answerHint;
  const ansTa = $("answer");
  if (ansTa) ansTa.placeholder = m.answerPlaceholder;
  $("btnRecStart") && ($("btnRecStart").textContent = m.btnRecStart);
  $("btnRecStop") && ($("btnRecStop").textContent = m.btnRecStop);
  $("btnSend") && ($("btnSend").textContent = m.btnSend);
  // Session state
  $("lbl-session-state") && ($("lbl-session-state").textContent = m.sessionState);
  const notice = document.querySelector(".notice");
  if (notice) notice.innerHTML = m.coldStart;
  const logSummary = document.querySelector("details.log-details summary");
  if (logSummary) logSummary.textContent = m.logTitle;
  // Report section
  $("lbl-report-title") && ($("lbl-report-title").textContent = m.reportTitle);
  const repHint = $("report-hint");
  if (repHint) repHint.textContent = m.reportHint;
  $("reportPageLink") && ($("reportPageLink").textContent = m.reportLink);
  $("lbl-candidates-title") && ($("lbl-candidates-title").textContent = m.candidatesTitle);
  $("candidate-entry-title") && ($("candidate-entry-title").textContent = m.candidateEntryTitle);
  $("candidate-entry-desc") && ($("candidate-entry-desc").textContent = m.candidateEntryDesc);
  $("btnOpenCandidatePage") && ($("btnOpenCandidatePage").textContent = m.btnOpenCandidatePage);
  // syncVoiceChrome titles
  syncVoiceChrome(true);
  // Persist preference
  try { sessionStorage.setItem(STORAGE_LOCALE, locale); } catch (e) {}
}

/** Language toggle in top-right corner: data-locale + aria-pressed */
function syncLocaleChrome(locale) {
  const track = $("localeTrack");
  const zh = $("localeBtnZh");
  const en = $("localeBtnEn");
  if (track) track.dataset.locale = locale === "en" ? "en" : "zh";
  if (zh) zh.setAttribute("aria-pressed", locale === "zh" ? "true" : "false");
  if (en) en.setAttribute("aria-pressed", locale === "en" ? "true" : "false");
}

function syncVoiceChrome(fromI18n) {
  const ttsBtn = $("btnTts");
  if (ttsBtn) {
    ttsBtn.style.display = appConfig.tts_enabled !== false ? "inline-flex" : "none";
  }
  const m = MESSAGES[currentLocale];
  const rec = !!mediaRecorder || transcribing;
  const canRec = sessionId && lastWaitingForAnswer && !rec;
  const btnStart = $("btnRecStart");
  const btnStop = $("btnRecStop");
  if (btnStart) {
    btnStart.disabled = !canRec;
    if (canRec) {
      btnStart.title = m.recStartTitleMic;
    } else if (rec) {
      btnStart.title = m.recStartTitleRecording;
    } else if (!sessionId) {
      btnStart.title = m.recStartTitleNoSession;
    } else if (!lastWaitingForAnswer) {
      btnStart.title = m.recStartTitleWrongState;
    } else {
      btnStart.title = "";
    }
  }
  if (btnStop) {
    btnStop.disabled = !mediaRecorder;
    btnStop.title = mediaRecorder ? m.recStopTitle : m.recStopTitleIdle;
  }
  if (fromI18n) return;
  // Update send button title when not called from i18n
  if (!fromI18n) {
    const m2 = MESSAGES[currentLocale];
    $("btnSend").title = lastWaitingForAnswer
      ? (mediaRecorder ? m2.btnSendTitleWaitWithRec : m2.btnSendTitleWait)
      : m2.btnSendTitleNotWait;
  }
}

/** Live transcription: start(250) accumulates all chunks; periodically uploads the complete WebM from start to current (continuation clusters cannot be decoded standalone, otherwise 422). Serial requests, replaces the current round's input with the latest full transcription. */
const LIVE_FIRST_SLICE_MS = 2000;
const LIVE_SLICE_MS = 5000;
let recordingLiveSlices = false;
let liveRecFirstTimer = null;
let liveRecIntervalTimer = null;
/** @type {Blob[]} */
let liveCumulativeChunks = [];
/** Number of chunks successfully transcribed (avoids duplicate requests when no new data) */
let liveLastTranscribedChunkCount = -1;
let liveAnswerBase = "";
let liveStreamedText = "";
let liveRecordSessionId = 0;
let liveTranscribeNextJob = null;
let liveTranscribeRunning = false;

/** Switch status text on a timer while waiting for a request; returns { stop } to call when the request ends. */
function startStagedStatus(statusEl, steps) {
  if (!statusEl) {
    return { stop: () => {} };
  }
  const ids = [];
  steps.forEach(function (row) {
    const delay = row[0];
    const text = row[1];
    ids.push(
      setTimeout(function () {
        statusEl.textContent = text;
      }, delay)
    );
  });
  return {
    stop: function () {
      ids.forEach(function (id) {
        clearTimeout(id);
      });
    },
  };
}

function setSubmitStatusMode(el, mode) {
  if (!el) return;
  el.classList.remove("status-busy", "status-report");
  if (mode === "busy") el.classList.add("status-busy");
  if (mode === "report") el.classList.add("status-report");
}

function log(msg, isErr) {
  const el = $("log");
  const line = document.createElement("div");
  line.textContent = new Date().toISOString() + " " + msg;
  if (isErr) line.className = "err";
  el.appendChild(line);
  el.scrollTop = el.scrollHeight;
}

async function api(path, opts) {
  const r = await fetch(path, opts);
  if (!r.ok) {
    const t = await r.text();
    throw new Error(r.status + " " + t);
  }
  return r.json();
}

$("btnCreate").onclick = async () => {
  try {
    const fd = new FormData();
    const candidateName = $("candidateName").value.trim();
    const candidateEmail = $("candidateEmail").value.trim();
    if ((candidateName && !candidateEmail) || (candidateEmail && !candidateName)) {
      throw new Error("candidate_name and candidate_email must be provided together");
    }
    if (candidateName) fd.append("candidate_name", candidateName);
    if (candidateEmail) fd.append("candidate_email", candidateEmail);
    fd.append("reuse_candidate_snapshot", $("reuseSnapshot").checked ? "true" : "false");
    const jd = $("jd").value.trim();
    if (jd) fd.append("job_description", jd);
    const f = $("resume").files[0];
    if (f) fd.append("resume", f);
    fd.append("personality_enabled", $("personality").checked ? "true" : "false");
    fd.append("locale", currentLocale);
    applyI18n(currentLocale);
    const data = await api("/api/sessions", { method: "POST", body: fd });
    sessionId = data.session_id;
    selectedCandidateId = data.candidate_id || null;
    try {
      sessionStorage.setItem(STORAGE_SESSION, sessionId);
    } catch (e) {}
    $("sid").textContent = sessionId;
    $("btnStart").disabled = false;
    $("btnPoll").disabled = false;
    $("report").textContent = "";
    const rp = $("reportPageLink");
    if (rp) rp.href = "#";
    log(MESSAGES[currentLocale].logCreated + sessionId);
  } catch (e) {
    log(String(e), true);
  }
};

async function loadCandidates(autoSelectFirst) {
  const listEl = $("candidateList");
  const detailEl = $("candidateDetail");
  const searchEl = $("candidateSearch");
  if (!listEl || !detailEl || !searchEl) return;
  const q = searchEl.value.trim();
  const path = q ? "/api/candidates?q=" + encodeURIComponent(q) : "/api/candidates";
  const data = await api(path);
  const items = data.items || [];
  const m = MESSAGES[currentLocale];
  if (!items.length) {
    listEl.textContent = m.candidateListEmpty;
    detailEl.textContent = m.candidateDetailEmpty;
    selectedCandidateId = null;
    return;
  }
  listEl.innerHTML = items
    .map(function (x) {
      const active = selectedCandidateId && selectedCandidateId === x.candidate_id;
      return (
        '<button type="button" class="ghost candidate-row ' +
        (active ? "active" : "") +
        '" data-cid="' +
        x.candidate_id +
        '">' +
        '<div class="name">' + x.name + "</div>" +
        '<div class="meta">' +
        x.email_masked +
        " · sessions=" + x.sessions_count +
        " · last=" + (x.last_session_at || "-") +
        "</div>" +
        "</button>"
      );
    })
    .join("");
  if (!selectedCandidateId && autoSelectFirst) {
    selectedCandidateId = items[0].candidate_id;
  }
}

function avgText(avgScores) {
  if (!avgScores) return "-";
  const e = avgScores.expertise || 0;
  const c = avgScores.clarity || 0;
  const d = avgScores.detailedness || 0;
  return "E " + e + " / C " + c + " / D " + d;
}

function renderCandidateDetailView(detail, history) {
  const m = MESSAGES[currentLocale];
  const rows = (history && history.timeline) || [];
  const historyHtml = rows.length
    ? '<ul class="mini-list">' +
      rows
        .slice()
        .reverse()
        .map(function (r) {
          return (
            "<li><strong>" +
            (r.created_at || "-") +
            "</strong> · " +
            (r.state || "-") +
            " · " +
            avgText(r.avg_scores) +
            "</li>"
          );
        })
        .join("") +
      "</ul>"
    : '<div class="hint">-</div>';
  return (
    '<div class="kv-title">' +
    m.candidateCoreInfoTitle +
    "</div>" +
    '<div class="hint">' +
    (detail.name || "-") +
    " · " +
    (detail.email_masked || "-") +
    " · sessions=" +
    (detail.sessions_count || 0) +
    "</div>" +
    '<div class="kv-title" style="margin-top:0.65rem">' +
    m.candidateHistoryTitle +
    "</div>" +
    historyHtml
  );
}

async function loadCandidateDetail(candidateId) {
  const detailEl = $("candidateDetail");
  if (!detailEl) return;
  if (!candidateId) {
    detailEl.textContent = MESSAGES[currentLocale].candidateDetailEmpty;
    return;
  }
  const [detail, history] = await Promise.all([
    api("/api/candidates/" + encodeURIComponent(candidateId)),
    api("/api/candidates/" + encodeURIComponent(candidateId) + "/history"),
  ]);
  detailEl.innerHTML = renderCandidateDetailView(detail, history);
}

async function refreshCandidatePanel() {
  const detailEl = $("candidateDetail");
  await loadCandidates(true);
  if (selectedCandidateId && detailEl) {
    await loadCandidateDetail(selectedCandidateId);
  } else if (detailEl) {
    detailEl.textContent = MESSAGES[currentLocale].candidateDetailEmpty;
  }
}

function renderView(data, opts) {
  opts = opts || {};
  const v = data.view || data;
  const m = MESSAGES[currentLocale];
  const shell = document.getElementById("appShell");
  if (shell) {
    shell.dataset.state = v.state || "";
  }
  $("state").textContent = v.state || "—";
  const errEl = $("lastError");
  if (errEl) {
    errEl.textContent = v.aborted && v.last_error ? m.errorReason + v.last_error : "";
  }
  let q = v.current_question_text || "";
  const isFollow = Boolean(v.technical_is_follow_up);
  if (isFollow && String(q).trim()) {
    q = m.followUpPrefix + q;
  }
  const qEl = $("question");
  const empty = !String(q).trim();
  qEl.textContent = empty ? m.questionEmpty : q;
  qEl.classList.toggle("is-empty", empty);
  qEl.classList.toggle("is-followup", isFollow && !empty);
  const wait = v.waiting_for_answer;
  lastWaitingForAnswer = !!wait;
  $("btnSend").disabled = !wait || transcribing;
  $("btnSend").title = wait
    ? mediaRecorder
      ? m.btnSendTitleWaitWithRec
      : m.btnSendTitleWait
    : m.btnSendTitleNotWait;
  syncVoiceChrome();
  if (empty) {
    lastAutoSpokenQuestionKey = "";
  } else if (
    appConfig.tts_enabled !== false &&
    appConfig.tts_auto_play_question !== false &&
    q !== lastAutoSpokenQuestionKey
  ) {
    lastAutoSpokenQuestionKey = q;
    void speakQuestionTts(q, { disableButton: false });
  }
  if (v.done && !opts.deferReport) {
    loadReport();
  }
  return v;
}

function syncVoiceChrome() {
  const ttsBtn = $("btnTts");
  if (ttsBtn) {
    ttsBtn.style.display = appConfig.tts_enabled !== false ? "inline-flex" : "none";
  }
  const m = MESSAGES[currentLocale];
  const rec = !!mediaRecorder || transcribing;
  const canRec = sessionId && lastWaitingForAnswer && !rec;
  const btnStart = $("btnRecStart");
  const btnStop = $("btnRecStop");
  if (btnStart) {
    btnStart.disabled = !canRec;
    if (canRec) {
      btnStart.title = m.recStartTitleMic;
    } else if (rec) {
      btnStart.title = m.recStartTitleRecording;
    } else if (!sessionId) {
      btnStart.title = m.recStartTitleNoSession;
    } else if (!lastWaitingForAnswer) {
      btnStart.title = m.recStartTitleWrongState;
    } else {
      btnStart.title = "";
    }
  }
  if (btnStop) {
    btnStop.disabled = !mediaRecorder;
    btnStop.title = mediaRecorder ? m.recStopTitle : m.recStopTitleIdle;
  }
}

function clearLiveSliceTimers() {
  if (liveRecFirstTimer) {
    clearTimeout(liveRecFirstTimer);
    liveRecFirstTimer = null;
  }
  if (liveRecIntervalTimer) {
    clearInterval(liveRecIntervalTimer);
    liveRecIntervalTimer = null;
  }
}

function resetLiveTranscribeSessionState() {
  clearLiveSliceTimers();
  liveCumulativeChunks = [];
  liveLastTranscribedChunkCount = -1;
  liveTranscribeNextJob = null;
  liveAnswerBase = "";
  liveStreamedText = "";
}

function applyLiveTranscriptToAnswer(text) {
  const ta = $("answer");
  if (!ta) return;
  liveStreamedText = String(text || "").trim();
  ta.value =
    liveAnswerBase + (liveAnswerBase && liveStreamedText ? "\n" : "") + liveStreamedText;
}

function enqueueLiveCumulativeTranscribe(blob, chunkCount, recordSessionId) {
  if (!sessionId || !blob || !blob.size) return;
  liveTranscribeNextJob = { blob: blob, chunkCount: chunkCount, recordSessionId: recordSessionId };
  if (!liveTranscribeRunning) {
    void runLiveTranscribeLoop();
  }
}

async function runLiveTranscribeLoop() {
  liveTranscribeRunning = true;
  transcribing = true;
  syncVoiceChrome();
  try {
    while (liveTranscribeNextJob) {
      const job = liveTranscribeNextJob;
      liveTranscribeNextJob = null;
      await runOneLiveTranscribe(job.blob, job.chunkCount, job.recordSessionId);
    }
  } finally {
    liveTranscribeRunning = false;
    transcribing = false;
    if ($("recHint") && !mediaRecorder) $("recHint").textContent = "";
    $("btnSend").disabled = !lastWaitingForAnswer;
    syncVoiceChrome();
    const statusEl = $("submitStatus");
    if (statusEl) {
      statusEl.textContent = "";
      setSubmitStatusMode(statusEl, null);
    }
  }
}

async function runOneLiveTranscribe(blob, chunkCount, recordSessionId) {
  if (!sessionId) return;
  try {
    const fd = new FormData();
    fd.append("audio", blob, "answer.webm");
    fd.append("locale", currentLocale);
    const r = await fetch("/api/sessions/" + encodeURIComponent(sessionId) + "/transcribe", {
      method: "POST",
      body: fd,
    });
    const t = await r.text();
    if (!r.ok) throw new Error(r.status + " " + t);
    if (recordSessionId !== liveRecordSessionId) return;
    const j = JSON.parse(t);
    const tx = (j.text || "").trim();
    liveLastTranscribedChunkCount = chunkCount;
    applyLiveTranscriptToAnswer(tx);
    log("live transcribe cumulative chunks=" + chunkCount + " chars=" + tx.length);
  } catch (e) {
    log(String(e), true);
  }
}

function flushLiveAudioSegment() {
  if (!recordingLiveSlices || !mediaRecorder || mediaRecorder.state !== "recording") return;
  if (liveCumulativeChunks.length === 0) return;
  if (liveCumulativeChunks.length === liveLastTranscribedChunkCount) return;
  const n = liveCumulativeChunks.length;
  const blob = new Blob(liveCumulativeChunks, { type: recordMime });
  if (!blob.size) return;
  enqueueLiveCumulativeTranscribe(blob, n, liveRecordSessionId);
}

function scheduleLiveSliceTimers() {
  clearLiveSliceTimers();
  liveRecFirstTimer = setTimeout(function () {
    liveRecFirstTimer = null;
    flushLiveAudioSegment();
    liveRecIntervalTimer = setInterval(flushLiveAudioSegment, LIVE_SLICE_MS);
  }, LIVE_FIRST_SLICE_MS);
}

async function uploadTranscribe(blob) {
  if (!sessionId || !blob || !blob.size) return;
  transcribing = true;
  syncVoiceChrome();
  const m = MESSAGES[currentLocale];
  const statusEl = $("submitStatus");
  setSubmitStatusMode(statusEl, "busy");
  const staged = startStagedStatus(statusEl, [
    [0, m.statusUploading],
    [600, m.statusTranscribing],
    [4000, m.statusTranscribingLong],
  ]);
  try {
    const fd = new FormData();
    fd.append("audio", blob, "answer.webm");
    fd.append("locale", currentLocale);
    const r = await fetch("/api/sessions/" + encodeURIComponent(sessionId) + "/transcribe", {
      method: "POST",
      body: fd,
    });
    const t = await r.text();
    staged.stop();
    if (!r.ok) throw new Error(r.status + " " + t);
    const j = JSON.parse(t);
    const tx = (j.text || "").trim();
    const prev = $("answer").value.trim();
    $("answer").value = prev ? prev + "\n" + tx : tx;
    log("transcribed chars=" + tx.length);
    if (appConfig.transcribe_auto_submit && tx) {
      $("btnSend").click();
    }
  } catch (e) {
    staged.stop();
    log(String(e), true);
  } finally {
    transcribing = false;
    if ($("recHint")) $("recHint").textContent = "";
    $("btnSend").disabled = !lastWaitingForAnswer;
    syncVoiceChrome();
    if (statusEl && !appConfig.transcribe_auto_submit) {
      statusEl.textContent = "";
      setSubmitStatusMode(statusEl, null);
    }
  }
}

function stopBrowserTts() {
  try {
    window.speechSynthesis.cancel();
  } catch (e) {}
}

function stopAllTts() {
  stopBrowserTts();
  if (ttsAudioEl) {
    try {
      ttsAudioEl.pause();
      const u = ttsAudioEl.src;
      ttsAudioEl.removeAttribute("src");
      ttsAudioEl.load();
      if (u && u.indexOf("blob:") === 0) URL.revokeObjectURL(u);
    } catch (e) {}
    ttsAudioEl = null;
  }
}

async function speakWithKokoro(text) {
  const fd = new FormData();
  fd.append("text", text);
  fd.append("locale", currentLocale);
  const r = await fetch("/api/tts", { method: "POST", body: fd });
  if (!r.ok) {
    const t = await r.text();
    throw new Error(r.status + " " + t);
  }
  const blob = await r.blob();
  const url = URL.createObjectURL(blob);
  const audio = new Audio(url);
  ttsAudioEl = audio;
  audio.onended = function () {
    if (ttsAudioEl === audio) ttsAudioEl = null;
    URL.revokeObjectURL(url);
  };
  audio.onerror = function () {
    if (ttsAudioEl === audio) ttsAudioEl = null;
    URL.revokeObjectURL(url);
  };
  await audio.play();
}

/**
 * @param {string} text
 * @param {{ disableButton?: boolean }} opts
 */
async function speakQuestionTts(text, opts) {
  opts = opts || {};
  const disableBtn = opts.disableButton === true;
  if (appConfig.tts_enabled === false) return;
  const t = (text || "").trim();
  if (!t) return;
  stopAllTts();
  const useKokoro = (appConfig.tts_backend || "").toLowerCase() === "kokoro";
  if (useKokoro) {
    const btn = $("btnTts");
    if (disableBtn && btn) btn.disabled = true;
    try {
      await speakWithKokoro(t);
    } catch (e) {
      log(String(e), true);
      try {
        const u = new SpeechSynthesisUtterance(t);
        u.lang = currentLocale === "en" ? "en-US" : "zh-CN";
        window.speechSynthesis.speak(u);
      } catch (e2) {
        log(String(e2), true);
      }
    } finally {
      if (disableBtn && btn) btn.disabled = false;
    }
    return;
  }
  try {
    const u = new SpeechSynthesisUtterance(t);
    u.lang = currentLocale === "en" ? "en-US" : "zh-CN";
    window.speechSynthesis.speak(u);
  } catch (e) {
    log(String(e), true);
  }
}

$("btnTts").onclick = async function () {
  const qEl = $("question");
  if (!qEl || qEl.classList.contains("is-empty")) return;
  const q = qEl.textContent.trim();
  if (!q) return;
  await speakQuestionTts(q, { disableButton: true });
};

$("btnRecStart").onclick = async function () {
  if (!sessionId || !lastWaitingForAnswer || mediaRecorder) return;
  recordChunks = [];
  resetLiveTranscribeSessionState();
  try {
    recordStream = await navigator.mediaDevices.getUserMedia({ audio: true });
    recordMime = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
      ? "audio/webm;codecs=opus"
      : "audio/webm";
    mediaRecorder = new MediaRecorder(recordStream, { mimeType: recordMime });
    recordingLiveSlices = true;
    liveRecordSessionId++;
    liveAnswerBase = $("answer") ? $("answer").value : "";
    mediaRecorder.ondataavailable = function (e) {
      if (e.data && e.data.size) liveCumulativeChunks.push(e.data);
    };
    mediaRecorder.onstop = async function () {
      recordingLiveSlices = false;
      clearLiveSliceTimers();
      try {
        if (recordStream) {
          recordStream.getTracks().forEach(function (t) {
            t.stop();
          });
        }
      } catch (x) {}
      recordStream = null;
      mediaRecorder = null;
      syncVoiceChrome();
      if (
        liveCumulativeChunks.length > liveLastTranscribedChunkCount &&
        liveCumulativeChunks.length > 0
      ) {
        const n = liveCumulativeChunks.length;
        const finalBlob = new Blob(liveCumulativeChunks, { type: recordMime });
        if (finalBlob.size) {
          enqueueLiveCumulativeTranscribe(finalBlob, n, liveRecordSessionId);
        }
      }
      liveCumulativeChunks.length = 0;
      recordChunks = [];
    };
    mediaRecorder.start(250);
    scheduleLiveSliceTimers();
    if ($("recHint")) $("recHint").textContent = MESSAGES[currentLocale].recHintRecording;
    syncVoiceChrome();
  } catch (e) {
    log(MESSAGES[currentLocale].errorCantRecord + String(e), true);
    recordingLiveSlices = false;
    clearLiveSliceTimers();
    mediaRecorder = null;
    recordChunks = [];
    syncVoiceChrome();
  }
};

function stopLiveRecordingIfActive() {
  if (!mediaRecorder || mediaRecorder.state === "inactive") return;
  clearLiveSliceTimers();
  mediaRecorder.stop();
}

$("btnRecStop").onclick = function () {
  stopLiveRecordingIfActive();
};

async function loadReport() {
  if (!sessionId) return;
  const link = $("reportPageLink");
  try {
    const rep = await api("/api/sessions/" + sessionId + "/report");
    $("report").textContent = JSON.stringify(rep, null, 2);
    if (link) {
      link.href = "/static/report.html?session_id=" + encodeURIComponent(sessionId);
    }
  } catch (e) {
    $("report").textContent = String(e);
    if (link) link.href = "#";
  }
}

const btnLoadCandidates = $("btnLoadCandidates");
if (btnLoadCandidates) {
  btnLoadCandidates.onclick = async function () {
    try {
      await refreshCandidatePanel();
    } catch (e) {
      log(String(e), true);
    }
  };
}

$("btnStart").onclick = async () => {
  if (!sessionId) return;
  const m = MESSAGES[currentLocale];
  const statusEl = $("submitStatus");
  setSubmitStatusMode(statusEl, "busy");
  const staged = startStagedStatus(statusEl, [
    [0, m.statusColdStart],
    [3500, m.statusResumeStruct],
    [14000, m.statusStillProcessing],
    [28000, m.statusTakingLong],
  ]);
  $("btnStart").disabled = true;
  try {
    const data = await api("/api/sessions/" + sessionId + "/start", { method: "POST" });
    staged.stop();
    renderView(data);
    if (statusEl) {
      statusEl.textContent = m.statusReady;
      setSubmitStatusMode(statusEl, "report");
      setTimeout(function () {
        statusEl.textContent = "";
        setSubmitStatusMode(statusEl, null);
      }, 2800);
    }
    log(m.logStarted);
  } catch (e) {
    staged.stop();
    log(String(e), true);
    if (statusEl) {
      statusEl.textContent = "";
      setSubmitStatusMode(statusEl, null);
    }
  } finally {
    $("btnStart").disabled = false;
  }
};

$("btnPoll").onclick = async () => {
  if (!sessionId) return;
  try {
    const data = await api("/api/sessions/" + sessionId);
    renderView(data);
  } catch (e) {
    log(String(e), true);
  }
};

$("btnSend").onclick = async () => {
  if (!sessionId) {
    log(MESSAGES[currentLocale].errorNoSession, true);
    return;
  }
  stopLiveRecordingIfActive();
  const text = $("answer").value.trim();
  if (!text) {
    log(MESSAGES[currentLocale].errorNoAnswer, true);
    syncVoiceChrome();
    return;
  }
  const fd = new FormData();
  fd.append("text", text);
  const statusEl = $("submitStatus");
  const qText = ($("question") && $("question").textContent) || "";
  const m = MESSAGES[currentLocale];
  const lastIntro = qText.toLowerCase().includes("ideal job") || qText.includes("理想工作");

  setSubmitStatusMode(statusEl, "busy");
  const stagedSteps = lastIntro
    ? [
        [0, m.statusSubmitting],
        [450, m.statusMerging],
        [2000, m.statusGapCheck],
        [4500, m.statusPlanning],
        [12000, m.statusPlanningStill],
        [25000, m.statusPlanningLong],
      ]
    : [
        [0, m.statusSubmitting],
        [500, m.statusProcessing],
        [1800, m.statusGenerating],
        [6500, m.statusStillProcessing],
      ];
  const staged = startStagedStatus(statusEl, stagedSteps);

  $("btnSend").disabled = true;
  try {
    const data = await api("/api/sessions/" + sessionId + "/answer", { method: "POST", body: fd });
    staged.stop();
    $("answer").value = "";
    const v = renderView(data, { deferReport: true });

    if (v.done) {
      setSubmitStatusMode(statusEl, "report");
      if (statusEl) statusEl.textContent = m.statusReportBuilding;
      await loadReport();
      if (statusEl) {
        statusEl.textContent = m.statusReportReady;
        setTimeout(function () {
          statusEl.textContent = "";
          setSubmitStatusMode(statusEl, null);
        }, 5500);
      }
    } else {
      if (statusEl) {
        statusEl.textContent = m.statusUpdated;
        setSubmitStatusMode(statusEl, "report");
        setTimeout(function () {
          statusEl.textContent = "";
          setSubmitStatusMode(statusEl, null);
        }, 2200);
      }
    }
    log(m.logAnswerSent);
  } catch (e) {
    staged.stop();
    log(String(e), true);
    $("btnSend").disabled = false;
    syncVoiceChrome();
    if (statusEl) {
      statusEl.textContent = "";
      setSubmitStatusMode(statusEl, null);
    }
  }
};

async function restoreSession() {
  try {
    const id = sessionStorage.getItem(STORAGE_SESSION);
    if (!id) return;
    sessionId = id;
    $("sid").textContent = sessionId;
    $("btnStart").disabled = false;
    $("btnPoll").disabled = false;
    const data = await api("/api/sessions/" + sessionId);
    renderView(data);
    const ctx = (data && data.context) || {};
    if (ctx.candidate_id) selectedCandidateId = ctx.candidate_id;
    const m = MESSAGES[currentLocale];
    log(m.logRestored.replace("{id}", sessionId));
  } catch (e) {
    try {
      sessionStorage.removeItem(STORAGE_SESSION);
    } catch (x) {}
    sessionId = null;
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  try {
    appConfig = await api("/api/config");
  } catch (e) {
    /* offline or old server */
  }
  // Restore locale preference
  let savedLocale = null;
  try { savedLocale = sessionStorage.getItem(STORAGE_LOCALE); } catch (e) {}
  if (savedLocale && MESSAGES[savedLocale]) {
    applyI18n(savedLocale);
  } else {
    syncLocaleChrome(currentLocale);
  }
  document.querySelectorAll(".locale-opt").forEach(function (btn) {
    btn.addEventListener("click", function () {
      const loc = this.getAttribute("data-locale");
      if (loc && MESSAGES[loc]) applyI18n(loc);
    });
  });
  initResumeDropzone();
  const cList = $("candidateList");
  if (cList) {
    cList.addEventListener("click", async function (e) {
      const target = e.target;
      if (!target || !target.getAttribute) return;
      const cid = target.getAttribute("data-cid");
      if (!cid) return;
      selectedCandidateId = cid;
      try {
        await refreshCandidatePanel();
      } catch (err) {
        log(String(err), true);
      }
    });
  }
  syncVoiceChrome();
  await restoreSession();
});
