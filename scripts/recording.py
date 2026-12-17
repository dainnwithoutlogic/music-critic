"""Align overlapping real-time player segments and export one local stereo WAV."""
import json
import math
import os
from pathlib import Path
import sys
import wave

import numpy as np

RATE = 44100


def align(left, right, nominal):
    """Find the best sample offset in the overlap, rejecting unrelated audio."""
    overlap = min(len(left) - nominal, len(right))
    if overlap < RATE * 2:
        raise ValueError("续播重叠不足两秒，无法验证接缝。")
    # Playback clocks can drift by a few milliseconds. Match multiple short
    # windows and require agreement, so a periodic bass note cannot pick the cut.
    window = round(.18 * RATE)
    radius = min(RATE // 4, nominal)
    candidates = []
    for lead in range(RATE // 2, min(overlap - RATE // 2, RATE * 5), RATE // 4):
        base = nominal + lead - radius
        x = left[base:base + window + 2 * radius].mean(axis=1)
        y = right[lead:lead + window].mean(axis=1)
        y -= y.mean()
        energy = np.dot(y, y)
        if energy < len(y):
            continue
        size = 1 << (len(x) + len(y) - 1).bit_length()
        corr = np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(y[::-1], size), size)
        square = np.concatenate(([0.], np.cumsum(x * x)))
        powers = square[window:] - square[:-window]
        scores = corr[window-1:len(x)] / np.sqrt(np.maximum(1., powers) * energy)
        best = int(scores.argmax())
        if scores[best] >= .5:
            candidates.append((float(scores[best]), best - radius, lead))
    groups = [[item for item in candidates if abs(item[1] - shift) <= RATE * .004]
              for _, shift, _ in candidates]
    matches = max(groups, key=lambda group: sum(item[0] for item in group), default=[])
    if len(matches) < 3 or max(matches)[0] < .7:
        raise ValueError("重叠区间波形不匹配，请补录。")
    quality, shift, lead = max(matches)
    return nominal + shift, lead + window // 2, quality


def join(chunks, duration):
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("无效曲长。")
    target = round(duration * RATE)
    previous = -1
    joined = None
    cuts = []
    for at, pcm in chunks:
        if not math.isfinite(at) or at <= previous or not 0 <= at < duration:
            raise ValueError("录音片段顺序有误。")
        previous = at
        piece = np.frombuffer(pcm, dtype="<i2").reshape(-1, 2)
        if not len(piece) or not np.any(piece):
            raise ValueError("录音为空或静音。")
        if joined is None:
            if at != 0:
                raise ValueError("缺少开头，不能导出整曲。")
            joined = piece
            continue
        start, cut, quality = align(joined, piece, round(at * RATE))
        # Blend only the aligned samples to avoid a discontinuity at codec boundaries.
        width = RATE // 50
        pos = start + cut
        if start + len(piece) <= len(joined):
            raise ValueError("续播没有提供新的音频。")
        weights = np.linspace(0, 1, width)[:, None]
        mix = joined[pos:pos+width] * (1 - weights) + piece[cut:cut+width] * weights
        joined = np.concatenate((joined[:pos], np.rint(mix).astype('<i2'), piece[cut+width:]))
        cuts.append(dict(at=round(pos/RATE, 4), correlation=round(quality, 4),
                         offset_ms=round((start/RATE - at)*1000, 3)))
    if joined is None or len(joined) < target - RATE // 20 or len(joined) > target + RATE // 4:
        raise ValueError("录音与曲长不符，请检查首尾和缺段。")
    return joined[:target], cuts


def export(path, duration, chunks):
    if path.suffix.lower() != ".wav":
        raise ValueError("录音请指定新 .wav 文件。")
    data, cuts = join(chunks, duration)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Never replace an existing recording or write the raw stream to a shared cache.
    with open(path, 'xb', opener=lambda name, flags: os.open(name, flags, 0o600)) as fp:
        with wave.open(fp, 'wb') as out:
            out.setparams((2, 2, RATE, 0, 'NONE', ''))
            out.writeframes(data.tobytes())
    return dict(path=str(path.resolve()), seconds=round(len(data)/RATE, 6), joins=cuts)


def read_parts(meta, stream):
    for at, length in meta:
        if length <= 0 or length % 4:
            raise ValueError("录音采样长度错误。")
        raw = stream.read(length)
        if len(raw) != length:
            raise ValueError("录音数据不完整。")
        yield at, raw


if __name__ == "__main__":
    try:
        dest, seconds, description = sys.argv[1:]
        print(json.dumps(export(Path(dest), float(seconds),
                                read_parts(json.loads(description), sys.stdin.buffer))))
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
