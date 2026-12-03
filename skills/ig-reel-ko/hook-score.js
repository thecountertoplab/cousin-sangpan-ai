// 훅 점수 도구(한국어판) — 릴스 첫 문장(훅) 후보를 0~100점으로 채점하고 순위를 매깁니다.
// 원본 instagram-agent-skill의 ig-reel hookscore.py·beats.py(Jake Schincariol, MIT)가 보는 원리를 참고해 한국어 기준으로 새로 썼습니다. 원본 코드는 옮기지 않았습니다.
// 한국어판: 뉴런 NEWRUN.
// 쓰는 법
//   node hook-score.js 훅후보.txt            한 줄에 후보 하나, 순위표
//   node hook-score.js --hook "한 줄"        하나만 자세히
//   node hook-score.js 훅후보.txt --screen   자막만 쓰는 릴스(읽는 시간으로 길이 채점)
//   --sps 6 (말 초당 음절) · --cps 12 (자막 초당 글자) · --json (기록용)
// - 두 줄 자막은 " / "로 이어 씁니다. "#"으로 시작하는 줄은 메모로 보고 건너뜁니다.
//   줄 앞에 "이름 | "을 붙이면 순위표에 그 이름이 나옵니다(예: "정면 대결 | 릴스 vs 캐러셀 / 90일 해 봤어요").
// - 실행할 때마다 말투 파일(~/.claude/instagram/voice.md)의 '쓰지 않는 표현' 칸과 --avoid 파일을 읽어 걸리면 함께 표시합니다.
// - 이 점수는 한국어 릴스로 검증한 적이 없습니다. 빈말·너무 긴 훅·구체적인 말 없는 훅을 거르는 점검표로만 씁니다.
// Node.js 기본 기능만 씁니다.

const fs = require("fs");
const k = require("./korean-text");

const CHECKS = [
  ["length", "길이"],
  ["concrete", "구체적인 말"],
  ["stakes", "걸린 것"],
  ["front", "핵심 앞에"],
  ["address", "누구에게"],
];

const clamp = (n) => Math.max(0, Math.min(100, n));

// 처음 1초를 아무 말 없이 쓰는 여는 말
const WEAK_OPENERS = ["안녕하세요", "안녕", "여러분", "오늘은", "오늘", "이번", "자", "음", "어", "그래서", "그러니까", "사실", "혹시",
  "일단", "우선", "다들", "요즘", "잠깐", "잠깐만요", "여기", "이거", "이건", "지금부터", "그냥", "아무튼", "많은"];

