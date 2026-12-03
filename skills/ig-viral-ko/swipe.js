#!/usr/bin/env node
// swipe.js — 직접 보고 적은 릴스 목록을 '그 계정 평소보다 몇 배 잘됐나'로 순위를 매기고,
// 훅(첫 줄)에 훅 공식 이름을 붙이고, 잘된 1/3과 덜된 1/3의 차이를 요약해 스와이프 파일을 써요.
//
// 왜 배수로 보나: 조회수 자체는 근거가 아니에요. 팔로워 200만 계정의 40만 회는 조용한 하루이고,
// 팔로워 4천 계정의 40만 회는 무언가를 찾은 거예요. 그래서 '조회수 ÷ 그 계정 평소 조회수(중앙값)'로 봐요.
//
// 입력: 탭(TAB)으로 나눈 글 파일(TSV). 첫 줄은 머리줄(칸 이름)이에요. 영어·한국어 둘 다 받아요.
//   account   followers   median       views     hook
//   계정      팔로워      평소조회수   조회수    훅
//   (더 적은 칸: 화면문구/on-screen, 길이/length, 부탁/cta 는 그대로 결과에 따라가요)
//   - '#'으로 시작하는 줄은 메모로 보고 건너뛰어요.
//   - 숫자는 12000, 12,000, 1.2만, 1만2천, 3천, 12k, 1.5M, 1억 같은 표기를 읽어요. '회', '명'은 무시해요.
//   - 평소조회수가 없으면 팔로워 수를 기준으로 쓰고, 그게 약한 기준이라고 화면에 알려요.
//
// 훅 공식 이름: 같은 폴더의 hooks.json을 읽어요(스키마: hooks[].id / name / name_ko / match(정규식),
//   classify_order). 같은 폴더에 없으면 ../ig-reel-ko/hooks.json을 찾아봐요. --hooks로 경로를 줄 수도 있어요.
//   이름은 name_ko가 있으면 그것을, 없으면 name을 보여 줘요.
//
// 쓰는 법:
//   node swipe.js 적은목록.tsv
//   node swipe.js 적은목록.tsv --out ~/.claude/instagram/swipe.md
//   node swipe.js 적은목록.tsv --json
//   node swipe.js - < 적은목록.tsv              (표준 입력)
//   node swipe.js 적은목록.tsv --hooks 다른경로/hooks.json
//
// 기준값:
//   - 3배 이상 = 눈여겨볼 신호, 1.5배 미만 = 그 계정의 평소 하루 → 원본 기준(영어), 근거 자료 없음.
//     --signal, --normal 옵션으로 바꿀 수 있어요.
//   - 훅 길이는 공백 뺀 글자 수와 어절(띄어쓰기 단위) 수로 세요. 한국어는 조사가 붙어 '낱말 수'가
//     영어처럼 딱 떨어지지 않아서, 어절 수는 대략적인 길이로만 보세요.
//   - 말하는 속도 초당 6음절(TV 뉴스 아나운서 평균 분당 약 355음절 ≈ 초당 5.9 — 김국환 외 2021,
//     언어치료연구 30(3)). 그래서 '첫 3초'에 말할 수 있는 양은 약 18음절이에요. 훅이 그보다 길면 알려 줘요.
//
// 한계: 정규식으로 훅 공식을 알아보므로 많은 훅이 '분류 안 됨'으로 남아요. 그게 정상이에요(원본도 실제 훅의
//   절반쯤만 이름을 붙였어요). 분류 안 된 훅은 사람이 직접 읽어야 해요. 훅 점수는 매기지 않아요.
//   손으로 모은 묶음은 근거이지 증명이 아니에요.
//
// 원본 instagram-agent-skill의 ig-viral/swipe.py(Jake Schincariol, MIT)가 보는 원리를 참고해 한국어 기준으로 새로 썼습니다. 원본 코드는 옮기지 않았습니다.
// 한국어판: 뉴런 NEWRUN. 인터넷에 연결하지 않고, Node.js 기본 기능만 써요.

