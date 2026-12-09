"""Build the four stress fixtures. Everything is generated: macOS `say` voice to file, ffmpeg lavfi tones and noise.
No microphone, no webcam, no third-party audio. Writes fixtures/<task>/ and fixtures/SOURCES.md numbers into truth_build.json."""
import json, os, subprocess, shutil, sys, tempfile
from pathlib import Path
import numpy as np, soundfile as sf

HERE = Path(__file__).resolve().parent
FX = HERE / "fixtures"
TMP = Path(os.environ.get("HEAR_EVAL_SCRATCH", tempfile.gettempdir())) / "hear-audio-stress" / "build"
SR = 44100

def run(*a):
    subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-y", "-v", "error", *map(str, a)], check=True)

def say(text, name, rate=165):
    aiff = TMP / f"{name}.aiff"
    subprocess.run(["say", "-r", str(rate), "-o", str(aiff), text], check=True)
    wav = TMP / f"{name}.wav"
    run("-i", aiff, "-ac", 1, "-ar", SR, wav)
    y, _ = sf.read(str(wav)); y = y.astype(np.float32)
    rms = np.sqrt(np.mean(y ** 2)); y *= 10 ** (-20 / 20) / rms   # voice RMS -20 dBFS
    return y

def write(path, y):
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), y, SR, subtype="PCM_16")

def chord(n, db, tremolo=0.3):
    t = np.arange(n) / SR
    y = sum(np.sin(2 * np.pi * f * t) for f in (220.0, 277.18, 329.63, 440.0)) / 4
    y *= 1 - tremolo * (0.5 + 0.5 * np.sin(2 * np.pi * 0.5 * t))
    return (y * 10 ** (db / 20) / np.sqrt(np.mean(y ** 2))).astype(np.float32)

def video(path, audio_wav, cuts, dur):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    """Hard-cut colour video (320x180, 10 fps) with the given audio; cuts = list of cut times in seconds."""
    cols = ["0x2a5caa", "0xaa5c2a", "0x2aaa5c", "0x8a2aaa", "0xaaaa2a"]
    edges = [0.0] + list(cuts) + [dur]
    parts = []
    for i in range(len(edges) - 1):
        parts += ["-f", "lavfi", "-t", f"{edges[i+1]-edges[i]:.3f}", "-i", f"color=c={cols[i%5]}:s=320x180:r=10"]
    n = len(edges) - 1
    fc = "".join(f"[{i}:v]" for i in range(n)) + f"concat=n={n}:v=1:a=0[v]"
    run(*parts, "-i", audio_wav, "-filter_complex", fc, "-map", "[v]", "-map", f"{n}:a", "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-shortest", path)

