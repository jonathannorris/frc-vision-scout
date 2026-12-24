"""What every season's field.py builds from."""
import numpy as np

IN = 0.0254  # metres per inch


def rect(cx, cy, w_x, w_y):
    return np.array([[cx - w_x / 2, cy - w_y / 2], [cx + w_x / 2, cy - w_y / 2],
                     [cx + w_x / 2, cy + w_y / 2], [cx - w_x / 2, cy + w_y / 2]])
