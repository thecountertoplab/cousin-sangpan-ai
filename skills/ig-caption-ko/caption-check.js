#!/usr/bin/env node
// caption-check.js — 인스타그램 캡션 점검 도구 (한국어판)
//
// 하는 일
//   피드에서 '... 더 보기' 전에 보이는 부분을 상자로 보여 주고, 캡션에서 따져 볼 만한 것들을 점검해요.
//   전체 길이, 첫 줄(빈 줄·해시태그·인사·머리말·이모지로 시작하는지), 보이는 부분의 구체적인 말
//   (숫자·단위·이름), 해시태그 개수(한글 해시태그 포함)와 위치, 링크, 부탁(CTA)이 하나인지,
//   이모지 밀도, 검색어(--keywords)가 들어 있는지.
//   실제 성과로 검증한 점수가 아니라, 약한 캡션을 거르는 점검표예요.
//
// 쓰는 법 (설치할 것 없음, Node.js만 있으면 돼요)
//   node caption-check.js caption.txt
//   node caption-check.js caption.txt --keywords "프리랜서 견적서,견적서 양식"
//   node caption-check.js caption.txt --truncate 55      (보이는 칸 수를 바꿔 시험)
//   node caption-check.js caption.txt --json             (결과를 JSON으로)
//   type caption.txt | node caption-check.js -           (Windows, 표준입력)
//   cat caption.txt | node caption-check.js -            (macOS·리눅스, 표준입력)
//   끝날 때 판정이 '준비됨'이면 0, 아니면 1, 파일을 못 읽는 등 오류면 2를 돌려줘요.
//
// 원본 instagram-agent-skill의 caption.py(Jake Schincariol, MIT)가 보는 원리를 참고해 한국어 기준으로 새로 썼습니다. 원본 코드는 옮기지 않았습니다.
// 한국어판: 뉴런 NEWRUN.
//
// 기준값과 근거 (확인한 날짜: 2026-10-21)
// - 캡션 전체 2,200자: Meta 개발자 문서(Instagram Graph API, IG User Media의 caption 항목)
//   "Maximum 2200 characters, 30 hashtags, and 20 @ tags."
//   https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media
//   여기서는 공백·줄바꿈을 포함한 글자 수(유니코드 문자 단위)로 세요. 이모지는 인스타그램 쪽에서
//   2자로 셀 수도 있어서 2,200자 가까이 쓰면 앱에서 한 번 더 확인하세요.
// - 해시태그 5개: 인스타그램 @creators 계정이 Threads에 "릴스·게시물 캡션에 넣을 수 있는 해시태그 수를
//   차츰(gradually) 5개로 바꾼다"고 알림. Social Media Today 2025-12-18 보도:
//   https://www.socialmediatoday.com/news/instagram-implements-new-limits-on-hashtag-use/808309/
//   단, 위 개발자 문서에는 2026-10-21에 확인했을 때도 '30 hashtags'로 남아 있었어요. 앱 기준(5개)을 따르고,
//   '차츰 적용'이라 계정마다 다를 수 있어요. 인스타그램 화면이 다르면 인스타그램이 맞아요.
// - '더 보기' 잘림: 인스타그램이 밝힌 공식 수치는 찾지 못했어요. 영어권 안내 글들이 "약 125자"라고 하고
//   (원본도 125자, 원본 스스로 '대략'이라고 밝힘), 실제로는 기기·글자 크기·줄바꿈에 따라 줄 단위로 잘려요.
//   한글 기준 근거는 찾지 못했어요. 그래서 "한글 1자는 영문 약 2자 폭"이라고 가정해 원본 125자를
//   한글 62칸으로 옮겼어요(추정치). 휴대폰에서 직접 확인하고 --truncate로 바꿔 쓰세요.
//   칸 세는 법: 한글·한자·전각 문자·그림 이모지 = 1칸, 영문·숫자·공백·기호 = 0.5칸, 줄바꿈 = 1칸.
//   (줄바꿈이 있으면 실제 화면은 더 일찍 잘릴 수 있어요.)
// - 이모지 100자당 4개 초과 주의, 해시태그 흔한 말 목록: 원본 기준.
//
// 한계
// - 한글은 띄어쓰기·조사 때문에 낱말 나누기가 완벽하지 않아요. '#카드뉴스를'처럼 해시태그 뒤에 조사를 붙이면
//   조사까지 태그로 읽어요(인스타그램도 그렇게 읽으니 띄어 쓰세요).
// - 부탁·인사·머리말은 자주 쓰는 표현 목록으로 찾아요. 목록에 없는 말은 놓치고, 드물게 엉뚱한 말을 잡을 수 있어요.
// - '구체적인 말'은 숫자, 숫자+단위, '세 가지' 같은 수 표현, 영문 대문자가 든 이름(ChatGPT 등), 따옴표로 묶은 말만
//   알아봐요. '노션', '엑셀' 같은 한글 이름은 알아보지 못해요.

