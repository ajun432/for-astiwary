"""Surat untuk animasi "For Astiwary".

Dua tugas di file ini:

1. ``parse_naskah`` membaca naskah Markdown APA ADANYA dari file (tidak ada satu
   kata pun yang diketik ulang di dalam kode) dan mengubahnya menjadi paragraf,
   baris, dan potongan teks bergaya (tebal / miring).
2. ``LetterView`` menampilkan naskah itu di atas animasi Pygame: font serif,
   muncul bertahap dengan fade lembut, bisa digulir vertikal.

Aturan format naskah (Markdown sederhana):
    baris kosong        -> pemisah paragraf
    akhir baris "\\"     -> baris baru (dipakai di bait lagu); baris tanpa "\\" di
                           dalam satu paragraf juga tetap tampil sebagai baris baru
    *teks*              -> miring
    **teks**            -> tebal
    ***teks***          -> tebal + miring
"""
from __future__ import annotations

import bisect
import math
import re
from pathlib import Path

import numpy as np
import pygame

# --------------------------------------------------------------------------- #
# Pengaturan tampilan (semua ukuran dalam piksel pada kanvas selebar 1080)
# --------------------------------------------------------------------------- #
LETTER_TITLE = "Untuk Astiwary"          # judul kecil di atas surat; "" untuk menonaktifkan
FONT_NAMES = ("georgia,palatinolinotype,bookantiqua,garamond,cambria,"
              "timesnewroman,liberationserif,dejavuserif,serif")
BODY_SIZE = 34
TITLE_SIZE = 44
LINE_SPACING = 1.72                     # tinggi baris = ukuran font * nilai ini
PARAGRAPH_GAP = 0.85                    # jarak antarparagraf (satuan tinggi baris)
COLUMN_WIDTH = 880
FIRST_LINE_AT = 0.34                    # posisi awal teks (pecahan tinggi layar)

LINE_DELAY = 0.45                       # jeda antarbaris saat muncul (detik)
PARAGRAPH_PAUSE = 0.50                  # jeda tambahan antarparagraf (detik)
FADE_SECONDS = 1.15                     # lama satu baris memudar masuk
RISE = 14                               # baris naik sekian piksel saat muncul
START_DELAY = 1.6                       # jeda sebelum judul/baris pertama muncul

TEXT_COLOR = (246, 236, 240)
BOLD_COLOR = (255, 251, 252)
ITALIC_COLOR = (255, 226, 237)
TITLE_COLOR = (250, 160, 200)
VEIL_COLOR = (6, 4, 8)

Run = tuple[str, bool, bool]            # (teks, tebal, miring)


# --------------------------------------------------------------------------- #
# 1. Parser naskah
# --------------------------------------------------------------------------- #
def parse_naskah(text: str) -> list[list[list[Run]]]:
    """Naskah -> daftar paragraf; paragraf = daftar baris; baris = daftar Run."""
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    blocks: list[list[str]] = []
    current: list[str] = []
    for raw in text.split("\n"):
        if raw.strip() == "":
            if current:
                blocks.append(current)
                current = []
        else:
            current.append(raw)
    if current:
        blocks.append(current)

    paragraphs: list[list[list[Run]]] = []
    for block in blocks:
        bold = italic = False           # gaya bisa berlanjut antarbaris dalam satu paragraf
        lines: list[list[Run]] = []
        for raw in block:
            line = raw.rstrip()
            if line.endswith("\\"):
                line = line[:-1].rstrip()
            runs: list[Run] = []
            buffer: list[str] = []

            def flush() -> None:
                if not buffer:
                    return
                piece = "".join(buffer)
                buffer.clear()
                if runs and runs[-1][1] == bold and runs[-1][2] == italic:
                    runs[-1] = (runs[-1][0] + piece, bold, italic)
                else:
                    runs.append((piece, bold, italic))

            i = 0
            while i < len(line):
                if line[i] != "*":
                    buffer.append(line[i])
                    i += 1
                    continue
                j = i
                while j < len(line) and line[j] == "*":
                    j += 1
                flush()
                count = j - i
                while count > 0:
                    if count >= 3:
                        bold, italic = not bold, not italic
                        count -= 3
                    elif count == 2:
                        bold = not bold
                        count -= 2
                    else:
                        italic = not italic
                        count -= 1
                i = j
            flush()
            if runs:
                lines.append(runs)
        if lines:
            paragraphs.append(lines)
    return paragraphs