"use strict";
const fs = require("fs");
const path = require("path");
const os = require("os");

const SYLLABLES_PER_SEC = 6; // 위 근거 참고
const HOOK_SECONDS = 3;

// ---------- 옵션 읽기 ----------
function parseArgs(argv) {
  const a = { input: null, out: null, json: false, hooks: null, signal: 3, normal: 1.5, help: false };
  for (let i = 0; i < argv.length; i++) {
    const t = argv[i];
    if (t === "--json") a.json = true;
    else if (t === "--help" || t === "-h") a.help = true;
    else if (t === "--out") a.out = argv[++i];
    else if (t === "--hooks") a.hooks = argv[++i];
    else if (t === "--signal") a.signal = Number(argv[++i]);
    else if (t === "--normal") a.normal = Number(argv[++i]);
    else if (t.startsWith("--out=")) a.out = t.slice(6);
    else if (t.startsWith("--hooks=")) a.hooks = t.slice(8);
    else if (a.input === null) a.input = t;
    else { fail(`알 수 없는 옵션이에요: ${t}`); }
  }
  if (!Number.isFinite(a.signal) || !Number.isFinite(a.normal)) fail("--signal, --normal 에는 숫자를 넣어 주세요.");
  return a;
}

function fail(msg, code = 2) {
  process.stderr.write(msg + "\n");
  process.exit(code);
}

const HELP = `쓰는 법:
  node swipe.js 적은목록.tsv [--out swipe.md] [--json] [--hooks hooks.json]
              [--signal 3] [--normal 1.5]

  머리줄: account followers median views hook
     또는 계정 팔로워 평소조회수 조회수 훅   (탭으로 나눔)
  --out     스와이프 파일(마크다운)도 이 경로에 써요. ~ 는 내 폴더로 바꿔요.
  --json    결과를 JSON으로 보여 줘요.
  --hooks   훅 공식 파일 경로(기본: 이 폴더의 hooks.json → ../ig-reel-ko/hooks.json).
  --signal  이 배수 이상을 '신호'로 봐요(기본 3, 원본 기준).
  --normal  이 배수 미만을 '평소 하루'로 봐요(기본 1.5, 원본 기준).`;

// ---------- 숫자 읽기 ----------
// '1.2만' '1만 2천' '12,000' '12k' '1.5M' '3천' '1억 2,000만' '조회수 3.4만회' → 정수
function parseCount(raw) {
  if (raw === undefined || raw === null) return null;
  let s = String(raw).trim();
  if (!s) return null;
  s = s.replace(/[,\s]/g, "").replace(/(회|명|views?|followers?)$/i, "");
  if (!s) return null;
  const units = { "천만": 1e7, "백만": 1e6, "억": 1e8, "만": 1e4, "천": 1e3, "k": 1e3, "m": 1e6, "b": 1e9 };
  const re = /(\d+(?:\.\d+)?)(천만|백만|억|만|천|k|m|b)?/gi;
  let total = 0, matched = "", m;
  while ((m = re.exec(s)) !== null) {
    if (m[0] === "") { re.lastIndex++; continue; }
    const n = parseFloat(m[1]);
    const u = m[2] ? units[m[2].toLowerCase()] : 1;
    total += n * u;
    matched += m[0];
  }
  if (!matched || matched.length !== s.length) return null; // 읽을 수 없는 글자가 섞였어요
  return Math.round(total);
}

// ---------- 머리줄 이름 ----------
const COLUMN_ALIASES = {
  account: ["account", "handle", "계정", "아이디"],
  followers: ["followers", "follower", "팔로워", "팔로워수"],
  median: ["median", "baseline", "평소조회수", "평소", "중앙값", "평소조회"],
  views: ["views", "view", "조회수", "조회"],
  hook: ["hook", "훅", "첫줄", "훅첫줄"],
  on_screen: ["on-screen", "onscreen", "on_screen", "화면문구", "화면글"],
  length: ["length", "길이", "길이초"],
  cta: ["cta", "부탁", "요청"],
};
function normalizeHeader(h) {
  const k = h.trim().toLowerCase().replace(/[\s()（）]/g, "");
  for (const [key, names] of Object.entries(COLUMN_ALIASES)) {
    if (names.includes(k)) return key;
  }
  return null;
}

