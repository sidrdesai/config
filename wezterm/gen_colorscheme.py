#!/usr/bin/env python3
"""Generate a WezTerm color scheme from OkLCH parameters.

All six chromatic colors (red, green, yellow, blue, magenta, cyan) share one
chroma, so none of them looks more saturated than the others. The regular
colors (1-6) share one lightness and the brights (9-14) share another. The
neutrals (black, white, background, foreground, ...) each have their own
lightness and share one tint, which follows the sun: day colors at solar
noon, night colors from the end of twilight until dawn.

    python3 gen_colorscheme.py               # colors for the sun right now
    python3 gen_colorscheme.py --warmth 1    # preview: 0 = noon, 1 = night

The result is written to colors/oklab.toml next to this script, only when it
changes. WezTerm watches that file and reloads on its own. A cron job runs
this every minute.
"""

import argparse
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

NAME = "OkLab"
OUTPUT = Path(__file__).resolve().parent / "colors" / "oklab.toml"

# --- Chromatic colors -------------------------------------------------------
# Lightness is OkLab L (0 = black, 1 = white). Chroma is OkLCH C (0 = grey).
LIGHTNESS = 0.77
BRIGHT_LIGHTNESS = 0.81
CHROMA = 0.094

# OkLCH hues in degrees, spaced evenly 60 degrees apart around the hue wheel
# starting from red. HUE_OFFSET is red's hue; raising it makes every color
# warmer, lowering it makes every color cooler. For reference, the pure sRGB
# colors sit at red 29.2, yellow 109.8, green 142.5, cyan 194.8, blue 264.1,
# magenta 328.4.
HUE_OFFSET = 24

# Pull every hue toward the tint (positive) or push it away (negative). Each
# color is nudged by this amount in the direction of the tint's hue, then
# scaled back to CHROMA, so lightness and chroma stay equal. Colors at right
# angles to the tint move the most: about 9 degrees at 0.015, about 18 at
# 0.03. Must stay below CHROMA. 0 keeps even spacing.
# (A spring pulling each color a fraction k of the way to the background in
# OkLab gives identical hues to HUE_GRAVITY = tint chroma * k / (1 - k).)
HUE_GRAVITY = 0.05

# --- Tint, following the sun (OkLCH) ----------------------------------------
# All the greys share one tint, and HUE_GRAVITY pulls the colors toward it.
# The tint moves from DAY_TINT (warmth 0) to NIGHT_TINT (warmth 1), taking the
# shorter way around the hue wheel.
DAY_TINT = (0.030, 283.9)  # (chroma, hue): Catppuccin Mocha's background
NIGHT_TINT = (0.030, 335.0)  # dark violet

# Warmth comes from the sun's elevation, roughly as the eye sees daylight:
# brightness is perceived on a log scale, so the change is fastest around
# sunrise and sunset, gentle through the day, and flat at night.
#   - Below TWILIGHT (end of civil twilight) it is fully night: warmth 1.
#   - Above it, warmth = 1 - log(1 + (e - TWILIGHT) / SUNSET_SHARPNESS)
#                          / log(1 + (e_noon - TWILIGHT) / SUNSET_SHARPNESS)
#     where e is the sun's elevation now and e_noon is its highest point
#     today, so every day reaches the full day colors at solar noon.
# A smaller SUNSET_SHARPNESS (degrees) concentrates more of the change near
# the horizon.
LATITUDE = 30.27  # Texas Capitol, Austin
LONGITUDE = -97.74
TWILIGHT = -6.0
SUNSET_SHARPNESS = 3.0

# --- Neutrals ---------------------------------------------------------------
# Lightness (OkLab L) of each grey. The background darkens from BACKGROUND at
# warmth 0 to NIGHT_BACKGROUND at warmth 1, on the same curve as the tint.
BACKGROUND = 0.243
NIGHT_BACKGROUND = 0.21
FOREGROUND = 0.91
BLACK = 0.40  # color 0
BRIGHT_BLACK = 0.53  # color 8, used for the prompt's lines and parentheses
WHITE = 0.85  # color 7
BRIGHT_WHITE = 0.93  # color 15
SELECTION_BACKGROUND = 0.40


def oklab_to_linear_srgb(L, a, b):
    """OkLab -> linear sRGB (https://bottosson.github.io/posts/oklab/)."""
    l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (
        +4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
        -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
        -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s,
    )


def oklch_to_linear_srgb(L, C, h):
    rad = math.radians(h)
    return oklab_to_linear_srgb(L, C * math.cos(rad), C * math.sin(rad))


def in_gamut(rgb, eps=1e-6):
    return all(-eps <= c <= 1 + eps for c in rgb)


