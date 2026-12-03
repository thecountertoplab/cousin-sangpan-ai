// 장면 시간표 도구(한국어판) — 릴스 대본을 장면별 시간표로 만들고, 찍기 전에 고칠 곳을 경고합니다.
// 원본 instagram-agent-skill의 ig-reel hookscore.py·beats.py(Jake Schincariol, MIT)가 보는 원리를 참고해 한국어 기준으로 새로 썼습니다. 원본 코드는 옮기지 않았습니다.
// 한국어판: 뉴런 NEWRUN.
// 쓰는 법
//   node reel-beats.js content/날짜/릴스N/대본.md           대본.md 형식을 그대로 읽음(장면 제목의 계획 시간 사용)
//   node reel-beats.js 대본.txt --target 30                 한 줄 = 한 장면인 글(시간은 말하는 속도로 계산)
//   --screen (자막만 쓰는 릴스 — 읽는 시간 기준. 대본.md는 '자막만'이 적혀 있으면 저절로 자막판)
//   --voice (대본.md라도 목소리판으로 봄) · --sps 6 · --cps 12 · --target 초 · --json
// - 대본.md에서 읽는 것: "### 번호. 이름 (시작–끝초)" 장면 제목, "자막:" 줄(이어지는 줄과 "→" 다음 자막 포함), "작은 글씨:" 줄,
//   머리의 "길이: 약 N초"(목표 길이). 굵게(**)·"(강조: …)" 표시는 빼고 셉니다.
// - 실행할 때마다 말투 파일(~/.claude/instagram/voice.md)의 '쓰지 않는 표현' 칸과 --avoid 파일을 읽어 걸린 장면을 표시합니다.
// Node.js 기본 기능만 씁니다.

const fs = require("fs");
const path = require("path");
const k = require("./korean-text");

const HOOK_WINDOW = 3.0;   // 초. 이 안에 엄지가 넘길지 정함
const MAX_BEAT = 4.0;      // 초. 화면 변화 없이 한 생각에 머무는 한계
const ABSTRACT_RUN = 3;    // 구체적인 말 없는 장면이 이만큼 이어지면 경고

// ---------- 읽기 ----------

function cleanCaption(s) {
  return s.replace(/\(강조:[^)]*\)/g, "").replace(/\*\*/g, "").replace(/^\s*→\s*/, "").replace(/\s+/g, " ").trim();
}

