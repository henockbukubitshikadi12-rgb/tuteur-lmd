import json
import os
import re
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib import error, request

import fitz
from flask import Flask, jsonify, request
from flask_cors import CORS

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("TUTEUR_LMD_DATA_DIR", str(BASE_DIR / "data")))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = Path(os.getenv("TUTEUR_LMD_DB", str(DATA_DIR / "tuteur_lmd.db")))

LLM_API_URL = os.getenv("LLM_API_URL", "https://api.openai.com/v1/chat/completions")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "gpt-4o-mini")

app = Flask(__name__)
CORS(app)

INDEX_HTML = """<!DOCTYPE html>
<html lang="fr">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Tuteur LMD — Discipline & Révision Math-Info henock bukubi</title>
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css" crossorigin="anonymous" />
  <script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js" crossorigin="anonymous"></script>
  <script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/contrib/auto-render.min.js" crossorigin="anonymous"></script>
  <style>
    :root {
      --bg: #0f172a;
      --panel: #1e293b;
      --panel-alt: #162032;
      --text: #f8fafc;
      --muted: #94a3b8;
      --accent: #38bdf8;
      --accent-strong: #0284c7;
      --danger: #ef4444;
      --border: #334155;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }
    .topbar {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      padding: 14px 20px;
      background: var(--panel);
      border-bottom: 1px solid var(--border);
    }
    .brand h1 { margin: 0; font-size: 1.25rem; }
    .subtitle { color: var(--muted); font-size: 0.85rem; }
    .discipline-bar { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
    .stat-pill {
      background: var(--panel-alt);
      border: 1px solid var(--border);
      padding: 6px 10px;
      border-radius: 8px;
      font-size: 0.85rem;
    }
    .timer-box {
      background: #082f49;
      border: 1px solid var(--accent);
      color: #e0f2fe;
      font-weight: 700;
      font-variant-numeric: tabular-nums;
      padding: 6px 12px;
      border-radius: 8px;
    }
    .layout {
      display: grid;
      grid-template-columns: 340px 1fr;
      gap: 18px;
      padding: 18px 20px;
      max-width: 1380px;
      margin: 0 auto;
    }
    @media (max-width: 900px) { .layout { grid-template-columns: 1fr; } }
    .sidebar, .workspace { display: flex; flex-direction: column; gap: 18px; }
    .card {
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 16px;
    }
    .card h2 { margin: 0 0 12px; font-size: 1.05rem; }
    .section-header {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      margin-bottom: 12px;
    }
    .section-header h2 { margin: 0; }
    .field-group { display: flex; flex-direction: column; gap: 6px; margin-bottom: 12px; }
    label { font-size: 0.85rem; color: var(--muted); }
    input, select, textarea {
      width: 100%;
      background: var(--panel-alt);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 9px 10px;
      font-family: inherit;
      font-size: 0.92rem;
    }
    .btn {
      border: none;
      border-radius: 8px;
      padding: 9px 14px;
      font-weight: 600;
      cursor: pointer;
      font-size: 0.9rem;
    }
    .btn:disabled { opacity: 0.45; cursor: not-allowed; }
    .btn-primary { background: var(--accent-strong); color: #ffffff; }
    .btn-primary:hover:not(:disabled) { background: var(--accent); color: #082f49; }
    .btn-secondary { background: var(--panel-alt); color: var(--text); border: 1px solid var(--border); }
    .btn-danger { background: var(--danger); color: #ffffff; }
    .full-width { width: 100%; }
    .inline-actions, .role-tabs, .duration-group, .catchup-row {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
    }
    .role-btn, .dur-btn {
      background: var(--panel-alt);
      color: var(--muted);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 6px 10px;
      cursor: pointer;
      font-size: 0.85rem;
    }
    .role-btn.active, .dur-btn.active {
      background: var(--accent-strong);
      color: #ffffff;
      border-color: var(--accent);
    }
    .meta-box, .math-output, .quiz-box, .result-box {
      background: var(--panel-alt);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 12px;
      margin-top: 10px;
      font-size: 0.92rem;
      white-space: pre-wrap;
    }
    .status-text { margin: 8px 0 0; font-size: 0.84rem; color: var(--muted); }
    .question-card {
      border-bottom: 1px solid var(--border);
      padding-bottom: 12px;
      margin-bottom: 12px;
    }
    .question-card:last-child { border-bottom: none; margin-bottom: 0; }
    .option-label {
      display: flex;
      align-items: center;
      gap: 8px;
      margin-top: 6px;
      cursor: pointer;
      color: var(--text);
    }
    .option-label input[type="radio"] { width: auto; }
    .modal-backdrop {
      position: fixed;
      inset: 0;
      background: rgba(2, 6, 23, 0.84);
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 16px;
      z-index: 999;
    }
    .modal-backdrop.hidden { display: none; }
    .modal-card {
      width: 100%;
      max-width: 440px;
      background: var(--panel);
      border: 2px solid var(--accent);
      border-radius: 14px;
      padding: 20px;
      box-shadow: 0 20px 50px rgba(0, 0, 0, 0.6);
    }
    .modal-badge {
      display: inline-block;
      font-size: 0.75rem;
      font-weight: 700;
      letter-spacing: 0.06em;
      background: #082f49;
      color: var(--accent);
      padding: 4px 8px;
      border-radius: 6px;
      margin-bottom: 8px;
    }
    .modal-card h3 { margin: 0 0 8px; }
    .catchup-row { margin: 14px 0; }
    .modal-footer { margin-top: 10px; }
  </style>
</head>
<body>
  <header class="topbar">
    <div class="brand">
      <h1>Tuteur LMD</h1>
      <span class="subtitle">Discipline & Révision Math-Info</span>
    </div>
    <div class="discipline-bar">
      <div class="stat-pill"><span>Urgence max :</span> <strong id="topUrgency">0.0</strong></div>
      <div class="stat-pill"><span>Reports :</span> <strong id="totalPostpones">0</strong></div>
      <div class="stat-pill"><span>Abandons :</span> <strong id="totalAbandons">0</strong></div>
      <div class="timer-box" id="sessionTimerDisplay">15:00</div>
    </div>
  </header>

  <main class="layout">
    <aside class="sidebar">
      <section class="card">
        <h2>Cours & Priorités</h2>
        <div class="field-group">
          <label for="courseSelect">Cours actif</label>
          <select id="courseSelect"></select>
        </div>
        <div id="courseMeta" class="meta-box">Chargement des cours...</div>
        <button id="refreshPlanBtn" class="btn btn-secondary full-width" type="button">Actualiser le plan</button>
      </section>

      <section class="card">
        <h2>Importer un syllabus (PDF / Texte)</h2>
        <form id="uploadForm">
          <div class="field-group">
            <label for="courseNameInput">Intitulé du cours</label>
            <input id="courseNameInput" type="text" placeholder="Ex. : Algèbre Linéaire L2" />
          </div>
          <div class="field-group">
            <label for="syllabusFileInput">Fichier PDF</label>
            <input id="syllabusFileInput" type="file" accept="application/pdf" />
          </div>
          <div class="field-group">
            <label for="syllabusTextInput">Ou extrait / notes</label>
            <textarea id="syllabusTextInput" rows="3" placeholder="Colle un chapitre ou sujet d'examen..."></textarea>
          </div>
          <button class="btn btn-primary full-width" type="submit">Ingérer dans la base</button>
        </form>
        <p id="uploadStatus" class="status-text"></p>
      </section>

      <section class="card">
        <h2>Alarme & Discipline</h2>
        <div class="field-group">
          <label for="alarmTimeInput">Heure programmée</label>
          <input id="alarmTimeInput" type="time" value="21:30" />
        </div>
        <div class="inline-actions">
          <button id="setAlarmBtn" class="btn btn-primary" type="button">Activer</button>
          <button id="testAlarmBtn" class="btn btn-secondary" type="button">Tester l'alerte</button>
        </div>
        <p id="alarmStatus" class="status-text">Aucune alarme active.</p>
      </section>
    </aside>

    <section class="workspace">
      <section class="card">
        <div class="section-header">
          <h2>Multi-Assistant IA</h2>
          <div class="role-tabs" id="roleTabs">
            <button class="role-btn active" data-role="explication" type="button">Explication</button>
            <button class="role-btn" data-role="socratique" type="button">Socratique</button>
            <button class="role-btn" data-role="examens" type="button">Examens & TD</button>
            <button class="role-btn" data-role="correcteur" type="button">Correcteur</button>
          </div>
        </div>
        <form id="askForm">
          <div class="field-group">
            <label for="questionInput">Question ou démonstration</label>
            <textarea id="questionInput" rows="3" placeholder="Ex. : Montre que $\det(AB) = \det(A)\det(B)$"></textarea>
          </div>
          <button class="btn btn-primary" type="submit">Envoyer à l'assistant</button>
        </form>
        <div id="assistantOutput" class="math-output">Les formules LaTeX s'afficheront ici.</div>
      </section>

      <section class="card">
        <div class="section-header">
          <h2>Session Quiz Chronométrée</h2>
          <div class="duration-group" id="durationGroup">
            <button class="dur-btn" data-minutes="10" type="button">10 min</button>
            <button class="dur-btn active" data-minutes="15" type="button">15 min</button>
            <button class="dur-btn" data-minutes="25" type="button">25 min</button>
          </div>
        </div>
        <div class="inline-actions">
          <select id="difficultySelect">
            <option value="easy">Niveau : Fondamentaux</option>
            <option value="medium" selected>Niveau : TD / Interrogation</option>
            <option value="hard">Niveau : Examen exigeant</option>
          </select>
          <button id="startQuizBtn" class="btn btn-primary" type="button">Démarrer la session</button>
          <button id="abortSessionBtn" class="btn btn-danger" type="button" disabled>Quitter / Abandonner</button>
        </div>
        <div id="quizContainer" class="quiz-box">Choisis un cours et une durée, puis démarre la session.</div>
        <div id="quizResult" class="result-box"></div>
      </section>
    </section>
  </main>

  <div id="alarmModal" class="modal-backdrop hidden" role="dialog" aria-modal="true">
    <div class="modal-card">
      <div class="modal-badge">ALERTE DISCIPLINE</div>
      <h3>Session de révision programmée</h3>
      <p id="alarmModalMessage">C'est l'heure de travailler. Choisis un rattrapage différé ou lance la session.</p>
      <div class="catchup-row">
        <button id="catchup30mBtn" class="btn btn-secondary" type="button">+30 min</button>
        <button id="catchup2hBtn" class="btn btn-secondary" type="button">+2 h</button>
        <button id="catchupTonightBtn" class="btn btn-secondary" type="button">Ce soir</button>
      </div>
      <div class="modal-footer">
        <button id="launchFromAlarmBtn" class="btn btn-primary full-width" type="button">
          Lancer la session maintenant
        </button>
      </div>
    </div>
  </div>

  <script>
    const API_BASE = "";
    const state = {
      courses: [],
      selectedCourseId: null,
      role: "explication",
      sessionMinutes: 15,
      remainingSeconds: 15 * 60,
      sessionActive: false,
      sessionTimerId: null,
      alarmTargetTime: null,
      alarmTriggeredForMinute: null,
      questions: [],
    };

    const els = {
      courseSelect: document.getElementById("courseSelect"),
      courseMeta: document.getElementById("courseMeta"),
      refreshPlanBtn: document.getElementById("refreshPlanBtn"),
      uploadForm: document.getElementById("uploadForm"),
      courseNameInput: document.getElementById("courseNameInput"),
      syllabusFileInput: document.getElementById("syllabusFileInput"),
      syllabusTextInput: document.getElementById("syllabusTextInput"),
      uploadStatus: document.getElementById("uploadStatus"),
      alarmTimeInput: document.getElementById("alarmTimeInput"),
      setAlarmBtn: document.getElementById("setAlarmBtn"),
      testAlarmBtn: document.getElementById("testAlarmBtn"),
      alarmStatus: document.getElementById("alarmStatus"),
      roleTabs: document.getElementById("roleTabs"),
      askForm: document.getElementById("askForm"),
      questionInput: document.getElementById("questionInput"),
      assistantOutput: document.getElementById("assistantOutput"),
      durationGroup: document.getElementById("durationGroup"),
      difficultySelect: document.getElementById("difficultySelect"),
      startQuizBtn: document.getElementById("startQuizBtn"),
      abortSessionBtn: document.getElementById("abortSessionBtn"),
      quizContainer: document.getElementById("quizContainer"),
      quizResult: document.getElementById("quizResult"),
      sessionTimerDisplay: document.getElementById("sessionTimerDisplay"),
      topUrgency: document.getElementById("topUrgency"),
      totalPostpones: document.getElementById("totalPostpones"),
      totalAbandons: document.getElementById("totalAbandons"),
      alarmModal: document.getElementById("alarmModal"),
      alarmModalMessage: document.getElementById("alarmModalMessage"),
      catchup30mBtn: document.getElementById("catchup30mBtn"),
      catchup2hBtn: document.getElementById("catchup2hBtn"),
      catchupTonightBtn: document.getElementById("catchupTonightBtn"),
      launchFromAlarmBtn: document.getElementById("launchFromAlarmBtn"),
    };

    function renderMathIn(element) {
      if (typeof window.renderMathInElement === "function") {
        window.renderMathInElement(element, {
          delimiters: [
            { left: "$$", right: "$$", display: true },
            { left: "$", right: "$", display: false },
          ],
          throwOnError: false,
        });
      }
    }

    function formatSeconds(sec) {
      const safe = Math.max(0, sec);
      const mm = String(Math.floor(safe / 60)).padStart(2, "0");
      const ss = String(safe % 60).padStart(2, "0");
      return `${mm}:${ss}`;
    }

    function getCurrentCourse() {
      return state.courses.find((c) => c.id === state.selectedCourseId) || null;
    }

    function playBeep() {
      try {
        const AudioCtx = window.AudioContext || window.webkitAudioContext;
        if (!AudioCtx) return;
        const ctx = new AudioCtx();
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = "sine";
        osc.frequency.value = 660;
        gain.gain.value = 0.08;
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start();
        setTimeout(() => { osc.stop(); ctx.close(); }, 550);
      } catch (_) {}
    }

    function openPersistentAlarmModal(customMessage) {
      const course = getCurrentCourse();
      els.alarmModalMessage.textContent =
        customMessage ||
        `Session programmée${course ? ` (${course.name})` : ""}. Choisis un rattrapage différé ou lance la session maintenant.`;
      els.alarmModal.classList.remove("hidden");
      playBeep();
      if ("Notification" in window && Notification.permission === "granted") {
        const n = new Notification("Alarme Tuteur LMD", {
          body: els.alarmModalMessage.textContent,
          requireInteraction: true,
        });
        n.onclick = () => {
          window.focus();
          els.alarmModal.classList.remove("hidden");
          n.close();
        };
      }
    }

    function closePersistentAlarmModal() {
      els.alarmModal.classList.add("hidden");
    }

    els.alarmModal.addEventListener("click", (e) => {
      if (e.target === els.alarmModal) {}
    });

    async function loadRevisionPlan() {
      try {
        const res = await fetch(`${API_BASE}/api/revision-plan`);
        if (!res.ok) throw new Error("Erreur");
        const data = await res.json();
        state.courses = data.plan || [];
        if (!state.selectedCourseId && state.courses.length > 0) {
          state.selectedCourseId = state.courses[0].id;
        } else if (state.selectedCourseId && !state.courses.some((c) => c.id === state.selectedCourseId)) {
          state.selectedCourseId = state.courses[0]?.id || null;
        }
        const topCourse = state.courses[0];
        els.topUrgency.textContent = topCourse ? Number(topCourse.urgency_score).toFixed(1) : "0.0";
        els.totalPostpones.textContent = String(data.total_postpones ?? 0);
        els.totalAbandons.textContent = String(data.total_abandons ?? 0);
        renderCourseSelect();
        renderCourseMeta();
      } catch (_) {
        els.courseMeta.textContent = "Backend inaccessible.";
      }
    }

    function renderCourseSelect() {
      els.courseSelect.innerHTML = "";
      if (state.courses.length === 0) {
        const opt = document.createElement("option");
        opt.value = "";
        opt.textContent = "Aucun cours importé";
        els.courseSelect.appendChild(opt);
        return;
      }
      for (const c of state.courses) {
        const opt = document.createElement("option");
        opt.value = c.id;
        opt.textContent = `${c.name} (urgence ${c.urgency_score})`;
        if (c.id === state.selectedCourseId) opt.selected = true;
        els.courseSelect.appendChild(opt);
      }
    }

    function renderCourseMeta() {
      const c = getCurrentCourse();
      if (!c) {
        els.courseMeta.textContent = "Importe un syllabus PDF ou un texte pour commencer.";
        return;
      }
      els.courseMeta.textContent =
        `Maîtrise : ${c.mastery_score}% • Intervalle : ${c.review_interval_days} j\\n` +
        `Urgence : ${c.urgency_score} • Reports : ${c.postpone_count} • Abandons : ${c.abandoned_sessions}\\n` +
        `État : ${c.last_session_status}`;
    }

    els.courseSelect.addEventListener("change", () => {
      state.selectedCourseId = els.courseSelect.value || null;
      renderCourseMeta();
    });

    els.refreshPlanBtn.addEventListener("click", loadRevisionPlan);

    els.uploadForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const formData = new FormData();
      if (els.courseNameInput.value.trim()) formData.append("name", els.courseNameInput.value.trim());
      if (els.syllabusTextInput.value.trim()) formData.append("text", els.syllabusTextInput.value.trim());
      if (els.syllabusFileInput.files[0]) formData.append("file", els.syllabusFileInput.files[0]);

      els.uploadStatus.textContent = "Import en cours...";
      try {
        const res = await fetch(`${API_BASE}/api/upload`, { method: "POST", body: formData });
        const data = await res.json();
        if (!res.ok) {
          els.uploadStatus.textContent = data.error || "Erreur d'import.";
          return;
        }
        state.selectedCourseId = data.course.id;
        els.uploadStatus.textContent = `Cours ajouté : ${data.course.name}`;
        els.syllabusTextInput.value = "";
        els.syllabusFileInput.value = "";
        await loadRevisionPlan();
      } catch (_) {
        els.uploadStatus.textContent = "Impossible de joindre le serveur.";
      }
    });

    els.setAlarmBtn.addEventListener("click", async () => {
      if ("Notification" in window && Notification.permission === "default") {
        await Notification.requestPermission();
      }
      const val = els.alarmTimeInput.value;
      if (!val) return;
      state.alarmTargetTime = val;
      state.alarmTriggeredForMinute = null;
      els.alarmStatus.textContent = `Alarme programmée à ${val}.`;
    });

    els.testAlarmBtn.addEventListener("click", () => {
      openPersistentAlarmModal("Test d'alerte persistante : clique sur un bouton pour agir.");
    });

    async function applyCatchUp(delayMinutes, label) {
      const course = getCurrentCourse();
      const target = new Date(Date.now() + delayMinutes * 60000);
      const hh = String(target.getHours()).padStart(2, "0");
      const mm = String(target.getMinutes()).padStart(2, "0");
      const hhmm = `${hh}:${mm}`;
      state.alarmTargetTime = hhmm;
      state.alarmTriggeredForMinute = null;
      els.alarmTimeInput.value = hhmm;
      els.alarmStatus.textContent = `Rattrapage (${label}) fixé à ${hhmm}.`;
      closePersistentAlarmModal();
      if (course) {
        try {
          await fetch(`${API_BASE}/api/reschedule-revision`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ course_id: course.id, delay_minutes: delayMinutes }),
          });
          await loadRevisionPlan();
        } catch (_) {}
      }
    }

    els.catchup30mBtn.addEventListener("click", () => applyCatchUp(30, "+30 min"));
    els.catchup2hBtn.addEventListener("click", () => applyCatchUp(120, "+2 h"));
    els.catchupTonightBtn.addEventListener("click", () => {
      const now = new Date();
      const tonight = new Date(now.getFullYear(), now.getMonth(), now.getDate(), 21, 0);
      const diffMin = Math.max(30, Math.round((tonight.getTime() - now.getTime()) / 60000));
      applyCatchUp(diffMin, "Ce soir");
    });

    els.launchFromAlarmBtn.addEventListener("click", () => {
      closePersistentAlarmModal();
      startTimedSession();
    });

    setInterval(() => {
      if (!state.alarmTargetTime) return;
      const now = new Date();
      const hh = String(now.getHours()).padStart(2, "0");
      const mm = String(now.getMinutes()).padStart(2, "0");
      const currentHHMM = `${hh}:${mm}`;
      if (currentHHMM === state.alarmTargetTime && state.alarmTriggeredForMinute !== currentHHMM) {
        state.alarmTriggeredForMinute = currentHHMM;
        openPersistentAlarmModal(`Créneau atteint (${currentHHMM}) : démarre ta session ou planifie un rattrapage.`);
      }
    }, 15000);

    els.roleTabs.addEventListener("click", (e) => {
      const btn = e.target.closest(".role-btn");
      if (!btn) return;
      state.role = btn.dataset.role;
      els.roleTabs.querySelectorAll(".role-btn").forEach((b) => b.classList.toggle("active", b === btn));
    });

    els.askForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const question = els.questionInput.value.trim();
      if (!question) return;
      els.assistantOutput.textContent = "Réflexion en cours...";
      try {
        const res = await fetch(`${API_BASE}/api/ask`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ course_id: state.selectedCourseId, role: state.role, question }),
        });
        const data = await res.json();
        els.assistantOutput.textContent = data.answer || data.error || "Aucune réponse.";
        renderMathIn(els.assistantOutput);
      } catch (_) {
        els.assistantOutput.textContent = "Erreur lors de l'appel à /api/ask.";
      }
    });

    els.durationGroup.addEventListener("click", (e) => {
      const btn = e.target.closest(".dur-btn");
      if (!btn || state.sessionActive) return;
      state.sessionMinutes = Number(btn.dataset.minutes);
      state.remainingSeconds = state.sessionMinutes * 60;
      els.sessionTimerDisplay.textContent = formatSeconds(state.remainingSeconds);
      els.durationGroup.querySelectorAll(".dur-btn").forEach((b) => b.classList.toggle("active", b === btn));
    });

    async function submitQuizScore(scorePercent) {
      const course = getCurrentCourse();
      if (!course) return;
      try {
        await fetch(`${API_BASE}/api/record-score`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ course_id: course.id, score: scorePercent }),
        });
        await loadRevisionPlan();
      } catch (_) {}
    }

    function finishSession(completedByTimer) {
      clearInterval(state.sessionTimerId);
      state.sessionTimerId = null;
      state.sessionActive = false;
      els.abortSessionBtn.disabled = true;
      els.startQuizBtn.disabled = false;
      if (completedByTimer) {
        els.quizResult.textContent = "Temps écoulé : session validée.";
        submitQuizScore(75);
      }
    }

    async function startTimedSession() {
      const course = getCurrentCourse();
      if (!course) {
        els.quizContainer.textContent = "Sélectionne d'abord un cours.";
        return;
      }
      state.sessionActive = true;
      state.remainingSeconds = state.sessionMinutes * 60;
      els.sessionTimerDisplay.textContent = formatSeconds(state.remainingSeconds);
      els.startQuizBtn.disabled = true;
      els.abortSessionBtn.disabled = false;
      els.quizResult.textContent = "";
      els.quizContainer.textContent = "Génération des questions...";

      clearInterval(state.sessionTimerId);
      state.sessionTimerId = setInterval(() => {
        state.remainingSeconds -= 1;
        els.sessionTimerDisplay.textContent = formatSeconds(state.remainingSeconds);
        if (state.remainingSeconds <= 0) finishSession(true);
      }, 1000);

      try {
        const res = await fetch(`${API_BASE}/api/generate-quiz`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            course_id: course.id,
            question_count: 4,
            difficulty: els.difficultySelect.value,
          }),
        });
        const data = await res.json();
        state.questions = data.questions || [];
        renderQuestions();
      } catch (_) {
        els.quizContainer.textContent = "Erreur de génération du quiz.";
      }
    }

    function renderQuestions() {
      if (!state.questions.length) {
        els.quizContainer.textContent = "Aucune question générée.";
        return;
      }
      els.quizContainer.innerHTML = "";
      state.questions.forEach((q, idx) => {
        const card = document.createElement("div");
        card.className = "question-card";
        const promptEl = document.createElement("div");
        promptEl.innerHTML = `<strong>Q${idx + 1}.</strong> ${q.prompt}`;
        card.appendChild(promptEl);

        q.options.forEach((optText, optIdx) => {
          const label = document.createElement("label");
          label.className = "option-label";
          const radio = document.createElement("input");
          radio.type = "radio";
          radio.name = `q_${idx}`;
          radio.value = String(optIdx);
          label.appendChild(radio);
          label.appendChild(document.createTextNode(optText));
          card.appendChild(label);
        });
        els.quizContainer.appendChild(card);
      });

      const validateBtn = document.createElement("button");
      validateBtn.type = "button";
      validateBtn.className = "btn btn-primary";
      validateBtn.textContent = "Valider les réponses";
      validateBtn.addEventListener("click", async () => {
        let correct = 0;
        state.questions.forEach((q, idx) => {
          const checked = els.quizContainer.querySelector(`input[name="q_${idx}"]:checked`);
          if (checked && Number(checked.value) === q.correct_index) correct += 1;
        });
        const pct = Math.round((correct / state.questions.length) * 100);
        els.quizResult.textContent = `Score obtenu : ${pct}% (${correct}/${state.questions.length}).`;
        finishSession(false);
        await submitQuizScore(pct);
      });

      els.quizContainer.appendChild(validateBtn);
      renderMathIn(els.quizContainer);
    }

    els.abortSessionBtn.addEventListener("click", async () => {
      if (!state.sessionActive) return;
      const ok = window.confirm(
        `Il reste ${formatSeconds(state.remainingSeconds)}. Confirmer l'abandon de cette session ?`
      );
      if (!ok) return;
      const remainingAtAbort = state.remainingSeconds;
      const course = getCurrentCourse();
      finishSession(false);
      els.quizResult.textContent = "Session interrompue : l'abandon est enregistré dans la priorité de révision.";
      if (course) {
        try {
          await fetch(`${API_BASE}/api/record-abandon`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ course_id: course.id, remaining_seconds: remainingAtAbort }),
          });
          await loadRevisionPlan();
        } catch (_) {}
      }
    });

    window.addEventListener("beforeunload", (e) => {
      if (state.sessionActive) {
        e.preventDefault();
        e.returnValue = "";
      }
    });

    els.sessionTimerDisplay.textContent = formatSeconds(state.remainingSeconds);
    loadRevisionPlan();
  </script>
</body>
</html>
"""


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso_now() -> str:
    return utc_now().isoformat()


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def get_db_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    return {row["name"] for row in rows}


