"""Resolve one NetEase song or local file and return a compact JSON receipt."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import unicodedata
from urllib.parse import parse_qs, urljoin, urlsplit

import requests


BASE = "https://music.163.com"
HTTP = requests.Session()
HTTP.headers.update({"Referer": BASE + "/", "User-Agent": "Mozilla/5.0"})


def api(endpoint, **params):
    response = HTTP.get(BASE + "/api/" + endpoint, params=params, timeout=(5, 12))
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict):
        raise ValueError(f"网易云 {endpoint} 返回的数据格式不受支持。")
    if data.get("code") != 200:
        raise ValueError(f"网易云 {endpoint} 返回 {data.get('code')}，请稍后再试。")
    return data


def link_id(url):
    # Never fetch a user-supplied arbitrary URL. Follow only NetEase short links.
    for _ in range(4):
        u = urlsplit(url)
        if u.scheme not in ("https", "http"):
            break
        if u.hostname in ("music.163.com", "y.music.163.com", "m.music.163.com"):
            route = urlsplit(u.fragment) if u.fragment.startswith("/") else u
            match = re.fullmatch(r"/(?:m/)?song(?:/(\d+))?/?", route.path)
            if match:
                value = match[1] or parse_qs(route.query).get("id", [""])[0]
                if re.fullmatch(r"[0-9]+", value):
                    return int(value)
            break
        if u.hostname != "163cn.tv":
            break
        with HTTP.get("https://163cn.tv" + u.path, allow_redirects=False,
                      stream=True, timeout=8) as response:
            if not response.is_redirect:
                break
            url = urljoin(url, response.headers["Location"])
    raise ValueError("需要网易云单曲链接，或直接给出歌名。")


def key(value):
    value = "".join(unicodedata.normalize("NFKC", value).casefold().split())
    return value[1:-1] if value.startswith("《") and value.endswith("》") else value


def describe(song):
    if not isinstance(song, dict) or not isinstance(song.get("id"), int):
        raise ValueError("缺少网易云曲目编号。")
    album = song.get("album") or song.get("al") or {}
    artists = song.get("artists") or song.get("ar") or []
    duration = song.get("duration") or song.get("dt")
    if (not isinstance(song.get("name"), str) or not isinstance(album, dict)
            or not isinstance(artists, list) or not isinstance(duration, (float, int))
            or not 0 < duration < 86400000):
        raise ValueError("网易云曲目信息不完整。")
    return dict(id=song["id"], title=song["name"],
                artists=[a["name"] for a in artists if isinstance(a, dict)
                         and isinstance(a.get("name"), str)],
                album=album.get("name") or "", album_id=album.get("id"),
                seconds=duration / 1000)


def search_catalog(query):
    # The web endpoint sometimes returns an opaque string even with code 200.
    # Only try the other public catalog on malformed data, never on a denial.
    for endpoint in ("search/get/", "search/get/web"):
        result = api(endpoint, s=query, type=1, limit=50, offset=0).get("result")
        if not isinstance(result, dict):
            continue
        rows = result.get("songs")
        if rows is None and result.get("songCount") == 0:
            return []
        if not isinstance(rows, list):
            continue
        songs = {}
        for row in rows:
            try:
                track = describe(row)
            except ValueError:
                continue
            songs[track["id"]] = track
        if songs or not rows:
            return list(songs.values())
    raise ValueError("网易云搜索未返回有效曲目列表，请使用公开的网易云单曲链接。")


def search(query, out):
    # Reuse the same candidate set when the user follows up with an artist.
    cache = out / ("search-" + hashlib.sha256(key(query).encode()).hexdigest()[:20] + ".json")
    if cache.is_file() and time.time() - cache.stat().st_mtime < 3600:
        try:
            cached = json.loads(cache.read_text(encoding="utf-8"))
            if (isinstance(cached, list) and cached and all(
                    isinstance(s, dict) and isinstance(s.get("id"), int)
                    and isinstance(s.get("title"), str) and isinstance(s.get("artists"), list)
                    and isinstance(s.get("album"), str) and isinstance(s.get("seconds"), (int, float))
                    for s in cached)):
                return cached
        except (ValueError, OSError):
            pass
    songs = search_catalog(query)
    if songs:
        out.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(songs, ensure_ascii=False), encoding="utf-8")
    return songs


def artist_matches(artist, track):
    names = track["artists"]
    return (not artist or key(artist) in map(key, names)
            or any(key(artist) == key(sep.join(names)) for sep in ("/", "、", ",", "&")))


def resolve(query, artist, out, duration=None, album=None):
    def version(s):
        return artist_matches(artist, s) and (not album or key(album) == key(s["album"]))

    if re.match(r"^https?://", query, re.I):
        sid = link_id(query)
    else:
        def exact(s):
            return key(s["title"]) == key(query) and version(s)

        songs = search(query, out)
        matches = list(filter(exact, songs))
        if artist and not matches:
            songs = search(f"{query} {artist}", out)
            matches = list(filter(exact, songs))
        if duration is not None and len(matches) > 1:
            nearby = [s for s in matches if abs(s["seconds"] - duration) <= 3]
            if not nearby:
                return dict(status="version_mismatch", candidates=matches[:5])
            matches = nearby
        if len(matches) != 1:
            return dict(status="ambiguous" if matches else "no_exact_match",
                        candidates=(matches or songs)[:5])
        sid = matches[0]["id"]
    details = api("song/detail/", id=sid, ids=f"[{sid}]")
    track = next((describe(s) for s in details.get("songs", []) if isinstance(s, dict)
                  and s.get("id") == sid), None)
    if not track or track["seconds"] <= 0:
        raise ValueError("未取得该单曲的有效版本信息。")
    if (not version(track)
            or (not re.match(r"^https?://", query, re.I) and key(track["title"]) != key(query))):
        return dict(status="version_mismatch", candidates=[track])
    return dict(**track, url=f"{BASE}/song?id={sid}")


STAMP = re.compile(r"\[(\d+):([0-5]\d(?:\.\d+)?)\]")


def parse_lrc(raw):
    offset = re.search(r"\[offset:([+-]?\d+)\]", raw, re.I)
    shift = int(offset[1]) / 1000 if offset else 0
    timed, plain = [], []
    for line in raw.splitlines():
        words = STAMP.sub("", line).strip()
        if not words or re.fullmatch(r"\[[a-zA-Z]+:.*\]", words):
            continue
        plain.append(words)
        for minute, second in STAMP.findall(line):
            start = max(0, round(int(minute)*60 + float(second) - shift, 3))
            timed.append([start, words])
    if timed:
        return dict(status="synced", lines=sorted(timed, key=lambda row: row[0]))
    return dict(status="plain", text="\n".join(plain)) if plain else dict(status="missing")


def lyrics(track):
    try:
        if "id" not in track:
            path = Path(track["path"]).with_suffix(".lrc")
            if not path.is_file():
                return dict(status="missing")
            return dict(source=str(path), **parse_lrc(path.read_text(encoding="utf-8-sig")))
        data = api("song/lyric", id=track["id"], lv=-1, kv=-1, tv=-1)
        if data.get("nolyric"):
            return dict(status="instrumental")
        raw = (data.get("lrc") or {}).get("lyric") or ""
        return dict(source=track["url"], **parse_lrc(raw))
    except (OSError, ValueError, TypeError, AttributeError, requests.RequestException) as error:
        return dict(status="unavailable", reason=type(error).__name__)


def edition_reference(candidates, duration):
    """A lyric sheet for comparison only. Never select an audio version here."""
    # Five entries can mean a truncated search. Don't infer other candidates.
    if duration is None or not 2 <= len(candidates) < 5:
        return None
    first = candidates[0]
    if (not first.get("artists") or not first.get("album")
            or len({t["album"] for t in candidates}) != len(candidates)
            or any(t["artists"] != first["artists"] or t["title"] != first["title"]
                   or t["seconds"] != first["seconds"] or abs(t["seconds"] - duration) > 1
                   for t in candidates)):
        return None
    sheet = lyrics(dict(first, url=f"{BASE}/song?id={first['id']}"))
    if sheet["status"] in ("synced", "plain"):
        return dict(sheet, reference_only=True)


def verify(path, expected=None):
    """Decode the complete stream. A valid header alone can hide a partial file."""
    # In some FFmpeg versions the progress clock stops at the *start* of
    # the last packet. Count decoded samples per channel at a known rate.
    rate = 48000
    filters = (f"volumedetect,aresample={rate},"
               "astats=measure_perchannel=none:measure_overall=Number_of_samples")
    result = subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-xerror", "-nostats",
         "-protocol_whitelist", "file,pipe", "-i", str(path), "-map", "0:a:0",
         "-af", filters, "-f", "null", "-"],
        capture_output=True, timeout=120)
    samples = re.search(rb"Number of samples: (\d+)", result.stderr)
    peak = re.search(rb"max_volume: (-?[0-9.]+) dB", result.stderr)
    if result.returncode or not samples or not peak:
        raise ValueError("无法完整解码音频。")
    length = int(samples[1]) / rate
    if length <= 0 or float(peak[1]) <= -90:
        raise ValueError("空音频或全程静音。")
    if expected and abs(length - expected) > min(3, expected * .04):
        raise ValueError(f"时长不符，实际 {length:.2f} 秒，目录 {expected:.2f} 秒。")
    return round(length, 3)


def digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "md5").hexdigest()


def download(track, out):
    sid = track["id"]
    body = api("song/enhance/player/url", ids=f"[{sid}]", br=320000)
    items = body.get("data")
    if not isinstance(items, list):
        return dict(status="needs_playback", reason="invalid_player_response", **track)
    item = next((i for i in items if isinstance(i, dict) and i.get("id") == sid), None)
    if not item or not item.get("url") or item.get("freeTrialInfo") is not None:
        reason = "preview_only" if item and item.get("freeTrialInfo") is not None else "no_full_url"
        return dict(status="needs_playback", reason=reason, **track)
    if item.get("code", 200) != 200 or not isinstance(item["url"], str):
        return dict(status="needs_playback", reason="no_full_url", **track)
    media = urlsplit(item["url"])
    md5 = str(item.get("md5") or "").lower()
    ext = item.get("type")
    if (not (media.hostname or "").endswith(".music.126.net")
            or media.scheme not in ("http", "https") or ext not in ("mp3", "m4a", "flac")
            or not re.fullmatch("[0-9a-f]{32}", md5) or not item.get("size")):
        raise ValueError("音源地址、格式或校验信息异常。")
    target = out / f"{sid}-{md5}.{ext}"
    if target.is_file() and digest(target) == md5:
        return ready(track, target, "cache")
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=out, suffix=".part", delete=False) as tmp:
        path = Path(tmp.name)
    try:
        with HTTP.get(media._replace(scheme="https").geturl(), timeout=(6, 20),
                      stream=True, allow_redirects=False) as response:
            if response.status_code not in (200, 206):
                raise ValueError(f"音源返回 HTTP {response.status_code}。")
            with path.open("wb") as handle:
                for chunk in response.iter_content(131072):
                    handle.write(chunk)
                    if handle.tell() > item["size"]:
                        raise ValueError("音频超过声明大小。")
        if path.stat().st_size != item["size"] or digest(path) != md5:
            raise ValueError("音频不完整或校验失败。")
        receipt = ready(track, path, "netease")
        os.replace(path, target)
        return dict(receipt, path=str(target))
    finally:
        path.unlink(missing_ok=True)


def ready(track, path, source):
    length = verify(path, track.get("seconds"))
    return dict(status="ready", source=source, path=str(path), audio_seconds=length, **track)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="歌名、网易云单曲链接或本地音频路径")
    parser.add_argument("--artist", help="可选歌手名")
    parser.add_argument("--album", help="可选专辑名，精确匹配，保留同名的不同发行版")
    parser.add_argument("--out", type=Path, default=Path(".music-critic"))
    parser.add_argument("--capture", type=Path, help="核验已确认曲目的系统回录 WAV")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--resolve-only", action="store_true", help="仅查歌曲版本和目录时长，供一起听歌使用")
    mode.add_argument("--lyrics-only", action="store_true", help="只查版本和歌词，不下载音频")
    mode.add_argument("--lyrics", action="store_true", help="同时返回歌词")
    parser.add_argument("--duration", type=float, help="核对已知曲长（秒）")
    args = parser.parse_args()
    receipt = acquire(args)
    if (args.lyrics or args.lyrics_only) and receipt["status"] in ("ready", "resolved", "needs_playback"):
        receipt["lyrics"] = lyrics(receipt)
    elif args.lyrics_only and args.artist and receipt["status"] == "ambiguous":
        reference = edition_reference(receipt["candidates"], args.duration)
        if reference:
            receipt["lyrics"] = reference
    return receipt


def acquire(args):
    query = args.input.strip()
    if not query:
        raise ValueError("请提供歌名、网易云单曲链接或文件。")
    if (args.resolve_only or args.lyrics_only) and args.capture:
        raise ValueError("仅查询模式不能与 --capture 同用。")
    if not (args.resolve_only or args.lyrics_only) and not shutil.which("ffmpeg"):
        raise ValueError("找不到 ffmpeg，无法验证音频。")
    path = Path(query).expanduser()
    if not re.match(r"^https?://", query, re.I):
        if args.capture:
            raise ValueError("核验回录请使用已确定的网易云单曲链接。")
        if path.is_file():
            if args.lyrics_only:
                return dict(status="resolved", source="local", path=str(path.resolve()))
            if args.resolve_only:
                raise ValueError("--resolve-only 仅用于在线曲目。")
            return ready({}, path.resolve(), "local")
        if (path.drive or path.root or query.startswith(("./", "../", ".\\", "..\\", "~"))
                or path.suffix.lower() in (".mp3", ".m4a", ".flac", ".wav", ".ogg", ".aac", ".opus", ".ncm")):
            raise ValueError("本地文件不存在。")
    out = args.out.resolve()
    track = resolve(query, args.artist, out, args.duration, args.album)
    if "status" in track:
        return track
    if args.duration is not None and abs(track["seconds"] - args.duration) > 3:
        return dict(status="version_mismatch", candidates=[track])
    if args.resolve_only or args.lyrics_only:
        return dict(status="resolved", **track)
    if args.capture:
        receipt = ready(track, args.capture.resolve(), "loopback")
        out.mkdir(parents=True, exist_ok=True)
        checksum = digest(args.capture)
        dest = out / f"{track['id']}-{checksum}{args.capture.suffix.lower()}"
        if not dest.is_file() or digest(dest) != checksum:
            shutil.copyfile(args.capture, dest)
        return dict(receipt, path=str(dest))
    try:
        return download(track, out)
    except (requests.RequestException, ValueError, KeyError, TypeError) as error:
        reason = str(error) if type(error) is ValueError else type(error).__name__
        return dict(status="needs_playback", reason=reason, **track)


if __name__ == "__main__":
    try:
        answer = main()
    except (OSError, ValueError, KeyError, TypeError, requests.RequestException,
            subprocess.TimeoutExpired) as error:
        reason = str(error) if type(error) is ValueError else type(error).__name__
        answer = dict(status="error", reason=reason)
    print(json.dumps(answer, ensure_ascii=False))
    raise SystemExit(0 if answer["status"] in ("ready", "resolved") else 2)
