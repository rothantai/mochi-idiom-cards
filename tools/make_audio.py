#!/usr/bin/env python3
"""用 Furedo-TTS-1-Nano 產生成語朗讀 audio/<成語>.mp3。

成語與注音直接讀 index.html 裡的 BANK，不另外抄題庫。

準備（Python 3.9 以上，另需 ffmpeg）：
  python3.12 -m venv tools/.venv
  tools/.venv/bin/pip install "git+https://huggingface.co/FenrirData/Furedo-TTS-1-Nano"
  如果 pip 在 git clone 這步失敗，先自己 git clone 那個 repo，再 pip install 那個資料夾。

用法：
  tools/.venv/bin/python tools/make_audio.py                 全部，已有的跳過
  tools/.venv/bin/python tools/make_audio.py --force         全部重產
  tools/.venv/bin/python tools/make_audio.py --only 毛遂自薦  只產指定的成語
  tools/.venv/bin/python tools/make_audio.py --dry-run       只印出要送出的文字
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUDIO = ROOT / "audio"
MODEL = "FenrirData/Furedo-TTS-1-Nano"
SPEED = 0.75   # 語速：1 是原速，越小越慢
SYLLABLE = re.compile(r"^˙?[ㄅ-ㄩ]+[ˊˇˋ]?$")
# 去掉頭尾空白（各留 0.05 秒）
TRIM = "silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.05:detection=peak"
FILTERS = f"{TRIM},areverse,{TRIM},areverse,loudnorm=I=-16:TP=-1.5:LRA=11"


def read_bank():
    """從 index.html 取出 [(成語, 注音)]。"""
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    m = re.search(r"const BANK=\[\n(.*?)\n\];", html, re.S)
    if not m:
        sys.exit("index.html 裡找不到 BANK 題庫")
    rows = json.loads("[" + m.group(1).rstrip().rstrip(",") + "]")
    return [(r[1], r[2]) for r in rows]


def tts_text(word, zhuyin):
    """毛遂自薦 → 毛[ㄇㄠˊ]遂[ㄙㄨㄟˋ]自[ㄗˋ]薦[ㄐㄧㄢˋ]"""
    z = zhuyin.split()
    if len(z) != len(word):
        raise ValueError(f"字數 {len(word)} 和注音段數 {len(z)} 不一致：{zhuyin}")
    bad = [s for s in z if not SYLLABLE.match(s)]
    if bad:
        raise ValueError(f"注音格式不對：{' '.join(bad)}")
    return "".join(f"{c}[{s}]" for c, s in zip(word, z))


def to_mp3(wav, out):
    """先寫到暫存檔，成功才換成正式檔名，中斷時不會留下壞檔。"""
    tmp = out.with_name(out.name + ".part")
    try:
        subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(wav),
             "-af", FILTERS, "-ac", "1", "-ar", "24000",
             "-c:a", "libmp3lame", "-b:a", "64k", "-f", "mp3", str(tmp)],
            check=True, capture_output=True, text=True)
        if tmp.stat().st_size < 1000:
            raise RuntimeError("轉出的 mp3 幾乎是空的")
        os.replace(tmp, out)
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"ffmpeg 失敗：{e.stderr.strip()}") from e
    finally:
        tmp.unlink(missing_ok=True)


def main():
    ap = argparse.ArgumentParser(description="產生成語朗讀 mp3")
    ap.add_argument("--force", action="store_true", help="已有的也重產")
    ap.add_argument("--only", nargs="+", metavar="成語", help="只處理這幾個成語")
    ap.add_argument("--dry-run", action="store_true", help="只印出要送出的文字")
    a = ap.parse_args()

    bank = read_bank()
    if a.only:
        unknown = [w for w in a.only if w not in dict(bank)]
        if unknown:
            sys.exit("題庫裡沒有：" + "、".join(unknown))
        bank = [r for r in bank if r[0] in a.only]

    made, skipped, failed, jobs = 0, 0, [], []
    for word, zhuyin in bank:
        try:
            text = tts_text(word, zhuyin)   # 已有音檔的也檢查，資料不一致不會被跳過蓋住
        except ValueError as e:
            failed.append((word, str(e)))
            continue
        out = AUDIO / f"{word}.mp3"
        if not a.force and out.exists() and out.stat().st_size > 0:
            skipped += 1
        else:
            jobs.append((word, text, out))

    if a.dry_run:
        for word, text, _ in jobs:
            print(f"{word}\t{text}")
    elif jobs:
        if not shutil.which("ffmpeg"):
            sys.exit("找不到 ffmpeg，請先安裝再執行")
        from furedo_tts import FuredoTTS
        tts = FuredoTTS.from_pretrained(MODEL)
        AUDIO.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory() as d:
            wav = Path(d) / "out.wav"
            for n, (word, text, out) in enumerate(jobs, 1):
                try:
                    tts.synthesize(text, lang="zh", spk=0, speed=SPEED).save_wav(wav)
                    to_mp3(wav, out)
                    made += 1
                    print(f"[{n}/{len(jobs)}] {text}", flush=True)
                except Exception as e:   # 一條失敗不影響其他條，最後一起列出
                    failed.append((word, str(e)))
                    print(f"[{n}/{len(jobs)}] 失敗 {word}：{e}", flush=True)

    print(f"\n題庫 {len(bank)} 條：產製 {made}、跳過 {skipped}、失敗 {len(failed)}"
          + (f"、待產 {len(jobs)}（dry-run）" if a.dry_run else ""))
    for word, why in failed:
        print(f"  失敗 {word}：{why}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
