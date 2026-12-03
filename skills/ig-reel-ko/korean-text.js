// 한국어 글 세기 부품 — 훅 점수(hook-score.js)와 장면 시간표(reel-beats.js)가 같이 씁니다.
// 원본 instagram-agent-skill의 ig-reel hookscore.py·beats.py(Jake Schincariol, MIT)가 보는 원리를 참고해 한국어 기준으로 새로 썼습니다. 원본 코드는 옮기지 않았습니다.
// 한국어판: 뉴런 NEWRUN.
// - 글자 수: 공백을 뺀 글자 수. 음절 수: 소리 내어 읽었을 때의 음절 수(숫자·영문은 읽는 소리로 바꿔 셈).
// - 말하는 속도 기준: 초당 6음절(TV 뉴스 아나운서 평균 분당 약 355음절 ≈ 초당 5.9 — 김국환 외 2021, 언어치료연구 30(3);
//   서울말 낭독 청년 6.9·장년 5.8음절 — 김예지 외 2022, 말소리와 음성과학 14(1)).
// - 자막 읽는 속도 기준: 초당 12글자, 한 줄 16글자(넷플릭스 한국어 자막 지침, 성인 프로그램).
// Node.js 기본 기능만 씁니다.

const fs = require("fs");
const os = require("os");
const path = require("path");

// 말투 파일(모든 인스타 스킬이 같이 읽음). '쓰지 않는 표현' 칸을 여기서 가져옵니다.
const VOICE_FILE = path.join(os.homedir(), ".claude", "instagram", "voice.md");

const SPEAK_SPS = 6;      // 초당 음절(말)
const READ_CPS = 12;      // 초당 글자(자막 읽기)
const LINE_MAX = 16;      // 자막 한 줄 글자

// ---------- 글자·음절 세기 ----------

function chars(text) {
  return text.replace(/\s+/g, "").replace(/[*/]/g, "").length;
}

// 한자어 수(일·이·삼…)로 읽은 음절 수. 10 → 십(1), 24 → 이십사(3), 10000 → 만(1), 2026 → 이천이십육(5)
function sinoSyllables(intText) {
  const digits = intText.replace(/^0+(?=\d)/, "");
  if (/^0+$/.test(digits)) return 1;                  // 영
  let count = 0;
  const groups = [];
  for (let end = digits.length; end > 0; end -= 4) groups.unshift(digits.slice(Math.max(0, end - 4), end));
  groups.forEach((g, gi) => {
    const level = groups.length - 1 - gi;               // 0: 일 자리, 1: 만, 2: 억, 3: 조
    if (/^0+$/.test(g)) return;
    if (level >= 1 && Number(g) === 1) { count += 1; return; }   // "만", "억" (일만이라 하지 않음)
    const p = g.padStart(4, "0");
    for (let i = 0; i < 4; i++) {
      const d = Number(p[i]);
      const place = 3 - i;                              // 3: 천, 2: 백, 1: 십, 0: 일
      if (!d) continue;
      count += place === 0 ? 1 : (d === 1 ? 1 : 2);     // 천(1) / 이천(2)
    }
    if (level >= 1) count += 1;
  });
  return count;
}

// 우리말 수(한·두·세…)로 읽는 단위 — 1~99만 우리말로 읽고 그 위는 한자어로 읽음
const NATIVE_COUNTERS = ["가지", "개", "장", "명", "번", "시간", "살", "마리", "권", "잔", "달", "줄", "곳", "군데", "사람", "문장", "마디"];
const NATIVE_TENS = [0, 1, 2, 2, 2, 1, 2, 2, 2, 2];  // 열·스물·서른·마흔·쉰·예순·일흔·여든·아흔
const NATIVE_ONES = [0, 1, 1, 1, 1, 2, 2, 2, 2, 2];  // 한·두·세·네·다섯·여섯·일곱·여덟·아홉
function nativeSyllables(n) {
  return NATIVE_TENS[Math.floor(n / 10)] + NATIVE_ONES[n % 10];
}

const LETTER_SYL = { a: 2, b: 1, c: 1, d: 1, e: 1, f: 2, g: 1, h: 3, i: 2, j: 2, k: 2, l: 1, m: 1, n: 1, o: 1, p: 1, q: 1, r: 1, s: 2, t: 1, u: 1, v: 2, w: 3, x: 2, y: 2, z: 1 };
// 자주 나오는 영문 이름은 우리가 실제로 읽는 소리로 셈
const LATIN_WORDS = {
  ai: 4, vs: 4, claude: 3, chatgpt: 4, gpt: 3, gemini: 4, canva: 2, notion: 2, instagram: 5, reels: 2, reel: 2,
  pixabay: 4, dm: 2, ok: 3, pdf: 4, sns: 5, youtube: 3, google: 2, openai: 5, excel: 2, ppt: 3, ax: 3,
};
function latinSyllables(word) {
  const w = word.toLowerCase();
  if (LATIN_WORDS[w] != null) return LATIN_WORDS[w];
  if (word.length <= 5 && word === word.toUpperCase()) {      // 줄임말은 알파벳 하나씩
    return [...w].reduce((s, ch) => s + (LETTER_SYL[ch] || 1), 0);
  }
  const vowelGroups = (w.match(/[aeiouy]+/g) || []).length;
  return Math.max(1, Math.round(vowelGroups * 1.5));         // 우리말로 읽으면 모음이 붙어 늘어남
}

