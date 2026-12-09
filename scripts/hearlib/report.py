"""REPORT.md (verdict first, plain words) from the measured results."""
from __future__ import annotations

import re
from collections import Counter

from .audio_io import no_dashes


def _fmt(v, nd=1):
    return "n/a" if v is None else f"{v:.{nd}f}"


def music_vs_voice(loud: dict, words: list[dict]) -> dict:
    """Median momentary loudness of voice and non-voice over word-covered 100 ms steps."""
    import numpy as np
    from .voice import word_mask
    v, nv = loud.get("voice"), loud.get("nonvoice")
    if not v or not nv or not v.get("t"):
        return {}
    t = np.array(v["t"])
    m = word_mask(words, t, pad=0.0) if words else np.ones(len(t), bool)
    vm = np.array(v["momentary_lufs"])
    nvm = np.interp(t, nv["t"], nv["momentary_lufs"])
    ok = m & (vm > -60)
    if ok.sum() < 10:
        return {}
    return {"voice_m_median": round(float(np.median(vm[ok])), 1),
            "nonvoice_m_median": round(float(np.median(nvm[ok])), 1),
            "music_under_voice_db": round(float(np.median(vm[ok] - nvm[ok])), 1)}


def write(path, meta: dict, pace: dict, pitch: dict, wl: dict, loud_rows: list[dict], mvv: dict,
          events: list[dict], tags_meta: dict, method: str, notes: list[str], silent: list | None = None):
    cand = [e for e in events if e.get("verdict", "candidate effect").startswith("candidate effect")]
    tiers = Counter(e["tier"] for e in cand)
    leaks = Counter(e.get("verdict") for e in events if not e.get("verdict", "candidate effect").startswith("candidate effect"))
    labs = Counter(e.get("label", "?") for e in cand if e["tier"] != "C faint")
    top_labs = ", ".join(f"{k} x{v}" for k, v in labs.most_common(6)) or "none"
    L = []
    L.append(f"# Hearing report: {meta['name']}")
    L.append("")
    L.append("## Verdict")
    leak_txt = ", ".join(f"{v} {k}" for k, v in leaks.items()) or "none"
    exact = [e for e in cand if str(e.get("music_fit", "")).startswith(("exact", "n/a"))]
    ex_t = Counter(e["tier"] for e in exact)
    v1 = (f"**{tiers.get('A clear', 0)} clear and {tiers.get('B audible', 0)} probably audible candidate "
          f"sound effects** that neither the music model nor the voice explains (music model: {method}); "
          f"{ex_t.get('A clear', 0)} clear and {ex_t.get('B audible', 0)} audible of them sit where the music "
          f"was removed exactly or in the voice stem, the rest may be music leak, so check `strips/`. "
          f"{tiers.get('C faint', 0)} faint candidates (under -20 dB of the mix) are mostly leftovers. "
          f"{len(events) - len(cand)} other detections were set aside ({leak_txt}).")
    v2 = f"Most common labels among the clear and audible candidates (CLAP guesses, not heard): {top_labs}."
    v3 = (f"The narrator speaks {_fmt(pace.get('words_per_minute'), 0)} words per minute at a median pitch of "
          f"{_fmt(pitch.get('median_hz'), 0)} Hz; the music sits about {_fmt(mvv.get('music_under_voice_db'))} dB "
          f"under the voice while words are spoken.") if pace.get("n_words") else "No speech was transcribed."
    L += [v1, v2, v3, ""]
    # weak = REPET-SIM only, or the loop's own repeats explain under half the file. (The earlier test,
    # "0% of frames" in method, also matched 90% and 100% and warned on the best-modelled reels.)
    cover = re.search(r"(\d+)% of frames", method)
    if method.startswith("repeat") or (cover is not None and int(cover.group(1)) < 50):
        L.append("**Warning: weak music model.** No bed was given and the music does not repeat inside this "
                 "file (or the file is shorter than one loop), so melody notes the model cannot explain show up "
                 "as candidates. Treat every candidate here as music until the spectrogram says otherwise.")
        L.append("")
    L.append("Everything here is MEASURED by tools on the audio. Nobody listened. Labels are model guesses: "
             "check them against `contact_sheet.png` (frame, mix and residual spectrogram for every event).")
    L.append("")
    L.append("## Files")
    L.append("| File | What it is |")
    L.append("|---|---|")
    for f, d in (("words.json, transcript.txt", "Whisper medium words with start and end times"),
                 ("voice.json", "pace (words per second over time), pauses, pitch, word levels"),
                 ("loudness.json", "EBU R128 momentary and short-term loudness every 100 ms, per track; silent stretches"),
                 ("cues.json", "every sound event with all measurements and labels"),
                 ("sfx.wav", "the sound-effect residual (non-voice minus music), to compare or reuse"),
                 ("stems/word_gaps.wav, stems/voice_tones.wav", "between-word track, and tones found in the voice stem"),
                 ("overview.png", "whole file: mix, residual with numbered events, loudness, pace"),
                 ("contact_sheet.png", "every event: video frame, mix and residual spectrogram, labels"),
                 ("strips/", "every 10 s: mix, and the mix with the music removed, with words, cuts and events"),
                 ("events/", "one small spectrogram PNG per event (and its video frame)"),
                 ("stems/", "the voice and non-voice stems used")):
        L.append(f"| `{f}` | {d} |")
    L.append("")
    L.append("## Voice")
    if pace.get("n_words"):
        L.append(f"- {pace['n_words']} words, {pace['first_word']} s to {pace['last_word_end']} s, "
                 f"**{pace['words_per_minute']} words per minute**.")
        L.append(f"- Pauses of 0.12 s or more: {pace['pauses_over_0.12s']} (median {pace['pause_median_s']} s, "
                 f"90th percentile {pace['pause_p90_s']} s); {pace['pauses_over_0.5s']} of 0.5 s or more.")
        lp = "; ".join(f"{p['length']} s after \"{p['after_word']}\" at {p['at']} s" for p in pace["longest_pauses"][:4])
        L.append(f"- Longest pauses: {lp}.")
    if pitch.get("median_hz"):
        L.append(f"- Pitch: median **{pitch['median_hz']} Hz**, 10th to 90th percentile {pitch['p10_hz']} to "
                 f"{pitch['p90_hz']} Hz ({pitch['range_semitones_p10_p90']} semitones).")
    if wl:
        L.append(f"- Voice level inside words: median {wl['word_rms_dbfs_median']} dBFS RMS "
                 f"(10th to 90th percentile {wl['word_rms_dbfs_p10']} to {wl['word_rms_dbfs_p90']}).")
    L.append("")
    L.append("## Loudness (EBU R128, ffmpeg)")
    L.append("| Track | Integrated LUFS | LRA LU | True peak dBFS | Short-term 10th to 90th pct |")
    L.append("|---|---|---|---|---|")
    for r in loud_rows:
        L.append(f"| {r['track']} | {_fmt(r['integrated_lufs'])} | {_fmt(r['lra_lu'])} | "
                 f"{_fmt(r['true_peak_dbfs'])} | {_fmt(r['short_term_p10'])} to {_fmt(r['short_term_p90'])} |")
    if silent is not None:
        sl = "; ".join(f"{a:.2f} to {b:.2f} s" for a, b in silent[:12]) + (" and more" if len(silent) > 12 else "")
        L.append(f"\nSilent stretches (whole mix under -60 dBFS for 0.5 s or more, ffmpeg silencedetect): "
                 f"{len(silent)}" + (f": {sl}." if silent else "."))
    if mvv:
        L.append(f"\nWhile words are spoken: voice momentary median {mvv['voice_m_median']} LUFS, non-voice "
                 f"{mvv['nonvoice_m_median']} LUFS, so the music bed sits **{mvv['music_under_voice_db']} dB under the voice**.")
    L.append("")
    L.append("## Sound events")
    L.append("Columns: onset (s); length (s); tier (share of the mix at the event's loudest 46 ms: A at least "
             "-10 dB, B -10 to -20, C below); level vs the narrator's median word level within 2 s; level vs the "
             "music around it; CLAP best label and probability; AST AudioSet top tag; the word being spoken; "
             "distance from the nearest picture cut (if a video was given).")
    L.append("")
    L.append("| # | onset | len | where | verdict | music removed | tier | share dB | vs voice dB | vs music dB | CLAP label (p) | AST top (P music) | word | onset minus cut s |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for e in events:
        w = e.get("word", {}).get("word", "")
        pm = e.get("ast_watch", {}).get("Music")
        where = {"word gaps": "gap", "voice-stem tones": "tone in voice stem"}.get(e["found_in"], "residual")
        mf = str(e.get("music_fit", "")).split(":")[0]
        L.append(f"| {e['id']} | {e['onset']:.2f} | {e['length']:.2f} | {where} | {e.get('verdict', '')} | {mf} | "
                 f"{e['tier']} | {e['share_of_mix_db']} | {e['vs_voice_db']} | {e['vs_music_db']} | "
                 f"{e.get('label', '')} ({e.get('label_score', 0):.2f}) | {e.get('ast_top', '')} "
                 f"({'' if pm is None else f'{pm:.2f}'}) | {w} | {e.get('onset_minus_cut_s', '')} |")
    L.append("")
    L.append("Verdict rule: AST P(Speech) at least 0.5, or a voice-shaped spectrum while a word is spoken, means "
             "voice leak (between words: P(Speech) at least 0.3 or a breath-type tag means voice or breath); "
             "otherwise candidate effect. Music leak is NOT called automatically (no read-out separated it in "
             "testing): the 'music removed' column says exact (a bed matched sample for sample there), "
             "approximate (leak possible) or modelled (no bed, leak likely). Check `strips/`. Tones found in the voice stem (one narrow partial above 900 Hz, not "
             "speech-shaped) are listed as candidate effect (tone) with their start and end pitch.")
    L.append("")
    L.append("## How it was measured, and how far to trust it")
    for n in notes:
        L.append(f"- {n}")
    if tags_meta:
        L.append(f"- Labels: CLAP `{tags_meta['clap_model']}` zero-shot over {len(tags_meta['clap_labels'])} "
                 f"prompts (\"{tags_meta['clap_prompt']}\", clip zero-padded, level-normalised), and AST "
                 f"`{tags_meta['ast_model']}` AudioSet tags. Both are guesses from a short, separated, sometimes "
                 "smeared clip. Treat a label as a hint and the spectrogram as the evidence.")
    path.write_text(no_dashes("\n".join(L)) + "\n")
