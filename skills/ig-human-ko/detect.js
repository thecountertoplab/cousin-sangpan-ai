#!/usr/bin/env node
// detect.js — 글이 얼마나 기계가 쓴 것처럼 보이는지 다섯 가지로 점검해 0~100 '사람다움' 점수를 내요.
//
// 이게 무엇인가: 공개된 AI 탐지기들이 주로 보는 신호를 본뜬 다섯 가지 점검이에요.
//   문장 길이 변화 · 구체성 · 상투어 밀도 · 기호 흔적 · 말투. 모든 계산은 내 컴퓨터에서
//   글만 보고 해요. 아무것도 올리지 않아요.
// 이게 아닌 것: GPTZero, 카피킬러 같은 외부 탐지기가 아니에요. 그 서비스를 부르지 않고,
//   그 판정을 약속하지도 못해요. 실제 성과로 검증한 점수도 아니에요. 약한 글을 거르는 점검표예요.
//
// 쓰는 법
//   node detect.js 초안.txt
//   node detect.js 고치기전.txt 고친뒤.txt     두 글의 변화 보기
//   node detect.js 초안.txt --json
//   type 초안.txt | node detect.js -
//   --lexicon 다른목록.json
//
// 기준값과 근거
//   - 점수 합치기(평균 60% + 가장 약한 점검 40%), 통과 기준(70점 이상이면서 모든 점검 55점 이상),
//     문장 길이 변화 기준(사람 0.70 / 기계 0.22): 원본 기준(영어).
//   - 한국어는 어절(띄어쓰기 덩어리) 하나에 영어 낱말 1~2개 몫이 들어가서, '100어절당' 기준과
//     '1000글자당' 기준은 원본 숫자를 한국어에 맞게 늘려 잡은 추정치예요. 한국어 글 묶음으로
//     맞춰 본 숫자가 아니에요. 아래 TH 값을 고쳐 쓸 수 있어요.
//   - 문장 길이는 낱말 수 대신 글자 수(공백·문장부호 뺀 수)로 재요(만들기 기준: 글자 수는 공백 뺀 수).
//
// 원본 instagram-agent-skill의 detect.py(Jake Schincariol, MIT)가 보는 원리를 참고해
// 한국어 기준으로 새로 썼습니다. 원본 코드는 옮기지 않았습니다.

"use strict";

const path = require("path");
const K = require("./ko-text.js");

const TH = {
  burst: { human: 0.7, machine: 0.22 },          // 원본 기준(영어), 글자 수로 재서 적용
  specific: { human: 8.0, machine: 0.7 },        // 100어절당 구체 표지, 추정치(원본 100낱말당 6.0/0.5)
  slop: { human: 0.0, machine: 5.0 },            // 100어절당 상투어, 추정치(원본 100낱말당 4.0)
  finger: { human: 0.0, machine: 20.0 },         // 1000글자당 가중 기호 수, 추정치(원본 12.0)
  colloq: { human: 5.0, machine: 0.0 },          // 100어절당 입말 표지, 추정치
  person: { human: 4.0, machine: 0.5 },          // 100어절당 1인칭, 추정치(원본 '나·너' 8.0/1.0)
  minEojeol: 15,                                  // 이보다 짧으면 판단 보류(원본 25낱말)
};

const CHECKS = [
  ["BURSTINESS", "문장 길이 변화"],
  ["SPECIFICITY", "구체성"],
  ["SLOP", "상투어 밀도"],
  ["FINGERPRINT", "기호 흔적"],
  ["VOICE", "말투"],
];

function clamp(n) { return Math.max(0, Math.min(100, n)); }
function scale(v, human, machine) {
  if (human === machine) return 50;
  return clamp(((v - machine) / (human - machine)) * 100);
}
function mean(a) { return a.reduce((x, y) => x + y, 0) / a.length; }
function pstdev(a) { const m = mean(a); return Math.sqrt(mean(a.map((x) => (x - m) ** 2))); }