// ---------- 표 읽기 ----------
function readRows(text) {
  const lines = text.replace(/^﻿/, "").split(/\r?\n/)
    .filter((l) => l.trim() && !l.trimStart().startsWith("#"));
  if (!lines.length) return { rows: [], skipped: [] };
  const firstCells = lines[0].split("\t").map(normalizeHeader);
  let cols, body;
  if (firstCells.includes("views") && firstCells.includes("hook")) {
    cols = firstCells; body = lines.slice(1);
  } else {
    // 머리줄이 없으면 정해진 순서로 봐요: 칸 5개 = 계정·팔로워·평소조회수·조회수·훅, 4개 = 평소조회수 없음
    const n = lines[0].split("\t").length;
    cols = n >= 5 ? ["account", "followers", "median", "views", "hook"] : ["account", "followers", "views", "hook"];
    body = lines;
  }
  const rows = [], skipped = [];
  body.forEach((line, idx) => {
    const cells = line.split("\t").map((c) => c.trim());
    const r = {};
    cols.forEach((c, i) => { if (c) r[c] = cells[i] !== undefined ? cells[i] : ""; });
    const views = parseCount(r.views);
    const hook = (r.hook || "").trim();
    if (!views || !hook) { skipped.push({ line: idx + 1, text: line.slice(0, 60) }); return; }
    rows.push({
      account: r.account || "",
      followers: parseCount(r.followers),
      median: parseCount(r.median),
      views,
      hook,
      on_screen: r.on_screen || undefined,
      length: r.length || undefined,
      cta: r.cta || undefined,
    });
  });
  return { rows, skipped };
}

// ---------- 훅 공식 ----------
function findHooksFile(given) {
  const candidates = given ? [given] : [path.join(__dirname, "hooks.json"), path.join(__dirname, "..", "ig-reel-ko", "hooks.json")];
  for (const p of candidates) {
    const full = expandHome(p);
    if (fs.existsSync(full)) return full;
  }
  return null;
}

function loadFormulas(file, warnings) {
  if (!file) return null;
  let d;
  try { d = JSON.parse(fs.readFileSync(file, "utf8")); }
  catch (e) { warnings.push(`hooks.json을 읽지 못했어요: ${e.message}`); return null; }
  if (!Array.isArray(d.hooks)) { warnings.push("hooks.json에 hooks 목록이 없어요."); return null; }
  const byId = new Map(d.hooks.map((h) => [String(h.id), h]));
  const order = Array.isArray(d.classify_order) && d.classify_order.length
    ? d.classify_order.map(String)
    : [...byId.keys()].sort((x, y) => Number(x) - Number(y) || x.localeCompare(y));
  const list = [];
  for (const id of order) {
    const h = byId.get(id);
    if (!h || !h.match) continue;
    let src = String(h.match);
    if (/^\(\?i\)/.test(src)) src = src.slice(4); // 파이썬식 (?i) 앞머리는 i 깃발로 대신해요
    let re = null;
    try { re = new RegExp(src, "iu"); } catch (_) {
      try { re = new RegExp(src, "i"); } catch (e) { warnings.push(`훅 #${id}의 match 정규식을 읽지 못해 건너뛰어요: ${e.message}`); }
    }
    if (re) list.push({ id: h.id, name: h.name_ko || h.name || `#${h.id}`, re });
  }
  return list;
}

function classify(hook, formulas) {
  if (!formulas) return { id: null, name: "분류 안 됨" };
  for (const f of formulas) if (f.re.test(hook)) return { id: f.id, name: f.name };
  return { id: null, name: "분류 안 됨" };
}

