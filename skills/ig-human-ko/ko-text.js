// ko-text.js — humanize.js와 detect.js가 같이 쓰는 한국어 글 부품
//
// 하는 일: 말투 목록(slop-ko.json) 읽기, 링크·해시태그 보호, 한국어 문장 나누기,
//          어절 세기, 받침 보고 조사 고르기, 목록의 말 찾기, 문장 모양 찾기.
// 쓰는 법: 직접 실행하지 않아요. 같은 폴더의 humanize.js, detect.js가 불러 써요.
//
// 원본 instagram-agent-skill의 humanize.py·detect.py(Jake Schincariol, MIT)가 보는 원리를
// 참고해 한국어 기준으로 새로 썼습니다. 원본 코드는 옮기지 않았습니다.
//
// 한계: 한국어는 띄어쓰기·조사·어미 때문에 낱말 나누기가 완벽하지 않아요. 여기서는
// 형태소 분석기 없이 글자 모양으로만 판단하므로, 목록의 말이 다른 뜻으로 쓰인 경우까지
// 가려내지는 못해요. 그래서 바꾸면 문장이 깨질 수 있는 곳은 바꾸지 않고 표시만 해요.

"use strict";

const fs = require("fs");
const path = require("path");

const HERE = __dirname;
const DEFAULT_LEXICON = path.join(HERE, "slop-ko.json");

// ---------------------------------------------------------------- 읽기
function loadLexicon(p) {
  const file = p || DEFAULT_LEXICON;
  const raw = fs.readFileSync(file, "utf8").replace(/^﻿/, "");
  return JSON.parse(raw);
}

function readInput(p) {
  if (!p || p === "-") return fs.readFileSync(0, "utf8").replace(/^﻿/, "");
  return fs.readFileSync(p, "utf8").replace(/^﻿/, "");
}

// ---------------------------------------------------------------- 한글 판별
function isHangul(ch) {
  if (!ch) return false;
  const c = ch.codePointAt(0);
  return (c >= 0xac00 && c <= 0xd7a3) || (c >= 0x3131 && c <= 0x318e) || (c >= 0x1100 && c <= 0x11ff);
}

// 받침 번호: 0 = 받침 없음, 8 = ㄹ, 그 밖 = 받침 있음. 한글 음절이 아니면 null.
function jongseong(ch) {
  if (!ch) return null;
  const c = ch.codePointAt(0);
  if (c < 0xac00 || c > 0xd7a3) return null;
  return (c - 0xac00) % 28;
}

// ---------------------------------------------------------------- 조사
// [받침 있을 때, 받침 없을 때, 종류]. 'ro'는 ㄹ받침도 '로'를 쓰는 짝.
// 경계 필요: 조사 뒤가 띄어쓰기·문장부호·줄끝이어야 조사로 봐요.
const JOSA_BOUNDED = [
  ["이라고", "라고"], ["이라는", "라는"], ["이라서", "라서"], ["이에요", "예요"],
  ["으로서", "로서", "ro"], ["으로써", "로써", "ro"], ["이든지", "든지"],
  ["으로", "로", "ro"], ["이랑", "랑"], ["이나", "나"], ["이란", "란"], ["이며", "며"],
  ["이든", "든"], ["이야", "야"], ["이다", "다"],
  ["은", "는"], ["이", "가"], ["을", "를"], ["과", "와"],
];
// 경계 없이 뒤에 어미가 더 붙는 짝(이었어요/였어요 등)
const JOSA_OPEN = [
  ["이었", "였"], ["이지만", "지만"], ["이니까", "니까"], ["이라면", "라면"],
  ["이면", "면"], ["이죠", "죠"], ["이네요", "네요"],
];
// 받침과 상관없는 뒤붙이(바꿔도 그대로 둬도 되는 것)
const SAFE_SUFFIX = [
  "에서", "에게", "한테", "께서", "까지", "부터", "처럼", "보다", "마다", "조차", "마저",
  "밖에", "만큼", "하고", "입니", "에", "께", "의", "도", "만", "들", "인", "일",
];