"use strict";

const fs = require("fs");

const LIMIT = 2200;          // 캡션 전체 글자 수 상한 (Meta 개발자 문서)
const HASHTAG_LIMIT = 5;     // 게시물·릴스당 해시태그 (인스타그램 @creators 공지, 2025-12 보도)
const TRUNCATE = 62;         // '더 보기' 전 보이는 칸 (추정치: 원본 영문 125자 ÷ 2)
const EMOJI_PER_100 = 4;     // 원본 기준

// ---------- 글자 폭 ----------

const ZERO_WIDTH_RE = /[̀-ͯ​-‏⁠-⁤︀-️﻿\u{1F3FB}-\u{1F3FF}\u{E0020}-\u{E007F}\u{E0100}-\u{E01EF}]/u;
const PICTO_RE = /\p{Extended_Pictographic}/u;

function isWide(cp) {
  return (cp >= 0x1100 && cp <= 0x115F) || (cp >= 0x2E80 && cp <= 0x303E) ||
    (cp >= 0x3041 && cp <= 0x33FF) || (cp >= 0x3400 && cp <= 0x4DBF) ||
    (cp >= 0x4E00 && cp <= 0x9FFF) || (cp >= 0xA960 && cp <= 0xA97F) ||
    (cp >= 0xAC00 && cp <= 0xD7A3) || (cp >= 0xD7B0 && cp <= 0xD7FF) ||
    (cp >= 0xF900 && cp <= 0xFAFF) || (cp >= 0xFE30 && cp <= 0xFE4F) ||
    (cp >= 0xFF00 && cp <= 0xFF60) || (cp >= 0xFFE0 && cp <= 0xFFE6) ||
    (cp >= 0x1F000 && cp <= 0x1FAFF) || (cp >= 0x20000 && cp <= 0x3FFFD);
}

// 피드 화면에서 차지하는 칸 (한글 1자 = 1칸 기준)
function feedUnits(ch) {
  if (ch === "\n") return 1;
  if (ZERO_WIDTH_RE.test(ch)) return 0;
  const cp = ch.codePointAt(0);
  if (isWide(cp) || PICTO_RE.test(ch)) return 1;
  return 0.5;
}

// 터미널 화면에서 차지하는 칸 (상자 그리기용)
function termWidth(str) {
  let w = 0;
  for (const ch of str) {
    if (ZERO_WIDTH_RE.test(ch)) continue;
    w += isWide(ch.codePointAt(0)) ? 2 : 1;
  }
  return w;
}

function countUnits(str) {
  let u = 0;
  for (const ch of str) u += feedUnits(ch);
  return u;
}

function visibleWindow(text, cut) {
  let acc = 0;
  let out = "";
  for (const ch of text) {
    const u = feedUnits(ch);
    if (acc + u > cut) return { window: out, truncated: true };
    acc += u;
    out += ch;
  }
  return { window: out, truncated: false };
}

// ---------- 찾는 표현들 ----------

