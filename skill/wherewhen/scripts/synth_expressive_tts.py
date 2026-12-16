#!/usr/bin/env python3
"""
wherewhen 高表现力第一人称推理配音 + 卡点音效 + 律动侧链闪避混音生成器
用法:
  python3 synth_expressive_tts.py --beats beats.json --out-dir ./video_build [--voice zh-CN-YunjianNeural]
"""
import argparse
import json
import math
import os
import shutil
import subprocess
import wave
import numpy as np
from scipy import signal

SR = 44100

# 6 档推理情绪韵律表 (语速、音高、音量、默认句后戏剧停顿秒数)
MOOD_PROSODY = {
    "hook":     {"rate": "+2%",  "pitch": "-1Hz", "volume": "+4%", "pause": 0.45},
    "scan":     {"rate": "+9%",  "pitch": "+2Hz", "volume": "+2%", "pause": 0.22},
    "suspense": {"rate": "-5%",  "pitch": "-2Hz", "volume": "+4%", "pause": 0.42},
    "strike":   {"rate": "+4%",  "pitch": "-3Hz", "volume": "+7%", "pause": 0.38},
    "lock":     {"rate": "+3%",  "pitch": "+1Hz", "volume": "+4%", "pause": 0.32},
    "bet":      {"rate": "-4%",  "pitch": "+0Hz", "volume": "+8%", "pause": 1.45},
}


def find_edge_tts_cmd():
    direct = shutil.which("edge-tts")
    if direct:
        return [direct]
    for cand in [shutil.which("uv"), os.path.expanduser("~/.local/bin/uv"), "/opt/homebrew/bin/uv"]:
        if cand and os.path.exists(cand):
            return [cand, "tool", "run", "edge-tts"]
    raise RuntimeError("未找到 edge-tts 或 uv，请先安装 uv (https://docs.astral.sh/uv/) 或 pip install edge-tts")


def read_wav_mono(path):
    with wave.open(path, "rb") as wf:
        raw = wf.readframes(wf.getnframes())
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def write_wav_mono(path, arr):
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(np.clip(arr * 32767.0, -32767, 32767).astype(np.int16).tobytes())


def synth_one_beat(tts_base_cmd, voice, beat, out_dir):
    mood = beat.get("mood", "lock")
    preset = MOOD_PROSODY.get(mood, MOOD_PROSODY["lock"])
    rate = beat.get("rate", preset["rate"])
    pitch = beat.get("pitch", preset["pitch"])
    volume = beat.get("volume", preset["volume"])
    pause = float(beat.get("pause", preset["pause"]))

    mp3_path = os.path.join(out_dir, f"beat_{beat['id']}.mp3")
    wav_path = os.path.join(out_dir, f"beat_{beat['id']}.wav")

    cmd = tts_base_cmd + [
        "--voice", voice,
        f"--rate={rate}",
        f"--pitch={pitch}",
        f"--volume={volume}",
        "--text", beat["text"],
        "--write-media", mp3_path,
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    af = (
        "highpass=f=75,"
        "equalizer=f=190:t=q:w=1.1:g=1.8,"
        "equalizer=f=3400:t=q:w=1.3:g=1.2,"
        "acompressor=threshold=-18dB:ratio=2.3:attack=10:release=140"
    )
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-i", mp3_path,
        "-af", af, "-ar", str(SR), "-ac", "1", wav_path
    ], check=True)

    samples = read_wav_mono(wav_path)
    nz = np.where(np.abs(samples) > 0.0045)[0]
    if len(nz) > 0:
        s0 = max(0, nz[0] - int(0.025 * SR))
        s1 = min(len(samples), nz[-1] + int(0.085 * SR))
        samples = samples[s0:s1]
    write_wav_mono(wav_path, samples)
    return wav_path, len(samples) / float(SR), pause