def init_db() -> None:
    conn = get_db_connection()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS courses (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                syllabus_text TEXT NOT NULL DEFAULT '',
                mastery_score REAL NOT NULL DEFAULT 0.0,
                review_interval_days INTEGER NOT NULL DEFAULT 1,
                next_review_at TEXT,
                postpone_count INTEGER NOT NULL DEFAULT 0,
                abandoned_sessions INTEGER NOT NULL DEFAULT 0,
                last_session_status TEXT NOT NULL DEFAULT 'none',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS revision_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                course_id TEXT NOT NULL,
                action TEXT NOT NULL,
                score REAL,
                remaining_seconds INTEGER NOT NULL DEFAULT 0,
                scheduled_for TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE
            );
            """
        )
        course_cols = _table_columns(conn, "courses")
        migrations = {
            "mastery_score": "ALTER TABLE courses ADD COLUMN mastery_score REAL NOT NULL DEFAULT 0.0",
            "review_interval_days": "ALTER TABLE courses ADD COLUMN review_interval_days INTEGER NOT NULL DEFAULT 1",
            "next_review_at": "ALTER TABLE courses ADD COLUMN next_review_at TEXT",
            "postpone_count": "ALTER TABLE courses ADD COLUMN postpone_count INTEGER NOT NULL DEFAULT 0",
            "abandoned_sessions": "ALTER TABLE courses ADD COLUMN abandoned_sessions INTEGER NOT NULL DEFAULT 0",
            "last_session_status": "ALTER TABLE courses ADD COLUMN last_session_status TEXT NOT NULL DEFAULT 'none'",
            "updated_at": "ALTER TABLE courses ADD COLUMN updated_at TEXT",
        }
        for col, sql in migrations.items():
            if col not in course_cols:
                conn.execute(sql)

        now_str = iso_now()
        conn.execute(
            """
            UPDATE courses
            SET next_review_at = COALESCE(next_review_at, ?),
                updated_at = COALESCE(updated_at, ?)
            """,
            (now_str, now_str),
        )
        conn.commit()
    finally:
        conn.close()


def extract_text_from_pdf_bytes(pdf_bytes: bytes) -> str:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        parts: list[str] = []
        for idx, page in enumerate(doc, start=1):
            text = page.get_text("text").strip()
            if text:
                parts.append(f"--- Page {idx} ---\n{text}")
        return "\n\n".join(parts)
    finally:
        doc.close()


def call_llm(system_prompt: str, user_prompt: str, fallback_text: str) -> str:
    if not LLM_API_KEY:
        return fallback_text

    payload = {
        "model": LLM_MODEL,
        "temperature": 0.3,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    req = request.Request(
        LLM_API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {LLM_API_KEY}",
        },
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=30) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            choices = body.get("choices") or []
            if choices:
                content = (choices[0].get("message") or {}).get("content")
                if content:
                    return content.strip()
    except (error.URLError, error.HTTPError, TimeoutError, json.JSONDecodeError):
        pass
    return fallback_text


def compute_urgency(row: sqlite3.Row, now: datetime) -> tuple[float, bool]:
    mastery = float(row["mastery_score"] or 0.0)
    postpones = int(row["postpone_count"] or 0)
    abandons = int(row["abandoned_sessions"] or 0)
    last_status = row["last_session_status"] or "none"
    next_dt = parse_iso(row["next_review_at"])

    is_due = next_dt is None or next_dt <= now
    overdue_days = 0.0
    if next_dt is not None and next_dt < now:
        overdue_days = (now - next_dt).total_seconds() / 86400.0

    deficit_score = (100.0 - max(0.0, min(100.0, mastery))) * 0.6
    due_bonus = 35.0 if is_due else 0.0
    overdue_bonus = min(40.0, overdue_days * 12.0)
    postpone_penalty = min(30.0, postpones * 7.5)
    abandon_penalty = min(45.0, abandons * 12.0)
    status_bonus = 15.0 if last_status in {"missed", "rescheduled", "abandoned"} else 0.0

    urgency = round(
        deficit_score + due_bonus + overdue_bonus + postpone_penalty + abandon_penalty + status_bonus,
        2,
    )
    return urgency, is_due


def serialize_course(row: sqlite3.Row, now: datetime | None = None) -> dict:
    current_now = now or utc_now()
    urgency, is_due = compute_urgency(row, current_now)
    return {
        "id": row["id"],
        "name": row["name"],
        "syllabus_length": len(row["syllabus_text"] or ""),
        "mastery_score": round(float(row["mastery_score"] or 0.0), 1),
        "review_interval_days": int(row["review_interval_days"] or 1),
        "next_review_at": row["next_review_at"],
        "postpone_count": int(row["postpone_count"] or 0),
        "abandoned_sessions": int(row["abandoned_sessions"] or 0),
        "last_session_status": row["last_session_status"] or "none",
        "is_due": is_due,
        "urgency_score": urgency,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _fallback_quiz(course_name: str, difficulty: str, question_count: int) -> list[dict]:
    return [
        {
            "id": f"q_{i}",
            "prompt": f"[{course_name} — {difficulty}] Question {i} : quelle propriété s'applique avec $\\sum_{{k=1}}^n k = \\frac{{n(n+1)}}{{2}}$ ?",
            "options": [
                "Condition vérifiée par récurrence sur $n \\ge 1$",
                "Propriété limitée aux suites constantes",
                "Équivalence sans vérification des cas limites",
                "Aucune de ces propositions",
            ],
            "correct_index": 0,
            "explanation": "Vérifie l'initialisation puis l'hérédité.",
        }
        for i in range(1, question_count + 1)
    ]


@app.get("/")
def index():
    return INDEX_HTML, 200, {"Content-Type": "text/html; charset=utf-8"}


@app.get("/api/health")
def health():
    return jsonify({"status": "ok", "timestamp": iso_now()})


@app.get("/api/courses")
def list_courses():
    now = utc_now()
    conn = get_db_connection()
    try:
        rows = conn.execute("SELECT * FROM courses").fetchall()
        items = [serialize_course(r, now) for r in rows]
        items.sort(key=lambda item: item["urgency_score"], reverse=True)
        return jsonify({"courses": items})
    finally:
        conn.close()


@app.post("/api/upload")
def upload_syllabus():
    name = (request.form.get("name") or "").strip()
    raw_text = (request.form.get("text") or "").strip()
    pdf_file = request.files.get("file")

    extracted = ""
    if pdf_file and pdf_file.filename:
        extracted = extract_text_from_pdf_bytes(pdf_file.read())

    syllabus_text = "\n\n".join(part for part in [extracted, raw_text] if part).strip()
    if not name:
        name = (
            Path(pdf_file.filename).stem
            if pdf_file and pdf_file.filename
            else f"Cours_{uuid.uuid4().hex[:6]}"
        )
    if not syllabus_text:
        return jsonify({"error": "Aucun contenu PDF ou texte fourni"}), 400

    course_id = f"course_{uuid.uuid4().hex[:10]}"
    now_str = iso_now()

    conn = get_db_connection()
    try:
        conn.execute(
            """
            INSERT INTO courses (
                id, name, syllabus_text, mastery_score, review_interval_days,
                next_review_at, postpone_count, abandoned_sessions,
                last_session_status, created_at, updated_at
            )
            VALUES (?, ?, ?, 0.0, 1, ?, 0, 0, 'scheduled', ?, ?)
            """,
            (course_id, name, syllabus_text, now_str, now_str, now_str),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM courses WHERE id = ?", (course_id,)).fetchone()
        return jsonify({"course": serialize_course(row)}), 201
    finally:
        conn.close()


@app.post("/api/ask")
def ask_assistant():
    data = request.get_json(silent=True) or {}
    course_id = data.get("course_id")
    role = (data.get("role") or "explication").strip().lower()
    question = (data.get("question") or "").strip()

    if not question:
        return jsonify({"error": "La question est requise"}), 400

    syllabus_excerpt = ""
    course_name = "Cours LMD"
    if course_id:
        conn = get_db_connection()
        try:
            row = conn.execute("SELECT name, syllabus_text FROM courses WHERE id = ?", (course_id,)).fetchone()
            if row:
                course_name = row["name"]
                syllabus_excerpt = (row["syllabus_text"] or "")[:3000]
        finally:
            conn.close()

    role_prompts = {
        "explication": "Explique rigoureusement avec des étapes claires, définitions formelles et exemples en LaTeX ($...$ / $$...$$).",
        "socratique": "Ne donne jamais la réponse directe. Pose des questions guidées et donne un indice progressif pour amener l'étudiant à démontrer ou résoudre lui-même.",
        "examens": "Adopte le point de vue d'un chargé de TD/examen LMD : pièges classiques, critères de notation et attendus de démonstration.",
        "correcteur": "Évalue la démarche, repère les erreurs logiques ou de calcul, et indique comment corriger proprement.",
    }
    system_prompt = (
        f"Tu es un assistant pédagogique pour un étudiant en Math-Info (LMD) sur le cours '{course_name}'. "
        f"{role_prompts.get(role, role_prompts['explication'])}"
    )
    user_prompt = f"Extrait du cours :\n{syllabus_excerpt}\n\nDemande :\n{question}"
    fallback = (
        f"[{role.upper()} — {course_name}] Question reçue : {question}. "
        "Définis LLM_API_KEY pour activer la génération complète sur ton syllabus."
    )

    answer = call_llm(system_prompt, user_prompt, fallback)
    return jsonify({"role": role, "course_name": course_name, "answer": answer})


@app.post("/api/generate-quiz")
def generate_quiz():
    data = request.get_json(silent=True) or {}
    course_id = data.get("course_id")
    question_count = max(1, min(15, int(data.get("question_count", 4))))
    difficulty = (data.get("difficulty") or "medium").strip().lower()

    course_name = "Cours LMD"
    syllabus_excerpt = ""
    if course_id:
        conn = get_db_connection()
        try:
            row = conn.execute("SELECT name, syllabus_text FROM courses WHERE id = ?", (course_id,)).fetchone()
            if row:
                course_name = row["name"]
                syllabus_excerpt = (row["syllabus_text"] or "")[:3000]
        finally:
            conn.close()

    fallback_questions = _fallback_quiz(course_name, difficulty, question_count)
    if LLM_API_KEY and syllabus_excerpt:
        raw = call_llm(
            "Génère uniquement un objet JSON valide sans markdown : "
            '{"questions":[{"id":"q_1","prompt":"...","options":["...","...","...","..."],"correct_index":0,"explanation":"..."}]}',
            f"Cours: {course_name}, difficulté: {difficulty}, nombre: {question_count}.\nExtrait:\n{syllabus_excerpt}",
            "",
        )
        match = re.search(r"\{[\s\S]*\}", raw)
        if match:
            try:
                parsed = json.loads(match.group(0))
                qs = parsed.get("questions")
                if isinstance(qs, list) and qs:
                    return jsonify({"course_id": course_id, "difficulty": difficulty, "questions": qs[:question_count]})
            except json.JSONDecodeError:
                pass

    return jsonify({"course_id": course_id, "difficulty": difficulty, "questions": fallback_questions})


@app.post("/api/record-score")
def record_score():
    data = request.get_json(silent=True) or {}
    course_id = data.get("course_id")
    score = data.get("score")

    if not course_id or score is None:
        return jsonify({"error": "course_id et score sont requis"}), 400

    score_val = max(0.0, min(100.0, float(score)))
    now = utc_now()
    now_str = now.isoformat()

    conn = get_db_connection()
    try:
        row = conn.execute("SELECT * FROM courses WHERE id = ?", (course_id,)).fetchone()
        if not row:
            return jsonify({"error": "Cours introuvable"}), 404

        prev_mastery = float(row["mastery_score"] or 0.0)
        new_mastery = round(prev_mastery * 0.6 + score_val * 0.4, 1)

        prev_interval = int(row["review_interval_days"] or 1)
        if score_val >= 80.0:
            new_interval = min(30, max(2, int(round(prev_interval * 2))))
            new_postpones = 0
        elif score_val >= 50.0:
            new_interval = max(1, int(round(prev_interval * 1.2)))
            new_postpones = int(row["postpone_count"] or 0)
        else:
            new_interval = 1
            new_postpones = int(row["postpone_count"] or 0) + 1

        next_review = (now + timedelta(days=new_interval)).isoformat()

        conn.execute(
            """
            UPDATE courses
            SET mastery_score = ?,
                review_interval_days = ?,
                next_review_at = ?,
                postpone_count = ?,
                last_session_status = 'completed',
                updated_at = ?
            WHERE id = ?
            """,
            (new_mastery, new_interval, next_review, new_postpones, now_str, course_id),
        )
        conn.execute(
            """
            INSERT INTO revision_logs (course_id, action, score, remaining_seconds, scheduled_for, created_at)
            VALUES (?, 'completed', ?, 0, ?, ?)
            """,
            (course_id, score_val, next_review, now_str),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM courses WHERE id = ?", (course_id,)).fetchone()
        return jsonify({"course": serialize_course(updated, now)})
    finally:
        conn.close()


@app.post("/api/record-abandon")
def record_abandon():
    data = request.get_json(silent=True) or {}
    course_id = data.get("course_id")
    remaining_seconds = max(0, int(data.get("remaining_seconds", 0)))

    if not course_id:
        return jsonify({"error": "course_id requis"}), 400

    now = utc_now()
    now_str = now.isoformat()
    soon_review = (now + timedelta(hours=6)).isoformat()

    conn = get_db_connection()
    try:
        row = conn.execute("SELECT * FROM courses WHERE id = ?", (course_id,)).fetchone()
        if not row:
            return jsonify({"error": "Cours introuvable"}), 404

        new_abandons = int(row["abandoned_sessions"] or 0) + 1
        current_next = parse_iso(row["next_review_at"])
        target_next = soon_review
        if current_next is not None and current_next < now + timedelta(hours=6):
            target_next = current_next.isoformat()

        conn.execute(
            """
            UPDATE courses
            SET abandoned_sessions = ?,
                last_session_status = 'abandoned',
                next_review_at = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (new_abandons, target_next, now_str, course_id),
        )
        conn.execute(
            """
            INSERT INTO revision_logs (course_id, action, score, remaining_seconds, scheduled_for, created_at)
            VALUES (?, 'abandoned', NULL, ?, ?, ?)
            """,
            (course_id, remaining_seconds, target_next, now_str),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM courses WHERE id = ?", (course_id,)).fetchone()
        return jsonify(
            {
                "course_id": course_id,
                "abandoned_sessions": new_abandons,
                "remaining_seconds_at_abort": remaining_seconds,
                "course": serialize_course(updated, now),
            }
        )
    finally:
        conn.close()


@app.post("/api/reschedule-revision")
def reschedule_revision():
    data = request.get_json(silent=True) or {}
    course_id = data.get("course_id")
    delay_minutes = max(5, int(data.get("delay_minutes", 30)))

    if not course_id:
        return jsonify({"error": "course_id requis"}), 400

    now = utc_now()
    now_str = now.isoformat()
    target_dt = now + timedelta(minutes=delay_minutes)
    target_str = target_dt.isoformat()

    conn = get_db_connection()
    try:
        row = conn.execute("SELECT * FROM courses WHERE id = ?", (course_id,)).fetchone()
        if not row:
            return jsonify({"error": "Cours introuvable"}), 404

        new_postpones = int(row["postpone_count"] or 0) + 1
        conn.execute(
            """
            UPDATE courses
            SET postpone_count = ?,
                next_review_at = ?,
                last_session_status = 'rescheduled',
                updated_at = ?
            WHERE id = ?
            """,
            (new_postpones, target_str, now_str, course_id),
        )
        conn.execute(
            """
            INSERT INTO revision_logs (course_id, action, score, remaining_seconds, scheduled_for, created_at)
            VALUES (?, 'rescheduled', NULL, 0, ?, ?)
            """,
            (course_id, target_str, now_str),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM courses WHERE id = ?", (course_id,)).fetchone()
        return jsonify({"course": serialize_course(updated, now)})
    finally:
        conn.close()


@app.get("/api/revision-plan")
def revision_plan():
    now = utc_now()
    conn = get_db_connection()
    try:
        rows = conn.execute("SELECT * FROM courses").fetchall()
        serialized = [serialize_course(r, now) for r in rows]
        serialized.sort(key=lambda item: item["urgency_score"], reverse=True)

        due_courses = [c for c in serialized if c["is_due"]]
        total_abandons = sum(c["abandoned_sessions"] for c in serialized)
        total_postpones = sum(c["postpone_count"] for c in serialized)

        return jsonify(
            {
                "generated_at": now.isoformat(),
                "priority_course": serialized[0] if serialized else None,
                "due_count": len(due_courses),
                "total_abandons": total_abandons,
                "total_postpones": total_postpones,
                "plan": serialized,
            }
        )
    finally:
        conn.close()


init_db()

if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=False)