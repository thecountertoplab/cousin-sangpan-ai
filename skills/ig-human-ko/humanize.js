#!/usr/bin/env node
// humanize.js — 초안에서 AI 티(보이지 않는 문자, 기계식 기호, 상투어)를 걷어 내요.
//
// 세 단계를 이 순서로 해요.
//   1. 보이지 않는 문자  키보드로는 칠 수 없는 폭 없는 공백·결합자·방향 표시·BOM·태그 문자를
//                        지우고, 특수 공백은 보통 띄어쓰기로 바꿔요. 이모지 묶음 안의 결합자와,
//                        빈 줄을 띄우려고 혼자 넣은 한글 채움 문자(ㅤ) 줄은 남겨요.
//   2. 기호              줄표(—) → 쉼표, 숫자 사이 짧은 줄표(–) → 물결표(~), 둥근따옴표 → 곧은따옴표,
//                        말줄임표 한 글자(…) → 마침표 세 개, 글머리 점(•) → 하이픈.
//                        가운뎃점(·)은 한국어 정상 문장부호라 그대로 둬요.
//   3. 말 바꾸기         slop-ko.json의 상투어를 쉬운 말로 바꿔요. 명사는 바꾼 뒤 받침에 맞춰
//                        조사(은/는, 이/가, 을/를 …)를 고치고, 조사를 알 수 없는 말이 붙어 있으면
//                        바꾸지 않고 표시만 해요. 링크·@아이디·#해시태그 안은 건드리지 않아요.
// 문장 모양("단순히 A가 아니라 B", 세 개씩 늘어놓기, 해시태그 벽 …)은 고치지 않고 알려만 줘요.
// 문장 모양을 바꾸려면 판단이 필요하니까요.
//
// 쓰는 법
//   node humanize.js 초안.txt                  고친 글을 화면에
//   node humanize.js 초안.txt --report         고친 글 + 바꾼 곳 전부(보고는 stderr로)
//   node humanize.js 초안.txt -o 고친글.txt --report
//   node humanize.js 초안.txt --json
//   type 초안.txt | node humanize.js - --report    (붙여 넣은 글은 - 로)
//   --lexicon 다른목록.json                    목록 파일을 바꿔 쓸 때
//
// 원본 instagram-agent-skill의 humanize.py(Jake Schincariol, MIT)가 보는 원리를 참고해
// 한국어 기준으로 새로 썼습니다. 원본 코드는 옮기지 않았습니다.
// 한계: 형태소 분석 없이 글자 모양으로만 판단해요. 자세한 한계는 SKILL.md에 있어요.

"use strict";

const fs = require("fs");
const K = require("./ko-text.js");

// ---------------------------------------------------------------- 1. 보이지 않는 문자
function parseCp(spec) {
  const parts = spec.split("-").map((p) => parseInt(p.trim().replace(/^U\+/i, ""), 16));
  return parts.length === 2 ? parts : [parts[0], parts[0]];
}

function cpClass(a, b) {
  const h = (n) => "\\u{" + n.toString(16) + "}";
  return a === b ? h(a) : h(a) + "-" + h(b);
}

function passInvisible(text, lex) {
  const hits = [];
  const spacerEntries = (lex.invisible || []).filter((e) => e.action === "spacer");
  const spacerClass = spacerEntries.map((e) => cpClass(...parseCp(e.cp))).join("");
  // 빈 줄 띄우기용 줄(채움 문자와 공백만 있는 줄)은 표시해 두고 남겨요.
  let keptSpacerLines = 0;
  const spacerLineRe = spacerClass ? new RegExp("^[ \\t" + spacerClass + "]*[" + spacerClass + "][ \\t" + spacerClass + "]*$", "u") : null;
  const lines = text.split("\n");
  const keep = new Set();
  lines.forEach((l, i) => {
    if (spacerLineRe && spacerLineRe.test(l)) { keep.add(i); keptSpacerLines++; }
  });

  const out = lines.map((line, i) => {
    if (keep.has(i)) return line;
    for (const e of lex.invisible || []) {
      const [a, b] = parseCp(e.cp);
      const re = new RegExp("[" + cpClass(a, b) + "]", "gu");
      const n = (line.match(re) || []).length;
      if (!n) continue;
      const rep = e.action === "space" ? " " : e.action === "newline" ? "\n" : "";
      line = line.replace(re, rep);
      addHit(hits, e.cp + " " + e.name, n, e.action);
    }
    // 이름 없는 서식 문자(유니코드 Cf)도 보이지 않으니 지워요. 이모지 묶음은 이미 보호돼 있어요.
    const stray = line.match(/\p{Cf}/gu);
    if (stray) {
      addHit(hits, "그 밖의 보이지 않는 서식 문자", stray.length, "delete");
      line = line.replace(/\p{Cf}/gu, "");
    }
    return line;
  });
  if (keptSpacerLines) {
    hits.push({ name: "빈 줄 띄우기용 채움 문자 줄", count: keptSpacerLines, action: "keep" });
  }
  return { text: out.join("\n"), hits };
}