// ---------------------------------------------------------------- 1. 문장 길이 변화
function checkBurstiness(text) {
  const lv = K.lengthVariation(text);
  if (lv.cv === null) return [50, "문장이 4개보다 적어 판단 보류"];
  return [scale(lv.cv, TH.burst.human, TH.burst.machine), "문장 " + lv.n + "개의 길이 변화 " + lv.cv.toFixed(2) + " (0.55 넘으면 좋음)"];
}

// ---------------------------------------------------------------- 2. 구체성
const UNIT = "(?:%|퍼센트|배|개월|개|명|원|만\\s?원|천\\s?원|억|만|천|분|초|시간|시|일|주|달|년|살|세|장|번|회|위|등|쪽|줄|건|곳|kg|g|km|m|cm|mm|GB|MB|TB|px|K|k)?";
const NUM_RE = new RegExp("\\d[\\d,.]*\\s?" + UNIT, "gu");
const TIME_RE = /(?:월|화|수|목|금|토|일)요일|어제|그저께|그제|지난주|지난달|지난해|작년|재작년|새벽|출근길|퇴근길|점심시간/gu;
const GENERIC_LATIN = new Set(["ai", "sns", "dm", "ok", "it", "pc", "url", "new", "best", "top", "vs", "mz", "tip", "tips", "ceo", "app", "faq", "diy", "q", "a", "the", "and", "or", "of", "to"]);

function checkSpecificity(text) {
  const w = K.eojeol(text);
  if (w.length < TH.minEojeol) return [50, "어절이 " + TH.minEojeol + "개보다 적어 판단 보류"];
  const plain = K.stripForCounting(text);
  const nums = (plain.match(NUM_RE) || []).length;
  const times = (plain.match(TIME_RE) || []).length;
  const latin = new Set((plain.match(/[A-Za-z][A-Za-z0-9]*(?:[.+-][A-Za-z0-9]+)*/g) || [])
    .map((s) => s.toLowerCase()).filter((s) => s.length >= 2 && !GENERIC_LATIN.has(s)));
  const mentions = new Set(text.match(/@[A-Za-z0-9._]+/g) || []);
  const hits = nums + times + latin.size + mentions.size;
  const density = (hits * 100) / w.length;
  return [scale(density, TH.specific.human, TH.specific.machine),
    "구체 표지 " + hits + "개(숫자 " + nums + " · 때 " + times + " · 영문 이름 " + latin.size + " · @아이디 " + mentions.size + "), 100어절당 " + density.toFixed(1) + " (5 넘으면 좋음)"];
}

// ---------------------------------------------------------------- 3. 상투어 밀도
function checkSlop(text, lex) {
  const w = K.eojeol(text);
  if (!w.length) return [50, "빈 글"];
  const found = K.findTerms(text, lex);
  const density = (found.length * 100) / w.length;
  let detail = "상투어 " + found.length + "개, 100어절당 " + density.toFixed(1);
  if (found.length) {
    const uniq = [...new Set(found.map((f) => f.find))];
    detail += " (" + uniq.slice(0, 4).join(", ") + (uniq.length > 4 ? ", …" : "") + ")";
  }
  return [scale(density, TH.slop.human, TH.slop.machine), detail];
}

// ---------------------------------------------------------------- 4. 기호 흔적
function checkFingerprint(text) {
  // 이모지 묶음 안의 결합자, 빈 줄 띄우기용 채움 문자 줄은 사람이 일부러 넣는 것이라 빼고 세요.
  const body = text
    .replace(/\p{Extended_Pictographic}️?(?:‍\p{Extended_Pictographic}️?)+/gu, "")
    .replace(/\u{1F3F4}[\u{E0020}-\u{E007E}]+\u{E007F}/gu, "")
    .split("\n").filter((l) => !/^[ \tㅤ⠀ᅟᅠﾠ]+$/u.test(l) || !/[ㅤ⠀ᅟᅠﾠ]/u.test(l)).join("\n");
  const invisible = (body.match(/[\p{Cf}ㅤᅟᅠﾠ⠀]/gu) || []).length;
  const dash = (body.match(/[—―]/g) || []).length;
  const curly = (body.match(/[‘’“”]/g) || []).length;
  const ellip = (body.match(/…/g) || []).length;
  const hard = (body.match(/[      - 　]/g) || []).length;
  // 둥근따옴표는 아이폰 '스마트 구두점'이나 한글 워드프로세서도 만들어서 가볍게(0.5) 쳐요.
  const total = invisible * 4 + dash * 2 + curly * 0.5 + ellip + hard;
  const chars = Math.max(text.replace(/\s/g, "").length, 1);
  const per1k = (total * 1000) / chars;
  return [scale(per1k, TH.finger.human, TH.finger.machine),
    "보이지 않는 문자 " + invisible + " · 줄표 " + dash + " · 둥근따옴표 " + curly + " · 말줄임표(…) " + ellip + " · 특수 공백 " + hard];
}

