"""Radio model: path loss, shadowing, antenna patterns and the per-tick geometry cache."""
from __future__ import annotations

import math
from collections import OrderedDict
from dataclasses import dataclass

import numpy as np

TICK_S = 10            # one tick is 10 s of network time
HALF_M = 760.0         # half the width of the map


@dataclass(frozen=True)
class Layer:
    ghz: float
    mhz: float
    noise_dbm: float
    pl0: float         # path loss: pl0 + pl1 * log10(distance)
    pl1: float
    height_m: float
    gain_dbi: float
    streams: int


LAYERS = {
    "macro": Layer(7, 200, -84, 13.54 + 20 * math.log10(7), 39.08, 25, 25, 3),
    "small": Layer(15, 400, -81, 22.4 + 21.3 * math.log10(15), 35.3, 10, 20, 2),
}


def shadow(site: int, x: np.ndarray, y: np.ndarray, seed: float) -> np.ndarray:
    """Smooth, repeatable shadow fading for one site: a sum of plane waves."""
    s = np.zeros_like(x)
    for i in range(1, 5):
        a = (site * 7.13 + i * 2.39 + seed) % 6.283
        k = 2 * math.pi / (110 + 70 * i)
        s += np.sin(k * (x * math.cos(a) + y * math.sin(a)) + site * i * 1.7 + seed)
    return s


@dataclass
class Geometry:
    base: np.ndarray       # received power at 0 dBm transmit power, before the antenna pattern
    twin_error: np.ndarray  # how wrong the digital twin's radio map is, in dB
    azimuth_loss: np.ndarray
    elevation: np.ndarray


def compute_geometry(cells, x, y, indoor_loss) -> Geometry:
    n, m = len(x), len(cells)
    g = Geometry(*(np.zeros((n, m)) for _ in range(4)))
    for j, c in enumerate(cells):
        layer = LAYERS[c.layer]
        dx, dy = x - c.x, y - c.y
        d = np.maximum(12.0, np.hypot(dx, dy))
        g.base[:, j] = layer.gain_dbi - layer.pl0 - layer.pl1 * np.log10(d) + 3.6 * shadow(c.site, x, y, 0.0) - indoor_loss
        g.twin_error[:, j] = 1.4 * shadow(c.site, x, y, 4.2)
        if c.layer == "macro":
            az = (np.degrees(np.arctan2(dy, dx)) - c.azimuth + 540) % 360 - 180
            g.azimuth_loss[:, j] = np.minimum(30, 12 * (az / 65) ** 2)
            g.elevation[:, j] = np.degrees(np.arctan2(layer.height_m - 1.5, d))
    return g


class GeometryCache:
    """Geometry does not depend on settings, and the live network, its twin and the untouched copy all
    move users the same way. So it is worked out once per tick and shared between them."""

    def __init__(self, size: int = 32):
        self._items: OrderedDict = OrderedDict()
        self._size = size

    def get(self, key, make) -> Geometry:
        if key in self._items:
            self._items.move_to_end(key)
            return self._items[key]
        g = self._items[key] = make()
        if len(self._items) > self._size:
            self._items.popitem(last=False)
        return g


def received_power(cells, g: Geometry, twin: bool = False) -> np.ndarray:
    """Received power in dBm, one row per location and one column per cell."""
    power = np.array([c.power for c in cells])
    tilt = np.array([c.tilt for c in cells])
    macro = np.array([c.layer == "macro" for c in cells])
    pattern = np.minimum(30, g.azimuth_loss + np.minimum(20, 12 * ((g.elevation - tilt) / 9) ** 2))
    rx = power + g.base - np.where(macro, pattern, 0.0)
    return rx + g.twin_error if twin else rx


def sinr_db(cells, rx: np.ndarray, serving: np.ndarray) -> np.ndarray:
    """Signal to interference and noise. Only active cells in the same layer interfere."""
    on = np.array([c.state == "active" for c in cells])
    load = np.array([c.load for c in cells])
    small = np.array([c.layer == "small" for c in cells])
    noise = np.array([10 ** (LAYERS[c.layer].noise_dbm / 10) for c in cells])
    contribution = np.where(on, np.exp(rx * (math.log(10) / 10)) * (0.05 + 0.95 * load) * 0.22, 0.0)
    rows = np.arange(len(serving))
    per_layer = np.stack([contribution[:, ~small].sum(1), contribution[:, small].sum(1)], 1)
    interference = np.maximum(0.0, per_layer[rows, small[serving].astype(int)] - contribution[rows, serving])
    return rx[rows, serving] - 10 * np.log10(interference + noise[serving])