function addHit(hits, name, count, action) {
  const found = hits.find((h) => h.name === name);
  if (found) found.count += count;
  else hits.push({ name, count, action });
}

// ---------------------------------------------------------------- 2. 기호
function passTypographic(text, lex) {
  const hits = [];
  for (const e of lex.typographic || []) {
    const ch = e.from;
    const n = text.split(ch).length - 1;
    if (!n) continue;
    if (ch === "—" || ch === "―") {
      text = text.replace(new RegExp("[ \\t]*" + ch + "+[ \\t]*", "g"), ", ");
      hits.push({ name: ch + " " + e.name, count: n, to: "쉼표(, )" });
    } else if (ch === "–") {
      text = text.replace(/(\d)[ \t]*–[ \t]*(?=\d)/g, "$1~");
      text = text.replace(/[ \t]+–[ \t]+/g, ", ");
      text = text.split("–").join("-");
      hits.push({ name: ch + " " + e.name, count: n, to: "숫자 사이는 ~, 나머지는 쉼표나 -" });
    } else if (ch === "…") {
      text = text.replace(/…+/g, "...");
      hits.push({ name: ch + " " + e.name, count: n, to: "..." });
    } else {
      text = text.split(ch).join(e.to);
      hits.push({ name: ch + " " + e.name, count: n, to: e.to });
    }
  }
  // 줄표가 쉼표가 되면서 생긴 어색한 문장부호를 정리해요.
  text = text.replace(/(?:,[ \t]*){2,}/g, ", ");
  text = text.replace(/,[ \t]*([,.;:!?])/g, "$1");
  text = text.replace(/,[ \t]*(?=\n|$)/g, "");
  text = text.replace(/(^|\n)[ \t]*,[ \t]*/g, "$1");
  // 끝난 문장 뒤의 쉼표("줍니다, 그리고")는 마침표로 바꿔 문장을 나눠요.
  text = text.replace(K.ENDED_COMMA_RE, "$1. ");
  return { text, hits };
}

// ---------------------------------------------------------------- 3. 말 바꾸기
// '여러'처럼 앞에 정도 부사를 받을 수 없는 말로 바꿀 때 살피는 정도 부사
const DEGREE = new Set(["정말", "매우", "아주", "너무", "꽤", "더", "가장", "제일", "참", "굉장히", "엄청", "진짜", "무척", "상당히", "훨씬", "되게", "완전"]);

