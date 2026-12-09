"""Pictures of sound: per-event spectrograms, one contact sheet, one overview of the whole file."""
from __future__ import annotations

import subprocess
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from .audio_io import FFMPEG  # noqa: E402

HOP = 512
FMAX = 16000


def mel_db(x: np.ndarray, sr: int, n_mels: int = 96) -> np.ndarray:
    import librosa
    S = librosa.feature.melspectrogram(y=x.astype(np.float32), sr=sr, n_fft=2048, hop_length=HOP,
                                       n_mels=n_mels, fmax=FMAX, power=2.0)
    return 10 * np.log10(np.maximum(S, 1e-12))


def _show(ax, S: np.ndarray, sr: int, t0: float, t1: float, vmax: float, rng: float = 70.0):
    a, b = int(t0 * sr / HOP), int(t1 * sr / HOP) + 1
    a, b = max(0, a), min(S.shape[1], b)
    ax.imshow(S[:, a:b], origin="lower", aspect="auto", cmap="magma", vmin=vmax - rng, vmax=vmax,
              extent=(a * HOP / sr, b * HOP / sr, 0, S.shape[0]))
    ax.set_yticks([])


def thumb(video: Path, t: float, out: Path, width: int = 200) -> Path | None:
    """One video frame at time t, scaled to `width` px."""
    out.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([FFMPEG, "-nostdin", "-y", "-v", "error", "-ss", f"{max(t, 0):.3f}", "-i", str(video),
                        "-frames:v", "1", "-vf", f"scale={width}:-2", str(out)], capture_output=True,
                       stdin=subprocess.DEVNULL)
    return out if r.returncode == 0 and out.exists() else None


def _window(ev: dict) -> tuple[float, float]:
    pad = 0.5
    return ev["start"] - pad, max(ev["end"], ev["start"] + 0.3) + pad


def event_png(path: Path, ev: dict, Smix: np.ndarray, Ssfx: np.ndarray, sr: int, vmax: float):
    """Two rows: the full mix and the sound-effect residual, the event marked in cyan."""
    t0, t1 = _window(ev)
    fig, axs = plt.subplots(2, 1, figsize=(3.4, 2.6), dpi=90, sharex=True)
    for ax, S, name in ((axs[0], Smix, "mix"), (axs[1], Ssfx, "sfx")):
        _show(ax, S, sr, t0, t1, vmax)
        ax.axvspan(ev["start"], ev["end"], color="cyan", alpha=0.12)
        ax.axvline(ev["onset"], color="cyan", lw=0.8)
        ax.set_ylabel(name, fontsize=7)
    axs[1].tick_params(labelsize=6)
    axs[0].set_title(f"#{ev['id']} {ev['onset']:.2f}s {ev.get('label', '')}", fontsize=7)
    fig.tight_layout(pad=0.3)
    fig.savefig(path)
    plt.close(fig)


def contact_sheet(path: Path, events: list[dict], Smix: np.ndarray, Stracks: dict, sr: int,
                  vmax: float, thumbs: dict, title: str, cols: int = 4):
    """All events on one sheet: frame (if video), mix and residual spectrograms, time and labels."""
    if not events:
        fig = plt.figure(figsize=(6, 1.5), dpi=80)
        fig.text(0.5, 0.5, f"{title}\nno events found", ha="center", va="center")
        fig.savefig(path)
        plt.close(fig)
        return
    rows = int(np.ceil(len(events) / cols))
    has_thumb = any(thumbs.values())
    cell_w = 4.6 if has_thumb else 3.4
    H = 2.9 * rows + 1.2
    fig = plt.figure(figsize=(cell_w * cols, H), dpi=72)
    fig.suptitle(title, fontsize=12, y=1 - 0.15 / H)
    gs = fig.add_gridspec(rows * 2, cols * (2 if has_thumb else 1),
                          width_ratios=([1.1, 2.0] * cols) if has_thumb else None,
                          hspace=0.75, wspace=0.12, top=1 - 1.1 / H, bottom=0.03,
                          left=0.01, right=0.99)
    for i, ev in enumerate(events):
        r, c = divmod(i, cols)
        cc = c * (2 if has_thumb else 1)
        if has_thumb:
            ax = fig.add_subplot(gs[2 * r: 2 * r + 2, cc])
            img = thumbs.get(ev["id"])
            if img is not None:
                ax.imshow(plt.imread(str(img)))
            ax.set_axis_off()
            cc += 1
        t0, t1 = _window(ev)
        Ssfx = Stracks.get(ev.get("found_in", "residual"), next(iter(Stracks.values())))
        row = {"word gaps": "gaps", "voice-stem tones": "tone"}.get(ev.get("found_in"), "sfx")
        for k, (S, name) in enumerate(((Smix, "mix"), (Ssfx, row))):
            ax = fig.add_subplot(gs[2 * r + k, cc])
            _show(ax, S, sr, t0, t1, vmax)
            ax.axvspan(ev["start"], ev["end"], color="cyan", alpha=0.12)
            ax.axvline(ev["onset"], color="cyan", lw=0.8)
            ax.tick_params(labelsize=6)
            if k == 0:
                ax.set_xticks([])
                lab = ev.get("label", "")
                ax.set_title(f"#{ev['id']} {ev['onset']:.2f}s {ev['tier'][0]} {ev['vs_voice_db']:+.0f}dB v voice"
                             f" ({row})\n"
                             f"{lab} {ev.get('label_score', 0):.2f} | AST {ev.get('ast_top', '')}\n"
                             f"{ev.get('verdict', '')}", fontsize=7, loc="left")
            else:
                ax.set_xlabel("")
            ax.set_ylabel(name, fontsize=6)
    fig.savefig(path)
    plt.close(fig)