// 대본.md → 장면 [{ n, title, start, end, cards: [[줄, 줄]], small }]
function parseScript(raw) {
  const lines = raw.split(/\r?\n/);
  const scenes = [];
  let scene = null;
  let mode = null;               // "caption" | "small" | null
  lines.forEach((line) => {
    const h = line.match(/^###\s*(\d+)\.\s*(.*?)\s*\(([\d.]+)\s*[–-]\s*([\d.]+)\s*초\)\s*$/);
    if (h) {
      scene = { n: Number(h[1]), title: h[2].trim(), start: Number(h[3]), end: Number(h[4]), cards: [], small: [] };
      scenes.push(scene);
      mode = null;
      return;
    }
    if (/^#{1,3}\s/.test(line)) { scene = null; mode = null; return; }
    if (!scene) return;
    const bullet = line.match(/^\s*-\s*([^:：]+?)\s*[:：]\s*(.*)$/);
    if (bullet) {
      const label = bullet[1];
      if (/^자막/.test(label)) {
        mode = "caption";
        scene.cards.push([]);
        const t = cleanCaption(bullet[2]);
        if (t) scene.cards[scene.cards.length - 1].push(t);
      } else if (/^작은\s*글씨/.test(label)) {
        mode = "small";
        const t = cleanCaption(bullet[2].replace(/^\([^)]*\)\s*/, ""));
        if (t) scene.small.push(t);
      } else mode = null;
      return;
    }
    if (/^\s*-\s/.test(line) || !line.trim()) { mode = null; return; }
    if (mode === "caption") {
      if (/^\s*→/.test(line)) scene.cards.push([]);       // 같은 장면 안의 다음 자막
      const t = cleanCaption(line);
      if (t) scene.cards[scene.cards.length - 1].push(t);
    }
  });
  return scenes.filter((s) => s.cards.length || s.small.length);
}

// ---------- 분석 ----------

function analyse(scenes, opt, banned) {
  let clock = 0;
  const rows = scenes.map((s, i) => {
    const caption = s.cards.map((c) => c.join(" / ")).join(" → ");
    const captionText = s.cards.flat().join(" ");
    const syl = k.syllables(captionText);
    const ch = k.chars(captionText);
    const smallCh = s.small.reduce((a, t) => a + k.chars(t), 0);
    const speak = syl / opt.sps;
    const read = ch / opt.cps;
    const need = opt.screen ? read : speak;
    const planned = s.end != null ? s.end - s.start : null;
    const dur = planned != null ? planned : need;
    const start = s.start != null ? s.start : clock;
    clock = start + dur;
    const flags = [];
    const longLines = s.cards.flat().filter((l) => k.chars(l) > k.LINE_MAX);
    longLines.forEach((l) => flags.push(`자막 한 줄 ${k.chars(l)}자 — ${k.LINE_MAX}자 넘음("${l}")`));
    if (planned != null && need > planned + 0.05) {
      flags.push(`${opt.screen ? "자막을 읽는 데" : "말하는 데"} ${need.toFixed(1)}초 — 장면 ${planned.toFixed(1)}초보다 김`);
    }
    if (opt.screen && planned != null && smallCh && (ch + smallCh) / opt.cps > planned + 0.05) {
      flags.push(`작은 글씨까지 읽으면 ${((ch + smallCh) / opt.cps).toFixed(1)}초 — 장면보다 김(작은 글씨는 못 읽고 지나갈 수 있음)`);
    }
    const brand = k.bannedHits([captionText, ...s.small].join(" "), banned);
    brand.forEach((b) => flags.push(`쓰지 않는 표현 "${b}"`));
    return {
      n: s.n != null ? s.n : i + 1, title: s.title || "", start, dur, planned, caption, small: s.small,
      syllables: syl, chars: ch, smallChars: smallCh, speak, read,
      concrete: k.concreteMarkers(captionText), label: "", flags,
    };
  });
  const total = rows.length ? rows[rows.length - 1].start + rows[rows.length - 1].dur : 0;

  // 릴스의 자리 이름표
  rows.forEach((r, i) => { if (i === 0 || r.start + r.dur <= HOOK_WINDOW) r.label = "훅"; });
  const last = rows[rows.length - 1];
  last.label = last.label ? "훅·마무리" : "마무리";
  rows.forEach((r) => { if (!r.label && r.start <= total / 2 && total / 2 < r.start + r.dur) r.label = "가운데"; });

  const notes = [];
  const first = rows[0];
  const hookNeed = opt.screen ? first.read : first.speak;
  if (first.dur > HOOK_WINDOW + 0.05) {
    first.flags.push(`훅이 ${first.dur.toFixed(1)}초 — ${HOOK_WINDOW}초 넘음`);
    notes.push(`첫 장면이 ${first.dur.toFixed(1)}초예요. 3초 안에 끝내야 넘기기 전에 훅이 닿아요.`);
  }
  if (hookNeed > HOOK_WINDOW + 0.05) {
    notes.push(`첫 자막을 ${opt.screen ? "읽는" : "말하는"} 데 ${hookNeed.toFixed(1)}초 걸려요. ` +
      (opt.screen ? `${Math.floor(HOOK_WINDOW * opt.cps)}글자` : `${Math.floor(HOOK_WINDOW * opt.sps)}음절`) + " 안으로 줄여 주세요.");
  }
  if (opt.screen && first.speak > HOOK_WINDOW + 0.05) {
    notes.push(`(참고) 목소리판을 만들면 첫 자막을 말하는 데 ${first.speak.toFixed(1)}초 — ${Math.floor(HOOK_WINDOW * opt.sps)}음절 안으로 줄여야 3초 안에 들어와요.`);
  }
  if (!first.concrete.length) notes.push("첫 장면에 숫자도 이름도 없어요. 확인할 수 있는 말이 없는 훅이 가장 쉽게 넘겨져요.");

  rows.forEach((r) => {
    if (r.dur <= MAX_BEAT + 0.05) return;
    const cards = r.caption.split(" → ").length;
    r.flags.push(`한 장면 ${r.dur.toFixed(1)}초 — ${MAX_BEAT}초 넘음` +
      (cards > 1 ? ` (안에서 자막이 ${cards}번 나옴 → 자막 하나에 약 ${(r.dur / cards).toFixed(1)}초. 자막과 함께 화면도 바뀌면 덜 위험)` : ""));
  });
  const longOnes = rows.filter((r) => r.dur > MAX_BEAT + 0.05).map((r) => r.n);
  if (longOnes.length) {
    notes.push(`장면 ${longOnes.join(", ")}이(가) ${MAX_BEAT}초를 넘어요. 나누거나 그 안에서 화면을 바꿔 주세요. 멈춘 화면에서 사람들이 나가요.`);
  }

  let run = 0;
  let runStart = null;
  rows.forEach((r) => {
    if (!r.concrete.length) {
      run += 1;
      if (runStart == null) runStart = r.n;
      if (run === ABSTRACT_RUN) notes.push(`장면 ${runStart}~${r.n}에 구체적인 말이 없어요. 그중 하나에 숫자·이름·값을 넣어 주세요.`);
    } else { run = 0; runStart = null; }
  });

  // 끝이 처음을 다시 부르는가 — 자막과 작은 글씨 모두에서 찾음
  const firstWords = k.contentWords([first.caption, ...first.small].join(" "));
  const lastCaption = k.contentWords(last.caption);
  const lastSmall = k.contentWords(last.small.join(" "));
  const inCaption = [...firstWords].filter((w) => lastCaption.has(w));
  const inSmall = [...firstWords].filter((w) => lastSmall.has(w) && !lastCaption.has(w));
  if (inCaption.length || inSmall.length) {
    const parts = [];
    if (inCaption.length) parts.push(`마지막 자막에 "${inCaption.slice(0, 3).join(", ")}"`);
    if (inSmall.length) parts.push(`마지막 작은 글씨에 "${inSmall.slice(0, 3).join(", ")}"`);
    notes.push(`이어짐: ${parts.join(", ")} — 첫 장면 말이 다시 나와요. 다시 보기가 자연스러워요.`);
  } else {
    notes.push("이어짐 없음: 마지막 장면이 첫 장면 말을 다시 쓰지 않아요. 첫 장면의 말 하나만 다시 써도 다시 보기가 생겨요.");
  }

  if (opt.target) {
    const delta = total - opt.target;
    const unit = opt.screen ? Math.round(Math.abs(delta) * opt.cps) + "글자" : Math.round(Math.abs(delta) * opt.sps) + "음절";
    if (Math.abs(delta) <= opt.target * 0.1) notes.push(`길이가 목표와 맞아요(${total.toFixed(1)}초 / 목표 ${opt.target}초).`);
    else if (delta > 0) notes.push(`목표보다 ${delta.toFixed(1)}초 길어요. 약 ${unit} 줄여 주세요.`);
    else notes.push(`목표보다 ${(-delta).toFixed(1)}초 짧아요. ${unit}쯤 더하거나 짧게 찍어도 돼요(대개 짧은 쪽이 맞아요).`);
  }

  const planned = rows.every((r) => r.planned != null);
  const needTotal = rows.reduce((a, r) => a + (opt.screen ? r.read : r.speak), 0);
  if (planned) {
    notes.push(`자막을 ${opt.screen ? "읽는" : "말하는"} 데 드는 시간 합계 ${needTotal.toFixed(1)}초 / 계획 ${total.toFixed(1)}초 — 남는 ${Math.max(0, total - needTotal).toFixed(1)}초는 화면 움직임·숨 고르기 몫이에요.`);
  }
  const brandScenes = rows.filter((r) => r.flags.some((f) => f.startsWith("쓰지 않는 표현")));
  notes.push(brandScenes.length ? `'쓰지 않는 표현'이 장면 ${brandScenes.map((r) => r.n).join(", ")}에 있어요.`
    : "'쓰지 않는 표현'에 걸린 장면은 없어요.");

  return {
    mode: opt.screen ? "자막" : "말", sps: opt.sps, cps: opt.cps, target: opt.target || null,
    totalSeconds: Math.round(total * 100) / 100, needSeconds: Math.round(needTotal * 100) / 100,
    totalSyllables: rows.reduce((a, r) => a + r.syllables, 0), totalChars: rows.reduce((a, r) => a + r.chars, 0),
    planned, beats: rows, notes,
  };
}

// ---------- 보여 주기 ----------

const tc = (s) => `${Math.floor(s / 60)}:${(s % 60).toFixed(1).padStart(4, "0")}`;

function render(a, name) {
  const head = `장면 시간표 · ${name} · ${a.mode === "자막" ? "자막판(읽는 시간)" : "말(말하는 시간)"} · ${a.beats.length}장면 · ` +
    `${a.planned ? "계획" : "추정"} ${a.totalSeconds.toFixed(1)}초 · 자막 ${a.totalChars}글자 / ${a.totalSyllables}음절` +
    (a.target ? ` · 목표 ${a.target}초` : "");
  console.log("\n" + head);
  console.log(`기준: 말 초당 ${a.sps}음절 · 자막 초당 ${a.cps}글자 · 훅 ${HOOK_WINDOW}초 · 한 장면 ${MAX_BEAT}초 · 자막 한 줄 ${k.LINE_MAX}자`);
  console.log("=".repeat(76));
  a.beats.forEach((r) => {
    const label = (r.label || "").padEnd(5, "　");
    console.log(`  ${tc(r.start)}  ${r.dur.toFixed(1).padStart(4)}초  ${label} ${r.n}. ${r.caption}`);
    const info = `글자 ${r.chars} · 읽기 ${r.read.toFixed(1)}초 · 말 ${r.syllables}음절 ${r.speak.toFixed(1)}초` +
      (r.smallChars ? ` · 작은 글씨 ${r.smallChars}글자` : "") +
      ` · 구체적인 말: ${r.concrete.length ? r.concrete.slice(0, 3).join(", ") : "없음"}`;
    console.log(`  ${" ".repeat(19)}${info}`);
    r.flags.forEach((f) => console.log(`  ${" ".repeat(19)}^ ${f}`));
  });
  console.log("-".repeat(76));
  a.notes.forEach((n) => console.log(`  - ${n}`));
  console.log("");
}

function parseArgs(argv) {
  const opt = { sps: k.SPEAK_SPS, cps: k.READ_CPS, screen: null, target: null, json: false, input: null };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--sps") opt.sps = Number(argv[++i]);
    else if (a === "--cps") opt.cps = Number(argv[++i]);
    else if (a === "--target") opt.target = Number(argv[++i]);
    else if (a === "--screen") opt.screen = true;
    else if (a === "--voice") opt.screen = false;
    else if (a === "--json") opt.json = true;
    else if (a === "--avoid") opt.avoid = argv[++i];
    else opt.input = a;
  }
  return opt;
}

