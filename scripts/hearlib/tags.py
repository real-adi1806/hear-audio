"""Name each sound: CLAP zero-shot against a list of likely sound effects, and AST AudioSet top 3.

Both models run offline from the Hugging Face cache. Reject classes (music, speech, silence) are in the
CLAP list on purpose: an event whose best label is one of them is probably music or voice leaking
through the separation, not a sound effect.
"""
from __future__ import annotations


import numpy as np

CLAP_ID = "laion/clap-htsat-unfused"
AST_ID = "MIT/ast-finetuned-audioset-10-10-0.4593"

SFX_LABELS = [
    "pop", "bubble pop", "whoosh", "swoosh", "whip", "ding", "chime", "bell", "coin", "cash register",
    "camera shutter", "gavel", "thud", "impact hit", "punch", "boom", "rumble", "riser", "record scratch",
    "glass shatter", "clock tick", "clock ticking", "heartbeat", "notification", "beep", "typing",
    "footsteps", "snow crunch", "door", "applause", "crowd", "gasp", "laugh", "crying", "sniff", "sigh",
    "cartoon boing", "magic sparkle", "shimmer", "wind", "ice crack", "splash", "water", "dog whimper",
    "dog bark", "paper rustle", "page turn", "glitch", "static noise", "slide whistle", "whistle",
]
REJECT_LABELS = ["music", "piano music", "guitar music", "a person speaking", "silence"]
PROMPT = "the sound of {}"


def _to48k(x: np.ndarray, sr: int) -> np.ndarray:
    import librosa
    return librosa.resample(x.astype(np.float32), orig_sr=sr, target_sr=48000)


def _to16k(x: np.ndarray, sr: int) -> np.ndarray:
    import librosa
    return librosa.resample(x.astype(np.float32), orig_sr=sr, target_sr=16000)


def _feat(out):
    """transformers 4 returns a tensor from get_*_features; 5 may return an output object."""
    import torch
    if isinstance(out, torch.Tensor):
        return out
    for name in ("pooler_output", "text_embeds", "audio_embeds", "last_hidden_state"):
        v = getattr(out, name, None)
        if v is not None:
            return v
    raise TypeError(f"unexpected feature output {type(out)}")


def clap_scores(clips: list[np.ndarray], sr: int, labels: list[str] | None = None,
                padding: str = "pad", batch: int = 8) -> dict:
    """Zero-shot CLAP. Returns labels, softmax probabilities [n_clips, n_labels] and raw cosine."""
    import torch
    from transformers import ClapModel, ClapProcessor

    labels = labels or (SFX_LABELS + REJECT_LABELS)
    model = ClapModel.from_pretrained(CLAP_ID).eval()
    proc = ClapProcessor.from_pretrained(CLAP_ID)
    with torch.no_grad():
        tin = proc.tokenizer([PROMPT.format(l) for l in labels], padding=True, return_tensors="pt")
        temb = _feat(model.get_text_features(**tin))
        temb = temb / temb.norm(dim=-1, keepdim=True)
        scale = float(model.logit_scale_a.exp())
        cos_all = []
        for i in range(0, len(clips), batch):
            aud = [_to48k(c, sr) for c in clips[i:i + batch]]
            ain = proc.feature_extractor(aud, sampling_rate=48000, return_tensors="pt", padding=padding)
            aemb = _feat(model.get_audio_features(**ain))
            aemb = aemb / aemb.norm(dim=-1, keepdim=True)
            cos_all.append((aemb @ temb.T).cpu().numpy())
    cos = np.concatenate(cos_all) if cos_all else np.zeros((0, len(labels)))
    z = cos * scale
    p = np.exp(z - z.max(axis=1, keepdims=True))
    p /= p.sum(axis=1, keepdims=True)
    return {"labels": labels, "prob": p, "cos": cos, "padding": padding, "temperature": scale}


WATCH = ("Music", "Speech", "Sound effect")  # AudioSet classes read out for every clip


def ast_top(clips: list[np.ndarray], sr: int, k: int = 3, batch: int = 8) -> list[dict]:
    """AudioSet tags from AST (sigmoid scores): top k per clip, plus P(Music), P(Speech), P(Sound effect)."""
    import torch
    from transformers import ASTFeatureExtractor, ASTForAudioClassification

    model = ASTForAudioClassification.from_pretrained(AST_ID).eval()
    fe = ASTFeatureExtractor.from_pretrained(AST_ID)
    out = []
    with torch.no_grad():
        for i in range(0, len(clips), batch):
            aud = [_to16k(c, sr) for c in clips[i:i + batch]]
            inp = fe(aud, sampling_rate=16000, return_tensors="pt")
            prob = torch.sigmoid(model(**inp).logits).cpu().numpy()
            ids = {name: model.config.label2id[name] for name in WATCH if name in model.config.label2id}
            for row in prob:
                top = np.argsort(-row)[:k]
                out.append({"top": [(model.config.id2label[int(j)], round(float(row[j]), 3)) for j in top],
                            "watch": {name: round(float(row[j]), 3) for name, j in ids.items()}})
    return out


def top_labels(scores: dict, i: int, k: int = 3) -> list[tuple[str, float]]:
    p = scores["prob"][i]
    order = np.argsort(-p)[:k]
    return [(scores["labels"][j], round(float(p[j]), 3)) for j in order]