def max_chroma(L, h):
    """Largest chroma at this lightness and hue that sRGB can display."""
    lo, hi = 0.0, 0.5
    for _ in range(50):
        mid = (lo + hi) / 2
        if in_gamut(oklch_to_linear_srgb(L, mid, h)):
            lo = mid
        else:
            hi = mid
    return lo


def to_hex(rgb):
    def encode(c):
        c = min(max(c, 0.0), 1.0)
        c = 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055
        return round(c * 255)

    return "#{:02x}{:02x}{:02x}".format(*(encode(c) for c in rgb))


def oklch_hex(L, C=0.0, h=0.0):
    return to_hex(oklch_to_linear_srgb(L, C, h))


def sun_position(when):
    """(elevation, declination) of the sun in degrees at LATITUDE/LONGITUDE,
    using NOAA's solar position approximation (accurate to well under a
    degree). `when` must be timezone-aware; daylight saving doesn't matter
    because everything is computed in UTC."""
    r = math.radians
    t = when.astimezone(timezone.utc)
    jd = t.timestamp() / 86400 + 2440587.5  # Julian day
    T = (jd - 2451545) / 36525  # Julian centuries since J2000
    L0 = (280.46646 + T * (36000.76983 + T * 0.0003032)) % 360  # mean longitude
    M = 357.52911 + T * (35999.05029 - 0.0001537 * T)  # mean anomaly
    ecc = 0.016708634 - T * (0.000042037 + 0.0000001267 * T)
    center = (
        math.sin(r(M)) * (1.914602 - T * (0.004817 + 0.000014 * T))
        + math.sin(r(2 * M)) * (0.019993 - 0.000101 * T)
        + math.sin(r(3 * M)) * 0.000289
    )
    omega = 125.04 - 1934.136 * T
    apparent_lon = L0 + center - 0.00569 - 0.00478 * math.sin(r(omega))
    obliquity = (
        23 + (26 + (21.448 - T * (46.815 + T * (0.00059 - T * 0.001813))) / 60) / 60
    ) + 0.00256 * math.cos(r(omega))
    decl = math.asin(math.sin(r(obliquity)) * math.sin(r(apparent_lon)))

    y = math.tan(r(obliquity / 2)) ** 2
    equation_of_time = 4 * math.degrees(  # minutes
        y * math.sin(2 * r(L0))
        - 2 * ecc * math.sin(r(M))
        + 4 * ecc * y * math.sin(r(M)) * math.cos(2 * r(L0))
        - 0.5 * y * y * math.sin(4 * r(L0))
        - 1.25 * ecc * ecc * math.sin(2 * r(M))
    )
    solar_minutes = t.hour * 60 + t.minute + t.second / 60 + equation_of_time
    hour_angle = r((solar_minutes + 4 * LONGITUDE) / 4 - 180)
    cos_zenith = math.sin(r(LATITUDE)) * math.sin(decl) + math.cos(
        r(LATITUDE)
    ) * math.cos(decl) * math.cos(hour_angle)
    elevation = 90 - math.degrees(math.acos(max(-1.0, min(1.0, cos_zenith))))
    return elevation, math.degrees(decl)


def warmth_at(now):
    """(warmth, elevation): 0 at solar noon, 1 from the end of twilight until
    dawn, on a log curve in between (see the settings at the top)."""
    elevation, decl = sun_position(now)
    noon_elevation = 90 - abs(LATITUDE - decl)
    if elevation <= TWILIGHT or noon_elevation <= TWILIGHT:
        return 1.0, elevation
    above = math.log1p((elevation - TWILIGHT) / SUNSET_SHARPNESS)
    full = math.log1p((noon_elevation - TWILIGHT) / SUNSET_SHARPNESS)
    return min(1.0, max(0.0, 1 - above / full)), elevation


def tint_at(warmth):
    """(chroma, hue) of the tint, interpolated between DAY_TINT and
    NIGHT_TINT the shorter way around the hue wheel."""
    (c0, h0), (c1, h1) = DAY_TINT, NIGHT_TINT
    dh = (h1 - h0 + 180) % 360 - 180
    return c0 + warmth * (c1 - c0), (h0 + warmth * dh) % 360


def background_at(warmth):
    return BACKGROUND + warmth * (NIGHT_BACKGROUND - BACKGROUND)


def chromatic_hues(tint):
    """Evenly spaced hues, each nudged toward (or away from) the tint by
    HUE_GRAVITY in the a/b plane. Only the resulting direction is kept;
    chroma is applied afterwards."""
    pull = math.radians(tint[1])
    hues = {}
    for i, name in enumerate(["red", "yellow", "green", "cyan", "blue", "magenta"]):
        h = math.radians(HUE_OFFSET + 60 * i)
        a = CHROMA * math.cos(h) + HUE_GRAVITY * math.cos(pull)
        b = CHROMA * math.sin(h) + HUE_GRAVITY * math.sin(pull)
        hues[name] = math.degrees(math.atan2(b, a)) % 360
    return hues