// ---------------------------------------------------------------- 5. 말투
// 입말 표지: 사람이 말하듯 쓸 때 나오는 끝맺음과 낱말
const COLLOQ_END = /(?:거든요|더라고요|더라구요|잖아요|던데요|던데|네요|군요|는데요|거예요|걸요|같아요|더라|죠)(?=[^\p{L}]|$)/gu;
const COLLOQ_WORD = new Set(["근데", "되게", "엄청", "진짜", "솔직히", "그냥", "좀", "막", "완전", "이건", "그건", "제일", "아마", "처음엔", "사실", "결국", "덕분에", "역시"]);
const LAUGH_RE = /[ㅋㅎ]{2,}|[ㅠㅜ]{2,}/gu;
const PERSON_RE = /^(?:저|제|저희|나|내|우리)(?:는|가|도|를|만|한테|에게|게|의|들|들이|들은|들도)?$/u;

function checkVoice(text, lex) {
  const w = K.eojeol(text);
  if (w.length < TH.minEojeol) return [50, "어절이 " + TH.minEojeol + "개보다 적어 판단 보류"];
  const per100 = 100 / w.length;
  const plain = K.stripForCounting(text);
  const tokens = w.map((t) => t.replace(/[^\p{L}\p{N}]/gu, ""));
  const colloqN = (plain.match(COLLOQ_END) || []).length
    + tokens.filter((t) => COLLOQ_WORD.has(t)).length
    + (plain.match(LAUGH_RE) || []).length;
  const personN = tokens.filter((t) => PERSON_RE.test(t)).length;
  const colloq = colloqN * per100;
  const person = personN * per100;

  const flags = K.scanStructures(text, lex).filter((f) => f.id !== "길이-고름");
  const tells = flags.reduce((a, f) => a + f.count, 0);
  const names = flags.map((f) => f.id);

  const bullets = (text.match(/^[ \t]*(?:[-*•·]|\p{Extended_Pictographic}️?|\d+[.)])[ \t]+(.+)$/gmu) || [])
    .map((l) => K.eojeol(l).length - 0);
  const uniform = bullets.length >= 3 && pstdev(bullets) < 1.6;

  let score = scale(colloq, TH.colloq.human, TH.colloq.machine) * 0.35
    + scale(person, TH.person.human, TH.person.machine) * 0.35
    + clamp(100 - tells * 22) * 0.3;
  if (uniform) { score -= 12; names.push("글머리-길이-고름"); }
  let detail = "100어절당 입말 표지 " + colloq.toFixed(1) + " · 1인칭 " + person.toFixed(1) + " · 문장 모양 " + tells + "곳";
  if (names.length) detail += " [" + names.slice(0, 4).join(", ") + (names.length > 4 ? ", …" : "") + "]";
  return [clamp(score), detail];
}

// ---------------------------------------------------------------- 합치기
function run(text, lex) {
  const r = {
    BURSTINESS: checkBurstiness(text),
    SPECIFICITY: checkSpecificity(text),
    SLOP: checkSlop(text, lex),
    FINGERPRINT: checkFingerprint(text),
    VOICE: checkVoice(text, lex),
  };
  const scores = CHECKS.map(([k]) => r[k][0]);
  const overall = mean(scores) * 0.6 + Math.min(...scores) * 0.4;
  const verdict = overall >= 70 && Math.min(...scores) >= 55 ? "통과" : overall >= 50 ? "다시 보기" : "걸림";
  return { r, overall, verdict };
}