def build_rhythmic_score(total_samples):
    """合成富有科技推进律动感的现代调查配乐 (120 BPM D小调脉冲合成器 + 柔和七和弦铺底)"""
    total_dur = total_samples / float(SR)
    music_L = np.zeros(total_samples, dtype=np.float32)
    music_R = np.zeros(total_samples, dtype=np.float32)

    chords = [
        [146.83, 220.00, 261.63, 329.63, 440.00],  # Dm9
        [116.54, 174.61, 220.00, 293.66, 392.00],  # Bb6/9
        [98.00,  146.83, 220.00, 261.63, 349.23],  # Gm9
        [110.00, 164.81, 220.00, 293.66, 329.63],  # A7sus4
    ]
    bar_dur = 4.0
    n_bars = int(math.ceil(total_dur / bar_dur))

    for b in range(n_bars):
        t0 = b * bar_dur
        t1 = min(total_dur, (b + 1) * bar_dur + 0.8)
        i0, i1 = int(t0 * SR), int(t1 * SR)
        if i1 <= i0:
            continue
        tb = np.arange(i1 - i0, dtype=np.float32) / SR
        dur_b = (i1 - i0) / SR
        env = np.sin(np.pi * np.clip(tb / dur_b, 0, 1)) ** 1.2
        notes = chords[b % len(chords)]

        pad_l = np.zeros_like(tb)
        pad_r = np.zeros_like(tb)
        for idx, freq in enumerate(notes):
            det = 1.0 + 0.002 * (idx - 2)
            pan = 0.3 + 0.4 * (idx / max(1, len(notes) - 1))
            w = 0.38 if idx == 0 else 0.20
            pad_l += w * (1.0 - pan * 0.4) * np.sin(2 * np.pi * freq * det * tb)
            pad_r += w * (0.6 + pan * 0.4) * np.sin(2 * np.pi * freq / det * tb + 0.35)

        arp_gate = np.exp(-((tb * 4.0) % 1.0) * 5.2)
        arp_idx = (tb * 4.0).astype(np.int32) % len(notes)
        arp_freqs = np.array(notes, dtype=np.float32)[arp_idx] * 2.0
        arp_phase = 2 * np.pi * np.cumsum(arp_freqs) / SR
        arp = 0.14 * arp_gate * np.sin(arp_phase)

        sub_gate = np.exp(-((tb * 2.0) % 1.0) * 4.0)
        sub = 0.26 * sub_gate * np.sin(2 * np.pi * (notes[0] * 0.5) * tb)

        music_L[i0:i1] += (pad_l + sub + arp * 0.8) * env
        music_R[i0:i1] += (pad_r + sub + arp * 1.2) * env

    b_lp, a_lp = signal.butter(2, 1350.0 / (SR * 0.5), btype="low")
    return signal.lfilter(b_lp, a_lp, music_L), signal.lfilter(b_lp, a_lp, music_R)


def inject_sfx(sfx_L, sfx_R, t_sec, kind):
    total_samples = len(sfx_L)
    i0 = max(0, int(t_sec * SR))
    if kind == "sub_boom":
        n = int(1.3 * SR)
        i1 = min(total_samples, i0 + n)
        ts = np.arange(i1 - i0, dtype=np.float32) / SR
        f_sw = 105.0 * np.exp(-ts * 2.6) + 35.0
        sub = 0.36 * np.sin(2 * np.pi * np.cumsum(f_sw) / SR) * np.exp(-ts * 2.1)
        chime = 0.11 * (np.sin(2*np.pi*880*ts) + 0.65*np.sin(2*np.pi*1318.5*ts)) * np.exp(-ts * 5.0)
        sfx_L[i0:i1] += sub + chime * 0.85
        sfx_R[i0:i1] += sub + chime * 1.15
    elif kind == "whip":
        ws = max(0, i0 - int(0.11 * SR))
        n = int(0.30 * SR)
        i1 = min(total_samples, ws + n)
        ts = np.arange(i1 - ws, dtype=np.float32) / SR
        rng = np.random.default_rng(ws + 17)
        noise = rng.normal(0, 1, len(ts)).astype(np.float32)
        bw, aw = signal.butter(2, [280/(SR*0.5), 2600/(SR*0.5)], btype="band")
        filt = signal.lfilter(bw, aw, noise) * (np.sin(np.pi * np.clip(ts / 0.30, 0, 1)) ** 2.4)
        pan = np.linspace(0.15, 0.85, len(ts))
        sfx_L[ws:i1] += 0.16 * filt * (1.0 - pan * 0.6)
        sfx_R[ws:i1] += 0.16 * filt * (0.4 + pan * 0.6)
    elif kind == "strike":
        n = int(0.35 * SR)
        i1 = min(total_samples, i0 + n)
        ts = np.arange(i1 - i0, dtype=np.float32) / SR
        rng = np.random.default_rng(i0 + 99)
        snap = 0.18 * rng.normal(0, 1, len(ts)).astype(np.float32) * np.exp(-ts * 38.0)
        tone = 0.14 * np.sin(2 * np.pi * (620.0 * np.exp(-ts * 3.5)) * ts) * np.exp(-ts * 8.0)
        sfx_L[i0:i1] += snap + tone
        sfx_R[i0:i1] += snap + tone
    elif kind in ("lock", "scan", "tick"):
        n = int(0.38 * SR)
        i1 = min(total_samples, i0 + n)
        ts = np.arange(i1 - i0, dtype=np.float32) / SR
        if kind == "tick":
            sig = 0.12 * np.sin(2 * np.pi * 1480.0 * ts) * np.exp(-ts * 28.0)
        else:
            f1, f2 = (1046.5, 1568.0) if kind == "lock" else (784.0, 1174.7)
            t2 = np.maximum(0.0, ts - 0.05)
            sig = 0.10 * (
                np.sin(2*np.pi*f1*ts)*np.exp(-ts*10.0)
                + 0.75 * np.sin(2*np.pi*f2*t2)*np.exp(-t2*11.0)*(ts > 0.05)
            )
        sfx_L[i0:i1] += sig * 0.85
        sfx_R[i0:i1] += sig * 1.15


