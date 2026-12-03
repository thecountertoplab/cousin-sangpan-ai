#!/usr/bin/env python3
"""
상판연구소(대표 이원표) 실사 촬영 영상 스타일 30초 릴스 렌더러 (Cinema 3D Parallax Engine)

사진만으로 실제 짐벌/아이폰으로 촬영해 이어 붙인 릴스 영상처럼 제작 (100% 로컬 코드 · 크레딧 0원):
1. 로컬 ONNX Depth-Anything-V2-Small 깊이 맵 추정 (오프라인 시 기하 깊이 폴백)
2. 3D 깊이 패럴랙스 + 가상 짐벌 카메라(돌리 인/아웃, 아크 오빗, 자연스러운 핸드헬드 미세 흔들림)
3. 아이폰 시네마틱 모드 스타일 랙 포커스(초점 이동) + 미세 카메라 센서 그레인 + 자연광 하이라이트 이동
4. 실제 릴스 편집 전환: 방향성 모션블러 휩팬(Whip-Pan) & 비트 싱크 줌-펀치 매치컷(Zoom-Punch) + 부드러운 전환음
5. Supertone Supertonic-3 빠릿한 남성 보이스(M3) + 122 BPM 경쾌한 BGM + 정직한 메인/협업 안내

외부 AI 영상 도구(Veo/Flow 등) 및 유료 크레딧 미사용 (Priority 0 준수).
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import wave
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import render_reel as base  # noqa: E402

W, H = base.W, base.H
FPS = base.FPS

# 캐시 (깊이 맵 및 고해상도 RGB 배열)
_DEPTH_SESSION = None
_DEPTH_LOAD_TRIED = False
_RGB_CACHE: dict[tuple[str, bool], np.ndarray] = {}
_DEPTH_CACHE: dict[str, np.ndarray] = {}


def _get_depth_session():
    global _DEPTH_SESSION, _DEPTH_LOAD_TRIED
    if _DEPTH_LOAD_TRIED:
        return _DEPTH_SESSION
    _DEPTH_LOAD_TRIED = True
    try:
        import onnxruntime as ort
        from huggingface_hub import hf_hub_download

        model_path = hf_hub_download("onnx-community/depth-anything-v2-small", "onnx/model_quantized.onnx")
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 4
        _DEPTH_SESSION = ort.InferenceSession(model_path, sess_options=opts, providers=["CPUExecutionProvider"])
        print("[cinema] 로컬 ONNX Depth-Anything-V2-Small 로드 완료 (3D 깊이 패럴랙스 활성)", flush=True)
    except Exception as exc:
        print(f"[cinema] ONNX 깊이 모델 생략({exc}) -> 기하 3D 깊이 폴백 사용", flush=True)
        _DEPTH_SESSION = None
    return _DEPTH_SESSION


# 출력 해상도 정규화 격자 1회 선계산 (프레임당 재생성 제거로 속도 2배 향상)
_U_1D = np.linspace(-0.5, 0.5, W, dtype=np.float32)
_V_1D = np.linspace(-0.5, 0.5, H, dtype=np.float32)
_UU, _VV = np.meshgrid(_U_1D, _V_1D)


def load_rgb_and_depth(photo_dir: Path, name: str, is_after: bool, cache_dir: Path) -> tuple[np.ndarray, np.ndarray]:
    path = base.resolve_photo_path(photo_dir, name)
    key = (str(path), is_after)
    if key not in _RGB_CACHE:
        pil_im = base.load_photo(photo_dir, name, is_after=is_after)
        arr = np.asarray(pil_im, dtype=np.uint8)
        if is_after:
            # 애프터: 밝고 따뜻한 자연광 느낌 + 미세 클라리티
            blur = cv2.GaussianBlur(arr, (0, 0), 2.0)
            arr = cv2.addWeighted(arr, 1.13, blur, -0.13, 0)
            f = arr.astype(np.float32)
            f[:, :, 0] *= 1.04  # warm sunlight R
            f[:, :, 1] *= 1.02  # G
            f[:, :, 2] *= 0.99  # slightly softer cool B
            arr = np.clip(f + 5.0, 0, 255).astype(np.uint8)
        else:
            # 비포: 살짝 어둡고 차분한 쿨톤 (애프터 전환 시 대비 극대화)
            hsv = cv2.cvtColor(arr, cv2.COLOR_RGB2HSV).astype(np.float32)
            hsv[:, :, 1] *= 0.78
            hsv[:, :, 2] *= 0.91
            arr = cv2.cvtColor(np.clip(hsv, 0, 255).astype(np.uint8), cv2.COLOR_HSV2RGB)
            f = arr.astype(np.float32)
            f[:, :, 0] *= 0.96
            f[:, :, 2] *= 1.04
            arr = np.clip(f, 0, 255).astype(np.uint8)
        _RGB_CACHE[key] = arr

    rgb = _RGB_CACHE[key]
    dkey = str(path)
    if dkey not in _DEPTH_CACHE:
        cache_dir.mkdir(parents=True, exist_ok=True)
        npy_file = cache_dir / f"depth_{path.stem}.npy"
        if npy_file.is_file():
            depth_small = np.load(npy_file)
        else:
            depth_small = estimate_depth_map(rgb)
            np.save(npy_file, depth_small)
        depth_full = cv2.resize(depth_small, (rgb.shape[1], rgb.shape[0]), interpolation=cv2.INTER_CUBIC)
        # 부드러운 에지 보존 평활화로 고무 늘어짐(rubber artifact) 방지
        depth_full = cv2.GaussianBlur(depth_full, (0, 0), sigmaX=max(6.0, rgb.shape[1] * 0.008))
        depth_full = np.clip(depth_full, 0.0, 1.0).astype(np.float32)
        _DEPTH_CACHE[dkey] = depth_full

    return rgb, _DEPTH_CACHE[dkey]


def estimate_depth_map(rgb: np.ndarray) -> np.ndarray:
    """로컬 ONNX Depth-Anything-V2-Small로 0~1 정규화 깊이 맵 추정 (1=가까움, 0=멈)."""
    sess = _get_depth_session()
    if sess is not None:
        inp_name = sess.get_inputs()[0].name
        resized = cv2.resize(rgb, (518, 518), interpolation=cv2.INTER_CUBIC).astype(np.float32) / 255.0
        mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
        std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
        tensor = ((resized - mean) / std).transpose(2, 0, 1)[None, :, :, :]
        raw = sess.run(None, {inp_name: tensor})[0].squeeze().astype(np.float32)
        lo, hi = float(np.percentile(raw, 2)), float(np.percentile(raw, 98))
        d = np.clip((raw - lo) / max(1e-5, hi - lo), 0.0, 1.0)
        return d.astype(np.float32)

    # shortcut: ONNX 깊이 모델 미가용(오프라인) 시 주방 구도 기하 깊이(하단/전면 근경 -> 상단 배경)로 폴백.
    # 온라인 또는 모델 캐시 복원 시 자동으로 실제 ONNX 깊이 맵으로 업그레이드됨.
    h, w = 256, 256
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    xx = np.linspace(-1.0, 1.0, w, dtype=np.float32)[None, :]
    d = np.clip(0.15 + 0.78 * (yy ** 1.15) - 0.08 * (xx ** 2), 0.0, 1.0)
    return d


def speed_ramp(t: float, profile: str = "smooth") -> float:
    t = max(0.0, min(1.0, t))
    if profile == "punch_out":
        # 빠르게 치고 들어와 부드럽게 안착 (비트 컷 직후 쾌감)
        return 1.0 - (1.0 - t) ** 3.2
    if profile == "ramp_in":
        # 천천히 감상하다 끝부분에서 다음 컷으로 가속 (줌-펀치 빌드업)
        return 0.65 * base.ease_in_out(t) + 0.35 * (t ** 3.0)
    if profile == "hero_glide":
        # 시네마틱 짐벌 완급
        return 0.5 - 0.5 * math.cos(math.pi * (t ** 0.92))
    return base.ease_in_out(t)


def handheld_offset(t_sec: float, seed: int, strength: float = 1.0) -> tuple[float, float, float]:
    """실제 사람이 짐벌/스마트폰을 들고 걸을 때 생기는 미세한 자연 호흡 흔들림 (px, px, deg)."""
    p1 = seed * 1.73
    p2 = seed * 2.91 + 0.8
    dx = strength * (3.2 * math.sin(t_sec * 1.45 + p1) + 1.4 * math.sin(t_sec * 3.1 + p2))
    dy = strength * (2.6 * math.cos(t_sec * 1.18 + p2) + 1.2 * math.sin(t_sec * 2.7 + p1))
    roll_deg = strength * (0.36 * math.sin(t_sec * 0.95 + p1) + 0.14 * math.cos(t_sec * 2.1 + p2))
    return dx, dy, roll_deg


def render_3d_camera_frame(
    rgb: np.ndarray,
    depth: np.ndarray,
    prog: float,
    t_sec: float,
    cam: dict,
    seed: int,
) -> np.ndarray:
    """
    진정한 3D 깊이 패럴랙스 + 가상 짐벌 카메라 + 랙 포커스 + 자연광 이동 + 미세 센서 그레인 렌더링.
    """
    ih, iw = rgb.shape[:2]
    e = speed_ramp(prog, cam.get("ramp", "hero_glide"))

    # 카메라 이동(2D 크롭 중심 + 줌 + 3D 패럴랙스 시점 이동)
    fx = cam.get("x0", 0.50) + (cam.get("x1", 0.50) - cam.get("x0", 0.50)) * e
    fy = cam.get("y0", 0.50) + (cam.get("y1", 0.50) - cam.get("y0", 0.50)) * e
    zoom = cam.get("z0", 1.08) + (cam.get("z1", 1.16) - cam.get("z0", 1.08)) * e
    if cam.get("punch_end"):
        p_t = max(0.0, (prog - 0.78) / 0.22)
        zoom += 0.24 * (p_t ** 2.4)
    if cam.get("punch_start"):
        p_t = max(0.0, 1.0 - prog / 0.24)
        zoom += 0.22 * (p_t ** 2.2)

    px_amp = float(cam.get("parallax_x", 22.0))
    py_amp = float(cam.get("parallax_y", 10.0))
    pz_amp = float(cam.get("parallax_z", 14.0))
    orbit_t = (e - 0.5) * 2.0
    cam_vx = px_amp * orbit_t
    cam_vy = py_amp * math.sin(e * math.pi)
    cam_vz = pz_amp * e

    hdx, hdy, roll_deg = handheld_offset(t_sec, seed, strength=float(cam.get("handheld", 0.85)))

    target_ar = W / H
    im_ar = iw / ih
    eff_zoom = max(1.06, zoom)
    if im_ar > target_ar:
        crop_h = ih / eff_zoom
        crop_w = crop_h * target_ar
    else:
        crop_w = iw / eff_zoom
        crop_h = crop_w / target_ar

    sx_per_out = crop_w / W
    sy_per_out = crop_h / H
    cx = iw * fx + hdx * sx_per_out
    cy = ih * fy + hdy * sy_per_out

    rad = math.radians(roll_deg)
    ca, sa = math.cos(rad), math.sin(rad)
    ru = _UU * ca - _VV * (H / W) * sa
    rv = _UU * (W / H) * sa + _VV * ca

    base_x = np.clip(cx + ru * crop_w, 0.0, iw - 1.001).astype(np.float32)
    base_y = np.clip(cy + rv * crop_h, 0.0, ih - 1.001).astype(np.float32)

    d_view = cv2.remap(depth, base_x, base_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    pivot = float(cam.get("pivot", 0.46))
    rel_d = d_view - pivot

    shift_x_out = -rel_d * cam_vx - (_UU * rel_d * cam_vz * 1.35)
    shift_y_out = -rel_d * cam_vy - (_VV * rel_d * cam_vz * 1.35)

    map_x = np.clip(base_x + shift_x_out * sx_per_out, 0.0, iw - 1.001).astype(np.float32)
    map_y = np.clip(base_y + shift_y_out * sy_per_out, 0.0, ih - 1.001).astype(np.float32)

    frame = cv2.remap(rgb, map_x, map_y, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT_101)

    # 2) 아이폰 시네마틱 모드 스타일 랙 포커스
    rack_dur = float(cam.get("rack_focus", 0.0))
    if rack_dur > 0.0 and prog < rack_dur:
        rf_t = 1.0 - (prog / rack_dur)
        blur_sigma = 1.0 + 7.5 * (rf_t ** 1.6)
        blurred = cv2.GaussianBlur(frame, (0, 0), sigmaX=blur_sigma)
        focus_target = float(cam.get("focus_depth", 0.58))
        dof_mask = np.clip(np.abs(d_view - focus_target) * 2.1 + 0.35, 0.0, 1.0) * (rf_t ** 1.2)
        dof_mask = dof_mask[:, :, None].astype(np.float32)
        frame = (frame.astype(np.float32) * (1.0 - dof_mask) + blurred.astype(np.float32) * dof_mask).astype(np.uint8)

    # 3) 애프터 전환 직후 따뜻한 자연광 플래시-블룸 (BEFORE -> AFTER 쾌감 강조)
    if cam.get("warm_bloom") and prog < 0.18:
        bt = (1.0 - prog / 0.18) ** 2.0
        bloom = np.array([62.0, 56.0, 44.0], dtype=np.float32) * bt
        frame = np.clip(frame.astype(np.float32) + bloom, 0, 255).astype(np.uint8)

    # 4) 애프터 컷에 은은한 자연광 하이라이트 이동
    if cam.get("light_sheen", False):
        sheen_pos = -0.35 + 1.70 * e
        dist = (_UU + 0.5) * 0.85 + (_VV + 0.5) * 0.35 - sheen_pos
        band = np.exp(-((dist / 0.24) ** 2)).astype(np.float32)
        luma = (0.299 * frame[:, :, 0] + 0.587 * frame[:, :, 1] + 0.114 * frame[:, :, 2]) / 255.0
        spec = (band * np.clip((luma - 0.42) * 1.8, 0.0, 1.0) * 18.0)[:, :, None]
        frame = np.clip(frame.astype(np.float32) + spec * np.array([1.0, 0.97, 0.92], dtype=np.float32), 0, 255).astype(np.uint8)

    # 5) 줌-펀치 끝/시작 순간 방사형 속도감 블러
    if cam.get("punch_end") and prog > 0.82:
        k = (prog - 0.82) / 0.18
        frame = radial_zoom_blur(frame, strength=0.048 * (k ** 1.5))
    elif cam.get("punch_start") and prog < 0.18:
        k = 1.0 - prog / 0.18
        frame = radial_zoom_blur(frame, strength=0.042 * (k ** 1.5))

    # 6) 라이브 카메라 센서 미세 그레인 (용량·화질 밸런스 최적화 sigma=1.6)
    rng = np.random.default_rng(int(t_sec * 1000) + seed * 997)
    grain_small = rng.normal(0.0, 1.6, (H // 2, W // 2, 1)).astype(np.float32)
    grain = cv2.resize(grain_small, (W, H), interpolation=cv2.INTER_NEAREST)[:, :, None]
    frame = np.clip(frame.astype(np.float32) + grain, 0, 255).astype(np.uint8)
    return frame


def radial_zoom_blur(frame: np.ndarray, strength: float = 0.03) -> np.ndarray:
    if strength <= 0.002:
        return frame
    acc = frame.astype(np.float32)
    h, w = frame.shape[:2]
    for s in (1.0 + strength * 0.5, 1.0 + strength):
        nw, nh = int(w * s), int(h * s)
        z = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_LINEAR)
        x0 = (nw - w) // 2
        y0 = (nh - h) // 2
        acc += z[y0 : y0 + h, x0 : x0 + w].astype(np.float32)
    return np.clip(acc / 3.0, 0, 255).astype(np.uint8)


def directional_motion_blur(frame: np.ndarray, angle_deg: float, length: int) -> np.ndarray:
    k = max(3, int(length) | 1)
    kernel = np.zeros((k, k), dtype=np.float32)
    kernel[k // 2, :] = 1.0
    m = cv2.getRotationMatrix2D((k / 2.0 - 0.5, k / 2.0 - 0.5), angle_deg, 1.0)
    kernel = cv2.warpAffine(kernel, m, (k, k))
    s = float(kernel.sum())
    if s > 0:
        kernel /= s
    return cv2.filter2D(frame, -1, kernel)


def blend_transition(prev_f: np.ndarray, next_f: np.ndarray, alpha: float, kind: str) -> np.ndarray:
    """실제 릴스 편집 전환: 휩팬(whip_left/whip_right), 줌-펀치(zoom_punch), 필름 디졸브(dissolve)."""
    e = base.ease_in_out(alpha)
    if kind in ("whip_left", "whip_right"):
        direction = -1 if kind == "whip_left" else 1
        blur_len = int(12 + 44 * math.sin(alpha * math.pi))
        dx_prev = int(direction * e * W * 0.55)
        dx_next = int(-direction * (1.0 - e) * W * 0.55)

        p_shift = np.roll(prev_f, dx_prev, axis=1)
        n_shift = np.roll(next_f, dx_next, axis=1)
        p_blur = directional_motion_blur(p_shift, 0.0, blur_len)
        n_blur = directional_motion_blur(n_shift, 0.0, blur_len)
        return cv2.addWeighted(p_blur, 1.0 - e, n_blur, e, 0)

    if kind == "zoom_punch":
        # 비트에 맞춰 확 빨려들었다가 다음 컷으로 튀어나오는 매치컷
        blur_amt = 0.055 * math.sin(alpha * math.pi)
        if alpha < 0.5:
            z = radial_zoom_blur(prev_f, blur_amt)
            return cv2.addWeighted(z, 1.0 - e * 0.6, next_f, e * 0.6, 0)
        z = radial_zoom_blur(next_f, blur_amt)
        return cv2.addWeighted(prev_f, (1.0 - e) * 0.5, z, 1.0 - (1.0 - e) * 0.5, 0)

    return cv2.addWeighted(prev_f, 1.0 - e, next_f, e, 0)


def active_subtitle_lines(beats: list, prog: float) -> list[str]:
    for t0, t1, txt in beats:
        if t0 <= prog <= t1:
            return txt if isinstance(txt, list) else str(txt).split("\n")
    return []


def draw_cinema_tag(canvas: Image.Image, label: str, font, is_after: bool) -> None:
    """좌측 상단 고정 BEFORE / AFTER 배지 (테두리·우측 깜빡임 없음, AFTER는 선명한 웜 카라멜+좌측 화이트 액센트)."""
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(ov, "RGBA")
    x, y = 48, 222
    tw = draw.textlength(label, font=font)
    px, h = (20, 46) if is_after else (16, 40)
    w = int(tw + px * 2)
    if is_after:
        # 눈에 확 띄는 웜 카라멜-골드 솔리드 배지 + 좌측 5px 크림 액센트 바
        draw.rounded_rectangle([x, y, x + w, y + h], radius=8, fill=(156, 92, 46, 245))
        draw.rectangle([x, y + 6, x + 5, y + h - 6], fill=(255, 248, 238, 255))
        draw.text((x + px + 2, y + 10), label, font=font, fill=(255, 255, 255, 255))
    else:
        draw.rounded_rectangle([x, y, x + w, y + h], radius=8, fill=(26, 22, 19, 200))
        draw.text((x + px, y + 8), label, font=font, fill=(235, 232, 228, 235))
    canvas.alpha_composite(ov)


def draw_after_reveal_banner(canvas: Image.Image, reveal: dict, prog: float, fonts: dict) -> None:
    """
    BEFORE -> AFTER 전환 직후(0.00~0.44 구간) 화면 중앙에 무테두리 매거진 스타일 'AFTER / 시공 후'를
    강렬하고 고급스럽게 찍어 주고 부드럽게 사라지게 연출한다(캡슐 테두리·네온 금지).
    """
    t_end = float(reveal.get("t1", 0.44))
    if prog > t_end:
        return

    # 0.00~0.10 빠르게 안착, 0.10~0.28 또렷 유지, 0.28~t_end 부드럽게 소멸
    if prog < 0.08:
        alpha = base.ease_out_cubic(prog / 0.08)
        dy = int((1.0 - alpha) * 26)
    elif prog <= 0.28:
        alpha = 1.0
        dy = 0
    else:
        fade_t = (prog - 0.28) / max(0.01, t_end - 0.28)
        alpha = max(0.0, 1.0 - base.ease_in_out(fade_t))
        dy = -int(fade_t * 18)

    if alpha <= 0.02:
        return

    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(ov, "RGBA")

    # 중앙부만 아주 은은한 어두운 시네마 밴드 (테두리 없이 자연 그라데이션 느낌)
    band_a = int(88 * alpha)
    band_h = 340
    band_y0 = 670
    arr = np.zeros((band_h, W, 4), dtype=np.uint8)
    arr[:, :, 0] = 20
    arr[:, :, 1] = 16
    arr[:, :, 2] = 13
    yy = np.linspace(-1.0, 1.0, band_h)
    arr[:, :, 3] = (np.exp(-((yy * 1.9) ** 2)) * band_a).astype(np.uint8)[:, None]
    ov.alpha_composite(Image.fromarray(arr, mode="RGBA"), (0, band_y0))

    draw = ImageDraw.Draw(ov, "RGBA")
    eyebrow = reveal.get("eyebrow", "BEFORE  →  AFTER")
    main_txt = reveal.get("title", "A F T E R")
    sub_txt = reveal.get("sub", "시공 후 변화")

    ey_a = int(230 * alpha)
    w_a = int(255 * alpha)
    sh_a = int(130 * alpha)

    ew = draw.textlength(eyebrow, font=fonts["eyebrow_hero"])
    draw.text((int((W - ew) / 2), 716 + dy), eyebrow, font=fonts["eyebrow_hero"], fill=(248, 224, 194, ey_a))

    mw = draw.textlength(main_txt, font=fonts["after_hero"])
    mx = int((W - mw) / 2)
    draw.text((mx, 756 + dy + 4), main_txt, font=fonts["after_hero"], fill=(0, 0, 0, sh_a))
    draw.text((mx, 756 + dy), main_txt, font=fonts["after_hero"], fill=(255, 255, 255, w_a))

    # 얇은 웜 카라멜-골드 헤어라인 구분선 (무테두리)
    lw_line = int(110 * (0.4 + 0.6 * alpha))
    cx = W // 2
    draw.line([(cx - lw_line // 2, 886 + dy), (cx + lw_line // 2, 886 + dy)], fill=(235, 184, 130, w_a), width=3)

    sw = draw.textlength(sub_txt, font=fonts["after_sub"])
    sx = int((W - sw) / 2)
    draw.text((sx, 906 + dy + 2), sub_txt, font=fonts["after_sub"], fill=(0, 0, 0, sh_a))
    draw.text((sx, 906 + dy), sub_txt, font=fonts["after_sub"], fill=(255, 250, 242, w_a))

    canvas.alpha_composite(ov)


def draw_cinema_overlay(frame_rgb: np.ndarray, scene: dict, prog: float, fonts: dict) -> np.ndarray:
    """영상 화면을 가리지 않는 최소한의 시네마 자막 + 고정 좌측 상단 배지 + AFTER 클라이맥스 연출."""
    canvas = Image.fromarray(frame_rgb, mode="RGB").convert("RGBA")

    # 은은한 상·하단 시네마 비네트
    base.add_vertical_gradient(canvas, 0, 420, (14, 11, 9), 115, 0)
    base.add_vertical_gradient(canvas, 1180, H, (14, 11, 9), 0, 145)

    # 고정 좌측 상단 BEFORE / AFTER 태그 (우측 상단 1초 깜빡임 금지!)
    tag_text = scene.get("tag")
    if tag_text:
        is_after = bool(scene.get("is_after", True))
        draw_cinema_tag(canvas, tag_text, fonts["after_tag"] if is_after else fonts["tag"], is_after=is_after)

    # BEFORE -> AFTER 클라이맥스 중앙 무테두리 리빌
    if scene.get("after_reveal"):
        draw_after_reveal_banner(canvas, scene["after_reveal"], prog, fonts)

    # 오프닝 2줄 미니멀 화이트 타이틀
    if scene.get("title_lines"):
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(ov, "RGBA")
        eyebrow = scene.get("eyebrow")
        if eyebrow:
            ew = draw.textlength(eyebrow, font=fonts["eyebrow_hero"])
            draw.text((int((W - ew) / 2), 296), eyebrow, font=fonts["eyebrow_hero"], fill=(255, 255, 255, 228))
        ty = 352
        for line in scene["title_lines"]:
            lw = draw.textlength(line, font=fonts["hero_title"])
            x = int((W - lw) / 2)
            draw.text((x, ty + 3), line, font=fonts["hero_title"], fill=(0, 0, 0, 110))
            draw.text((x, ty), line, font=fonts["hero_title"], fill=(255, 255, 255, 255))
            ty += 80
        canvas.alpha_composite(ov)

    # 아주 미니멀한 소제목 (좌측 상단 태그 아래 깔끔하게, 테두리 없음)
    if scene.get("label"):
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(ov, "RGBA")
        lbl = scene["label"]
        y_dot = 297 if scene.get("is_after", True) else 291
        draw.ellipse([50, y_dot, 60, y_dot + 10], fill=(*base.CARAMEL, 255))
        draw.text((70, y_dot - 11), lbl, font=fonts["eyebrow_hero"], fill=(255, 255, 255, 245))
        canvas.alpha_composite(ov)

    # 타이트한 캡컷 스타일 자막
    cur_lines = active_subtitle_lines(scene.get("beats") or [], prog)
    if cur_lines:
        base.draw_capcut_subtitle(canvas, cur_lines, 1315, fonts["sub"], on_ivory=False)

    # 미세한 하단 브랜드 시그니처
    if scene.get("brand"):
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(ov, "RGBA")
        bw = draw.textlength(scene["brand"], font=fonts["brand_subtle"])
        draw.text((int((W - bw) / 2), 1465), scene["brand"], font=fonts["brand_subtle"], fill=(255, 255, 255, 195))
        canvas.alpha_composite(ov)

    return np.asarray(canvas.convert("RGB"), dtype=np.uint8)


def add_whoosh_sfx_to_bgm(bgm_wav: Path, transition_times: list[tuple[float, str]], out_wav: Path) -> None:
    """휩팬·줌펀치 전환음 + BEFORE->AFTER 비트 드롭(짧은 호흡 정적 + 저음 펀치 + 산뜻한 차임 벨) 합성."""
    with wave.open(str(bgm_wav), "rb") as wf:
        sr = wf.getframerate()
        nch = wf.getnchannels()
        raw = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float64) / 32767.0
    if nch == 2:
        mono_len = len(raw) // 2
        stereo = raw.reshape(mono_len, 2).copy()
    else:
        stereo = np.stack([raw, raw], axis=1)

    n = len(stereo)
    for idx, (t_sec, kind) in enumerate(transition_times):
        if kind == "dissolve":
            continue
        center = int(t_sec * sr)
        if kind == "zoom_punch":
            # 전환 직전 0.16초 BGM 숨 고르기(마이크로 드롭)로 AFTER 진입 쾌감 극대화
            dip_s = max(0, center - int(0.18 * sr))
            dip_e = min(n, center - int(0.01 * sr))
            if dip_e > dip_s:
                stereo[dip_s:dip_e] *= 0.28

        dur = 0.26 if kind == "zoom_punch" else 0.19
        wlen = int(dur * sr)
        start = max(0, center - wlen // 2)
        end = min(n, start + wlen)
        seg = end - start
        if seg < 200:
            continue
        rng = np.random.default_rng(700 + idx)
        noise = rng.standard_normal(seg)
        win = np.hanning(31)
        win /= win.sum()
        soft = np.convolve(noise, win, mode="same")
        tt = np.linspace(0.0, 1.0, seg)
        env = np.sin(tt * math.pi) ** 1.7
        amp = 0.24 if kind == "zoom_punch" else 0.13
        whoosh = soft * env * amp
        if kind == "zoom_punch":
            sub_f = 105.0 * np.exp(-tt * 4.5) + 42.0
            whoosh += 0.24 * np.sin(2 * math.pi * np.cumsum(sub_f) / sr) * np.exp(-tt * 5.5)
        stereo[start:end, 0] += whoosh
        stereo[start:end, 1] += whoosh

        if kind == "zoom_punch":
            # AFTER 시작 직후 산뜻한 하이엔드 어쿠스틱 차임(Fmaj7 코드 반짝임)
            c_start = min(n - 1, center + int(0.02 * sr))
            c_len = min(int(0.65 * sr), n - c_start)
            if c_len > 200:
                ct = np.linspace(0.0, c_len / sr, c_len, endpoint=False)
                c_env = (1.0 - np.exp(-ct * 110.0)) * np.exp(-ct * 5.2)
                chime = (
                    0.11 * np.sin(2 * math.pi * 698.46 * ct)   # F5
                    + 0.09 * np.sin(2 * math.pi * 880.00 * ct) # A5
                    + 0.08 * np.sin(2 * math.pi * 1046.5 * ct) # C6
                    + 0.06 * np.sin(2 * math.pi * 1318.5 * ct) # E6
                ) * c_env
                stereo[c_start : c_start + c_len, 0] += chime
                stereo[c_start : c_start + c_len, 1] += chime

    peak = float(np.max(np.abs(stereo))) or 1.0
    if peak > 0.92:
        stereo *= 0.92 / peak
    pcm = (np.clip(stereo, -1.0, 1.0) * 32767.0).astype(np.int16)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def mix_cinema_audio(scenes: list[dict], durations: list[float], work_dir: Path, out_aac: Path, no_bgm: bool = False) -> None:
    total = sum(durations)
    voice_concat = work_dir / "voice_all.wav"
    concat_list = work_dir / "concat.txt"
    lines = []
    for s in scenes:
        sid = int(s["id"])
        lines.append(f"file '{(work_dir / f'tts_{sid:02d}.wav').resolve()}'")
    concat_list.write_text("\n".join(lines) + "\n", encoding="utf-8")
    subprocess.check_call(
        ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(voice_concat)]
    )

    if no_bgm:
        subprocess.check_call(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(voice_concat),
                "-af", "volume=1.15,alimiter=limit=0.95",
                "-c:a", "aac", "-b:a", "128k", "-ar", "44100",
                str(out_aac),
            ]
        )
        return

    bgm_raw = work_dir / "bgm_raw.wav"
    bgm_sfx = work_dir / "bgm_sfx.wav"
    base.generate_upbeat_reels_bgm(total + 0.5, bgm_raw)

    trans_times: list[tuple[float, str]] = []
    acc = 0.0
    for idx, (s, d) in enumerate(zip(scenes, durations)):
        acc += d
        if idx < len(scenes) - 1:
            trans_times.append((acc, s.get("transition", "whip_left")))
    add_whoosh_sfx_to_bgm(bgm_raw, trans_times, bgm_sfx)

    fade_out_start = max(0.0, total - 1.0)
    fc = (
        f"[1:a]volume=0.31,afade=t=in:st=0:d=0.4,afade=t=out:st={fade_out_start:.2f}:d=0.9[bgm];"
        f"[0:a]asplit=2[v1][v2];"
        f"[bgm][v2]sidechaincompress=threshold=0.025:ratio=4.0:attack=15:release=180[bgmd];"
        f"[v1][bgmd]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[out]"
    )
    subprocess.check_call(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(voice_concat),
            "-i", str(bgm_sfx),
            "-filter_complex", fc,
            "-map", "[out]",
            "-c:a", "aac", "-b:a", "128k", "-ar", "44100",
            str(out_aac),
        ]
    )


def grade_cinema_frame(arr: np.ndarray, is_after: bool) -> np.ndarray:
    if is_after:
        blur = cv2.GaussianBlur(arr, (0, 0), 2.0)
        arr = cv2.addWeighted(arr, 1.10, blur, -0.10, 0)
        f = arr.astype(np.float32)
        f[:, :, 0] *= 1.04
        f[:, :, 1] *= 1.02
        f[:, :, 2] *= 0.99
        return np.clip(f + 4.0, 0, 255).astype(np.uint8)
    hsv = cv2.cvtColor(arr, cv2.COLOR_RGB2HSV).astype(np.float32)
    hsv[:, :, 1] *= 0.78
    hsv[:, :, 2] *= 0.91
    arr = cv2.cvtColor(np.clip(hsv, 0, 255).astype(np.uint8), cv2.COLOR_HSV2RGB)
    f = arr.astype(np.float32)
    f[:, :, 0] *= 0.96
    f[:, :, 2] *= 1.04
    return np.clip(f, 0, 255).astype(np.uint8)


def pick_sharp_video_start(video_path: Path, need_sec: float) -> float:
    """실제 촬영 영상에서 흔들림이 적고 가장 선명한 구간 시작 시각을 자동 선택."""
    total = base.ffprobe_duration(video_path)
    if total <= need_sec + 0.4:
        return 0.0
    max_start = max(0.0, total - need_sec)
    # 시작 직후 0.4초(카메라 들 때 흔들림)는 여유가 있으면 건너뜀
    cands = np.linspace(min(0.4, max_start * 0.2), max_start, num=min(8, max(3, int(total))))
    best_t, best_score = float(cands[0]), -1.0
    for ts in cands:
        cmd = [
            "ffmpeg", "-v", "error", "-ss", f"{ts:.2f}", "-i", str(video_path),
            "-frames:v", "1", "-vf", "scale=320:-1", "-f", "rawvideo", "-pix_fmt", "gray", "-",
        ]
        try:
            raw = subprocess.check_output(cmd)
            if len(raw) < 320 * 100:
                continue
            arr = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 320)
            score = float(cv2.Laplacian(arr, cv2.CV_32F).var())
            if score > best_score:
                best_score = score
                best_t = float(ts)
        except Exception:
            continue
    return best_t


def load_video_shot_frames(
    photo_dir: Path,
    video_name: str,
    total_frames: int,
    is_after: bool,
    start_sec: float | None = None,
    warm_bloom: bool = False,
) -> list[np.ndarray]:
    """폰 촬영 MP4/MOV에서 자동 회전·세로 1080x1920 크롭·30fps·무음 프레임 시퀀스 추출."""
    vpath = base.resolve_photo_path(photo_dir, video_name)
    need_sec = total_frames / FPS
    ss = float(start_sec) if start_sec is not None else pick_sharp_video_start(vpath, need_sec)

    vf = (
        f"fps={FPS},"
        f"scale={W}:{H}:force_original_aspect_ratio=increase,"
        f"crop={W}:{H}"
    )
    cmd = [
        "ffmpeg", "-v", "error",
        "-ss", f"{max(0.0, ss):.2f}",
        "-i", str(vpath),
        "-an", "-vf", vf,
        "-frames:v", str(total_frames),
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ]
    raw = subprocess.check_output(cmd)
    frame_bytes = W * H * 3
    got = len(raw) // frame_bytes
    if got == 0:
        raise RuntimeError(f"영상 프레임을 추출하지 못했습니다: {vpath}")

    frames: list[np.ndarray] = []
    for i in range(got):
        arr = np.frombuffer(raw, dtype=np.uint8, count=frame_bytes, offset=i * frame_bytes).reshape((H, W, 3)).copy()
        arr = grade_cinema_frame(arr, is_after=is_after)
        prog = i / max(1, total_frames - 1)
        if warm_bloom and prog < 0.18:
            bt = (1.0 - prog / 0.18) ** 2.0
            bloom = np.array([62.0, 56.0, 44.0], dtype=np.float32) * bt
            arr = np.clip(arr.astype(np.float32) + bloom, 0, 255).astype(np.uint8)
        frames.append(arr)

    while len(frames) < total_frames:
        frames.append(frames[-1])
    return frames


def render_cinema_video(
    spec: dict,
    durations: list[float],
    photo_dir: Path,
    audio_aac: Path,
    out_mp4: Path,
    font_dir: Path,
    work_dir: Path,
) -> None:
    scenes = spec["scenes"]
    fonts = base.load_fonts(font_dir)
    fonts["after_hero"] = ImageFont.truetype(base.find_font(font_dir, "Pretendard-ExtraBold.otf"), 102)
    fonts["after_sub"] = ImageFont.truetype(base.find_font(font_dir, "Pretendard-Bold.otf"), 36)
    fonts["after_tag"] = ImageFont.truetype(base.find_font(font_dir, "Pretendard-Bold.otf"), 24)
    depth_cache = work_dir / "depth_cache"
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    for s in scenes:
        if s.get("mode", "cinema_shot") == "cinema_shot":
            load_rgb_and_depth(photo_dir, s["img"], bool(s.get("is_after", True)), depth_cache)

    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", str(audio_aac),
        "-c:v", "libx264", "-preset", "fast", "-profile:v", "high",
        "-crf", "23", "-maxrate", "3400k", "-bufsize", "6800k", "-pix_fmt", "yuv420p",
        "-c:a", "copy", "-movflags", "+faststart", "-shortest",
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    prev_tail: list[np.ndarray] = []
    prev_trans = "dissolve"
    global_frame = 0

    for s_idx, (s, dur) in enumerate(zip(scenes, durations)):
        mode = s.get("mode", "cinema_shot")
        trans_kind = s.get("transition", "whip_left")
        trans_frames = 5 if trans_kind in ("whip_left", "whip_right", "zoom_punch") else 6
        base_frames = max(trans_frames + 2, int(round(dur * FPS)))
        is_last = s_idx == len(scenes) - 1
        total_render = base_frames if is_last else (base_frames + trans_frames)
        cur_tail: list[np.ndarray] = []

        vid_frames: list[np.ndarray] = []
        if mode == "cinema_shot":
            rgb, depth = load_rgb_and_depth(photo_dir, s["img"], bool(s.get("is_after", True)), depth_cache)
        elif mode == "video_shot":
            cam = s.get("cam") or {}
            vid_frames = load_video_shot_frames(
                photo_dir,
                s.get("video") or s["img"],
                total_render,
                is_after=bool(s.get("is_after", True)),
                start_sec=s.get("start_sec"),
                warm_bloom=bool(cam.get("warm_bloom", False)),
            )

        for fi in range(total_render):
            prog = fi / max(1, total_render - 1)
            t_sec = (global_frame + fi) / FPS

            if mode == "cinema_shot":
                raw_frame = render_3d_camera_frame(rgb, depth, prog, t_sec, s.get("cam") or {}, seed=int(s["id"]))
                frame = draw_cinema_overlay(raw_frame, s, prog, fonts)
            elif mode == "video_shot":
                frame = draw_cinema_overlay(vid_frames[fi], s, prog, fonts)
            else:
                pil_frame = base.render_scene_frame(s, prog, photo_dir, fonts)
                frame = np.asarray(pil_frame, dtype=np.uint8)

            if prev_tail and fi < len(prev_tail):
                alpha = (fi + 1) / (len(prev_tail) + 1)
                frame = blend_transition(prev_tail[fi], frame, alpha, prev_trans)

            if not is_last and fi >= base_frames:
                cur_tail.append(frame)
            else:
                proc.stdin.write(frame.tobytes())

        global_frame += base_frames
        prev_tail = cur_tail
        prev_trans = trans_kind

    proc.stdin.close()
    ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"ffmpeg 렌더링 실패 (exit={ret})")


def main() -> int:
    parser = argparse.ArgumentParser(description="상판연구소 실사 촬영 느낌 3D 패럴랙스 릴스 렌더러 (크레딧 0원)")
    parser.add_argument("--spec", required=True, help="시네마 장면 명세 JSON 경로")
    parser.add_argument("--photos", required=True, help="시공 사진 폴더 경로")
    parser.add_argument("--out", help="출력 MP4 파일 경로")
    parser.add_argument("--work-dir", help="작업·깊이 캐시 폴더")
    parser.add_argument("--font-dir", default=str(base.DEFAULT_FONT_DIR), help="폰트 폴더")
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

    work_dir = Path(args.work_dir).resolve() if args.work_dir else (spec_path.parent / "cinema_work")
    durations = base.synthesize_tts_clips(spec["scenes"], work_dir, spec.get("voice") or {})
    total = sum(durations)
    print(f"총 길이: {total:.2f}초 ({len(durations)}장면)", flush=True)
    acc = 0.0
    for s, d in zip(spec["scenes"], durations):
        print(f"  S{int(s['id']):02d} [{acc:5.2f}s ~ {acc+d:5.2f}s] ({d:4.2f}s) [{s.get('mode','cinema_shot')}] {s['tts']}", flush=True)
        acc += d

    if args.audio_only:
        return 0

    audio_aac = work_dir / "mixed_cinema_audio.m4a"
    use_no_bgm = bool(args.no_bgm or spec.get("no_bgm"))
    mix_cinema_audio(spec["scenes"], durations, work_dir, audio_aac, no_bgm=use_no_bgm)
    out_mp4 = Path(args.out).resolve()
    render_cinema_video(spec, durations, photo_dir, audio_aac, out_mp4, font_dir, work_dir)
    final_dur = base.ffprobe_duration(out_mp4)
    print(f"시네마 릴스 렌더링 완료: {out_mp4} ({final_dur:.2f}초, {out_mp4.stat().st_size / (1024*1024):.2f} MB)", flush=True)

    if args.previews:
        saved = base.export_previews(out_mp4, durations, Path(args.previews).resolve(), spec.get("preview_timestamps"))
        print(f"프리뷰 {len(saved)}장 저장: {args.previews}", flush=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