function pickJosa(lastChar, pair) {
  const j = jongseong(lastChar);
  if (j === null) return null;
  if (pair[2] === "ro") return j === 0 || j === 8 ? pair[1] : pair[0];
  return j === 0 ? pair[1] : pair[0];
}

function variantsByLength(list) {
  const out = [];
  for (const pair of list) for (const v of [pair[0], pair[1]]) out.push({ v, pair });
  return out.sort((a, b) => b.v.length - a.v.length);
}
const BOUNDED_VARIANTS = variantsByLength(JOSA_BOUNDED);
const OPEN_VARIANTS = variantsByLength(JOSA_OPEN);

// 명사를 바꿀 때 뒤에 붙은 말을 살펴요.
// 돌려주는 값: {ok:true, consumed, tail}  또는 {ok:false, reason}
function resolveNounTail(rest, replacement) {
  const next = rest[0];
  if (next === undefined || !isHangul(next)) return { ok: true, consumed: 0, tail: "" };
  const last = replacement[replacement.length - 1];
  for (const { v, pair } of BOUNDED_VARIANTS) {
    if (rest.startsWith(v) && !isHangul(rest[v.length])) {
      const pick = pickJosa(last, pair);
      if (pick === null) return { ok: false, reason: "바꿀 말 끝이 한글이 아니라 조사를 고를 수 없음" };
      return { ok: true, consumed: v.length, tail: pick, josaFrom: v };
    }
  }
  for (const { v, pair } of OPEN_VARIANTS) {
    if (rest.startsWith(v)) {
      const pick = pickJosa(last, pair);
      if (pick === null) return { ok: false, reason: "바꿀 말 끝이 한글이 아니라 조사를 고를 수 없음" };
      return { ok: true, consumed: v.length, tail: pick, josaFrom: v };
    }
  }
  for (const s of SAFE_SUFFIX) {
    if (rest.startsWith(s)) return { ok: true, consumed: 0, tail: "" };
  }
  return { ok: false, reason: "뒤에 붙은 말('" + rest.slice(0, 3) + "…')을 알 수 없어 자동으로 안 바꿈" };
}

// ---------------------------------------------------------------- 보호(링크·해시태그·이모지 묶음)
// \u0000n\u0000 = 링크·메일·@아이디·#해시태그 (말 바꾸기에서 제외)
// \u0001n\u0001 = 이모지 묶음(폭 없는 결합자가 들어간 이모지, 국기 태그 이모지)
const URL_RE = /https?:\/\/\S+|www\.\S+|[\w.+-]+@[\w-]+\.[\w.-]+|@[A-Za-z0-9._]+|#[\p{L}\p{N}_]+/gu;
const EMOJI_SEQ_RE = /\p{Extended_Pictographic}️?(?:‍\p{Extended_Pictographic}️?)+|\u{1F3F4}[\u{E0020}-\u{E007E}]+\u{E007F}/gu;

function protect(text) {
  const urls = [];
  const emoji = [];
  text = text.replace(EMOJI_SEQ_RE, (m) => { emoji.push(m); return "\u0001" + (emoji.length - 1) + "\u0001"; });
  text = text.replace(URL_RE, (m) => { urls.push(m); return "\u0000" + (urls.length - 1) + "\u0000"; });
  return { text, urls, emoji };
}

function restore(text, saved) {
  text = text.replace(/\u0000(\d+)\u0000/g, (_, i) => saved.urls[Number(i)]);
  text = text.replace(/\u0001(\d+)\u0001/g, (_, i) => saved.emoji[Number(i)]);
  return text;
}

