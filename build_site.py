"""Membangun site/index.html dari naskah.md.

Naskah dibaca langsung dari file (tidak diketik ulang di mana pun), diubah ke HTML
dengan parser yang sama seperti di program Pygame, lalu diverifikasi: teks hasil
HTML harus identik dengan naskah (di luar penanda Markdown).

Pemakaian:
    python build_site.py                  # memakai naskah.md
    python build_site.py --naskah lain.md
"""
from __future__ import annotations

import argparse
import html
import re
import sys
from pathlib import Path

from letter import LETTER_TITLE, expected_plain_lines, parse_naskah

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "site"


def run_html(text: str, bold: bool, italic: bool) -> str:
    out = html.escape(text, quote=False)
    if italic:
        out = f"<em>{out}</em>"
    if bold:
        out = f"<strong>{out}</strong>"
    return out


def letter_html(paragraphs) -> str:
    parts = []
    for lines in paragraphs:
        parts.append('<div class="para">')
        for runs in lines:
            size = sum(len(r[0]) for r in runs)
            body = "".join(run_html(*r) for r in runs)
            parts.append(f'<span class="ln" data-len="{size}">{body}</span>')
        parts.append("</div>")
    return "\n".join(parts)


def verify(markup: str, text: str) -> None:
    found = [html.unescape(re.sub(r"<[^>]+>", "", m))
             for m in re.findall(r'<span class="ln"[^>]*>(.*?)</span>', markup, flags=re.S)]
    if found != expected_plain_lines(text):
        sys.exit("Verifikasi gagal: teks di HTML tidak identik dengan naskah.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--naskah", type=Path, default=ROOT / "naskah.md")
    args = parser.parse_args()
    if not args.naskah.exists():
        sys.exit(f"File naskah tidak ditemukan: {args.naskah}\n"
                 "Simpan naskah surat Anda apa adanya sebagai naskah.md di folder ini.")

    text = args.naskah.read_text(encoding="utf-8")
    paragraphs = parse_naskah(text)
    markup = letter_html(paragraphs)
    verify(markup, text)

    template = (SITE / "index.template.html").read_text(encoding="utf-8")
    page = template.replace("{{TITLE}}", html.escape(LETTER_TITLE or "Surat")).replace("{{SURAT}}", markup)
    (SITE / "index.html").write_text(page, encoding="utf-8")

    lines = sum(len(p) for p in paragraphs)
    print(f"OK  site/index.html  ({len(paragraphs)} paragraf, {lines} baris; teks terverifikasi identik dengan naskah)")
    for rel, hint in (("assets/video/lily.mp4", "python main.py --export web --scale 1"),
                      ("assets/audio/stuck.mp3", "salin file musik ke lokasi ini")):
        if not (SITE / rel).exists():
            print(f"!!  site/{rel} belum ada -> {hint}")


if __name__ == "__main__":
    main()