// 소리 내어 읽은 음절 수. 3.9분 → 삼점구분(4), 8장 → 여덟장(3), 50% → 오십퍼센트(5)
function syllables(text) {
  let count = 0;
  const t = text.replace(/(?<=\d),(?=\d{3})/g, "");
  const re = /(\d+)(?:\.(\d+))?\s*(%|퍼센트)?|([A-Za-z]+)|([가-힣])|(~)/g;
  let m;
  while ((m = re.exec(t))) {
    if (m[1] != null) {
      const n = Number(m[1]);
      const after = t.slice(re.lastIndex).replace(/^\s+/, "");
      const native = !m[2] && !m[3] && n >= 1 && n <= 99 && NATIVE_COUNTERS.some((c) => after.startsWith(c));
      count += native ? nativeSyllables(n) : sinoSyllables(m[1]);
      if (m[2]) count += 1 + m[2].length;                       // 점 + 소수 자리 하나씩
      if (m[3]) count += 3;                                     // 퍼센트
    } else if (m[4]) count += latinSyllables(m[4]);
    else if (m[5]) count += 1;
    else if (m[6]) count += 2;                                  // "5~8" → 오에서팔
  }
  return count;
}

const speakSeconds = (text, sps = SPEAK_SPS) => syllables(text) / sps;
const readSeconds = (text, cps = READ_CPS) => chars(text) / cps;

// ---------- 구체적인 말·걸린 것 ----------

const UNITS = "%|퍼센트|분|초|시간|일|주|개월|달|년|장|개|가지|번|명|배|원|만\\s*원|억|천|화|라운드|회|단계|줄|쪽|살|위|등|판|차|단어|글자|음절|건|곳|권";
const NUMBER_RE = new RegExp(`\\d[\\d,]*(?:\\.\\d+)?(?:\\s*~\\s*\\d[\\d,]*(?:\\.\\d+)?)?\\s*(?:${UNITS})?`, "g");
// "한 번"은 빈말로 쓰일 때가 많아 넣지 않음(원본도 one을 뺐음)
const NATIVE_NUMBER_RE = /(?:두|세|네|다섯|여섯|일곱|여덟|아홉|열|스무|스물)\s*(?:가지|개|번|장|명|시간|달|주|줄|곳|사람|문장|단어|글자|배|라운드|단계|판)/g;
const NAMES = ["클로드", "챗GPT", "챗지피티", "제미나이", "노션", "캔바", "인스타그램", "인스타", "유튜브", "구글", "오픈AI", "퍼플렉시티",
  "픽사베이", "카카오", "네이버", "엑셀", "파워포인트", "슬랙", "미드저니", "힉스필드", "코파일럿", "마이크로소프트", "애플", "삼성"];
const LATIN_NOT_NAMES = new Set(["vs", "ok", "pm", "am"]);
const MONEY_WORDS = ["돈", "요금", "비용", "매출", "월급", "수익", "달러", "무료", "유료", "가격", "구독료", "적자", "흑자"];

function concreteMarkers(text) {
  const found = [];
  (text.match(NUMBER_RE) || []).forEach((x) => found.push(x.trim()));
  (text.match(NATIVE_NUMBER_RE) || []).forEach((x) => found.push(x.trim()));
  (text.match(/[A-Za-z][A-Za-z0-9]+/g) || []).forEach((x) => {
    if (!LATIN_NOT_NAMES.has(x.toLowerCase())) found.push(x);
  });
  NAMES.forEach((n) => { if (text.includes(n) && !found.some((f) => f.includes(n) || n.includes(f))) found.push(n); });
  MONEY_WORDS.forEach((w) => { if (new RegExp(`(^|[\\s'"‘“(])${w}`).test(text)) found.push(w); });
  return [...new Set(found)];
}

// 무언가 걸려 있다는 신호(긴장 말). [이름, 찾는 모양]
const STAKES = [
  ["실수", /실수/], ["틀림", /틀리|틀렸|틀린/], ["잃음", /잃/], ["손해", /손해/], ["날림", /날렸|날린/],
  ["망함", /망했|망친|망쳤/], ["실패", /실패/], ["낭비", /낭비|버렸/], ["아까움", /아깝|아까운/], ["놓침", /놓쳤|놓치/],
  ["빈", /(^|\s)빈(\s|칸|$)/], ["없음", /없/], ["안(부정)", /(^|\s)안\s/], ["않음", /않/], ["못", /(^|\s)못(\s|해|했)/],
  ["말고", /말고|마세요|지\s*마/], ["대신", /대신/], ["아니라", /아니라|아니었|아닌|아니에요/],
  ["하지만", /하지만|그런데|근데|그러나/], ["오히려", /오히려/], ["반전", /반전/], ["의외", /의외/],
  ["처음", /처음|첫/], ["가장", /가장|제일/], ["이미·아직", /이미|아직/], ["뿐", /뿐/],
  ["비밀", /비밀|몰래/], ["아무도", /아무도/], ["몰랐음", /몰랐|모르는|모르면/], ["대결", /대결|맞붙|붙여|(^|[\s\d])vs(\s|$)|(^|\s)VS(\s|$)/i],
  ["이김", /이겼|이긴|졌어요|졌다/], ["빠름·느림", /빨랐|빠른|느렸|느린|빨리/], ["멈춤", /멈추|멈춰|그만/],
  ["위험", /위험|경고|주의/], ["후회", /후회/], ["갈림", /가른|갈랐|갈린/], ["진짜", /진짜|사실은/],
];
function stakeMarkers(text) {
  return STAKES.filter(([, re]) => re.test(text)).map(([name]) => name);
}