// ---------- 길이 세기 ----------
function charCount(s) { return [...s.replace(/\s/g, "")].length; }
function eojeolCount(s) { return s.trim().split(/\s+/).filter(Boolean).length; }
// 소리 내어 읽는 음절 수(대략): 한글 음절 1개 = 1, 숫자는 읽는 소리로, 영문 낱말은 모음 덩어리 수로 어림
function digitsToSyllables(numStr) {
  // 한국어로 읽을 때의 음절 수: 자리마다 숫자(1은 '일'을 생략하는 경우도 있지만 단순히 셈) + 자리 이름
  const n = numStr.replace(/\D/g, "");
  if (!n) return 0;
  if (n.length > 12) return n.length; // 너무 길면 한 자리씩 읽는다고 봐요
  const groups = [];
  for (let i = n.length; i > 0; i -= 4) groups.unshift(n.slice(Math.max(0, i - 4), i));
  let count = 0;
  groups.forEach((g, gi) => {
    const gv = parseInt(g, 10);
    if (!gv) return;
    const d = g.padStart(4, "0");
    for (let k = 0; k < 4; k++) {
      const digit = d[k];
      if (digit === "0") continue;
      const place = 3 - k; // 천·백·십·일
      count += (digit === "1" && place > 0) ? 0 : 1; // '일백' 대신 '백'
      if (place > 0) count += 1;
    }
    if (gi < groups.length - 1) count += 1; // 만·억
  });
  return count || 1; // 0 → '영'
}
function spokenSyllables(s) {
  let count = 0;
  for (const m of s.matchAll(/[가-힣]|\d[\d,.]*|[A-Za-z]+/g)) {
    const t = m[0];
    if (/^[가-힣]$/.test(t)) count += 1;
    else if (/^\d/.test(t)) count += digitsToSyllables(t.split(".")[0]) + (t.includes(".") ? 1 + t.split(".")[1].replace(/\D/g, "").length : 0);
    else count += Math.max(1, (t.match(/[aeiouy]+/gi) || []).length);
  }
  return count;
}

// ---------- 분석 ----------
function median(vals) {
  const v = vals.filter((x) => x !== null && x !== undefined && Number.isFinite(x)).sort((a, b) => a - b);
  if (!v.length) return null;
  const mid = Math.floor(v.length / 2);
  return v.length % 2 ? v[mid] : (v[mid - 1] + v[mid]) / 2;
}
function round1(x) { return x === null ? null : Math.round(x * 10) / 10; }