def overview(path: Path, dur: float, Smix: np.ndarray, Ssfx: np.ndarray, sr: int, vmax: float,
             loud: dict, pace: dict, events: list[dict], cuts: list[float], title: str):
    """Whole file in four rows: mix, sfx residual with events, loudness of each track, speaking pace."""
    fig, axs = plt.subplots(4, 1, figsize=(26, 11), dpi=70, sharex=True,
                            gridspec_kw={"height_ratios": [2, 2, 1.6, 0.9]})
    _show(axs[0], Smix, sr, 0, dur, vmax)
    axs[0].set_ylabel("mix (mel)")
    _show(axs[1], Ssfx, sr, 0, dur, vmax)
    axs[1].set_ylabel("sfx residual (mel)")
    for ev in events:
        axs[1].axvspan(ev["start"], ev["end"], color="cyan", alpha=0.18)
        axs[1].text(ev["onset"], Ssfx.shape[0] * 0.97, str(ev["id"]), color="cyan", fontsize=8, va="top")
    for c in cuts:
        axs[0].axvline(c, color="white", lw=0.4, alpha=0.5)
    colours = {"mix": "black", "voice": "tab:blue", "nonvoice": "tab:green", "sfx": "tab:red", "bed": "tab:purple"}
    for name, d in loud.items():
        if d.get("t"):
            axs[2].plot(d["t"], np.maximum(d["momentary_lufs"], -70), lw=0.8, label=f"{name} M",
                        color=colours.get(name, None))
    axs[2].set_ylim(-70, -5)
    axs[2].set_ylabel("LUFS (400 ms)")
    axs[2].legend(loc="lower left", fontsize=8, ncol=5)
    axs[2].grid(alpha=0.3)
    if pace.get("wps"):
        axs[3].plot(pace["wps_t"], pace["wps"], color="tab:blue")
    axs[3].set_ylabel("words/s")
    axs[3].set_xlabel("time (s)")
    axs[3].set_xticks(np.arange(0, dur + 1, 5))
    axs[3].grid(alpha=0.3)
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def strips(out_dir: Path, dur: float, Smix: np.ndarray, Snomusic: np.ndarray, sr: int, vmax: float,
           words: list[dict], cuts: list[float], events: list[dict], name: str, span: float = 10.0,
           per_page: int = 3):
    """Pages of 10 s rows: mix, then voice + effects (music removed), with words, cuts and event ids.

    The second row is where an effect shows whatever stem the separator put it in: a whoosh is a
    vertical noise band that does not line up with a word, a ding is stacked flat lines, a hit is a
    short bright column reaching the bottom.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    starts = list(np.arange(0, dur, span))
    for p in range(0, len(starts), per_page):
        rows = starts[p:p + per_page]
        fig, axs = plt.subplots(2 * len(rows), 1, figsize=(20, 3.1 * len(rows)), dpi=70, squeeze=False)
        for i, t0 in enumerate(rows):
            t1 = min(t0 + span, dur)
            for k, (S, lab) in enumerate(((Smix, "mix"), (Snomusic, "music removed"))):
                ax = axs[2 * i + k, 0]
                _show(ax, S, sr, t0, t1, vmax)
                ax.set_xlim(t0, t0 + span)
                ax.set_ylabel(lab, fontsize=8)
                for c in cuts:
                    if t0 <= c <= t1:
                        ax.axvline(c, color="white", lw=0.8, ls="--", alpha=0.8)
                if k == 1:
                    for w in words:
                        if t0 <= w["start"] <= t1:
                            ax.text(w["start"], S.shape[0] * 0.92, w["w"], color="cyan", fontsize=7, rotation=0)
                    for e in events:
                        if t0 <= e["onset"] <= t1:
                            ax.axvline(e["onset"], color="lime", lw=0.8)
                            ax.text(e["onset"], 2, f"#{e['id']}", color="lime", fontsize=8)
                ax.set_xticks(np.arange(t0, t0 + span + 0.01, 0.5))
                ax.tick_params(labelsize=6)
        fig.suptitle(f"{name}: {rows[0]:.0f} to {min(rows[-1] + span, dur):.0f} s. White dashes = picture cuts, "
                     "green = events, cyan = words", fontsize=10)
        fig.tight_layout()
        fig.savefig(out_dir / f"strip-{int(rows[0]):03d}s.png")
        plt.close(fig)