// ---------------------------------------------------------------- 어절·문장
function stripForCounting(text) {
  return text
    .replace(/https?:\/\/\S+|www\.\S+/g, " ")
    .replace(/#[\p{L}\p{N}_]+/gu, " ");
}

// 어절 = 띄어쓰기로 나눈 덩어리 중 글자나 숫자가 들어 있는 것(해시태그·링크 제외)
function eojeol(text) {
  return stripForCounting(text).split(/\s+/).filter((t) => /[\p{L}\p{N}]/u.test(t));
}

// 한국어 문장 끝: . ? ! … 뒤의 띄어쓰기, 줄바꿈, 그리고 마침표 없이 '~요'·'~니다'로 끝난 뒤의 띄어쓰기.
// '필요', '주요', '중요'처럼 '요'로 끝나는 낱말은 문장 끝으로 보지 않도록 끝맺음 모양을 정해 둬요.
const ENDINGS = "(?:어요|아요|에요|예요|여요|해요|세요|네요|군요|래요|대요|게요|걸요|든요|고요|데요|까요|지요|나요|죠|니다|니까)";
const TRAIL = "[\\p{Extended_Pictographic}\\uFE0F\\u200D~!?.ㅋㅎㅠㅜ^]*";
const SPLIT_RE = new RegExp("(?<=[.!?…]+[\"')\\]\\p{Cf}]*)[\\s\\p{Cf}]+|(?<=" + ENDINGS + TRAIL + ")[ \\t]+(?=\\S)", "gu");

// 끝맺음 바로 뒤에 쉼표가 온 곳(줄표를 쉼표로 바꾼 뒤 생기는 이어 붙은 문장)
const ENDED_COMMA_RE = new RegExp("(" + ENDINGS + "),[ \\t]+(?=\\S)", "gu");

function isHashtagLine(line) {
  const t = line.replace(/\p{Cf}/gu, "").trim();
  return t.length > 0 && /^(?:#[\p{L}\p{N}_]+[\s,]*)+$/u.test(t);
}

function sentences(text) {
  const out = [];
  for (const rawLine of text.split(/\n/)) {
    const line = rawLine.replace(/https?:\/\/\S+|www\.\S+/g, " ").trim();
    if (!line || isHashtagLine(line)) continue;
    for (const s of line.split(SPLIT_RE)) {
      const t = s.trim();
      if (t) out.push(t);
    }
  }
  return out;
}

// 문장 길이 = 글자 수(공백·문장부호·이모지 뺀 한글·영문·숫자)
function sentenceLength(s) {
  const m = s.replace(/#[\p{L}\p{N}_]+/gu, "").match(/[\p{L}\p{N}]/gu);
  return m ? m.length : 0;
}

function lengthVariation(text, minLen) {
  const lens = sentences(text).map(sentenceLength).filter((n) => n >= (minLen || 3));
  if (lens.length < 4) return { cv: null, n: lens.length };
  const mean = lens.reduce((a, b) => a + b, 0) / lens.length;
  const sd = Math.sqrt(lens.reduce((a, b) => a + (b - mean) ** 2, 0) / lens.length);
  return { cv: mean ? sd / mean : 0, n: lens.length };
}

// ---------------------------------------------------------------- 말투(합니다체/해요체)
const HAEYO_RE = new RegExp(ENDINGS.replace("|니다|니까", "") + "(?=[^\\p{L}]|$)", "gu");
const HAMNIDA_RE = /(?:니다|니까)(?=[^\p{L}]|$)/gu;
function register(text) {
  const formal = (text.match(HAMNIDA_RE) || []).length;
  const haeyo = (text.match(HAEYO_RE) || []).length;
  return { formal, haeyo, isFormal: formal > haeyo };
}

// ---------------------------------------------------------------- 목록의 말 찾기
function escapeRe(s) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function entryRegex(find) {
  const body = find.trim().split(/\s+/).map(escapeRe).join("[ \\t]*");
  return new RegExp(body, "giu");
}

function allEntries(lex) {
  const list = [...(lex.words || []), ...(lex.phrases || [])];
  return list.sort((a, b) => b.find.replace(/\s/g, "").length - a.find.replace(/\s/g, "").length);
}

// 한 줄 안에서 목록 항목이 '그 자리에 맞게' 나온 곳을 찾아요(바꾸지는 않음).
function boundaryOk(entry, line, start, end) {
  const before = line[start - 1];
  const after = line[end];
  const kind = entry.kind || "낱말";
  if (kind !== "꼬리" && isHangul(before)) return false;
  if ((kind === "낱말" || kind === "꼬리") && isHangul(after)) return false;
  // 꾸밈 모양(다양한·혁신적인·꼭 알아야 할 …)은 뒤에 꾸밀 말이 올 때만 바꿔요.
  // "기능이 다양한, …"처럼 문장 끝에 쓰였으면 바꾸면 문장이 깨져요.
  if (entry.noun_after && !/^[ \t]+[\p{L}\p{N}\u0000\u0001"']/u.test(line.slice(end))) return false;
  return true;
}

// 줄을 비교하려고 이모지·문장부호·띄어쓰기를 걷어 내요(링크 자리는 남겨서 링크 줄을 지우지 않게).
function normalizeLine(s) {
  return s
    .replace(/\u0001\d+\u0001/g, "")
    .replace(/[\p{Extended_Pictographic}️‍⃣]/gu, "")
    .replace(/[\s.!?~,…:;"'()\-ㅋㅎ^]/gu, "");
}

// 글 전체에서 목록의 말이 몇 번 나오는지 셉니다(겹치는 자리는 한 번만).
function findTerms(text, lex) {
  const found = [];
  const lines = protect(text).text.split("\n");
  const entries = allEntries(lex);
  lines.forEach((line, li) => {
    const taken = [];
    for (const e of entries) {
      const re = entryRegex(e.find);
      let m;
      while ((m = re.exec(line))) {
        const s = m.index, en = s + m[0].length;
        if (e.kind === "한줄") {
          if (isHangul(line[s - 1])) continue;
        } else if (!boundaryOk(e, line, s, en)) continue;
        if (taken.some(([a, b]) => s < b && en > a)) continue;
        taken.push([s, en]);
        found.push({ line: li + 1, find: e.find, kind: e.kind || "낱말", family: e.family });
      }
    }
  });
  return found;
}

// ---------------------------------------------------------------- 문장 모양 찾기
function lineOf(text, index) {
  let n = 1;
  for (let i = 0; i < index && i < text.length; i++) if (text[i] === "\n") n++;
  return n;
}

function scanStructures(text, lex) {
  const flags = [];
  for (const s of lex.structures || []) {
    let re;
    try {
      re = new RegExp(s.regex, (s.flags || "gu").includes("g") ? s.flags || "gu" : (s.flags || "u") + "g");
    } catch (err) {
      continue;
    }
    const lines = [];
    let m;
    let count = 0;
    while ((m = re.exec(text))) {
      count++;
      lines.push(lineOf(text, m.index));
      if (m[0].length === 0) re.lastIndex++;
    }
    if (count && count >= (s.min || 1)) {
      flags.push({ id: s.id, name: s.name, count, lines: [...new Set(lines)], fix: s.fix });
    }
  }
  // 문장 길이가 다 비슷함
  const lv = lengthVariation(text);
  if (lv.cv !== null && lv.cv < 0.35) {
    flags.push({
      id: "길이-고름",
      name: "문장 길이가 다 비슷함(변화 " + lv.cv.toFixed(2) + ")",
      count: lv.n,
      lines: [],
      fix: "한 문장은 반으로 자르고, 다른 하나는 길게 늘여 보세요. 기계는 고르게 써요.",
    });
  }
  // 줄 끝마다 이모지
  const content = text.split("\n").map((l) => l.trim()).filter((l) => l && !isHashtagLine(l));
  if (content.length >= 4) {
    const ending = content.filter((l) => /\p{Extended_Pictographic}️?$/u.test(l)).length;
    if (ending / content.length >= 0.6) {
      flags.push({
        id: "줄끝-이모지",
        name: "줄 끝마다 이모지(" + ending + "/" + content.length + "줄)",
        count: ending,
        lines: [],
        fix: "이모지는 꼭 필요한 한두 곳에만 두세요.",
      });
    }
  }
  return flags;
}

module.exports = {
  DEFAULT_LEXICON,
  ENDED_COMMA_RE,
  loadLexicon,
  readInput,
  isHangul,
  jongseong,
  pickJosa,
  resolveNounTail,
  protect,
  restore,
  eojeol,
  sentences,
  sentenceLength,
  lengthVariation,
  register,
  entryRegex,
  allEntries,
  boundaryOk,
  normalizeLine,
  findTerms,
  scanStructures,
  isHashtagLine,
  stripForCounting,
};