def plain_lines(paragraphs: list[list[list[Run]]]) -> list[str]:
    return ["".join(r[0] for r in line) for para in paragraphs for line in para]


def expected_plain_lines(text: str) -> list[str]:
    """Pembanding independen: naskah tanpa penanda Markdown, baris demi baris."""
    out = []
    for raw in text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if raw.strip() == "":
            continue
        line = raw.rstrip()
        if line.endswith("\\"):
            line = line[:-1].rstrip()
        line = line.replace("*", "")
        if line:
            out.append(line)
    return out


def load_naskah(path: Path) -> list[list[list[Run]]]:
    text = Path(path).read_text(encoding="utf-8")
    paragraphs = parse_naskah(text)
    if plain_lines(paragraphs) != expected_plain_lines(text):
        raise ValueError("Isi surat tidak cocok dengan naskah asli (parser bermasalah).")
    return paragraphs


# --------------------------------------------------------------------------- #
# 2. Tampilan surat di Pygame
# --------------------------------------------------------------------------- #
def _smooth(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return x * x * (3.0 - 2.0 * x)


class LetterView:
    def __init__(self, paragraphs, title: str = LETTER_TITLE, font_names: str = FONT_NAMES):
        self.paragraphs = paragraphs
        self.title = title
        self.font_names = font_names
        self.is_open = False
        self.clock = 0.0                # detik sejak surat dibuka
        self.scroll = 0.0
        self.follow = True              # ikuti teks yang baru muncul
        self.veil = 0.0                 # 0..1, gelapnya latar saat surat terbuka
        self.button_fade = 0.0
        self.size: tuple[int, int] | None = None
        self.button_rect = pygame.Rect(0, 0, 0, 0)
        self._dragging = False
        self._fonts: dict[tuple[int, bool, bool], pygame.font.Font] = {}
        self._lines: list[dict] = []
        self._starts: list[float] = []

    # ---- fonts -------------------------------------------------------------
    def _font(self, size: int, bold: bool, italic: bool) -> pygame.font.Font:
        key = (size, bold, italic)
        if key not in self._fonts:
            path = pygame.font.match_font(self.font_names, bold=bold, italic=italic)
            font = pygame.font.Font(path, size)
            if (bold or italic) and path == pygame.font.match_font(self.font_names):
                font.set_bold(bold)     # keluarga font tanpa varian: pakai gaya sintetis
                font.set_italic(italic)
            self._fonts[key] = font
        return self._fonts[key]

    # ---- layout ------------------------------------------------------------
    def _layout(self, size: tuple[int, int]) -> None:
        width, height = size
        k = width / 1080
        self.size = size
        self._fonts.clear()
        body = max(13, round(BODY_SIZE * k))
        line_h = round(body * LINE_SPACING)
        col_w = min(round(COLUMN_WIDTH * k), round(width * 0.84))
        x0 = (width - col_w) // 2
        gap = round(line_h * PARAGRAPH_GAP)
        pad = round(body * 0.45)
        shadow = max(1, round(2 * k))

        lines: list[dict] = []
        y = round(height * FIRST_LINE_AT)
        t = START_DELAY

        def paint(atoms, widths, tint_for, font_for) -> pygame.Surface:
            surf = pygame.Surface((col_w + 2 * shadow, line_h + pad), pygame.SRCALPHA)
            x = 0
            for (kind, text, bold, italic), w in zip(atoms, widths):
                if kind == "word":
                    font = font_for(bold, italic)
                    dark = font.render(text, True, (0, 0, 0))
                    dark.set_alpha(120)
                    surf.blit(dark, (x + shadow, (line_h - font.get_height()) // 2 + shadow))
                    surf.blit(font.render(text, True, tint_for(bold, italic)),
                              (x, (line_h - font.get_height()) // 2))
                x += w
            return surf

        if self.title:
            tsize = max(16, round(TITLE_SIZE * k))
            font = self._font(tsize, False, True)
            img = font.render(self.title, True, TITLE_COLOR)
            surf = pygame.Surface((col_w, img.get_height() + pad), pygame.SRCALPHA)
            surf.blit(img, ((col_w - img.get_width()) // 2, 0))
            lines.append(dict(surf=surf, x=x0, y=y, h=surf.get_height(), start=START_DELAY * 0.5))
            y += surf.get_height() + gap * 2

        for lines_of_para in self.paragraphs:
            for runs in lines_of_para:
                atoms = []
                for text, bold, italic in runs:
                    for piece in re.split(r"(\s+)", text):
                        if piece:
                            atoms.append(("space" if piece.isspace() else "word", piece, bold, italic))
                row: list = []
                row_w = 0
                rows: list[tuple[list, list[int]]] = []

                def metric(atom) -> int:
                    return self._font(body, atom[2], atom[3]).size(atom[1])[0]

                widths_row: list[int] = []
                for atom in atoms:
                    w = metric(atom)
                    if atom[0] == "space" and not row:
                        continue                          # tidak mulai baris dengan spasi
                    if atom[0] == "word" and row and row_w + w > col_w:
                        while row and row[-1][0] == "space":
                            row.pop()
                            widths_row.pop()
                        rows.append((row, widths_row))
                        row, widths_row, row_w = [], [], 0
                    row.append(atom)
                    widths_row.append(w)
                    row_w += w
                while row and row[-1][0] == "space":
                    row.pop()
                    widths_row.pop()
                if row:
                    rows.append((row, widths_row))

                for atoms_row, widths in rows:
                    surf = paint(
                        atoms_row, widths,
                        lambda b, i: BOLD_COLOR if b else (ITALIC_COLOR if i else TEXT_COLOR),
                        lambda b, i: self._font(body, b, i))
                    lines.append(dict(surf=surf, x=x0, y=y, h=line_h, start=t))
                    y += line_h
                    t += LINE_DELAY
            y += gap
            t += PARAGRAPH_PAUSE

        self._lines = lines
        self._starts = [ln["start"] for ln in lines]
        self.total_height = y + round(height * 0.30)
        self._build_veil(size, col_w)

        label = self._font(max(13, round(30 * k)), False, True)
        text = label.render("Buka Surat", True, (255, 232, 242))
        bw, bh = text.get_width() + round(76 * k), text.get_height() + round(34 * k)
        self.button_rect = pygame.Rect((width - bw) // 2, height - round(300 * k) - bh // 2, bw, bh)
        self._button_text = text

    def _build_veil(self, size: tuple[int, int], col_w: int) -> None:
        width, height = size
        xs = np.abs(np.arange(width) - width / 2)
        edge = np.clip((xs - col_w * 0.42) / (col_w * 0.30), 0.0, 1.0)
        column = 1.0 - edge * edge * (3 - 2 * edge)
        alpha = 96 + 74 * column                                   # (width,)
        ys = np.arange(height) / height
        rim = 1.0 + 0.22 * (np.clip((0.10 - ys) / 0.10, 0, 1) + np.clip((ys - 0.90) / 0.10, 0, 1))
        arr = np.clip(alpha[:, None] * rim[None, :], 0, 255).astype(np.uint8)
        veil = pygame.Surface(size, pygame.SRCALPHA)
        veil.fill((*VEIL_COLOR, 255))
        view = pygame.surfarray.pixels_alpha(veil)
        view[:] = arr
        del view
        self._veil = veil

    # ---- state -------------------------------------------------------------
    def toggle(self) -> None:
        self.is_open = not self.is_open
        if self.is_open:
            self.clock, self.scroll, self.follow = 0.0, 0.0, True

    def reset(self) -> None:
        self.is_open = False
        self.clock, self.scroll, self.follow, self.veil = 0.0, 0.0, True, 0.0

    def _revealed_bottom(self) -> float:
        n = bisect.bisect_right(self._starts, self.clock)
        if n == 0:
            return 0.0
        ln = self._lines[n - 1]
        return ln["y"] + ln["h"]

    def _limit(self) -> float:
        height = self.size[1]
        revealed = self._revealed_bottom()
        done = len(self._starts) and self.clock >= self._starts[-1]
        bottom = self.total_height if done else revealed + height * 0.22
        return max(0.0, bottom - height)

    def _follow_target(self) -> float:
        return max(0.0, self._revealed_bottom() - self.size[1] * 0.78)

    def scroll_by(self, pixels: float) -> None:
        if not self.size:
            return
        self.scroll = min(self._limit(), max(0.0, self.scroll + pixels))
        self.follow = self.scroll >= self._follow_target() - 30

    # ---- input -------------------------------------------------------------
    def handle_event(self, event: pygame.event.Event, to_canvas=lambda p: p) -> bool:
        """Mengembalikan True bila event sudah diurus surat."""
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if not self.is_open and self.button_fade > 0.5 and self.button_rect.collidepoint(to_canvas(event.pos)):
                self.toggle()
                return True
            if self.is_open:
                self._dragging = True
                return True
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self._dragging = False
        elif event.type == pygame.MOUSEMOTION and self._dragging:
            self.scroll_by(-event.rel[1])
            return True
        elif event.type == pygame.MOUSEWHEEL and self.is_open and self.size:
            self.scroll_by(-event.y * self.size[0] / 1080 * 130)
            return True
        elif event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_l, pygame.K_RETURN, pygame.K_KP_ENTER):
                self.toggle()
                return True
            if self.is_open and self.size:
                step = self.size[0] / 1080 * 90
                page = self.size[1] * 0.8
                moves = {pygame.K_UP: -step, pygame.K_DOWN: step,
                         pygame.K_PAGEUP: -page, pygame.K_PAGEDOWN: page}
                if event.key in moves:
                    self.scroll_by(moves[event.key])
                    return True
                if event.key == pygame.K_HOME:
                    self.scroll_by(-1e9)
                    return True
                if event.key == pygame.K_END:
                    self.follow = True
                    return True
        return False

    # ---- drawing -----------------------------------------------------------
    def draw(self, canvas: pygame.Surface, dt: float, ready: bool = True) -> None:
        if self.size != canvas.get_size():
            self._layout(canvas.get_size())
        width, height = self.size
        k = width / 1080

        rate = 2.0 if self.is_open else 4.0
        self.veil += ((1.0 if self.is_open else 0.0) - self.veil) * min(1.0, dt * rate)
        self.button_fade += ((1.0 if (ready and not self.is_open) else 0.0) - self.button_fade) * min(1.0, dt * 3.0)
        if self.is_open:
            self.clock += dt
            if self.follow:
                self.scroll += (min(self._follow_target(), self._limit()) - self.scroll) * min(1.0, dt * 2.6)
            self.scroll = min(self._limit(), max(0.0, self.scroll))

        if self.button_fade > 0.01:
            self._draw_button(canvas, k)
        if self.veil < 0.01:
            return

        visible = _smooth((self.veil - 0.15) / 0.65)
        self._veil.set_alpha(round(255 * self.veil))
        canvas.blit(self._veil, (0, 0))

        top_fade, bottom_start = height * 0.09, height * 0.88
        for ln in self._lines:
            age = (self.clock - ln["start"]) / FADE_SECONDS
            if age <= 0:
                break
            a = _smooth(age)
            y = ln["y"] - self.scroll + RISE * k * (1.0 - a)
            if y + ln["h"] < 0 or y > height:
                continue
            centre = y + ln["h"] / 2
            edge = _smooth(centre / top_fade) * (1.0 - _smooth((centre - bottom_start) / (height * 0.08)))
            alpha = a * edge * visible
            if alpha <= 0.004:
                continue
            ln["surf"].set_alpha(round(255 * alpha))
            canvas.blit(ln["surf"], (ln["x"], round(y)))

        span = self.total_height - height
        if span > 0 and visible > 0.2:
            track_h = height * 0.30
            thumb = max(24, track_h * min(1.0, height / self.total_height))
            ty = height * 0.06 + (track_h - thumb) * min(1.0, self.scroll / span)
            bar = pygame.Surface((max(2, round(3 * k)), round(thumb)), pygame.SRCALPHA)
            bar.fill((255, 226, 237, round(70 * visible)))
            canvas.blit(bar, (width - round(18 * k), round(ty)))

    def _draw_button(self, canvas: pygame.Surface, k: float) -> None:
        rect = self.button_rect
        pulse = 0.82 + 0.18 * math.sin(pygame.time.get_ticks() / 700.0)
        a = self.button_fade
        pill = pygame.Surface(rect.size, pygame.SRCALPHA)
        radius = rect.height // 2
        pygame.draw.rect(pill, (10, 6, 10, round(120 * a)), pill.get_rect(), border_radius=radius)
        pygame.draw.rect(pill, (255, 200, 222, round(190 * a * pulse)), pill.get_rect(),
                         width=max(1, round(2 * k)), border_radius=radius)
        text = self._button_text.copy()
        text.set_alpha(round(255 * a))
        pill.blit(text, ((rect.width - text.get_width()) // 2, (rect.height - text.get_height()) // 2))
        canvas.blit(pill, rect.topleft)