function passLexical(text, lex, isFormal) {
  const hits = [];
  const skipped = [];
  const entries = K.allEntries(lex);
  const lineEntries = entries.filter((e) => e.kind === "한줄");
  const changeEntries = entries.filter((e) => e.kind !== "한줄" && e.kind !== "표시");
  const flagEntries = entries.filter((e) => e.kind === "표시");

  const lines = text.split("\n");
  const outLines = [];

  lines.forEach((line, idx) => {
    const lineNo = idx + 1;
    // 3-1. 그 말만으로 된 줄은 통째로 지워요.
    const norm = K.normalizeLine(line);
    const whole = norm && lineEntries.find((e) => K.normalizeLine(e.find) === norm);
    if (whole) {
      hits.push({ line: lineNo, find: whole.find, from: line.trim(), to: "(줄 지움)", family: whole.family });
      outLines.push(null);
      return;
    }
    for (const e of lineEntries) {
      const re = K.entryRegex(e.find);
      let m;
      while ((m = re.exec(line))) {
        if (K.isHangul(line[m.index - 1])) continue;
        skipped.push({ line: lineNo, find: e.find, text: m[0], reason: "다른 말과 한 줄에 섞여 있어 자동으로 안 지움. 그 부분만 직접 빼 보세요." });
      }
    }

    // 3-2. 목록의 말 바꾸기(긴 말부터)
    for (const e of changeEntries) {
      const re = K.entryRegex(e.find);
      let out = "";
      let last = 0;
      let m;
      while ((m = re.exec(line))) {
        const s = m.index;
        const en = s + m[0].length;
        if (!K.boundaryOk(e, line, s, en)) continue;
        if (e.determiner) {
          const prev = line.slice(0, s).trimEnd().split(/\s+/).pop() || "";
          if (DEGREE.has(prev) || /[이가]$/.test(prev)) {
            skipped.push({ line: lineNo, find: e.find, text: prev + " " + m[0], reason: "앞말과 이어진 서술일 수 있어 자동으로 안 바꿈(예: 기능이 다양한 앱). '" + e.replace + "'로 바꿔도 되는지 직접 보세요." });
            continue;
          }
        }
        if (e.to_haeyo && isFormal) {
          skipped.push({ line: lineNo, find: e.find, text: m[0], reason: "글이 합니다체라 말투가 섞이지 않게 자동으로 안 바꿈(바꿀 말: " + e.replace + ")" });
          continue;
        }
        let consumed = 0;
        let tail = "";
        if (e.kind === "명사") {
          const r = K.resolveNounTail(line.slice(en), e.replace);
          if (!r.ok) {
            skipped.push({ line: lineNo, find: e.find, text: m[0] + line.slice(en, en + 3), reason: r.reason });
            continue;
          }
          consumed = r.consumed;
          tail = r.tail;
        }
        const from = m[0] + line.slice(en, en + consumed);
        const to = e.replace + tail;
        out += line.slice(last, s) + to;
        last = en + consumed;
        re.lastIndex = last;
        hits.push({ line: lineNo, find: e.find, from, to: to || "(지움)", family: e.family, josa: consumed && from.slice(m[0].length) !== tail ? from.slice(m[0].length) + "→" + tail : undefined });
      }
      if (last > 0) line = out + line.slice(last);
    }

    // 3-3. 표시만 하는 말
    for (const e of flagEntries) {
      const re = K.entryRegex(e.find);
      let m;
      while ((m = re.exec(line))) {
        if (K.isHangul(line[m.index - 1])) continue;
        skipped.push({ line: lineNo, find: e.find, text: m[0], reason: e.hint || "표시만 함" });
      }
    }
    outLines.push(line);
  });

  // 지운 줄을 빼고, 지우고 남은 띄어쓰기·문장부호를 정리해요.
  let result = outLines.filter((l) => l !== null).join("\n");
  result = result.replace(/[ \t]{2,}/g, " ");
  result = result.replace(/(^|\n)[ \t]*(?:[,.;:]+[ \t]*)+/g, "$1");
  result = result.replace(/(^|\n) (?=\S)/g, "$1");
  result = result.replace(/[ \t]+([,.;:!?])/g, "$1");
  result = result.replace(/,[ \t]*([,.;:!?])/g, "$1");
  result = result.replace(/\.\.\./g, "\u0002");
  result = result.replace(/\.[ \t]*\.+/g, ".");
  result = result.replace(/([!?])[ \t]*\./g, "$1");
  result = result.replace(/\u0002/g, "...");
  result = result.replace(/(^|\n)[ \t]+(?=\n|$)/g, "$1");
  result = result.replace(/\n{3,}/g, "\n\n");
  return { text: result, hits, skipped };
}

// ---------------------------------------------------------------- 전체
function humanize(raw, lex) {
  const reg = K.register(raw);
  const saved = K.protect(raw.replace(/\r\n?/g, "\n"));
  let text = saved.text;
  const inv = passInvisible(text, lex);
  text = inv.text;
  const typo = passTypographic(text, lex);
  text = typo.text;
  const lexi = passLexical(text, lex, reg.isFormal);
  text = K.restore(lexi.text, saved);
  text = text.replace(/^\s+|\s+$/g, "") + "\n";
  return {
    text,
    report: {
      register: reg.isFormal ? "합니다체" : "해요체(또는 섞임)",
      invisible: inv.hits,
      typographic: typo.hits,
      lexical: lexi.hits,
      skipped: lexi.skipped,
      structures: K.scanStructures(text, lex),
    },
  };
}

