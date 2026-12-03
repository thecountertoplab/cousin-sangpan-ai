#!/usr/bin/env python3
"""
상판연구소(상판·싱크볼·수전 전문 + 타일·도어 협업) 30초 세로형 인스타 릴스 에디토리얼 렌더러 V4 (1080x1920, 30fps)

AI 티·캡슐 테두리·원형 버튼·네온 HUD·우측 상단 깜빡임·느릿한 텐션 완전 제거:
- 5가지 미니멀 매거진 레이아웃 (상판연구소 실제 브랜드 톤 + 인기 인테리어 릴스):
  1) hero_fullbleed   : 9:16 풀블리드 패닝 + 정갈한 화이트 2줄 타이틀 + 타이트 반투명 자막
  2) ivory_split      : 웜 아이보리(#F6F2EA) 매거진 전·후 분할 + 투톤 헤드라인 (캡슐 테두리 제거)
  3) fullbleed_wipe   : 9:16 풀블리드 전·후 슬라이드 와이프(좌측 상단 단일 배지) + 무테두리 프로스트 번호 카드
  4) fullbleed_detail : 9:16 풀블리드 디테일 패닝 + 라운드 BEFORE 인셋 비교
  5) editorial_outro  : 상판연구소 매거진 스타일 아이보리 요약표(3~4행 자동 간격) + 무테두리 소프트 샌드 문의 블록
- 음성: Supertone Supertonic-3 빠릿빠릿한 한국어 남성 크리에이터 보이스(기본 M3, M1~M5 지원)
- BGM: 122 BPM 경쾌하고 깔끔한 모던 라이프스타일 어쿠스틱 플럭 그루브
- 100% 자체 코드 렌더링 (외부 AI 영상 도구 및 유료 크레딧 미사용)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import subprocess
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

try:
    import pillow_heif  # type: ignore

    pillow_heif.register_heif_opener()
except Exception:
    pass

W, H = 1080, 1920
FPS = 30
TRANSITION_FRAMES = 4  # 0.13s 빠릿하고 매끄러운 전환

SKILL_DIR = Path(__file__).resolve().parent.parent
DEFAULT_FONT_DIR = SKILL_DIR / "fonts"

# 상판연구소 Warm Minimal Magazine Palette (테두리·네온·골드캡슐 없음)
IVORY_BG = (246, 242, 234)        # #F6F2EA
SAND_BOX = (233, 226, 213)        # #E9E2D5
HAIRLINE = (222, 214, 201)        # #DED6C9
ESPRESSO = (32, 27, 23)           # #201B17
CARAMEL = (138, 86, 50)           # #8A5632
TAUPE = (122, 111, 99)            # #7A6F63
FROST_IVORY = (250, 247, 242)     # #FAF7F2
DARK_PILL = (24, 20, 17)          # #181411
WHITE = (255, 255, 255)

_PHOTO_CACHE: dict[tuple[str, bool], Image.Image] = {}


def find_font(font_dir: Path, name: str) -> str:
    repo_font_dir = SKILL_DIR.parent.parent / "fonts"
    candidates = [
        font_dir / name,
        DEFAULT_FONT_DIR / name,
        repo_font_dir / name,
        Path("/home/antigravity/thecountertoplab/cousin-sangpan-ai/fonts") / name,
        Path.home() / ".local" / "share" / "fonts" / name,
        Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"),
        Path("/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf"),
    ]
    for p in candidates:
        if p.is_file():
            return str(p)
    raise FileNotFoundError(f"폰트를 찾을 수 없습니다: {name} (검색 위치: {font_dir})")


def ffprobe_duration(path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ]
    )
    return float(out.decode().strip())


def resolve_photo_path(photo_dir: Path, name: str) -> Path:
    raw = Path(name)
    if raw.is_file():
        return raw
    direct = photo_dir / name
    if direct.is_file():
        return direct
    if "_" in name:
        alt = photo_dir / name.split("_", 1)[1]
        if alt.is_file():
            return alt
    matches = sorted(photo_dir.glob(f"*{name}"))
    if matches:
        return matches[0]
    rmatches = sorted(photo_dir.rglob(f"*{raw.name}"))
    if rmatches:
        return rmatches[0]
    raise FileNotFoundError(f"사진 파일을 찾을 수 없습니다: {name} (폴더: {photo_dir})")


def load_photo(photo_dir: Path, name: str, is_after: bool = False) -> Image.Image:
    key = (str(photo_dir / name), is_after)
    if key not in _PHOTO_CACHE:
        path = resolve_photo_path(photo_dir, name)
        try:
            im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
        except Exception as exc:
            if path.suffix.lower() in (".heic", ".heif"):
                raise RuntimeError(
                    f"아이폰 HEIC 사진({path.name})을 열 수 없습니다. "
                    "JPG로 저장하거나 `pip install pillow-heif`를 설치해 주세요."
                ) from exc
            raise
        im.thumbnail((2400, 2400), Image.Resampling.LANCZOS)
        if is_after:
            im = ImageEnhance.Brightness(im).enhance(1.04)
            im = ImageEnhance.Contrast(im).enhance(1.06)
            im = ImageEnhance.Color(im).enhance(1.05)
        else:
            im = ImageEnhance.Brightness(im).enhance(0.95)
            im = ImageEnhance.Contrast(im).enhance(1.04)
            im = ImageEnhance.Color(im).enhance(0.92)
        _PHOTO_CACHE[key] = im
    return _PHOTO_CACHE[key]


def ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 0.5 - 0.5 * math.cos(math.pi * t)


def ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def crop_pan_zoom(
    im: Image.Image,
    tw: int,
    th: int,
    prog: float,
    pan_x0: float = 0.5,
    pan_x1: float = 0.5,
    pan_y0: float = 0.5,
    pan_y1: float = 0.5,
    z0: float = 1.00,
    z1: float = 1.05,
) -> Image.Image:
    e = ease_in_out(prog)
    zoom = z0 + (z1 - z0) * e
    fx = pan_x0 + (pan_x1 - pan_x0) * e
    fy = pan_y0 + (pan_y1 - pan_y0) * e

    iw, ih = im.size
    target_ar = tw / th
    im_ar = iw / ih

    if im_ar > target_ar:
        crop_h = ih / zoom
        crop_w = crop_h * target_ar
    else:
        crop_w = iw / zoom
        crop_h = crop_w / target_ar

    cx = iw * fx
    cy = ih * fy
    x0 = max(0.0, min(iw - crop_w, cx - crop_w / 2.0))
    y0 = max(0.0, min(ih - crop_h, cy - crop_h / 2.0))
    return im.crop((x0, y0, x0 + crop_w, y0 + crop_h)).resize((tw, th), Image.Resampling.BICUBIC)


def paste_rounded(
    canvas: Image.Image,
    im: Image.Image,
    pos: tuple[int, int],
    radius: int = 16,
    shadow_alpha: int = 38,
) -> None:
    x, y = pos
    tw, th = im.size
    if shadow_alpha > 0:
        sh = Image.new("RGBA", (tw + 24, th + 24), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sh)
        sd.rounded_rectangle([12, 16, tw + 12, th + 16], radius=radius, fill=(24, 18, 14, shadow_alpha))
        sh = sh.filter(ImageFilter.GaussianBlur(9))
        canvas.alpha_composite(sh, (x - 12, y - 8))

    mask = Image.new("L", (tw, th), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, tw, th], radius=radius, fill=255)
    rgba = im.convert("RGBA")
    rgba.putalpha(mask)
    canvas.alpha_composite(rgba, (x, y))


def add_vertical_gradient(
    canvas: Image.Image,
    y0: int,
    y1: int,
    rgb: tuple[int, int, int],
    a0: int,
    a1: int,
) -> None:
    h = max(1, y1 - y0)
    arr = np.zeros((h, W, 4), dtype=np.uint8)
    arr[:, :, 0] = rgb[0]
    arr[:, :, 1] = rgb[1]
    arr[:, :, 2] = rgb[2]
    arr[:, :, 3] = np.linspace(a0, a1, h).astype(np.uint8)[:, None]
    canvas.alpha_composite(Image.fromarray(arr, mode="RGBA"), (0, y0))


def synthesize_tts_clips(scenes: list[dict], work_dir: Path, voice_cfg: dict) -> list[float]:
    """Supertone Supertonic-3 빠릿한 남성 크리에이터 보이스(기본 M3) 우선 사용, 미설치 시 edge-tts 폴백."""
    work_dir.mkdir(parents=True, exist_ok=True)
    engine = str(voice_cfg.get("engine") or "supertonic").lower()
    voice_name = str(voice_cfg.get("voice") or "M3")
    speed = float(voice_cfg.get("speed", 1.24))
    steps = int(voice_cfg.get("steps", 16))
    default_pad = float(voice_cfg.get("pad_sec", 0.06))

    use_supertonic = False
    st_tts = None
    st_style = None
    if engine == "supertonic":
        try:
            from supertonic import TTS
            st_tts = TTS(auto_download=True)
            st_style = st_tts.get_voice_style(voice_name)
            use_supertonic = True
        except Exception as exc:
            print(f"[warn] supertonic 로드 실패({exc}), edge-tts 폴백 사용")

    async def _edge_one(text: str, dst: Path, rate: str, pitch: str):
        import edge_tts
        comm = edge_tts.Communicate(text, voice=voice_cfg.get("edge_voice", "ko-KR-HyunsuMultilingualNeural"), rate=rate, pitch=pitch)
        await comm.save(str(dst))

    durations: list[float] = []
    for s in scenes:
        sid = int(s["id"])
        raw_path = work_dir / f"tts_{sid:02d}_raw.wav"
        proc_wav = work_dir / f"tts_{sid:02d}.wav"
        pad_dur = float(s.get("pad", default_pad))
        s_speed = float(s.get("speed", speed))

        if use_supertonic:
            wav, _ = st_tts.synthesize(s["tts"], voice_style=st_style, lang="ko", total_steps=steps, speed=s_speed)
            st_tts.save_audio(wav, str(raw_path))
            # 빠릿하고 또렷한 숏폼 보이스 EQ (탁한 저음 정리 + 3.2kHz 또렷함 + 타이트 컴프레서)
            af = (
                "aresample=44100,"
                "silenceremove=start_periods=1:start_threshold=-40dB:detection=peak,"
                "areverse,silenceremove=start_periods=1:start_threshold=-40dB:detection=peak,areverse,"
                "highpass=f=108,"
                "equalizer=f=3200:t=q:w=1.3:g=2.4,"
                "acompressor=threshold=-15dB:ratio=3.0:attack=4:release=55,"
                f"apad=pad_dur={pad_dur:.3f}"
            )
        else:
            raw_path = work_dir / f"tts_{sid:02d}_raw.mp3"
            asyncio.run(_edge_one(s["tts"], raw_path, str(voice_cfg.get("rate", "+18%")), str(voice_cfg.get("pitch", "+0Hz"))))
            af = (
                "aresample=44100,"
                "silenceremove=start_periods=1:start_threshold=-40dB:detection=peak,"
                "areverse,silenceremove=start_periods=1:start_threshold=-40dB:detection=peak,areverse,"
                "highpass=f=105,equalizer=f=3100:t=q:w=1.3:g=2.2,"
                "acompressor=threshold=-15dB:ratio=2.8:attack=5:release=60,"
                f"apad=pad_dur={pad_dur:.3f}"
            )

        subprocess.check_call(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-i",
                str(raw_path),
                "-af",
                af,
                "-ar",
                "44100",
                "-ac",
                "2",
                str(proc_wav),
            ]
        )
        durations.append(ffprobe_duration(proc_wav))
    return durations


def generate_upbeat_reels_bgm(total_sec: float, out_wav: Path) -> None:
    """122 BPM 경쾌하고 깔끔한 모던 라이프스타일 어쿠스틱 플럭 그루브 BGM (빠릿한 릴스 템포)."""
    sr = 44100
    n = int(total_sec * sr)
    audio = np.zeros(n, dtype=np.float64)

    bpm = 122.0
    beat_sec = 60.0 / bpm
    eighth_sec = beat_sec / 2.0

    # 밝고 세련된 코드 진행 (Fmaj7 - G6 - Em7 - Am7, 각 4박자 = 약 1.97초)
    chords = [
        [174.61, 220.00, 261.63, 329.63, 440.00],
        [196.00, 246.94, 293.66, 329.63, 493.88],
        [164.81, 196.00, 246.94, 293.66, 392.00],
        [220.00, 261.63, 329.63, 392.00, 523.25],
    ]

    # 경쾌한 8분음표 리듬 플럭 패턴
    total_eighths = int(math.ceil(total_sec / eighth_sec))
    pluck_pattern = [1, 0, 1, 1, 0, 1, 1, 0]
    for e_idx in range(total_eighths):
        bar = e_idx // 8
        step = e_idx % 8
        if not pluck_pattern[step]:
            continue
        pos = int(e_idx * eighth_sec * sr)
        plen = min(int(0.36 * sr), n - pos)
        if plen <= 0:
            break
        pt = np.linspace(0, plen / sr, plen, endpoint=False)
        chord = chords[bar % len(chords)]
        env = (1.0 - np.exp(-pt * 70.0)) * np.exp(-pt * 7.5)
        sig = np.zeros(plen, dtype=np.float64)
        notes = chord[:4] if step in (0, 3) else chord[1:5]
        for i, f in enumerate(notes):
            amp = 0.20 if i == 0 else 0.13
            sig += amp * (np.sin(2 * np.pi * f * pt) + 0.22 * np.sin(2 * np.pi * f * 2 * pt) * np.exp(-pt * 10.0))
        audio[pos : pos + plen] += sig * env

    # 깔끔한 122 BPM 킥 + 소프트 핑거스냅 리듬
    for b in range(int(total_sec / beat_sec)):
        pos = int(b * beat_sec * sr)
        plen = min(int(0.075 * sr), n - pos)
        if plen <= 0:
            break
        pt = np.linspace(0, plen / sr, plen, endpoint=False)
        if b % 2 == 0:
            fe = 115 * np.exp(-pt * 42) + 52
            p = 0.24 * np.sin(2 * np.pi * np.cumsum(fe) / sr) * np.exp(-pt * 30)
        else:
            # 경쾌한 핑거스냅 느낌의 짧은 미드-하이 타격
            rng = np.random.default_rng(b + 31)
            snap_noise = rng.standard_normal(plen) * np.exp(-pt * 95)
            snap_body = np.sin(2 * np.pi * 1650 * pt) * np.exp(-pt * 110)
            p = 0.055 * snap_noise + 0.045 * snap_body
        audio[pos : pos + plen] += p

    audio = (audio / (np.max(np.abs(audio)) + 1e-9)) * 0.135
    fade_in = min(int(0.35 * sr), n)
    fade_out = min(int(0.90 * sr), n)
    audio[:fade_in] *= np.linspace(0, 1, fade_in)
    audio[-fade_out:] *= np.linspace(1, 0, fade_out)

    pcm = np.clip(audio * 32767, -32768, 32767).astype(np.int16)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(np.column_stack((pcm, pcm)).ravel().tobytes())


def mix_audio(scenes: list[dict], durations: list[float], work_dir: Path, out_aac: Path, no_bgm: bool = False) -> float:
    concat_txt = work_dir / "concat.txt"
    with open(concat_txt, "w", encoding="utf-8") as f:
        for s in scenes:
            sid = int(s["id"])
            f.write(f"file '{(work_dir / f'tts_{sid:02d}.wav').resolve()}'\n")
    voice_wav = work_dir / "voice_full.wav"
    subprocess.check_call(
        ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(voice_wav)]
    )
    total_sec = ffprobe_duration(voice_wav)
    if no_bgm:
        subprocess.check_call(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(voice_wav),
                "-af", "volume=1.18,alimiter=limit=0.95",
                "-c:a", "aac", "-b:a", "192k",
                str(out_aac),
            ]
        )
        return total_sec
    bgm_wav = work_dir / "bgm_upbeat.wav"
    generate_upbeat_reels_bgm(total_sec, bgm_wav)
    subprocess.check_call(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(voice_wav),
            "-i",
            str(bgm_wav),
            "-filter_complex",
            "[0:a]volume=1.32[v];[1:a]volume=0.36[b];[v][b]amix=inputs=2:duration=first:dropout_transition=2,dynaudnorm=f=120:g=11[a]",
            "-map",
            "[a]",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            str(out_aac),
        ]
    )
    return total_sec


def draw_soft_text(draw, x: int, y: int, text: str, font, fill=(255, 255, 255, 255), shadow_a: int = 105):
    if shadow_a > 0:
        draw.text((x, y + 3), text, font=font, fill=(18, 14, 11, shadow_a))
    draw.text((x, y), text, font=font, fill=fill)


def draw_centered_text(draw, cx: int, y: int, text: str, font, fill, shadow_a: int = 105):
    tw = draw.textlength(text, font=font)
    draw_soft_text(draw, int(cx - tw / 2), y, text, font, fill=fill, shadow_a=shadow_a)


def draw_capcut_subtitle(canvas: Image.Image, lines: list[str], y_start: int, font, on_ivory: bool = False) -> None:
    """image_8.png 스타일 — 두꺼운 테두리 없이 각 줄에 타이트하게 감싸는 깔끔한 릴스 자막."""
    ov = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(ov, "RGBA")
    line_gap = 10
    cur_y = y_start
    for ln in lines:
        if not ln:
            continue
        bb = draw.textbbox((0, 0), ln, font=font)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        if on_ivory:
            draw.text((int((W - tw) / 2), cur_y), ln, font=font, fill=(*ESPRESSO, 255))
            cur_y += th + 16
        else:
            px, py = 20, 9
            x0 = int((W - tw) / 2 - px)
            y0 = cur_y
            draw.rounded_rectangle(
                [x0, y0, x0 + tw + px * 2, y0 + th + py * 2],
                radius=8,
                fill=(*DARK_PILL, 162),
            )
            draw.text((x0 + px, y0 + py - bb[1]), ln, font=font, fill=(255, 255, 255, 252))
            cur_y += th + py * 2 + line_gap
    canvas.alpha_composite(ov)


def draw_flat_tag(draw, x: int, y: int, label: str, font, is_after: bool, align_right: bool = False):
    """테두리·원형 캡슐 없는 미니멀 플랫 에디토리얼 라벨."""
    bg = (*CARAMEL, 228) if is_after else (*ESPRESSO, 212)
    bb = draw.textbbox((0, 0), label, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    px, py = 16, 7
    bw, bh = tw + px * 2, th + py * 2
    bx = (x - bw) if align_right else x
    draw.rounded_rectangle([bx, y, bx + bw, y + bh], radius=5, fill=bg)
    draw.text((bx + px, y + py - bb[1]), label, font=font, fill=(255, 255, 255, 255))


def draw_frosted_number_card(
    canvas: Image.Image,
    num: str,
    title: str,
    sub: str,
    y_top: int,
    alpha_f: float,
    font_num,
    font_title,
    font_sub,
) -> None:
    """image_6.png 스타일 — 테두리 없는 부드러운 반투명 아이보리 카드 + 상단 번호."""
    if alpha_f <= 0.01:
        return
    card_w = 820
    card_h = 158
    x0 = (W - card_w) // 2
    dy = int((1.0 - alpha_f) * 16)
    cy0 = y_top + dy

    ov = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(ov, "RGBA")
    draw.rounded_rectangle(
        [x0 + 3, cy0 + 7, x0 + card_w + 3, cy0 + card_h + 7],
        radius=18,
        fill=(24, 18, 14, int(40 * alpha_f)),
    )
    draw.rounded_rectangle(
        [x0, cy0, x0 + card_w, cy0 + card_h],
        radius=18,
        fill=(*FROST_IVORY, int(234 * alpha_f)),
    )

    # 카드 상단 중앙 원형 번호 배지 (무테두리)
    r = 30
    bx, by = W // 2, cy0
    draw.ellipse([bx - r, by - r, bx + r, by + r], fill=(*CARAMEL, int(248 * alpha_f)))
    nb = draw.textbbox((0, 0), num, font=font_num)
    nw, nh = nb[2] - nb[0], nb[3] - nb[1]
    draw.text((bx - nw // 2, by - nh // 2 - nb[1]), num, font=font_num, fill=(255, 255, 255, int(255 * alpha_f)))

    draw_centered_text(draw, W // 2, cy0 + 46, title, font_title, fill=(*ESPRESSO, int(255 * alpha_f)), shadow_a=0)
    draw_centered_text(draw, W // 2, cy0 + 100, sub, font_sub, fill=(*CARAMEL, int(255 * alpha_f)), shadow_a=0)
    canvas.alpha_composite(ov)


def draw_before_inset(
    canvas: Image.Image,
    photo_dir: Path,
    inset_cfg: dict,
    prog: float,
    font_tag,
    font_cap,
) -> None:
    """풀블리드 AFTER 화면 위 BEFORE 비교 썸네일 (테두리 없이 깔끔한 그림자 처리)."""
    t0 = float(inset_cfg.get("t0", 0.06))
    if prog < t0:
        return
    ease = ease_out_cubic(min(1.0, (prog - t0) / 0.14))
    iw, ih = int(inset_cfg.get("w", 384)), int(inset_cfg.get("h", 252))
    ix = int(inset_cfg.get("x", 54))
    iy = int(inset_cfg.get("y", 970)) + int((1.0 - ease) * 18)

    im_b = load_photo(photo_dir, inset_cfg["img"], is_after=False)
    crop = crop_pan_zoom(
        im_b, iw, ih, prog,
        pan_x0=float(inset_cfg.get("fx", 0.5)),
        pan_x1=float(inset_cfg.get("fx", 0.5)),
        pan_y0=float(inset_cfg.get("fy", 0.5)),
        pan_y1=float(inset_cfg.get("fy", 0.5)),
        z0=float(inset_cfg.get("zoom", 1.15)),
        z1=float(inset_cfg.get("zoom", 1.15)) + 0.03,
    )
    paste_rounded(canvas, crop, (ix, iy), radius=14, shadow_alpha=int(70 * ease))

    ov = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(ov, "RGBA")
    draw_flat_tag(draw, ix + 12, iy + 12, "BEFORE 시공 전", font_tag, is_after=False)
    if inset_cfg.get("label"):
        lbl = inset_cfg["label"]
        bb = draw.textbbox((0, 0), lbl, font=font_cap)
        lw, lh = bb[2] - bb[0], bb[3] - bb[1]
        draw.rounded_rectangle([ix + 12, iy + ih - lh - 20, ix + 12 + lw + 20, iy + ih - 10], radius=5, fill=(*DARK_PILL, 185))
        draw.text((ix + 22, iy + ih - lh - 15 - bb[1]), lbl, font=font_cap, fill=(255, 255, 255, 245))
    canvas.alpha_composite(ov)


def render_scene_frame(s: dict, prog: float, photo_dir: Path, fonts: dict) -> Image.Image:
    mode = s["mode"]
    canvas = Image.new("RGBA", (W, H), (*IVORY_BG, 255))

    cur_lines = []
    if s.get("beats"):
        cur_beat = s["beats"][-1]
        for b in s["beats"]:
            if b[0] <= prog < b[1]:
                cur_beat = b
                break
        cur_lines = [x for x in cur_beat[2:] if x]

    if mode == "hero_fullbleed":
        im = load_photo(photo_dir, s["img"], is_after=bool(s.get("is_after", True)))
        bg = crop_pan_zoom(
            im, W, H, prog,
            pan_x0=float(s.get("pan_x0", 0.36)), pan_x1=float(s.get("pan_x1", 0.62)),
            pan_y0=float(s.get("pan_y0", 0.48)), pan_y1=float(s.get("pan_y1", 0.48)),
            z0=float(s.get("z0", 1.02)), z1=float(s.get("z1", 1.09)),
        )
        canvas.paste(bg, (0, 0))
        add_vertical_gradient(canvas, 0, 660, (20, 16, 13), 175, 0)
        add_vertical_gradient(canvas, 1180, H, (20, 16, 13), 0, 175)

        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(ov, "RGBA")
        if s.get("eyebrow"):
            draw_centered_text(draw, W // 2, 290, s["eyebrow"], fonts["eyebrow_hero"], fill=(255, 250, 244, 232), shadow_a=90)
        title_lines = s.get("title_lines") or [s.get("title", "")]
        ty = 342
        for tl in title_lines:
            draw_centered_text(draw, W // 2, ty, tl, fonts["hero_title"], fill=(255, 255, 255, 255), shadow_a=120)
            ty += 80
        if s.get("brand"):
            draw_centered_text(draw, W // 2, 1515, s["brand"], fonts["brand_subtle"], fill=(255, 255, 255, 165), shadow_a=60)
        canvas.alpha_composite(ov)
        if cur_lines:
            draw_capcut_subtitle(canvas, cur_lines, 1300, fonts["sub"], on_ivory=False)

    elif mode == "ivory_split":
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(ov, "RGBA")
        if s.get("eyebrow"):
            draw_centered_text(draw, W // 2, 238, s["eyebrow"], fonts["eyebrow_ivory"], fill=(*TAUPE, 255), shadow_a=0)
            draw.line([(W // 2 - 36, 274), (W // 2 + 36, 274)], fill=(*CARAMEL, 120), width=2)
        if s.get("head1"):
            draw_centered_text(draw, W // 2, 292, s["head1"], fonts["ivory_head"], fill=(*ESPRESSO, 255), shadow_a=0)
        if s.get("head2"):
            draw_centered_text(draw, W // 2, 354, s["head2"], fonts["ivory_head"], fill=(*CARAMEL, 255), shadow_a=0)
        canvas.alpha_composite(ov)

        pw, ph = 972, 392
        px = (W - pw) // 2
        y_top, y_bot = 432, 842
        im_top = load_photo(photo_dir, s["top_img"], is_after=False)
        im_bot = load_photo(photo_dir, s["bot_img"], is_after=True)
        paste_rounded(canvas, crop_pan_zoom(im_top, pw, ph, prog, 0.5, 0.5, 0.48, 0.48, 1.00, 1.03), (px, y_top), radius=16, shadow_alpha=32)
        paste_rounded(canvas, crop_pan_zoom(im_bot, pw, ph, prog, 0.5, 0.5, 0.50, 0.50, 1.00, 1.03), (px, y_bot), radius=16, shadow_alpha=38)

        ov2 = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d2 = ImageDraw.Draw(ov2, "RGBA")
        draw_flat_tag(d2, px + 18, y_top + 16, "BEFORE 시공 전", fonts["tag"], is_after=False)
        draw_flat_tag(d2, px + 18, y_bot + 16, "AFTER 시공 후", fonts["tag"], is_after=True)

        # 테두리·캡슐 없이 깔끔한 에디토리얼 타이포 요약 행
        if s.get("chips"):
            chip_txt = "   |   ".join(s["chips"])
            draw_centered_text(d2, W // 2, 1262, chip_txt, fonts["chip"], fill=(*CARAMEL, 240), shadow_a=0)

        if s.get("brand"):
            draw_centered_text(d2, W // 2, 1485, s["brand"], fonts["brand_subtle"], fill=(*TAUPE, 215), shadow_a=0)
        canvas.alpha_composite(ov2)
        if cur_lines:
            draw_capcut_subtitle(canvas, cur_lines, 1326, fonts["sub_ivory"], on_ivory=True)

    elif mode == "fullbleed_wipe":
        im_b = load_photo(photo_dir, s["before_img"], is_after=False)
        im_a = load_photo(photo_dir, s["after_img"], is_after=True)
        c_b = crop_pan_zoom(
            im_b, W, H, prog,
            float(s.get("b_x0", 0.50)), float(s.get("b_x1", 0.50)),
            float(s.get("b_y0", 0.48)), float(s.get("b_y1", 0.48)),
            float(s.get("b_z0", 1.00)), float(s.get("b_z1", 1.04)),
        )
        c_a = crop_pan_zoom(
            im_a, W, H, prog,
            float(s.get("a_x0", 0.50)), float(s.get("a_x1", 0.50)),
            float(s.get("a_y0", 0.48)), float(s.get("a_y1", 0.48)),
            float(s.get("a_z0", 1.00)), float(s.get("a_z1", 1.04)),
        )
        w0, w1 = float(s.get("wipe_t0", 0.30)), float(s.get("wipe_t1", 0.70))
        if prog < w0:
            wp = 0.0
        elif prog > w1:
            wp = 1.0
        else:
            wp = ease_in_out((prog - w0) / max(0.01, w1 - w0))

        sx = int(W * wp)
        comb = c_b.copy()
        if sx > 0:
            comb.paste(c_a.crop((0, 0, sx, H)), (0, 0))
        canvas.paste(comb, (0, 0))
        add_vertical_gradient(canvas, 0, 500, (20, 16, 13), 120, 0)
        add_vertical_gradient(canvas, 1220, H, (20, 16, 13), 0, 160)

        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(ov, "RGBA")
        if 0.02 < wp < 0.98:
            # 원형 핸들 없이 얇고 깔끔한 2px 수직 분할선만 사용
            draw.rectangle([sx - 1, 0, sx + 1, H], fill=(255, 255, 255, 230))

        # 우측 상단 깜빡임 제거: 좌측 상단 한 자리에서만 깔끔하게 전환
        if wp < 0.50:
            draw_flat_tag(draw, 48, 242, "BEFORE 시공 전", fonts["tag"], is_after=False)
        else:
            draw_flat_tag(draw, 48, 242, "AFTER 시공 후", fonts["tag"], is_after=True)
        canvas.alpha_composite(ov)

        if s.get("card"):
            card = s["card"]
            c_t0 = float(card.get("t0", 0.04))
            if prog >= c_t0:
                ca = ease_out_cubic(min(1.0, (prog - c_t0) / 0.14))
                draw_frosted_number_card(
                    canvas, card["num"], card["title"], card["sub"], 342, ca,
                    fonts["card_num"], fonts["card_title"], fonts["card_sub"],
                )
        if cur_lines:
            draw_capcut_subtitle(canvas, cur_lines, 1300, fonts["sub"], on_ivory=False)

    elif mode == "fullbleed_detail":
        im = load_photo(photo_dir, s["img"], is_after=bool(s.get("is_after", True)))
        bg = crop_pan_zoom(
            im, W, H, prog,
            float(s.get("pan_x0", 0.45)), float(s.get("pan_x1", 0.55)),
            float(s.get("pan_y0", 0.50)), float(s.get("pan_y1", 0.50)),
            float(s.get("z0", 1.02)), float(s.get("z1", 1.09)),
        )
        canvas.paste(bg, (0, 0))
        add_vertical_gradient(canvas, 0, 500, (20, 16, 13), 115, 0)
        add_vertical_gradient(canvas, 1220, H, (20, 16, 13), 0, 160)

        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(ov, "RGBA")
        tag_lbl = "AFTER 시공 후" if s.get("is_after", True) else "BEFORE 시공 전"
        draw_flat_tag(draw, 48, 242, tag_lbl, fonts["tag"], is_after=bool(s.get("is_after", True)))
        canvas.alpha_composite(ov)

        if s.get("card"):
            card = s["card"]
            c_t0 = float(card.get("t0", 0.02))
            if prog >= c_t0:
                ca = ease_out_cubic(min(1.0, (prog - c_t0) / 0.14))
                draw_frosted_number_card(
                    canvas, card["num"], card["title"], card["sub"], 342, ca,
                    fonts["card_num"], fonts["card_title"], fonts["card_sub"],
                )
        if s.get("before_inset"):
            draw_before_inset(canvas, photo_dir, s["before_inset"], prog, fonts["tag_sm"], fonts["chip_sm"])

        if cur_lines:
            draw_capcut_subtitle(canvas, cur_lines, 1300, fonts["sub"], on_ivory=False)

    elif mode in ("editorial_outro", "luxury_outro"):
        # 상판연구소 실제 브랜드 톤(insta_04_summary.jpg + image_3.png) — 테두리 캡슐·가짜 아이콘 완전 제거!
        mx = 76
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(ov, "RGBA")

        # 상단 미니멀 헤더 바 (갈색 점·테두리 없음)
        draw.text((mx, 244), s.get("top_left", "상판연구소  시공 요약"), font=fonts["eyebrow_ivory"], fill=(*ESPRESSO, 255))
        tr = s.get("top_right", "BEFORE · AFTER")
        tr_w = draw.textlength(tr, font=fonts["eyebrow_ivory"])
        draw.text((W - mx - tr_w, 244), tr, font=fonts["eyebrow_ivory"], fill=(*TAUPE, 255))
        draw.line([(mx, 286), (W - mx, 286)], fill=(*HAIRLINE, 255), width=2)

        # 좌측 정렬 에디토리얼 헤드라인
        draw.text((mx, 320), s.get("head1", "실측한 사람이"), font=fonts["outro_head"], fill=(*ESPRESSO, 255))
        draw.text((mx, 392), s.get("head2", "끝까지 시공합니다"), font=fonts["outro_head"], fill=(*CARAMEL, 255))
        if s.get("desc"):
            draw.text((mx, 478), s["desc"], font=fonts["outro_desc"], fill=(*TAUPE, 255))

        # 얇은 헤어라인 3~4항목 요약표 (네모/원/아이콘 없음)
        rows = s.get("rows") or [
            ("주방 상판", "회색 점박이 비스듬한 모서리  →  하얀 90° 직각 상판"),
            ("싱크볼", "좁고 둥근 옛날 볼  →  넓고 깊은 네모 싱크볼"),
            ("수도꼭지", "기본 수전  →  물때 덜 보이는 무광 수도꼭지"),
        ]
        ry = 544
        row_h = 66 if len(rows) >= 4 else 78
        txt_pad = 17 if len(rows) >= 4 else 22
        for label, val in rows:
            draw.line([(mx, ry), (W - mx, ry)], fill=(*HAIRLINE, 255), width=2)
            draw.text((mx, ry + txt_pad), label, font=fonts["row_key"], fill=(*TAUPE, 255))
            draw.text((mx + 168, ry + txt_pad), val, font=fonts["row_val"], fill=(*ESPRESSO, 255))
            ry += row_h
        draw.line([(mx, ry), (W - mx, ry)], fill=(*HAIRLINE, 255), width=2)
        canvas.alpha_composite(ov)

        # 전·후 비교 사진 (before_img가 있으면 BEFORE / AFTER 좌우 2분할 나란히 표시)
        photo_y = max(814, ry + 24)
        photo_h = max(260, 1156 - photo_y)
        photo_w = W - mx * 2
        if s.get("before_img"):
            gap = 16
            half_w = (photo_w - gap) // 2
            im_b = load_photo(photo_dir, s["before_img"], is_after=False)
            im_a = load_photo(photo_dir, s.get("after_img") or s["img"], is_after=True)
            paste_rounded(
                canvas,
                crop_pan_zoom(im_b, half_w, photo_h, prog, 0.48, 0.52, 0.48, 0.48, 1.00, 1.03),
                (mx, photo_y),
                radius=14,
                shadow_alpha=24,
            )
            paste_rounded(
                canvas,
                crop_pan_zoom(im_a, half_w, photo_h, prog, 0.48, 0.52, 0.48, 0.48, 1.00, 1.03),
                (mx + half_w + gap, photo_y),
                radius=14,
                shadow_alpha=24,
            )
            ov_lbl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            dl = ImageDraw.Draw(ov_lbl, "RGBA")
            draw_flat_tag(dl, mx + 14, photo_y + 14, "BEFORE", fonts["tag_sm"], is_after=False)
            draw_flat_tag(dl, mx + half_w + gap + 14, photo_y + 14, "AFTER", fonts["tag_sm"], is_after=True)
            canvas.alpha_composite(ov_lbl)
        else:
            im = load_photo(photo_dir, s["img"], is_after=True)
            paste_rounded(canvas, crop_pan_zoom(im, photo_w, photo_h, prog, 0.48, 0.54, 0.48, 0.48, 1.00, 1.04), (mx, photo_y), radius=16, shadow_alpha=28)

        # 하단 무테두리 소프트 샌드 문의 블록 (인스타 안전영역 y <= 1440 내)
        ov2 = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d2 = ImageDraw.Draw(ov2, "RGBA")
        bx0, by0, bx1, by1 = mx, 1188, W - mx, 1344
        d2.rounded_rectangle([bx0, by0, bx1, by1], radius=16, fill=(*SAND_BOX, 255))
        d2.text((bx0 + 36, by0 + 28), s.get("cta_title", "현장 사진으로 간편히 상담 받아보기"), font=fonts["cta_title"], fill=(*ESPRESSO, 255))
        d2.text((bx0 + 36, by0 + 82), s.get("cta_sub", "댓글에 '상판' 남기거나 인스타 DM으로 편하게 보내주세요"), font=fonts["cta_sub"], fill=(*CARAMEL, 255))

        # 미니멀 바닥글
        d2.text((mx, 1384), s.get("brand_left", "상판연구소 · 대표 이원표"), font=fonts["brand_subtle"], fill=(*ESPRESSO, 220))
        br = s.get("brand_right", "@the_countertop_lab_kr")
        br_w = d2.textlength(br, font=fonts["brand_subtle"])
        d2.text((W - mx - br_w, 1384), br, font=fonts["brand_subtle"], fill=(*TAUPE, 230))
        canvas.alpha_composite(ov2)
    else:
        raise ValueError(f"알 수 없는 장면 모드: {mode}")

    return canvas.convert("RGB")


def load_fonts(font_dir: Path) -> dict:
    return {
        "eyebrow_hero": ImageFont.truetype(find_font(font_dir, "Pretendard-Medium.otf"), 26),
        "eyebrow_ivory": ImageFont.truetype(find_font(font_dir, "Pretendard-SemiBold.otf"), 24),
        "hero_title": ImageFont.truetype(find_font(font_dir, "Pretendard-Bold.otf"), 62),
        "ivory_head": ImageFont.truetype(find_font(font_dir, "Pretendard-ExtraBold.otf"), 48),
        "outro_head": ImageFont.truetype(find_font(font_dir, "Pretendard-ExtraBold.otf"), 58),
        "outro_desc": ImageFont.truetype(find_font(font_dir, "Pretendard-Medium.otf"), 26),
        "row_key": ImageFont.truetype(find_font(font_dir, "Pretendard-SemiBold.otf"), 26),
        "row_val": ImageFont.truetype(find_font(font_dir, "Pretendard-SemiBold.otf"), 27),
        "tag": ImageFont.truetype(find_font(font_dir, "Pretendard-SemiBold.otf"), 22),
        "tag_sm": ImageFont.truetype(find_font(font_dir, "Pretendard-SemiBold.otf"), 18),
        "card_num": ImageFont.truetype(find_font(font_dir, "Pretendard-Bold.otf"), 25),
        "card_title": ImageFont.truetype(find_font(font_dir, "Pretendard-Bold.otf"), 38),
        "card_sub": ImageFont.truetype(find_font(font_dir, "Pretendard-Medium.otf"), 26),
        "chip": ImageFont.truetype(find_font(font_dir, "Pretendard-SemiBold.otf"), 25),
        "chip_sm": ImageFont.truetype(find_font(font_dir, "Pretendard-SemiBold.otf"), 20),
        "sub": ImageFont.truetype(find_font(font_dir, "Pretendard-SemiBold.otf"), 42),
        "sub_ivory": ImageFont.truetype(find_font(font_dir, "Pretendard-Bold.otf"), 38),
        "cta_title": ImageFont.truetype(find_font(font_dir, "Pretendard-Bold.otf"), 32),
        "cta_sub": ImageFont.truetype(find_font(font_dir, "Pretendard-SemiBold.otf"), 26),
        "brand_subtle": ImageFont.truetype(find_font(font_dir, "Pretendard-Medium.otf"), 24),
    }


def render_video(
    spec: dict,
    durations: list[float],
    photo_dir: Path,
    audio_aac: Path,
    out_mp4: Path,
    font_dir: Path,
) -> None:
    scenes = spec["scenes"]
    fonts = load_fonts(font_dir)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{W}x{H}",
        "-r",
        str(FPS),
        "-i",
        "-",
        "-i",
        str(audio_aac),
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "copy",
        "-movflags",
        "+faststart",
        "-shortest",
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    prev_tail: list[Image.Image] = []
    for s_idx, (s, dur) in enumerate(zip(scenes, durations)):
        base_frames = max(TRANSITION_FRAMES + 2, int(round(dur * FPS)))
        is_last = s_idx == len(scenes) - 1
        total_render = base_frames if is_last else (base_frames + TRANSITION_FRAMES)
        cur_tail: list[Image.Image] = []

        for fi in range(total_render):
            prog = fi / max(1, total_render - 1)
            frame = render_scene_frame(s, prog, photo_dir, fonts)

            if prev_tail and fi < len(prev_tail):
                alpha = (fi + 1) / (len(prev_tail) + 1)
                frame = Image.blend(prev_tail[fi], frame, ease_in_out(alpha))

            if not is_last and fi >= base_frames:
                cur_tail.append(frame)
            else:
                proc.stdin.write(frame.tobytes())

        prev_tail = cur_tail

    proc.stdin.close()
    ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"ffmpeg 렌더링 실패 (exit={ret})")


def export_previews(out_mp4: Path, durations: list[float], preview_dir: Path, timestamps: list[float] | None = None) -> list[Path]:
    preview_dir.mkdir(parents=True, exist_ok=True)
    total = ffprobe_duration(out_mp4)
    if not timestamps:
        acc = []
        t = 0.0
        for d in durations:
            acc.append((t, d))
            t += d
        pick_specs = [
            (0, 0.70),
            (1, 0.65),
            (2, 0.52),
            (3, 0.72),
            (4, 0.72),
            (5, 0.72),
            (len(durations) - 1, 0.70),
        ]
        timestamps = []
        for pi, ratio in pick_specs:
            if pi < len(acc):
                st, d = acc[pi]
                timestamps.append(min(total - 0.25, st + d * ratio))
    saved: list[Path] = []
    for idx, ts in enumerate(timestamps, 1):
        snap = preview_dir / f"preview_{idx:02d}.jpg"
        subprocess.check_call(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-ss",
                f"{max(0.0, ts):.2f}",
                "-i",
                str(out_mp4),
                "-frames:v",
                "1",
                str(snap),
            ]
        )
        saved.append(snap)
    return saved


def main() -> int:
    parser = argparse.ArgumentParser(description="상판연구소 30초 Before/After 인스타 릴스 에디토리얼 렌더러 V3")
    parser.add_argument("--spec", required=True, help="장면 명세 JSON 파일 경로")
    parser.add_argument("--photos", required=True, help="시공 사진 폴더 경로")
    parser.add_argument("--out", help="출력 MP4 파일 경로")
    parser.add_argument("--work-dir", help="임시 작업 폴더 경로")
    parser.add_argument("--font-dir", default=str(DEFAULT_FONT_DIR), help="폰트 폴더 경로")
    parser.add_argument("--previews", help="검수 프레임 저장 폴더")
    parser.add_argument("--no-bgm", action="store_true", help="배경음악 없이 음성만 렌더링(인스타 앱 인기 음원 삽입용)")
    parser.add_argument("--audio-only", action="store_true", help="음성 길이만 먼저 측정")
    args = parser.parse_args()

    spec_path = Path(args.spec).resolve()
    photo_dir = Path(args.photos).resolve()
    font_dir = Path(args.font_dir).resolve()
    spec = json.loads(spec_path.read_text(encoding="utf-8"))

    if not args.out and not args.audio_only:
        raise SystemExit("--out 또는 --audio-only 중 하나가 필요합니다.")

    work_dir = Path(args.work_dir).resolve() if args.work_dir else (spec_path.parent / "render_work")
    durations = synthesize_tts_clips(spec["scenes"], work_dir, spec.get("voice") or {})
    total = sum(durations)
    print(f"총 길이: {total:.2f}초 ({len(durations)}장면)")
    acc = 0.0
    for s, d in zip(spec["scenes"], durations):
        print(f"  S{int(s['id']):02d} [{acc:5.2f}s ~ {acc+d:5.2f}s] ({d:4.2f}s) [{s['mode']}] {s['tts']}")
        acc += d

    if args.audio_only:
        return 0

    audio_aac = work_dir / "mixed_audio.m4a"
    use_no_bgm = bool(args.no_bgm or spec.get("no_bgm"))
    mix_audio(spec["scenes"], durations, work_dir, audio_aac, no_bgm=use_no_bgm)
    out_mp4 = Path(args.out).resolve()
    render_video(spec, durations, photo_dir, audio_aac, out_mp4, font_dir)
    final_dur = ffprobe_duration(out_mp4)
    print(f"렌더링 완료: {out_mp4} ({final_dur:.2f}초, {out_mp4.stat().st_size / (1024*1024):.2f} MB)")

    if args.previews:
        saved = export_previews(out_mp4, durations, Path(args.previews).resolve(), spec.get("preview_timestamps"))
        print(f"프리뷰 {len(saved)}장 저장: {args.previews}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
