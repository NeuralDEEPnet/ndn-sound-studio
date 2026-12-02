"""WAV / MP3 export and the branded spectrogram card."""
from __future__ import annotations

import os
import shutil
import subprocess
import numpy as np
from scipy.io import wavfile

from .core import SR

BRAND = "Neural Deep Net Sound Studio"
ARTIST = "Neural Deep Net"
SITE = "neuraldeep.net"


def write_wav(path, x, bits=16, fade_edges=True):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    from .core import fade
    x = np.asarray(x, dtype=float)
    if fade_edges:  # never start/stop on a click (skip for seamless loops)
        x = fade(x, 0.0005, 0.012)
    peak = np.max(np.abs(x)) or 1.0
    if peak > 1.0:
        x = x / peak
    if bits == 16:
        dither = (np.random.default_rng(0).random(x.shape) - np.random.default_rng(1).random(x.shape)) / 32768
        data = np.clip((x + dither) * 32767, -32768, 32767).astype(np.int16)
    else:
        data = x.astype(np.float32)
    wavfile.write(path, SR, data)
    return path


def to_mp3(wav_path, title="Untitled", genre="Electronic", bitrate="256k"):
    if not shutil.which("ffmpeg"):
        return None
    mp3 = os.path.splitext(wav_path)[0] + ".mp3"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav_path, "-b:a", bitrate,
                    "-metadata", f"title={title}", "-metadata", f"artist={ARTIST}",
                    "-metadata", f"album={BRAND}", "-metadata", f"genre={genre}",
                    "-metadata", f"comment=Designed by Neural Deep Net · {SITE}", mp3], check=True)
    return mp3


def stats(x):
    mono = x.mean(axis=1) if x.ndim == 2 else x
    peak = float(np.max(np.abs(mono)) or 1e-9)
    rms = float(np.sqrt(np.mean(mono ** 2)) or 1e-9)
    return {"seconds": round(len(mono) / SR, 2), "peak_dbfs": round(float(20 * np.log10(peak)), 2),
            "rms_dbfs": round(float(20 * np.log10(rms)), 2), "crest_db": round(float(20 * np.log10(peak / rms)), 2),
            "clipped_samples": int(np.sum(np.abs(x) >= 0.9999))}


def spectrogram_card(x, path, title="", subtitle=""):
    """Dark neon waveform + spectrogram poster with NDN branding."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap

    mono = x.mean(axis=1) if x.ndim == 2 else x
    cmap = LinearSegmentedColormap.from_list("ndn", ["#05060a", "#1a0b3d", "#6a00ff", "#00e5ff", "#f0ff4a"])
    fig = plt.figure(figsize=(12, 6.2), facecolor="#05060a")
    ax_w = fig.add_axes([0.05, 0.62, 0.9, 0.2])
    ax_s = fig.add_axes([0.05, 0.12, 0.9, 0.48])
    t = np.arange(len(mono)) / SR
    step = max(1, len(mono) // 6000)
    ax_w.fill_between(t[::step], mono[::step], -mono[::step], color="#00e5ff", lw=0, alpha=0.85)
    ax_w.set_xlim(0, t[-1])
    ax_w.axis("off")
    ax_s.specgram(mono, NFFT=2048, Fs=SR, noverlap=1536, cmap=cmap, scale="dB", vmin=-120)
    ax_s.set_yscale("symlog", linthresh=200)
    ax_s.set_ylim(30, 18000)
    ax_s.set_facecolor("#05060a")
    for sp in ax_s.spines.values():
        sp.set_visible(False)
    ax_s.tick_params(colors="#6b7280", labelsize=8)
    ax_s.set_xlabel("seconds", color="#6b7280", fontsize=8)
    ax_s.set_ylabel("Hz", color="#6b7280", fontsize=8)
    fig.text(0.05, 0.92, title.upper(), color="#ffffff", fontsize=20, fontweight="bold", family="monospace")
    fig.text(0.05, 0.875, subtitle, color="#00e5ff", fontsize=10, family="monospace")
    fig.text(0.95, 0.92, "NEURAL DEEP NET", color="#a78bfa", fontsize=12, ha="right", fontweight="bold", family="monospace")
    fig.text(0.95, 0.885, "SOUND STUDIO", color="#00e5ff", fontsize=9, ha="right", family="monospace")
    fig.text(0.95, 0.03, f"designed by Neural Deep Net · {SITE}", color="#6b7280", fontsize=8, ha="right", family="monospace")
    fig.savefig(path, dpi=110, facecolor=fig.get_facecolor())
    plt.close(fig)
    return path