const DEALBREAKERS = [
  [/^\s*(안녕하세요|안녕|여러분\s*안녕|반가워요|반갑습니다|하이)/, "인사로 시작해요. 인사를 들으려고 피드를 넘기는 사람은 없어요."],
  [/(알려\s*드릴게요|알려\s*드리겠습니다|소개해\s*드릴게요|소개합니다|알아볼게요|알아보겠습니다|에\s*대해\s*(이야기|말씀|알아)|이번\s*영상(에서는|은)|오늘\s*영상)/,
    "영상 머리말이에요. 지우고 결과부터 말해 주세요."],
  [/(스크롤\s*(멈|그만)|넘기지\s*마|끝까지\s*보세요|잠깐만요)/, "주의를 끌어 달라고 부탁하는 말이에요. 부탁보다 내용으로 붙잡아요."],
  [/(^|\s)#\S+/, "훅에 해시태그가 있어요. 해시태그는 캡션 끝에 둡니다."],
  [/\p{Extended_Pictographic}/u, "훅에 이모지가 있어요. 훅 크기의 화면 글자에는 말이나 이모지 중 하나만 들어가요."],
];

function checkLength(text, opt) {
  const syl = k.syllables(text);
  const ch = k.chars(text);
  const speak = syl / opt.sps;
  const read = ch / opt.cps;
  const lines = text.split("/").map((l) => l.trim()).filter(Boolean);
  const longLine = lines.find((l) => k.chars(l) > k.LINE_MAX);
  let score;
  let detail;
  if (opt.screen) {
    // 자막판: 화면 글자 5~20자(두 줄, 한 줄 16자 안)면 만점
    if (ch >= 5 && ch <= 20) score = 100;
    else if (ch < 5) score = 100 - (5 - ch) * 15;
    else score = 100 - (ch - 20) * 4;
    if (longLine) score -= 10;
    if (lines.length > 2) score -= 10;
    detail = `자막 ${ch}글자 · 읽기 약 ${read.toFixed(1)}초 (말로 하면 ${syl}음절 ${speak.toFixed(1)}초) — 5~20글자, 한 줄 ${k.LINE_MAX}자 안이 좋아요`;
  } else {
    // 말: 7~18음절(초당 6음절로 약 1.2~3초)이면 만점
    if (syl >= 7 && syl <= 18) score = 100;
    else if (syl < 7) score = 100 - (7 - syl) * 15;
    else score = 100 - (syl - 18) * 7;
    if (ch > 28) score -= 12;                          // 화면 글자로 두 줄을 넘음
    detail = `${syl}음절 · 말하기 약 ${speak.toFixed(1)}초 · 자막 ${ch}글자 — 7~18음절(3초 안)이 좋아요`;
  }
  if (longLine) detail += ` · 한 줄이 ${k.LINE_MAX}자를 넘어요("${longLine}")`;
  if (lines.length > 2) detail += " · 자막이 세 줄 넘어요";
  return [clamp(score), detail];
}

function checkConcrete(text) {
  const found = k.concreteMarkers(text);
  const score = found.length === 0 ? 15 : clamp(45 + found.length * 30);
  return [score, found.length ? `구체적인 말 ${found.length}개: ${found.slice(0, 4).join(", ")}`
    : "숫자·이름·돈 말이 없어요 — 확인할 수 있는 말이 하나도 없음"];
}

function checkStakes(text) {
  const found = k.stakeMarkers(text);
  const score = found.length === 0 ? 20 : found.length === 1 ? 70 : 100;
  return [score, found.length ? `걸린 것 ${found.length}개: ${found.slice(0, 4).join(", ")}`
    : "이 줄에는 걸린 것(실수·손해·대결·반전 같은 긴장)이 없어요"];
}

function checkFront(text) {
  const words = k.eojeol(text);
  if (!words.length) return [0, "비어 있어요"];
  let penalty = 0;
  let weak = null;
  const first = words[0];
  if (WEAK_OPENERS.includes(first) || WEAK_OPENERS.some((w) => w.length >= 2 && first.startsWith(w) && first.length <= w.length + 1)) {
    penalty = 30; weak = first;
  }
  const at = words.findIndex((w, i) => {
    const two = i + 1 < words.length ? `${w} ${words[i + 1]}` : w;   // "두 번"처럼 띄어 쓴 수
    return k.concreteMarkers(w).length || k.stakeMarkers(` ${w} `).length || k.concreteMarkers(two).some((m) => m.startsWith(w));
  });
  let base;
  let where;
  if (at < 0) { base = 30; where = "눈길 끄는 말(숫자·이름·긴장 말)이 줄 어디에도 없어요"; }
  else if (at <= 1) { base = 100; where = `눈길 끄는 말이 ${at + 1}번째 어절("${words[at]}")`; }
  else if (at <= 3) { base = 70; where = `눈길 끄는 말이 ${at + 1}번째 어절("${words[at]}") — 더 앞으로 당길 수 있어요`; }
  else { base = 40; where = `눈길 끄는 말이 ${at + 1}번째 어절("${words[at]}") — 너무 늦어요`; }
  return [clamp(base - penalty), where + (weak ? ` · 빈말로 시작해요("${weak}")` : "")];
}

const VIEWER_RE = /(여러분|당신|하는\s*분|하시는\s*분|분이라면|분들|라면(?=\s|$|[,.!?])|다면(?=\s|$|[,.!?])|해\s*보세요|하세요|보세요|마세요|드려요|드릴게요|세요\?|나요\?|가요\?|죠\?|있으신|계신)/;
const FIRST_PERSON_RE = /(^|\s)(저|제가|저는|저희|저희가|저희는|우리|우리가|우리는|내가|나는|제)(\s|$)/;
function checkAddress(text) {
  const m = text.match(VIEWER_RE);
  if (m) return [100, `보는 사람에게 하는 말("${m[0].trim()}")`];
  const f = text.match(FIRST_PERSON_RE);
  if (f) return [70, `내 이야기("${f[2]}") — 보는 사람은 아직 안 나와요`];
  return [35, "누구에게 하는 말인지 없어요(보는 사람도, 나도 안 나옴)"];
}

function score(text, opt, banned) {
  const results = {
    length: checkLength(text, opt),
    concrete: checkConcrete(text),
    stakes: checkStakes(text),
    front: checkFront(text),
    address: checkAddress(text),
  };
  const flags = DEALBREAKERS.filter(([re]) => re.test(text)).map(([, msg]) => msg);
  const brand = k.bannedHits(text, banned);
  const scores = CHECKS.map(([key]) => results[key][0]);
  const mean = scores.reduce((a, b) => a + b, 0) / scores.length;
  // 가장 약한 항목이 전체를 끌어내림 — 한 가지만 약해도 엄지는 넘어감
  const overall = clamp(mean * 0.6 + Math.min(...scores) * 0.4 - (flags.length + brand.length) * 15);
  const verdict = overall >= 70 && Math.min(...scores) >= 55 && !flags.length && !brand.length ? "강함" : overall >= 50 ? "보통" : "약함";
  const weakest = CHECKS.reduce((a, b) => (results[b[0]][0] < results[a[0]][0] ? b : a));
  return { results, flags, brand, overall, verdict, weakest };
}

function bar(n, width = 20) {
  const filled = Math.round((n / 100) * width);
  return "█".repeat(filled) + "·".repeat(width - filled);
}

function renderOne(item, opt) {
  const { text, r } = item;
  console.log(`\n훅 점수 (${opt.screen ? "자막판 — 읽는 시간 기준" : "말 — 말하는 시간 기준"})`);
  console.log("=".repeat(60));
  console.log(`  "${text}"\n`);
  CHECKS.forEach(([key, name]) => {
    const [s, d] = r.results[key];
    console.log(`  ${name.padEnd(6, "　")} ${bar(s)} ${s.toFixed(0).padStart(3)}`);
    console.log(`  ${"".padEnd(6, "　")} ${d}`);
  });
  console.log("-".repeat(60));
  console.log(`  ${"훅 점수".padEnd(6, "　")} ${bar(r.overall)} ${r.overall.toFixed(0).padStart(3)}  ${r.verdict}`);
  r.flags.forEach((f) => console.log(`\n  감점  ${f}`));
  r.brand.forEach((b) => console.log(`\n  주의  '쓰지 않는 표현' "${b}"에 걸려요(쓰지 않는 표현 목록)`));
  if (r.verdict !== "강함") console.log(`\n  가장 약한 곳: ${r.weakest[1]}. 그것부터 고쳐 다시 돌려 보세요.`);
  console.log("");
}

function renderTable(items, opt) {
  console.log(`\n훅 순위 (${opt.screen ? "자막판 — 읽는 시간 기준" : "말 — 말하는 시간 기준"})`);
  console.log("=".repeat(72));
  items.forEach((it, i) => {
    const mark = i === 0 ? "→" : " ";
    console.log(`${mark} ${it.r.overall.toFixed(0).padStart(3)}  ${it.r.verdict}  ${it.name ? `[${it.name}] ` : ""}${it.text}`);
    const parts = CHECKS.map(([key, name]) => `${name} ${it.r.results[key][0].toFixed(0)}`).join(" · ");
    console.log(`         ${parts}`);
    console.log(`         가장 약한 곳: ${it.r.weakest[1]} — ${it.r.results[it.r.weakest[0]][1]}`);
    it.r.flags.forEach((f) => console.log(`         감점: ${f}`));
    it.r.brand.forEach((b) => console.log(`         주의: '쓰지 않는 표현' "${b}"`));
  });
  console.log("\n맨 위 후보를 씁니다. 맨 위가 50점 아래면 이 중에 훅이 없다는 뜻이에요.");
  console.log("(한국어 릴스로 검증한 점수가 아니에요. 빈말·긴 훅·구체적인 말 없는 훅을 거르는 점검표로 보세요.)\n");
}

function parseArgs(argv) {
  const opt = { sps: k.SPEAK_SPS, cps: k.READ_CPS, screen: false, json: false, hook: null, input: null };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--hook") opt.hook = argv[++i];
    else if (a === "--sps") opt.sps = Number(argv[++i]);
    else if (a === "--cps") opt.cps = Number(argv[++i]);
    else if (a === "--screen") opt.screen = true;
    else if (a === "--json") opt.json = true;
    else if (a === "--avoid") opt.avoid = argv[++i];
    else opt.input = a;
  }
  return opt;
}