def main():
    ap = argparse.ArgumentParser(description="生成高表现力逐拍神经配音与律动卡点混音")
    ap.add_argument("--beats", required=True, help="输入的 beats.json 路径")
    ap.add_argument("--out-dir", required=True, help="输出音频与 timeline.json 目录")
    ap.add_argument("--voice", default="zh-CN-YunjianNeural",
                    help="edge-tts 中文神经音色 (推荐 zh-CN-YunjianNeural / zh-CN-YunxiNeural / zh-CN-XiaoxiaoNeural)")
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    tts_cmd = find_edge_tts_cmd()
    with open(args.beats, encoding="utf-8") as f:
        beats = json.load(f)

    meta = []
    t_cursor = 0.55
    for b in beats:
        wav_p, dur, pause = synth_one_beat(tts_cmd, args.voice, b, args.out_dir)
        entry = {
            **b,
            "wav": wav_p,
            "start": round(t_cursor, 3),
            "speech_dur": round(dur, 3),
            "end": round(t_cursor + dur + pause, 3),
        }
        meta.append(entry)
        t_cursor += dur + pause
        print(f"Beat {b['id']} [{b.get('mood','lock'):8s}] {entry['start']:6.2f}s -> {entry['end']:6.2f}s | {b['text']}")

    total_dur = round(t_cursor + 0.65, 2)
    total_samples = int(total_dur * SR)
    t_arr = np.arange(total_samples, dtype=np.float32) / SR

    music_L, music_R = build_rhythmic_score(total_samples)
    sfx_L = np.zeros(total_samples, dtype=np.float32)
    sfx_R = np.zeros(total_samples, dtype=np.float32)

    voice_track = np.zeros(total_samples, dtype=np.float32)
    duck_mask = np.ones(total_samples, dtype=np.float32) * 0.21

    for idx, entry in enumerate(meta):
        sp = read_wav_mono(entry["wav"])
        sp = sp / (np.max(np.abs(sp)) + 1e-6) * 0.85
        i0 = int(entry["start"] * SR)
        i1 = min(total_samples, i0 + len(sp))
        voice_track[i0:i1] += sp[:i1 - i0]
        duck_mask[max(0, i0 - int(0.10*SR)):min(total_samples, i1 + int(0.12*SR))] = 0.095
        if entry.get("sfx"):
            inject_sfx(sfx_L, sfx_R, 0.12 if idx == 0 else entry["start"], entry["sfx"])

    win = int(0.15 * SR)
    duck_smooth = np.convolve(duck_mask, np.ones(win) / win, mode="same")
    master_env = np.clip(t_arr / 0.5, 0.0, 1.0) * np.clip((total_dur - t_arr) / 1.1, 0.0, 1.0)

    m_peak = max(np.max(np.abs(music_L)), np.max(np.abs(music_R)), 1e-6)
    mix_L = np.clip(voice_track + (music_L / m_peak) * duck_smooth * master_env + sfx_L * master_env, -0.96, 0.96)
    mix_R = np.clip(voice_track + (music_R / m_peak) * duck_smooth * master_env + sfx_R * master_env, -0.96, 0.96)

    stereo = np.empty((total_samples * 2,), dtype=np.int16)
    stereo[0::2] = (mix_L * 32767.0).astype(np.int16)
    stereo[1::2] = (mix_R * 32767.0).astype(np.int16)

    master_wav = os.path.join(args.out_dir, "master_audio.wav")
    with wave.open(master_wav, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(stereo.tobytes())

    tl_path = os.path.join(args.out_dir, "timeline.json")
    with open(tl_path, "w", encoding="utf-8") as f:
        json.dump({"total_duration": total_dur, "voice": args.voice, "segments": meta}, f, ensure_ascii=False, indent=2)
    print(f"Done: {total_dur:.2f}s -> {master_wav}")


if __name__ == "__main__":
    main()