function analyse(rows, formulas, opt) {
  const hookLimit = SYLLABLES_PER_SEC * HOOK_SECONDS;
  for (const r of rows) {
    if (r.median) { r.baseline = r.median; r.baseline_kind = "평소조회수"; }
    else if (r.followers) { r.baseline = r.followers; r.baseline_kind = "팔로워"; }
    else { r.baseline = null; r.baseline_kind = null; }
    r.multiple = r.baseline ? Math.round((r.views / r.baseline) * 100) / 100 : null;
    const c = classify(r.hook, formulas);
    r.formula_id = c.id; r.formula = c.name;
    r.chars = charCount(r.hook);
    r.eojeol = eojeolCount(r.hook);
    r.syllables = spokenSyllables(r.hook);
    r.over_3s = r.syllables > hookLimit;
    r.band = r.multiple === null ? "기준 없음" : r.multiple >= opt.signal ? "신호" : r.multiple < opt.normal ? "평소" : "보통";
  }
  const ranked = [...rows].sort((a, b) => (b.multiple ?? -1) - (a.multiple ?? -1));
  const third = Math.max(1, Math.floor(ranked.length / 3));
  const top = ranked.slice(0, third);
  const bottom = ranked.slice(-third);

  const countBy = (items) => {
    const m = new Map();
    for (const r of items) if (r.formula_id !== null) m.set(r.formula, (m.get(r.formula) || 0) + 1);
    return m;
  };
  const topC = countBy(top), botC = countBy(bottom);
  const topFormulas = [...topC.entries()].sort((a, b) => b[1] - a[1])
    .map(([name, n]) => ({ formula: name, top: n, bottom: botC.get(name) || 0 }));

  const usedMedian = rows.some((r) => r.baseline_kind === "평소조회수");
  const usedFollowers = rows.some((r) => r.baseline_kind === "팔로워");
  const accounts = new Set(ranked.map((r) => r.account)).size;
  return {
    baseline: usedMedian && !usedFollowers ? "평소조회수(중앙값)" : usedMedian ? "평소조회수, 없는 줄은 팔로워 수" : "팔로워 수(약한 기준)",
    thresholds: { signal: opt.signal, normal: opt.normal, note: "원본 기준(영어), 근거 자료 없음" },
    n: ranked.length,
    accounts,
    third_size: third,
    reels: ranked,
    signals: ranked.filter((r) => r.band === "신호").length,
    top_formulas: topFormulas,
    top_chars: round1(median(top.map((r) => r.chars))),
    bottom_chars: round1(median(bottom.map((r) => r.chars))),
    top_eojeol: round1(median(top.map((r) => r.eojeol))),
    bottom_eojeol: round1(median(bottom.map((r) => r.eojeol))),
    top_syllables: round1(median(top.map((r) => r.syllables))),
    bottom_syllables: round1(median(bottom.map((r) => r.syllables))),
    top_multiple: round1(median(top.map((r) => r.multiple))),
    bottom_multiple: round1(median(bottom.map((r) => r.multiple))),
    hook_limit_syllables: hookLimit,
    unclassified: ranked.filter((r) => r.formula_id === null).length,
    unclassified_hooks: ranked.filter((r) => r.formula_id === null).map((r) => ({ account: r.account, hook: r.hook, multiple: r.multiple })),
    small_sample: ranked.length < 40 || accounts < 6,
  };
}

// ---------- 화면 출력(한글 폭 맞추기) ----------
function cw(ch) {
  const c = ch.codePointAt(0);
  return (c >= 0x1100 && c <= 0x115F) || (c >= 0x2E80 && c <= 0xA4CF) || (c >= 0xAC00 && c <= 0xD7A3) ||
    (c >= 0xF900 && c <= 0xFAFF) || (c >= 0xFE30 && c <= 0xFE4F) || (c >= 0xFF00 && c <= 0xFF60) ||
    (c >= 0xFFE0 && c <= 0xFFE6) || (c >= 0x1F300 && c <= 0x1FAFF) ? 2 : 1;
}
function width(s) { let w = 0; for (const ch of s) w += cw(ch); return w; }
function cut(s, max) {
  if (width(s) <= max) return s;
  let out = "", w = 0;
  for (const ch of s) { if (w + cw(ch) > max - 1) break; out += ch; w += cw(ch); }
  return out + "…";
}
function padR(s, n) { s = cut(s, n); return s + " ".repeat(Math.max(0, n - width(s))); }
function padL(s, n) { return " ".repeat(Math.max(0, n - width(s))) + s; }
function fmt(n) { return n === null || n === undefined ? "?" : Math.round(n).toLocaleString("en-US"); }
function mult(x) { return x === null ? "?" : `${x.toFixed(1)}배`; }