const HASHTAG_RE = /(?<![\p{L}\p{N}_&#/])#([\p{L}\p{M}\p{N}_]+)/gu;
const MENTION_RE = /(?<![\p{L}\p{N}_.])@([A-Za-z0-9_.]+)/g;
const LINK_RE = /https?:\/\/\S+|\bwww\.\S+|\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|co|io|net|org|ai|app|kr|me|ly|link|site|page|shop|store|xyz)\/\S*/gi;
const EMOJI_RE = /\p{Extended_Pictographic}/gu;

// 구체적인 말
const NUM_UNIT_RE = /\d[\d,.]*\s?(?:%|퍼센트|만\s?원|억|천|원|개월|개|명|분|초|시간|일|주|달|년|배|장|번|가지|단계|회|쪽|줄|자|곳|살|위|건|권|편|컷|시|kg|km|GB|MB)/g;
const NUM_RE = /\d[\d,.]*/g;
const NUM_WORD_RE = /(?<![\p{L}])(?:두|세|네|다섯|여섯|일곱|여덟|아홉|열|스무)\s?(?:가지|번|개|명|장|단계|시간|줄|곳|달|권|편|번째)/gu;
const LATIN_NAME_RE = /\b(?=[A-Za-z0-9]*[A-Z])[A-Za-z][A-Za-z0-9]+\b/g;
const QUOTED_RE = /['"‘’“”「」『』][^'"‘’“”「」『』\n]{1,20}['"‘’“”「」『』]/g;

// 첫 줄: 인사(실패)와 머리말(주의)
const GREETING_RE = /^(?:안녕(?:하세요|하십니까|하신가요)?|안뇽|(?:하이루?|헬로)(?!\p{L})|반가워요|반갑습니다|반가워|여러분[\s,!~.]*(?:안녕|반가)|좋은\s*(?:아침|하루|저녁|오후|밤|주말)|굿모닝|굿밤|(?:hi|hello|hey)(?![A-Za-z]))/iu;
const PREAMBLE_START_RE = /^(?:오늘은|오늘도|이번(?:에는|엔|\s*시간에는|\s*게시물에서는|\s*글에서는)|여러분[\s,!~.]|오랜만(?:이에요|입니다|에)|드디어|공지|안내)/;
const PREAMBLE_ANY_RE = /(?:에\s*대해(?:서)?\s*(?:알아|이야기|얘기|소개|정리|공유)|알아(?:보겠|볼게|봐요|보아요|보도록|보려|봅시다)|소개해\s*(?:드릴|드리|볼)|공유해\s*(?:드릴|드리|봅)|준비했(?:어요|습니다)|가져왔(?:어요|습니다)|포스팅)/;

// 부탁(CTA): 종류별로 하나만 셈
const ASKS = [
  { name: "댓글에 키워드 남기기", re: /댓글(?:에|로|란에)?\s*['"‘“「『]?[^\s'"’”」』]{1,12}['"’”」』]?\s*(?:이?라고\s*)?(?:남겨|달아|써|적어|입력)|['"‘“「『][^'"’”」』\n]{1,12}['"’”」』]\s*(?:이?라고\s*)?댓글/ },
  { name: "질문에 답하기", re: /댓글로\s*(?:알려|의견|남겨\s*주|말해)|어떻게\s*생각하(?:세요|시나요)|여러분은\s*(?:어떠|어떻게|어느|뭐|무엇)|어느\s*쪽|골라\s*(?:주세요|봐요|보세요)|\b(?:tell me|which one)\b/i },
  { name: "저장하기", re: /저장(?:해|하)\s?(?:두|놓|주|세요|둬|봐|보세요|가)|저장\s?(?:필수|각|추천|하기)|\bsave (?:this|it)\b/i },
  { name: "공유하기", re: /공유(?:해|하)\s?(?:주|세요|줘|보세요)|공유\s?(?:부탁|필수|환영)|(?:친구|동료|지인)(?:를|에게|한테|들에게|들한테)?\s?(?:태그|소환)|\bshare (?:this|it)\b/i },
  { name: "팔로우", re: /팔로우(?:해|하)\s?(?:주|세요|줘|두|면|고)|팔로우\s?(?:부탁|환영|필수|하기)|선팔|\bfollow (?:me|for)\b/i },
  { name: "DM 보내기", re: /(?:DM|디엠|다이렉트\s?메시지|메시지)(?:을|를|으로|로)?\s?(?:주세요|줘|주시면|남겨|보내\s?주|보내\s?줘|보내\s?세요|보내주시면)|\b(?:dm|message) me\b/i },
  { name: "프로필 링크", re: /프로필\s*(?:상단\s*|맨\s*위\s*|에\s*있는\s*)?링크|링크는\s*프로필|바이오\s*링크|\blink in (?:my )?bio\b/i },
  { name: "넘겨 보기", re: /(?:옆으로|오른쪽으로|왼쪽으로)\s?(?:넘겨|밀어)|스와이프\s?(?:해|하)|넘겨\s?(?:보세요|주세요)|\bswipe\b/i },
];

// 아무것도 설명하지 않는 흔한 해시태그
const FILLER_TAGS = new Set([
  "#viral", "#fyp", "#explore", "#explorepage", "#foryou", "#foryoupage", "#trending", "#instagood",
  "#love", "#follow", "#like4like", "#reels", "#reelsinstagram", "#viralreels", "#instadaily",
  "#f4f", "#l4l", "#daily", "#selfie",
  "#선팔", "#맞팔", "#선팔맞팔", "#선팔하면맞팔", "#맞팔해요", "#좋아요", "#좋반", "#좋아요반사", "#좋아요테러",
  "#소통", "#소통해요", "#소통스타그램", "#인친", "#인친해요", "#팔로우", "#팔로우환영", "#팔로워",
  "#일상", "#데일리", "#일상스타그램", "#데일리그램", "#인스타그램", "#인스타", "#릴스", "#릴스추천",
  "#추천", "#인기", "#인기게시물", "#팔로우미",
]);

// ---------- 점검 ----------

function uniq(arr) { return [...new Set(arr)]; }

function analyse(raw, cut, keywords) {
  const text = raw.replace(/^﻿/, "").replace(/\r\n?/g, "\n").trim();
  const chars = [...text].length;
  const lines = text.split("\n");
  const firstLine = (lines[0] || "").trim();
  const firstLineChars = [...firstLine].length;
  const firstLineUnits = countUnits(firstLine);

  const tags = [...text.matchAll(HASHTAG_RE)].map(m => "#" + m[1]);
  const mentions = [...text.matchAll(MENTION_RE)].map(m => "@" + m[1]);
  const textNoMentions = text.replace(MENTION_RE, " ");
  const links = textNoMentions.match(LINK_RE) || [];
  const emoji = text.match(EMOJI_RE) || [];
  const { window, truncated } = visibleWindow(text, cut);
  const filler = tags.filter(t => FILLER_TAGS.has(t.toLowerCase()));
  const digitOnly = tags.filter(t => /^#\d+$/.test(t));

  const asks = [];
  for (const a of ASKS) {
    const m = text.match(a.re);
    if (m) asks.push({ name: a.name, matched: m[0].trim() });
  }

  const checks = [];
  const add = (key, label, status, detail) => checks.push({ check: key, label, status, detail });

  // 1. 전체 길이
  add("LENGTH", "전체 길이", chars > LIMIT ? "FAIL" : "PASS",
    `${chars.toLocaleString()} / ${LIMIT.toLocaleString()}자(공백 포함)` +
    (chars > LIMIT ? `, ${(chars - LIMIT).toLocaleString()}자 넘침` : ""));

  // 2. 첫 줄
  const bare = firstLine.replace(/^[\s\p{Extended_Pictographic}‍️]+/u, "");
  if (!firstLine) {
    add("FIRST LINE", "첫 줄", "FAIL", "빈 줄로 시작해요. 첫 줄은 가장 비싼 자리예요");
  } else if (firstLine.startsWith("#") || firstLine.startsWith("@")) {
    add("FIRST LINE", "첫 줄", "FAIL", "해시태그나 @계정으로 시작해요. 이 자리는 문장에 써야 해요");
  } else {
    const notes = [];
    const greet = bare.match(GREETING_RE);
    if (greet) notes.push(`인사로 시작해요("${greet[0]}"). 지나가던 사람은 인사를 보고 멈추지 않아요. 핵심부터`);
    if (PICTO_RE.test([...firstLine][0])) notes.push("이모지로 시작해요. 첫 글자는 글자로");
    const pre = (greet ? null : bare.match(PREAMBLE_START_RE)) || firstLine.match(PREAMBLE_ANY_RE);
    if (pre) notes.push(`머리말이 있어요("${pre[0].trim()}"). 하려는 말을 바로 꺼내 보세요`);
    if (firstLineUnits > cut) {
      notes.push(`${firstLineChars}자(${fmt(firstLineUnits)}칸)라 ${cut}칸에서 중간에 잘려요. ` +
        "궁금하게 끊기면 괜찮고, 문장 중간에서 끊기면 손보세요");
    }
    if (notes.length) add("FIRST LINE", "첫 줄", greet ? "FAIL" : "WARN", notes.join(" / "));
    else add("FIRST LINE", "첫 줄", "PASS", `${firstLineChars}자(${fmt(firstLineUnits)}칸), 잘리지 않고 다 보여요`);
  }

  // 3. 보이는 부분의 구체적인 말
  const numUnits = window.match(NUM_UNIT_RE) || [];
  const nums = window.match(NUM_RE) || [];
  const numWords = window.match(NUM_WORD_RE) || [];
  const names = window.match(LATIN_NAME_RE) || [];
  const quoted = window.match(QUOTED_RE) || [];
  const concrete = uniq([...numUnits, ...numWords, ...nums.filter(n => !numUnits.some(u => u.startsWith(n))), ...names, ...quoted]
    .map(s => s.trim()));
  add("CONCRETE", "구체적인 말", concrete.length ? "PASS" : "WARN",
    concrete.length
      ? `보이는 부분에 숫자·이름 ${concrete.length}개: ${concrete.slice(0, 5).join(", ")}`
      : "보이는 부분에 숫자·단위·이름이 없어요. 눌러 보기 전에 확인할 거리가 없어요");

  // 4. 해시태그 개수
  const uniqueTags = uniq(tags.map(t => t.toLowerCase()));
  const dupNote = uniqueTags.length < tags.length ? `(겹치는 것 빼면 ${uniqueTags.length}개)` : "";
  if (tags.length > HASHTAG_LIMIT) {
    add("HASHTAGS", "해시태그", "FAIL",
      `${tags.length}개${dupNote}라 한도 ${HASHTAG_LIMIT}개를 넘어요. 주제를 가장 잘 말하는 것만 남기세요` +
      (filler.length ? ` (흔한 말: ${filler.slice(0, 4).join(" ")})` : ""));
  } else if (filler.length) {
    add("HASHTAGS", "해시태그", "WARN",
      `${tags.length}개 중 ${filler.length}개가 아무것도 설명하지 않는 말(${filler.slice(0, 3).join(" ")}). 주제를 말하는 태그로`);
  } else if (digitOnly.length) {
    add("HASHTAGS", "해시태그", "WARN", `숫자만 있는 태그(${digitOnly.join(" ")})는 태그로 잡히지 않을 수 있어요`);
  } else {
    add("HASHTAGS", "해시태그", "PASS", `${tags.length}개` + (tags.length ? `: ${tags.join(" ")}` : ""));
  }

  // 5. 해시태그 위치
  if (!tags.length) {
    add("TAG PLACEMENT", "태그 위치", "PASS", "넣은 태그가 없어요");
  } else if ([...window.matchAll(HASHTAG_RE)].length) {
    add("TAG PLACEMENT", "태그 위치", "WARN", "보이는 부분에 해시태그가 있어요. 그 자리를 이름표에 쓰고 있어요");
  } else {
    add("TAG PLACEMENT", "태그 위치", "PASS", "태그가 '더 보기' 뒤에 있어요");
  }

  // 6. 링크
  add("LINKS", "링크", links.length ? "WARN" : "PASS",
    links.length
      ? `${links.length}개(${links.slice(0, 2).join(", ")}). 캡션의 링크는 눌리지 않아요. 프로필이나 DM으로 옮기세요`
      : "본문에 눌리지 않는 링크가 없어요");

  // 7. 부탁 하나
  if (asks.length === 1) {
    add("ONE ASK", "부탁 하나", "PASS", `부탁 하나: ${asks[0].name}("${asks[0].matched}")`);
  } else if (!asks.length) {
    add("ONE ASK", "부탁 하나", "WARN", "부탁이 없어요. 이 게시물로 무엇을 바라는지 정하세요");
  } else {
    add("ONE ASK", "부탁 하나", "WARN",
      `부탁이 ${asks.length}개예요(${asks.map(a => a.name).join(", ")}). 부탁 두 개는 부탁이 없는 것과 같아요`);
  }

  // 8. 이모지
  const density = emoji.length * 100 / Math.max(chars, 1);
  add("EMOJI", "이모지", density > EMOJI_PER_100 ? "WARN" : "PASS",
    `${emoji.length}개, 100자당 ${density.toFixed(1)}개` + (density > EMOJI_PER_100 ? " — 문장부호가 아니라 장식처럼 보여요" : ""));

  // 9. 검색어
  const kw = keywords.map(k => k.trim()).filter(Boolean);
  let keywordResult = [];
  if (kw.length) {
    const body = text.replace(HASHTAG_RE, " ").toLowerCase();
    const bodyNoSpace = body.replace(/\s+/g, "");
    const tagText = tags.join(" ").toLowerCase();
    const win = window.toLowerCase();
    keywordResult = kw.map(k => {
      const low = k.toLowerCase();
      const noSpace = low.replace(/\s+/g, "");
      const words = low.split(/\s+/).filter(Boolean);
      if (body.includes(low)) return { keyword: k, found: "exact", inWindow: win.includes(low) };
      if (bodyNoSpace.includes(noSpace)) return { keyword: k, found: "spacing", inWindow: win.replace(/\s+/g, "").includes(noSpace) };
      if (words.length > 1 && words.every(w => body.includes(w))) return { keyword: k, found: "words", inWindow: false };
      if (tagText.includes(noSpace)) return { keyword: k, found: "tag-only", inWindow: false };
      return { keyword: k, found: "missing", inWindow: false };
    });
    const ok = keywordResult.filter(r => r.found === "exact" || r.found === "spacing");
    const status = ok.length === kw.length ? "PASS" : (ok.length || keywordResult.some(r => r.found === "words") ? "WARN" : "FAIL");
    const parts = [`${ok.length}/${kw.length}개 들어 있음`];
    const inWin = ok.filter(r => r.inWindow).length;
    if (ok.length) parts.push(`그중 ${inWin}개는 보이는 부분에`);
    const spacing = keywordResult.filter(r => r.found === "spacing").map(r => r.keyword);
    const words = keywordResult.filter(r => r.found === "words").map(r => r.keyword);
    const tagOnly = keywordResult.filter(r => r.found === "tag-only").map(r => r.keyword);
    const missing = keywordResult.filter(r => r.found === "missing").map(r => r.keyword);
    if (spacing.length) parts.push(`띄어쓰기만 다름: ${spacing.join(", ")}`);
    if (words.length) parts.push(`낱말은 있지만 떨어져 있음: ${words.join(", ")}`);
    if (tagOnly.length) parts.push(`해시태그에만 있음(본문 문장에 넣으세요): ${tagOnly.join(", ")}`);
    if (missing.length) parts.push(`빠짐: ${missing.join(", ")}`);
    add("SEARCH TERMS", "검색어", status, parts.join(". "));
  }

  const fails = checks.filter(c => c.status === "FAIL").length;
  const warns = checks.filter(c => c.status === "WARN").length;
  const verdict = fails ? "FIX" : (warns ? "REVIEW" : "READY");

  return {
    characters: chars, limit: LIMIT, truncate_at: cut, truncate_unit: "한글 1자 = 1칸, 영문·숫자·공백 = 0.5칸 (추정치)",
    visible: window, truncated,
    first_line_chars: firstLineChars, first_line_units: firstLineUnits,
    hashtags: tags, hashtag_limit: HASHTAG_LIMIT, mentions, links,
    emoji: emoji.length, asks, keywords: keywordResult,
    checks, verdict, verdict_label: VERDICT_LABEL[verdict],
  };
}

const VERDICT_LABEL = { FIX: "고칠 것 있음", REVIEW: "확인 필요", READY: "준비됨" };
const STATUS_LABEL = { PASS: "통과", WARN: "주의", FAIL: "실패" };

function fmt(n) { return Number.isInteger(n) ? String(n) : n.toFixed(1); }

// ---------- 화면 ----------

function padTo(str, width) { return str + " ".repeat(Math.max(0, width - termWidth(str))); }

function wrapLine(line, width) {
  const out = [];
  let cur = "";
  for (const ch of line) {
    if (termWidth(cur + ch) > width) {
      const sp = cur.lastIndexOf(" ");
      if (sp > cur.length * 0.6) {
        out.push(cur.slice(0, sp));
        cur = cur.slice(sp + 1) + ch;
      } else {
        out.push(cur);
        cur = ch;
      }
    } else {
      cur += ch;
    }
  }
  out.push(cur);
  return out;
}

function renderBox(a, width = 52) {
  const p = [];
  p.push("");
  p.push(`  피드에서 '더 보기' 전에 보이는 부분 (한글 기준 ${a.truncate_at}칸, 추정치)`);
  p.push("  +" + "-".repeat(width + 2) + "+");
  const rows = [];
  for (const raw of a.visible.split("\n")) rows.push(...wrapLine(raw, width));
  for (const row of rows.slice(0, 8)) p.push(`  | ${padTo(row, width)} |`);
  const tail = a.truncated ? "... 더 보기" : "(캡션 전체가 다 보여요)";
  p.push("  +" + "-".repeat(Math.max(1, width + 2 - termWidth(tail) - 2)) + ` ${tail} +`);
  return p;
}

function render(a) {
  const head = `캡션 점검 · ${a.characters.toLocaleString()} / ${a.limit.toLocaleString()}자 · ` +
    `해시태그 ${a.hashtags.length}개 · 부탁 ${a.asks.length}개`;
  const bar = Math.max(termWidth(head), 62);
  const p = ["", head, "=".repeat(bar), ...renderBox(a), ""];
  const labelW = Math.max(...a.checks.map(c => termWidth(c.label))) + 2;
  for (const c of a.checks) {
    p.push(`  ${STATUS_LABEL[c.status]}  ${padTo(c.label, labelW)}${c.detail}`);
  }
  p.push("-".repeat(bar));
  p.push(`  판정  ${a.verdict_label} (${a.verdict})`);
  p.push("");
  p.push("  ※ '더 보기' 위치는 추정치예요. 휴대폰에서 직접 확인하고, 다르면 --truncate로 바꿔 주세요.");
  p.push(`  ※ 해시태그 ${a.hashtag_limit}개 한도는 2026-10-21에 확인한 기준이에요. 인스타그램 화면이 다르면 인스타그램이 맞아요.`);
  p.push("  ※ 실제 성과로 검증한 점수가 아니라, 약한 캡션을 거르는 점검표예요.");
  p.push("");
  return p.join("\n");
}

// ---------- 실행 ----------

const HELP = `캡션 점검 (한국어판)
쓰는 법:
  node caption-check.js 캡션파일.txt [--keywords "검색어1,검색어2"] [--truncate 칸수] [--json]
  type 캡션파일.txt | node caption-check.js -     (표준입력)
옵션:
  --keywords "가,나"   검색에 걸리고 싶은 말(쉼표로 나눔)이 본문에 있는지 봐요
  --truncate N         '더 보기' 전에 보이는 칸 수 (기본 ${TRUNCATE}, 한글 1자 = 1칸, 영문·숫자·공백 = 0.5칸, 추정치)
  --json               결과를 JSON으로 내보내요
  -h, --help           이 안내`;

function parseArgs(argv) {
  const opts = { input: null, truncate: TRUNCATE, keywords: "", json: false, help: false };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "-h" || a === "--help") opts.help = true;
    else if (a === "--json") opts.json = true;
    else if (a === "--truncate") opts.truncate = Number(argv[++i]);
    else if (a.startsWith("--truncate=")) opts.truncate = Number(a.slice(11));
    else if (a === "--keywords") opts.keywords = argv[++i] || "";
    else if (a.startsWith("--keywords=")) opts.keywords = a.slice(11);
    else if (a.startsWith("--")) throw new Error(`모르는 옵션이에요: ${a}`);
    else opts.input = a;
  }
  if (!Number.isFinite(opts.truncate) || opts.truncate <= 0) throw new Error("--truncate 뒤에는 0보다 큰 숫자를 넣어 주세요");
  return opts;
}

function main() {
  let opts;
  try {
    opts = parseArgs(process.argv.slice(2));
  } catch (e) {
    console.error(e.message + "\n\n" + HELP);
    process.exit(2);
  }
  if (opts.help) { console.log(HELP); process.exit(0); }
  const input = opts.input || "-";
  let raw;
  try {
    raw = input === "-" ? fs.readFileSync(0, "utf8") : fs.readFileSync(input, "utf8");
  } catch (e) {
    console.error(`캡션을 읽지 못했어요: ${input === "-" ? "표준입력" : input} (${e.code || e.message})`);
    process.exit(2);
  }
  if (!raw.trim()) {
    console.error("캡션이 비어 있어요.");
    process.exit(2);
  }
  const a = analyse(raw, opts.truncate, opts.keywords.split(/[,，]/));
  console.log(opts.json ? JSON.stringify(a, null, 2) : render(a));
  process.exit(a.verdict === "READY" ? 0 : 1);
}

if (require.main === module) main();

module.exports = { analyse, countUnits, visibleWindow };