// ---------------------------------------------------------------- 보고
function renderReport(r, out) {
  const p = (s) => out.write(s + "\n");
  const head = (t) => { p(""); p(t); p("-".repeat(Math.max(20, t.length * 2))); };
  const total = r.invisible.filter((h) => h.action !== "keep").reduce((a, h) => a + h.count, 0)
    + r.typographic.reduce((a, h) => a + h.count, 0)
    + r.lexical.length;

  head("AI 말투 지우기 보고");
  p("고친 곳 " + total + "군데 · 표시만 한 말 " + r.skipped.length + "군데 · 직접 고칠 문장 모양 " + r.structures.length + "가지");
  p("글 말투: " + r.register + " (합니다체 글에서는 해요체로 바꾸는 항목을 건너뛰어요)");

  if (r.invisible.length) {
    head("1. 보이지 않는 문자");
    for (const h of r.invisible) {
      const act = { delete: "지움", space: "띄어쓰기로", newline: "줄바꿈으로", spacer: "지움", keep: "남김" }[h.action] || h.action;
      p("  " + String(h.count).padStart(3) + "개  " + h.name + "  → " + act);
    }
  }
  if (r.typographic.length) {
    head("2. 기호");
    for (const h of r.typographic) p("  " + String(h.count).padStart(3) + "개  " + h.name + "  → " + h.to);
  }
  if (r.lexical.length) {
    head("3. 바꾼 말 (줄 번호는 고치기 전 글 기준)");
    for (const h of r.lexical) {
      p("  " + String(h.line).padStart(3) + "줄  \"" + h.from + "\" → \"" + h.to + "\"   [" + h.family + "]" + (h.josa ? "  조사 " + h.josa : ""));
    }
  }
  if (r.skipped.length) {
    head("4. 표시만 한 말 (자동으로 안 바꿈 — 직접 보고 고치세요)");
    for (const h of r.skipped) p("  " + String(h.line).padStart(3) + "줄  \"" + h.text + "\"  " + h.reason);
  }
  if (r.structures.length) {
    head("5. 문장 모양 (자동으로 안 고침 — 직접 다시 쓰세요)");
    for (const h of r.structures) {
      const where = h.lines && h.lines.length ? "  (고친 글 " + h.lines.slice(0, 8).join("·") + "줄)" : "";
      p("  " + String(h.count).padStart(3) + "번  " + h.name + where);
      p("         " + h.fix);
    }
  }
  if (!total && !r.skipped.length && !r.structures.length) {
    head("깨끗해요");
    p("  걷어 낼 것이 없어요.");
  }
  p("");
}

// ---------------------------------------------------------------- 실행
function parseArgs(argv) {
  const a = { input: "-", out: null, report: false, json: false, lexicon: null };
  const rest = [];
  for (let i = 0; i < argv.length; i++) {
    const x = argv[i];
    if (x === "-o" || x === "--out") a.out = argv[++i];
    else if (x === "--report") a.report = true;
    else if (x === "--json") a.json = true;
    else if (x === "--lexicon") a.lexicon = argv[++i];
    else if (x === "-h" || x === "--help") a.help = true;
    else rest.push(x);
  }
  if (rest.length) a.input = rest[0];
  return a;
}

function main() {
  const args = parseArgs(process.argv.slice(2));
  if (args.help) {
    process.stdout.write("쓰는 법: node humanize.js 초안.txt [-o 고친글.txt] [--report] [--json] [--lexicon 목록.json]\n");
    return;
  }
  let raw, lex;
  try {
    raw = K.readInput(args.input);
    lex = K.loadLexicon(args.lexicon);
  } catch (err) {
    process.stderr.write("파일을 읽지 못했어요: " + err.message + "\n");
    process.exitCode = 2;
    return;
  }
  const { text, report } = humanize(raw, lex);

  if (args.json) {
    process.stdout.write(JSON.stringify({ text, report }, null, 2) + "\n");
    return;
  }
  if (args.out) {
    fs.writeFileSync(args.out, text, "utf8");
    process.stderr.write("고친 글을 저장했어요: " + args.out + "\n");
  } else {
    process.stdout.write(text);
  }
  if (args.report) renderReport(report, process.stderr);
}

if (require.main === module) main();

module.exports = { humanize };
