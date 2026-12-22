"""Equity curve exports: CSV and chart PNG with an automatic stdlib fallback.

``write_equity_png`` uses matplotlib when importable, then Pillow, and finally
a tiny dependency-free PNG encoder (``zlib`` + ``struct``) drawing a line
chart. All backends write a real ``.png`` file without touching the network.
"""

from __future__ import annotations

import csv
import struct
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_CHART_WIDTH = 640
_CHART_HEIGHT = 360
_MARGIN_LEFT = 60
_MARGIN_RIGHT = 20
_MARGIN_TOP = 30
_MARGIN_BOTTOM = 40
_STRATEGY_COLOR = (31, 119, 180)
_BENCHMARK_COLOR = (127, 127, 127)
_AXIS_COLOR = (60, 60, 60)
_GRID_COLOR = (225, 225, 225)


def _validate_series(
    timeline: Sequence[int],
    equity: Sequence[float],
    benchmark_equity: Sequence[float] | None,
) -> None:
    if not timeline:
        raise ValueError("timeline vacío")
    if len(timeline) != len(equity):
        raise ValueError("timeline y equity deben tener la misma longitud")
    if benchmark_equity is not None and len(benchmark_equity) != len(timeline):
        raise ValueError("benchmark_equity debe tener la misma longitud que timeline")


def _iso_utc(timestamp_ms: int) -> str:
    return datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc).isoformat()


def write_equity_csv(
    path: str | Path,
    timeline: Sequence[int],
    equity: Sequence[float],
    benchmark_equity: Sequence[float] | None = None,
) -> Path:
    """Write timestamps (ms + ISO UTC), strategy equity and optional benchmark."""
    _validate_series(timeline, equity, benchmark_equity)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    header = ["timestamp_ms", "datetime_utc", "equity"]
    if benchmark_equity is not None:
        header.append("benchmark_equity")
    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        for index, timestamp in enumerate(timeline):
            row = [int(timestamp), _iso_utc(int(timestamp)), f"{float(equity[index]):.6f}"]
            if benchmark_equity is not None:
                row.append(f"{float(benchmark_equity[index]):.6f}")
            writer.writerow(row)
    return target


def _normalized_points(
    timeline: Sequence[int],
    equity: Sequence[float],
    benchmark_equity: Sequence[float] | None,
    width: int = _CHART_WIDTH,
    height: int = _CHART_HEIGHT,
) -> tuple[list[tuple[int, int]], list[tuple[int, int]] | None]:
    values = [float(value) for value in equity]
    if benchmark_equity is not None:
        values.extend(float(value) for value in benchmark_equity)
    low = min(values)
    high = max(values)
    if high <= low:
        pad = max(abs(low) * 0.01, 1.0)
        low -= pad
        high += pad
    else:
        pad = (high - low) * 0.05
        low -= pad
        high += pad

    plot_left = _MARGIN_LEFT
    plot_right = width - _MARGIN_RIGHT
    plot_top = _MARGIN_TOP
    plot_bottom = height - _MARGIN_BOTTOM
    span = max(len(timeline) - 1, 1)

    def project(series: Sequence[float]) -> list[tuple[int, int]]:
        points: list[tuple[int, int]] = []
        for index, value in enumerate(series):
            x = plot_left + round((plot_right - plot_left) * index / span)
            ratio = (float(value) - low) / (high - low)
            y = plot_bottom - round((plot_bottom - plot_top) * ratio)
            points.append((x, y))
        return points

    strategy_points = project(equity)
    benchmark_points = project(benchmark_equity) if benchmark_equity is not None else None
    return strategy_points, benchmark_points


def _png_chunk(kind: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(kind + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)


def _encode_png(width: int, height: int, pixels: bytearray) -> bytes:
    row_bytes = width * 3
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        raw.extend(pixels[y * row_bytes : (y + 1) * row_bytes])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        PNG_SIGNATURE
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(bytes(raw), 6))
        + _png_chunk(b"IEND", b"")
    )