// ---------- '쓰지 않는 표현' ----------
// 말투 파일(voice.md)에서 제목에 "쓰지 않"이 들어간 칸(예: "## 쓰지 않는 표현")의 "- " 줄을 읽습니다.
// 줄에 따옴표가 있으면 따옴표 안 표현만, 없으면 줄 전체(콜론 앞까지)를 씁니다. --avoid 파일을 주면 그 파일의 줄을 한 줄에 하나씩 더합니다.
// ○○는 아무 말 자리로 봅니다. 끝의 "다"는 떼어 "사라진다/사라진대요"를 함께 찾습니다.
function phrasesFromSection(text) {
  const lines = text.replace(/^\uFEFF/, "").split(/\r?\n/);
  const out = [];
  let inSection = false;
  for (const line of lines) {
    if (/^\s*(#{1,6}|■)/.test(line)) { inSection = /쓰지\s*않/.test(line); continue; }
    if (!inSection || !/^\s*[-*]\s+\S/.test(line)) continue;
    const quoted = [...line.matchAll(/["“']([^"”']+)["”']/g)].map((m) => m[1].trim());
    if (quoted.length) out.push(...quoted);
    else {
      const body = line.replace(/^\s*[-*]\s+/, "").split(/[:：(]/)[0].trim();
      if (body && body.length <= 30) out.push(body);
    }
  }
  return out;
}
function loadBannedPhrases(avoidFile) {
  const phrases = [];
  try { phrases.push(...phrasesFromSection(fs.readFileSync(VOICE_FILE, "utf8"))); } catch (e) { /* 말투 파일이 없으면 건너뜀 */ }
  if (avoidFile) {
    try {
      fs.readFileSync(avoidFile, "utf8").replace(/^\uFEFF/, "").split(/\r?\n/)
        .map((l) => l.replace(/^\s*[-*]\s+/, "").trim()).filter((l) => l && !l.startsWith("#")).forEach((l) => phrases.push(l));
    } catch (e) { console.error(`'쓰지 않는 표현' 파일을 열지 못했어요: ${avoidFile}`); }
  }
  return [...new Set(phrases)].map((p) => {
    const body = p.replace(/다$/, "")
      .split(/(○○)/)
      .map((part) => (part === "○○" ? "\\S{1,12}?" : part.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/\s+/g, "\\s*")))
      .join("")
      .replace(/낫$/, "(?:낫|나아|나았|나은)");                 // "낫다"는 "나아요·나았어요"로도 씀
    return { phrase: p, re: new RegExp(body) };
  });
}

function bannedHits(text, banned) {
  return banned.filter((b) => b.re.test(text)).map((b) => b.phrase);
}

// ---------- 어절·말 맞추기 ----------

function eojeol(text) {
  return text.split(/[\s/]+/).map((w) => w.replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{N}%]+$/gu, "")).filter(Boolean);
}

// 끝과 처음이 이어지는지 볼 때 쓰는 '내용 말' — 조사를 떼고 두 글자 이상만
const PARTICLES = ["이었어요", "였어요", "에서는", "으로는", "이라면", "이에요", "에서", "에게", "으로", "까지", "부터", "처럼", "보다", "라면",
  "예요", "은", "는", "이", "가", "을", "를", "에", "의", "도", "만", "로", "와", "과", "요"];
const LOOP_STOP = new Set(["그리고", "그래서", "있어요", "했어요", "해요", "하는", "있는", "봤어요", "드려요", "같은", "우리", "저희", "이번", "다음", "정말"]);
function contentWords(text) {
  const out = new Set();
  eojeol(text).forEach((w) => {
    let t = /^[A-Za-z]+$/.test(w) ? w.toLowerCase() : w;
    for (const p of PARTICLES) {
      if (t.length - p.length >= 2 && t.endsWith(p)) { t = t.slice(0, -p.length); break; }
    }
    if ((t.length >= 2 || /^[a-z]{2,}$/.test(t)) && !LOOP_STOP.has(t)) out.add(t);
  });
  return out;
}

module.exports = {
  VOICE_FILE, SPEAK_SPS, READ_CPS, LINE_MAX,
  chars, syllables, speakSeconds, readSeconds,
  concreteMarkers, stakeMarkers, loadBannedPhrases, bannedHits, eojeol, contentWords,
};