function main() {
  const opt = parseArgs(process.argv.slice(2));
  let lines;
  if (opt.hook) lines = [opt.hook];
  else {
    const raw = !opt.input || opt.input === "-" ? fs.readFileSync(0, "utf8") : fs.readFileSync(opt.input, "utf8");
    lines = raw.replace(/^﻿/, "").split(/\r?\n/).map((l) => l.trim()).filter((l) => l && !l.startsWith("#"));
  }
  if (!lines.length) {
    console.error("채점할 훅이 없어요. 한 줄에 후보 하나씩 적어 주세요.");
    process.exit(2);
  }
  const banned = k.loadBannedPhrases(opt.avoid);
  const items = lines.map((line) => {
    const m = line.match(/^([^|]+?)\s*\|\s*(.+)$/);
    const name = m ? m[1].trim() : null;
    const text = m ? m[2].trim() : line;
    return { name, text, r: score(text, opt, banned) };
  });

  if (opt.json) {
    const out = items.map((it) => ({
      name: it.name, hook: it.text, mode: opt.screen ? "자막" : "말",
      syllables: k.syllables(it.text), chars: k.chars(it.text),
      checks: Object.fromEntries(CHECKS.map(([key, name]) => [name, { score: Math.round(it.r.results[key][0]), detail: it.r.results[key][1] }])),
      weakest: it.r.weakest[1], flags: it.r.flags, brand: it.r.brand,
      score: Math.round(it.r.overall * 10) / 10, verdict: it.r.verdict,
    }));
    console.log(JSON.stringify(out.length > 1 ? out : out[0], null, 2));
    return;
  }
  if (items.length === 1) renderOne(items[0], opt);
  else renderTable([...items].sort((a, b) => b.r.overall - a.r.overall), opt);
}

main();