function main() {
  const opt = parseArgs(process.argv.slice(2));
  const raw = (!opt.input || opt.input === "-" ? fs.readFileSync(0, "utf8") : fs.readFileSync(opt.input, "utf8")).replace(/^﻿/, "");
  let scenes;
  const isScript = /^###\s*\d+\./m.test(raw);
  if (isScript) {
    scenes = parseScript(raw);
    if (opt.screen == null) opt.screen = /자막만|자막 중심/.test(raw.split(/\r?\n/).slice(0, 12).join("\n"));
    if (!opt.target) {
      const m = raw.match(/길이:\s*약\s*([\d.]+)\s*초/);
      if (m) opt.target = Number(m[1]);
    }
  } else {
    scenes = raw.split(/\r?\n/).map((l) => l.trim()).filter((l) => l && !l.startsWith("#"))
      .map((l) => ({ cards: [l.split("/").map((x) => x.trim()).filter(Boolean)], small: [] }));
  }
  if (opt.screen == null) opt.screen = false;
  if (!scenes.length) {
    console.error("장면을 찾지 못했어요. 한 줄에 한 장면씩 적거나, 대본.md 형식(### 번호. 이름 (시작–끝초))을 넣어 주세요.");
    process.exit(2);
  }
  const a = analyse(scenes, opt, k.loadBannedPhrases(opt.avoid));
  if (opt.json) console.log(JSON.stringify(a, null, 2));
  else render(a, opt.input && opt.input !== "-" ? path.basename(path.dirname(path.resolve(opt.input))) + "/" + path.basename(opt.input) : "입력");
}

main();
