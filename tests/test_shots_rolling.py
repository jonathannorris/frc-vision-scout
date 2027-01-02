"""The older counter drops what creeps over the floor or hardly moves (shots.rolling); real flights and their tops stay. Sightings of 2026miesc_qm18."""
from types import SimpleNamespace

import numpy as np

from frc_vision_scout import config as cfg
from frc_vision_scout.field import Camera
from frc_vision_scout.seasons.y2026 import shots as S
from frc_vision_scout.seasons.y2026.shots_fit import BALL_R, RayModel, trajectory

CAMERA = dict(rvec=[1.755389, 0.013435, 0.004609], tvec=[-8.154541, 3.10633, 16.792377], fx=1822.815336, fy=1839.31966, cx=951.566843, cy=113.807128,
              k=[0.402513, 0.023348, -0.059892])
FLEW = [[2303, 1692.8, 335.5], [2304, 1680.7, 320.2], [2305, 1665.7, 300.5], [2306, 1654.9, 278.2], [2307, 1641.2, 261.4], [2308, 1627.8, 244.5],
        [2309, 1614.2, 229.4], [2310, 1601.5, 213.6], [2311, 1587.1, 198.3], [2312, 1573.4, 185.4], [2313, 1563.5, 175.8], [2314, 1549.1, 165.9]]
TOP = [[2161, 1464.1, 112.9], [2162, 1457.7, 110.6], [2163, 1449.7, 108.8], [2164, 1440.0, 104.2], [2165, 1427.0, 102.7], [2166, 1418.9, 102.3],
       [2167, 1410.1, 103.2], [2168, 1402.4, 105.0], [2169, 1397.6, 109.3]]
SPECTATOR = [[4450, 1382.0, 120.5], [4451, 1377.9, 117.1], [4452, 1376.5, 116.5], [4453, 1373.5, 119.5], [4454, 1373.1, 123.9], [4455, 1373.0, 124.5]]


def _rolling(rows, rms, monkeypatch):
    monkeypatch.setattr(cfg, "FPS", 30.0)
    a = np.array(rows, float)
    return S.rolling(dict(f=a[:, 0].astype(int), uv=a[:, 1:3], fit=dict(rms_px=rms)), _rays())


def _rays():
    return RayModel(SimpleNamespace(camera=Camera.from_dict(CAMERA)))


def test_a_real_flight_and_the_top_of_one_stay(monkeypatch):
    assert not _rolling(FLEW, 2.1, monkeypatch) and not _rolling(TOP, 2.2, monkeypatch)


def test_a_spectator_and_creeping_fuel_go(monkeypatch):
    assert _rolling(SPECTATOR, 2.1, monkeypatch)
    f, t = np.arange(100, 130), np.arange(30) / 30
    for speed, gone in ((1.0, True), (3.0, False)):           # m/s along the field: the faster one is left to accept()'s own floor test
        uv = _rays().project(np.c_[6 + speed * t, np.full(30, 3.0), np.full(30, BALL_R)])
        assert _rolling(np.c_[f, uv], 1.0, monkeypatch) is gone


def test_a_launch_across_the_field_stays(monkeypatch):
    f = np.arange(100, 130)
    uv = _rays().project(trajectory(np.array([13.5, 3.0, 0.6]), np.array([-2.0, 1.0, 6.0]), (f - 100) / 30))
    assert not _rolling(np.c_[f, uv], 1.0, monkeypatch)