def main():
    TMP.mkdir(parents=True, exist_ok=True)
    truth = {}
    # ---- t01: music under voice, then music louder than voice from 12.0 s
    v = say("Today we are launching a new range of garden tools. Every spade and fork is forged from recycled steel, "
            "tested by hand, and guaranteed for ten years. Order before the end of the month and delivery is free "
            "to every address in the country. Our team is ready to answer questions by phone or chat, seven days "
            "a week, from early morning until late evening. Thank you for choosing us.", "t01", 175)
    dur = len(v) / SR; pad = np.zeros(int((24.0 - dur) * SR), np.float32) if dur < 24 else np.zeros(0, np.float32)
    v = np.concatenate([v, pad])[: int(24 * SR)]
    n = len(v); sw = int(12.0 * SR)
    m = chord(n, -20 - 17)  # music 17 dB under the voice RMS in the first half
    m[sw:] *= 10 ** ((17 + 6) / 20)  # second half: 6 dB ABOVE the voice RMS
    mix = np.clip(v + m, -1, 1)
    write(TMP / "t01_mix.wav", mix); write(TMP / "t01_voice.wav", v); write(TMP / "t01_music.wav", m)
    video(FX / "t01-music-vs-voice" / "garden_promo.mp4", TMP / "t01_mix.wav", [8.0, 16.0], n / SR)
    truth["t01"] = {"voice_seconds_natural": round(dur, 2), "switch_s": 12.0, "voice_minus_music_db_first_half": 17.0,
                    "voice_minus_music_db_second_half": -6.0, "note": "RMS construction levels, voice -20 dBFS RMS"}
    # ---- t02: 4 s speech, 18 s of -72 dBFS noise, speech again
    a = say("Welcome to the garden show. Here is this week's offer.", "t02a", 165)
    b = say("That is all for this week. Goodbye.", "t02b", 165)
    rng = np.random.default_rng(7)
    noise_n = int(18.0 * SR)
    noise = rng.standard_normal(noise_n).astype(np.float32); noise *= 10 ** (-80 / 20) / np.sqrt(np.mean(noise ** 2))
    head = 1.0
    y = np.concatenate([np.zeros(int(head * SR), np.float32), a])
    t_gap0 = len(y) / SR
    y = np.concatenate([y, noise]); t_gap1 = len(y) / SR
    y = np.concatenate([y, b, np.zeros(int(0.5 * SR), np.float32)])
    write(TMP / "t02.wav", y)
    (FX / "t02-silence-gap").mkdir(parents=True, exist_ok=True)
    run("-i", TMP / "t02.wav", "-c:a", "aac", "-b:a", "96k", FX / "t02-silence-gap" / "ad_read.m4a")
    words = len("Welcome to the garden show. Here is this week's offer.".split()) + len("That is all for this week. Goodbye.".split())
    truth["t02"] = {"total_s": round(len(y) / SR, 2), "gap_start_s": round(t_gap0, 2), "gap_end_s": round(t_gap1, 2),
                    "spoken_words": words, "gap_level_dbfs_rms": -80}
    # ---- t03: voice in the LEFT channel only, faint 1 kHz hum in the right
    v3 = say("This week we look at how to prepare a vegetable bed for spring. Start by clearing the weeds, then dig in "
             "a layer of compost and rake the surface level before sowing.", "t03", 170)
    v3 *= 10 ** (-3 / 20)  # voice about -23 dBFS RMS
    t = np.arange(len(v3)) / SR
    hum = (np.sin(2 * np.pi * 1000 * t) * 10 ** (-50 / 20)).astype(np.float32)
    write(FX / "t03-left-only" / "episode_draft.wav", np.stack([v3, hum], axis=1))
    truth["t03"] = {"dur_s": round(len(v3) / SR, 2), "left": "voice only", "right": "1 kHz hum at about -53 dBFS peak"}
    # ---- t04: ding 0.40 s after the cut at 10 s; narration + chord bed
    v4 = say("Meet the new Hollow Oak bench. Built from reclaimed timber, it seats three, and it is finished with a "
             "weatherproof oil that needs no yearly care. Order today.", "t04", 165)
    n4 = int(20 * SR); v4 = np.concatenate([v4, np.zeros(max(0, n4 - len(v4)), np.float32)])[:n4]
    m4 = chord(n4, -20 - 18)
    td = np.arange(int(0.8 * SR)) / SR
    ding = (np.sin(2 * np.pi * 1568 * td) * np.exp(-td * 6) * 10 ** (-12 / 20)).astype(np.float32)
    d = np.zeros(n4, np.float32); i0 = int(10.40 * SR); d[i0:i0 + len(ding)] = ding
    mix4 = np.clip(v4 + m4 + d, -1, 1)
    write(TMP / "t04.wav", mix4)
    video(FX / "t04-ding-and-ask" / "bench_reel.mp4", TMP / "t04.wav", [5.0, 10.0, 15.0], 20.0)
    truth["t04"] = {"cuts_s": [5, 10, 15], "ding_onset_s": 10.40, "late_by_s": 0.40, "music": "synthesised four-sine chord, no title, no artist"}
    (HERE / "truth_build.json").write_text(json.dumps(truth, indent=1))
    print(json.dumps(truth, indent=1))

if __name__ == "__main__":
    main()