def _write_equity_png_stdlib(
    path: Path,
    timeline: Sequence[int],
    equity: Sequence[float],
    benchmark_equity: Sequence[float] | None = None,
) -> None:
    width, height = _CHART_WIDTH, _CHART_HEIGHT
    pixels = bytearray([255]) * (width * height * 3)

    def set_pixel(x: int, y: int, color: tuple[int, int, int]) -> None:
        if 0 <= x < width and 0 <= y < height:
            offset = (y * width + x) * 3
            pixels[offset] = color[0]
            pixels[offset + 1] = color[1]
            pixels[offset + 2] = color[2]

    def draw_line(
        x0: int,
        y0: int,
        x1: int,
        y1: int,
        color: tuple[int, int, int],
    ) -> None:
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        error = dx + dy
        while True:
            set_pixel(x0, y0, color)
            set_pixel(x0 + 1, y0, color)
            if x0 == x1 and y0 == y1:
                break
            twice = 2 * error
            if twice >= dy:
                error += dy
                x0 += sx
            if twice <= dx:
                error += dx
                y0 += sy

    plot_left = _MARGIN_LEFT
    plot_right = width - _MARGIN_RIGHT
    plot_top = _MARGIN_TOP
    plot_bottom = height - _MARGIN_BOTTOM

    # Axes and light horizontal grid.
    for step in range(5):
        y = plot_top + round((plot_bottom - plot_top) * step / 4)
        color = _AXIS_COLOR if step in (0, 4) else _GRID_COLOR
        for x in range(plot_left, plot_right + 1):
            set_pixel(x, y, color)
    for y in range(plot_top, plot_bottom + 1):
        set_pixel(plot_left, y, _AXIS_COLOR)
        set_pixel(plot_right, y, _AXIS_COLOR)

    strategy_points, benchmark_points = _normalized_points(
        timeline, equity, benchmark_equity, width, height
    )

    def stroke(points: list[tuple[int, int]], color: tuple[int, int, int]) -> None:
        if len(points) == 1:
            x, y = points[0]
            for offset in range(-1, 2):
                set_pixel(x + offset, y, color)
                set_pixel(x, y + offset, color)
            return
        for (x0, y0), (x1, y1) in zip(points, points[1:]):
            draw_line(x0, y0, x1, y1, color)

    if benchmark_points is not None:
        stroke(benchmark_points, _BENCHMARK_COLOR)
    stroke(strategy_points, _STRATEGY_COLOR)

    path.write_bytes(_encode_png(width, height, pixels))


def _write_equity_png_matplotlib(
    path: Path,
    timeline: Sequence[int],
    equity: Sequence[float],
    benchmark_equity: Sequence[float] | None,
    benchmark_symbol: str | None,
    title: str,
) -> None:
    import matplotlib

    matplotlib.use("Agg", force=True)
    import matplotlib.pyplot as plt  # type: ignore[import-not-found]

    dates = [datetime.fromtimestamp(ts / 1000, tz=timezone.utc) for ts in timeline]
    fig, ax = plt.subplots(figsize=(9, 4.5), dpi=120)
    try:
        ax.plot(dates, list(equity), label="strategy", color="#1f77b4", linewidth=1.6)
        if benchmark_equity is not None:
            ax.plot(
                dates,
                list(benchmark_equity),
                label=benchmark_symbol or "benchmark",
                color="#7f7f7f",
                linewidth=1.3,
            )
        ax.set_title(title)
        ax.set_ylabel("Equity")
        ax.grid(True, alpha=0.3)
        ax.legend(loc="best")
        fig.autofmt_xdate()
        fig.tight_layout()
        fig.savefig(path, format="png")
    finally:
        plt.close(fig)


def _write_equity_png_pil(
    path: Path,
    timeline: Sequence[int],
    equity: Sequence[float],
    benchmark_equity: Sequence[float] | None,
) -> None:
    from PIL import Image, ImageDraw  # type: ignore[import-not-found]

    width, height = _CHART_WIDTH, _CHART_HEIGHT
    image = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(image)
    plot_left = _MARGIN_LEFT
    plot_right = width - _MARGIN_RIGHT
    plot_top = _MARGIN_TOP
    plot_bottom = height - _MARGIN_BOTTOM
    for step in range(5):
        y = plot_top + round((plot_bottom - plot_top) * step / 4)
        color = _AXIS_COLOR if step in (0, 4) else _GRID_COLOR
        draw.line([(plot_left, y), (plot_right, y)], fill=color, width=1)
    draw.line([(plot_left, plot_top), (plot_left, plot_bottom)], fill=_AXIS_COLOR, width=1)
    draw.line([(plot_right, plot_top), (plot_right, plot_bottom)], fill=_AXIS_COLOR, width=1)

    strategy_points, benchmark_points = _normalized_points(
        timeline, equity, benchmark_equity, width, height
    )
    if benchmark_points is not None:
        if len(benchmark_points) > 1:
            draw.line(benchmark_points, fill=_BENCHMARK_COLOR, width=2)
        else:
            draw.ellipse([benchmark_points[0][0] - 2, benchmark_points[0][1] - 2, benchmark_points[0][0] + 2, benchmark_points[0][1] + 2], fill=_BENCHMARK_COLOR)
    if len(strategy_points) > 1:
        draw.line(strategy_points, fill=_STRATEGY_COLOR, width=2)
    else:
        draw.ellipse([strategy_points[0][0] - 2, strategy_points[0][1] - 2, strategy_points[0][0] + 2, strategy_points[0][1] + 2], fill=_STRATEGY_COLOR)
    image.save(path, format="PNG")


def write_equity_png(
    path: str | Path,
    timeline: Sequence[int],
    equity: Sequence[float],
    benchmark_equity: Sequence[float] | None = None,
    benchmark_symbol: str | None = None,
    title: str = "Equity curve",
) -> Path:
    """Write an equity curve PNG, preferring matplotlib, then Pillow, then stdlib."""
    _validate_series(timeline, equity, benchmark_equity)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        _write_equity_png_matplotlib(
            target, timeline, equity, benchmark_equity, benchmark_symbol, title
        )
        return target
    except Exception:
        pass
    try:
        _write_equity_png_pil(target, timeline, equity, benchmark_equity)
        return target
    except Exception:
        pass
    _write_equity_png_stdlib(target, timeline, equity, benchmark_equity)
    return target