// ---------------------------------------------------------------- 화면
function width(s) {
  let n = 0;
  for (const ch of s) n += /[ᄀ-ᇿ　-〿㄰-㆏가-힣＀-｠]/u.test(ch) ? 2 : 1;
  return n;
}
function padV(s, w) { return s + " ".repeat(Math.max(0, w - width(s))); }
function bar(score, w = 24) { const f = Math.round((score / 100) * w); return "#".repeat(f) + ".".repeat(w - f); }

const NOTICE = [
  "※ 탐지기 API가 아니라 내 컴퓨터에서 도는 점검이에요. 글은 어디에도 올리지 않아요.",
  "   GPTZero, 카피킬러 같은 외부 탐지기의 판정을 약속하지 않고, 실제 성과로 검증한 점수도 아니에요.",
  "   약한 글을 거르는 점검표예요. 한국어 기준값 일부는 추정치예요(detect.js 머리 주석 참고).",
];

function render(res, label, out) {
  const p = (s) => out.write(s + "\n");
  const title = "사람다움 점검" + (label ? "  -  " + label : "");
  p("");
  p(title);
  p("=".repeat(66));
  for (const [k, name] of CHECKS) {
    const [score, detail] = res.r[k];
    p("  " + padV(name, 16) + bar(score) + " " + score.toFixed(1).padStart(5));
    p("  " + padV("", 16) + detail);
  }
  p("-".repeat(66));
  p("  " + padV("사람다움 점수", 16) + bar(res.overall) + " " + res.overall.toFixed(1).padStart(5) + "   " + res.verdict);
  if (res.verdict !== "통과") {
    const weakest = CHECKS.reduce((a, b) => (res.r[b[0]][0] < res.r[a[0]][0] ? b : a));
    p("");
    p("  가장 약한 점검: " + weakest[1] + ". 이것부터 고치세요.");
  }
  p("");
}

function parseArgs(argv) {
  const a = { files: [], json: false, lexicon: null };
  for (let i = 0; i < argv.length; i++) {
    const x = argv[i];
    if (x === "--json") a.json = true;
    else if (x === "--lexicon") a.lexicon = argv[++i];
    else if (x === "-h" || x === "--help") a.help = true;
    else a.files.push(x);
  }
  if (!a.files.length) a.files.push("-");
  return a;
}

function main() {
  const args = parseArgs(process.argv.slice(2));
  if (args.help) {
    process.stdout.write("쓰는 법: node detect.js 초안.txt [비교할글.txt] [--json] [--lexicon 목록.json]\n");
    return;
  }
  let lex;
  const targets = [];
  try {
    lex = K.loadLexicon(args.lexicon);
    for (const f of args.files.slice(0, 2)) targets.push([f, K.readInput(f)]);
  } catch (err) {
    process.stderr.write("파일을 읽지 못했어요: " + err.message + "\n");
    process.exitCode = 2;
    return;
  }
  const results = targets.map(([name, text]) => ({ name, ...run(text, lex) }));

  if (args.json) {
    const payload = results.map((x) => ({
      source: x.name,
      checks: Object.fromEntries(CHECKS.map(([k, n]) => [k, { name: n, score: Math.round(x.r[k][0] * 10) / 10, detail: x.r[k][1] }])),
      human_score: Math.round(x.overall * 10) / 10,
      verdict: x.verdict,
      notice: "탐지기 API가 아니라 내 컴퓨터에서 도는 점검. 외부 탐지기 판정을 약속하지 않음.",
    }));
    process.stdout.write(JSON.stringify(payload.length > 1 ? payload : payload[0], null, 2) + "\n");
    return;
  }

  const out = process.stdout;
  for (const line of NOTICE) out.write(line + "\n");
  for (const x of results) render(x, results.length > 1 ? path.basename(x.name) : null, out);
  if (results.length > 1) {
    const [a, b] = results;
    const d = b.overall - a.overall;
    out.write("  " + a.overall.toFixed(1) + " " + a.verdict + "  →  " + b.overall.toFixed(1) + " " + b.verdict + "   (" + (d >= 0 ? "+" : "") + d.toFixed(1) + ")\n\n");
  }
}

if (require.main === module) main();

module.exports = { run };