function render(a) {
  const L = [];
  const head = `스와이프 파일  ·  릴스 ${a.n}개  ·  계정 ${a.accounts}개  ·  기준: ${a.baseline}`;
  L.push("", head, "=".repeat(Math.max(width(head), 78)));
  for (const r of a.reels) {
    const fid = r.formula_id !== null ? `#${r.formula_id}` : "-";
    L.push(`  ${padL(mult(r.multiple), 7)}  ${padR(fid, 4)}${padR(r.formula, 20)}  ${padR(r.account, 14)} ${padL(fmt(r.views), 10)}  (평소 ${fmt(r.baseline)}${r.baseline_kind === "팔로워" ? ", 팔로워 기준" : ""})`);
    L.push(`           "${cut(r.hook, 90)}"  [${r.chars}자 · ${r.eojeol}어절 · 약 ${r.syllables}음절${r.over_3s ? " · 3초 넘음" : ""}]`);
  }
  L.push("-".repeat(Math.max(width(head), 78)));
  L.push("이번 묶음에서 잘된 것");
  L.push(`  ${a.thresholds.signal}배 이상(신호):        ${a.signals}개 / ${a.n}개   (${a.thresholds.signal}배·${a.thresholds.normal}배 기준은 원본 기준)`);
  L.push(`  상위·하위 1/3:          각 ${a.third_size}개, 배수 중앙값 상위 ${mult(a.top_multiple)} / 하위 ${mult(a.bottom_multiple)}`);
  if (a.top_formulas.length) {
    L.push("  상위 1/3에 많은 공식:   " + a.top_formulas.slice(0, 4).map((f) => `${f.formula} 상위 ${f.top}·하위 ${f.bottom}`).join(", "));
  } else {
    L.push("  상위 1/3에 많은 공식:   이름 붙은 공식이 없어요");
  }
  L.push(`  훅 길이(중앙값):        상위 ${a.top_chars}자·${a.top_eojeol}어절·약 ${a.top_syllables}음절  /  하위 ${a.bottom_chars}자·${a.bottom_eojeol}어절·약 ${a.bottom_syllables}음절`);
  L.push(`                          (첫 3초에 말할 수 있는 양 ≈ ${a.hook_limit_syllables}음절, 초당 6음절 기준)`);
  L.push(`  분류 안 됨:             ${a.unclassified}개 / ${a.n}개. 직접 읽어 보세요. 아직 목록에 없는 공식이 숨어 있는 곳이에요.`);
  for (const u of a.unclassified_hooks) L.push(`      ${padL(mult(u.multiple), 7)}  ${padR(u.account, 14)} "${cut(u.hook, 70)}"`);
  L.push("");
  if (a.small_sample) {
    L.push(`  표본이 작아요(릴스 ${a.n}개, 계정 ${a.accounts}개). 위 차이는 힌트로만 보세요.`);
    L.push("  계정 6개 이상에서 릴스 40개쯤 모이면 무언가를 말해 주기 시작해요(원본 기준).");
  } else {
    L.push("  손으로 모은 묶음은 근거이지 증명이 아니에요. 믿기 전에 더 모아 보세요.");
  }
  L.push("  공식(모양)만 빌리고, 남의 대본·목소리·편집은 베끼지 않아요.", "");
  return L.join("\n");
}