def check_gamut(steps=48):
    """Exit if any color, at any time of day, can't be shown at its requested
    chroma, since clipping it would quietly change the color. Checking the
    whole day up front means a bad setting fails when you run the script,
    not silently in the middle of the night."""
    if abs(HUE_GRAVITY) >= CHROMA:
        sys.exit(
            f"HUE_GRAVITY = {HUE_GRAVITY} must be smaller than CHROMA = "
            f"{CHROMA}, or some colors flip to the opposite hue."
        )
    for step in range(steps + 1):
        warmth = step / steps
        tint_chroma, tint_hue = tint_at(warmth)
        neutrals = {
            "BACKGROUND": background_at(warmth),
            "FOREGROUND": FOREGROUND,
            "BLACK": BLACK,
            "BRIGHT_BLACK": BRIGHT_BLACK,
            "WHITE": WHITE,
            "BRIGHT_WHITE": BRIGHT_WHITE,
            "SELECTION_BACKGROUND": SELECTION_BACKGROUND,
        }
        for name, L in neutrals.items():
            limit = max_chroma(L, tint_hue)
            if tint_chroma > limit:
                sys.exit(
                    f"The tint (chroma {tint_chroma:.3f}, hue {tint_hue:.1f}) "
                    f"at warmth {warmth:.2f} is out of the sRGB gamut for "
                    f"{name} (L = {L:.3f}). The highest chroma that works there is "
                    f"{math.floor(limit * 1000) / 1000}."
                )
        for name, h in chromatic_hues((tint_chroma, tint_hue)).items():
            for L in (LIGHTNESS, BRIGHT_LIGHTNESS):
                limit = max_chroma(L, h)
                if CHROMA > limit:
                    sys.exit(
                        f"CHROMA = {CHROMA} is out of the sRGB gamut for "
                        f"{name} (hue {h:.1f}) at L = {L} and warmth "
                        f"{warmth:.2f}. The highest that works there is "
                        f"{math.floor(limit * 1000) / 1000}."
                    )


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--warmth",
        type=float,
        help="override the sun: 0 = solar noon (bluest), 1 = night (reddest)",
    )
    args = parser.parse_args()

    check_gamut()

    now = datetime.now().astimezone()
    sun_warmth, elevation = warmth_at(now)
    warmth = sun_warmth if args.warmth is None else args.warmth
    if not 0 <= warmth <= 1:
        sys.exit("--warmth must be between 0 and 1.")
    tint = tint_at(warmth)
    hues = chromatic_hues(tint)

    def neutral_hex(L):
        return oklch_hex(L, *tint)

    order = ["red", "green", "yellow", "blue", "magenta", "cyan"]
    ansi = (
        [neutral_hex(BLACK)]
        + [oklch_hex(LIGHTNESS, CHROMA, hues[n]) for n in order]
        + [neutral_hex(WHITE)]
    )
    brights = (
        [neutral_hex(BRIGHT_BLACK)]
        + [oklch_hex(BRIGHT_LIGHTNESS, CHROMA, hues[n]) for n in order]
        + [neutral_hex(BRIGHT_WHITE)]
    )
    background = neutral_hex(background_at(warmth))
    foreground = neutral_hex(FOREGROUND)

    def toml_list(colors):
        return "[" + ", ".join(f'"{c}"' for c in colors) + "]"

    toml = f"""\
# Generated by gen_colorscheme.py. Edit that script instead of this file.

[colors]
foreground = "{foreground}"
background = "{background}"
cursor_bg = "{foreground}"
cursor_fg = "{background}"
cursor_border = "{foreground}"
selection_bg = "{neutral_hex(SELECTION_BACKGROUND)}"
selection_fg = "{foreground}"
ansi = {toml_list(ansi)}
brights = {toml_list(brights)}

[metadata]
name = "{NAME}"
"""
    # Only write when something changed, so WezTerm doesn't reload for nothing.
    changed = not OUTPUT.exists() or OUTPUT.read_text() != toml
    if changed:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_text(toml)

    source = (
        f"sun at {elevation:.1f}° at {now:%H:%M}"
        if args.warmth is None
        else "set by --warmth"
    )
    print(
        f"{'Wrote' if changed else 'Unchanged:'} {OUTPUT}\n"
        f"  warmth {warmth:.2f} ({source}), tint chroma {tint[0]:.3f} "
        f"hue {tint[1]:.1f}°, background {background}"
    )
    labels = ["black", *order, "white"]
    for i, (label, regular, bright) in enumerate(zip(labels, ansi, brights)):
        hue = f"{hues[label]:5.1f}°" if label in hues else ""
        print(f"  {i:2} {label:8} {regular}   {i + 8:2} {bright}   {hue}")


if __name__ == "__main__":
    main()