function toMarkdown(a, srcName) {
  const L = ["# 스와이프 파일", "",
    `릴스 ${a.n}개 · 계정 ${a.accounts}개 · 기준: ${a.baseline} 대비 배수로 순위를 매겼어요.`,
    `만든 날: ${new Date().toISOString().slice(0, 10)} · 입력: ${srcName}`,
    "", "> 공식(모양)만 빌리고, 남의 대본·목소리·편집은 베끼지 않아요. 줄마다 출처 계정을 남겨 둬요.", ""];
  L.push("## 요약", "");
  L.push(`- ${a.thresholds.signal}배 이상(신호): ${a.signals}개 / ${a.n}개 (기준은 원본 기준)`);
  if (a.top_formulas.length) L.push(`- 상위 1/3에 많은 공식: ${a.top_formulas.map((f) => `${f.formula}(상위 ${f.top}·하위 ${f.bottom})`).join(", ")}`);
  L.push(`- 훅 길이 중앙값: 상위 ${a.top_chars}자·${a.top_eojeol}어절 / 하위 ${a.bottom_chars}자·${a.bottom_eojeol}어절`);
  L.push(`- 분류 안 됨: ${a.unclassified}개 — 직접 읽어 볼 것`);
  if (a.small_sample) L.push(`- 표본이 작아요(릴스 ${a.n}개, 계정 ${a.accounts}개). 힌트로만 보세요.`);
  L.push("");
  L.push("## 순위", "");
  for (const r of a.reels) {
    L.push(`### ${mult(r.multiple)}  ${r.formula}${r.formula_id !== null ? ` (#${r.formula_id})` : ""}  — ${r.account}`);
    L.push(`- 조회수: ${fmt(r.views)} · 기준(${r.baseline_kind || "없음"}): ${fmt(r.baseline)}`);
    L.push(`- 훅 길이: ${r.chars}자 · ${r.eojeol}어절 · 약 ${r.syllables}음절${r.over_3s ? " (3초 넘음)" : ""}`);
    L.push(`- 훅: "${r.hook}"`);
    if (r.on_screen) L.push(`- 화면 문구: "${r.on_screen}"`);
    if (r.length) L.push(`- 길이: ${r.length}`);
    if (r.cta) L.push(`- 부탁: ${r.cta}`);
    L.push("");
  }
  return L.join("\n") + "\n";
}

function expandHome(p) {
  if (!p) return p;
  if (p === "~") return os.homedir();
  if (p.startsWith("~/") || p.startsWith("~\\")) return path.join(os.homedir(), p.slice(2));
  return p;
}

// ---------- 실행 ----------
function main() {
  const opt = parseArgs(process.argv.slice(2));
  if (opt.help) { console.log(HELP); return; }
  if (!opt.input) { console.log(HELP); process.exit(2); }

  let text;
  try { text = opt.input === "-" ? fs.readFileSync(0, "utf8") : fs.readFileSync(expandHome(opt.input), "utf8"); }
  catch (e) { fail(`입력 파일을 읽지 못했어요: ${opt.input}`); }

  const { rows, skipped } = readRows(text);
  if (!rows.length) fail("쓸 수 있는 줄이 없어요. 탭으로 나눈 파일에 적어도 '조회수(views)'와 '훅(hook)' 칸이 있어야 해요.");

  const warnings = [];
  const hooksFile = findHooksFile(opt.hooks);
  const formulas = loadFormulas(hooksFile, warnings);
  if (!hooksFile) warnings.push("알림: hooks.json을 찾지 못해 공식 이름을 붙이지 않았어요. --hooks로 경로를 주세요.");
  if (skipped.length) warnings.push(`알림: 조회수나 훅이 비었거나 숫자를 읽지 못한 줄 ${skipped.length}개를 건너뛰었어요: ` + skipped.map((s) => `자료 ${s.line}번째 줄("${s.text.replace(/\t/g, " | ")}")`).join(", "));

  const a = analyse(rows, formulas, opt);
  if (a.baseline !== "평소조회수(중앙값)") warnings.push("알림: 평소조회수가 없는 줄은 팔로워 수로 나눴어요. 팔로워 수는 약한 기준이에요. 그 계정 최근 릴스 12개의 가운데 조회수를 적으면 더 정확해요.");
  a.hooks_file = hooksFile;

  if (opt.json) {
    const out = { ...a, reels: a.reels.map((r) => ({ ...r })) };
    console.log(JSON.stringify(out, null, 2));
  } else {
    console.log(render(a));
  }
  for (const w of warnings) process.stderr.write(w + "\n");

  if (opt.out) {
    const p = path.resolve(expandHome(opt.out));
    fs.mkdirSync(path.dirname(p), { recursive: true });
    fs.writeFileSync(p, toMarkdown(a, opt.input === "-" ? "표준 입력" : path.basename(opt.input)), "utf8");
    process.stderr.write(`스와이프 파일을 썼어요: ${p}\n`);
  }
}

if (require.main === module) main();
module.exports = { parseCount, readRows, loadFormulas, classify, analyse, spokenSyllables };
