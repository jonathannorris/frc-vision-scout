"""Small invariants for shutter-centred averaging. No Blender needed."""
import unittest
from pathlib import Path
import sys

import numpy as np
import cv2
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from steady_robots import centred, quiet_labels

cv2.setNumThreads(1)


def frame(index, value, label=1):
    return index, np.full((9, 9, 3), value, np.uint8), np.full((9, 9), label, np.uint8), str(index)


class TestSteady(unittest.TestCase):
    def test_order_and_support(self):
        for indices in ([], [1], [1, 2], [1, 3, 4], [1, 2, 3, 4, 5]):
            rows = [frame(i, 100+i) for i in indices]
            result = list(centred(iter(rows)))
            self.assertEqual([(i, tag) for i, _, tag in result], [(i, str(i)) for i in indices])
            for i, img, _ in result:
                self.assertTrue(np.all(img == 100+i))

    def test_reject_changed_id_and_motion(self):
        for label in (0, 2, 6):
            rows = [frame(1, 100), frame(2, 109), frame(3, 100, label)]
            self.assertTrue(np.all(list(centred(rows))[1][1] == 109))
        rows = [frame(1, 15), frame(2, 210), frame(3, 15)]
        self.assertTrue(np.all(list(centred(rows))[1][1] == 210))
        for delta in ((1., 0., 0.), (0., -.6, 0.), (0., 0., .01)):
            poses = {1: {1: (0, 0, 0)}, 2: {1: (0, 0, 0)}, 3: {1: delta}}
            self.assertFalse(quiet_labels(frame(2, 110)[2], poses, 2).any())

    def test_foreground_only_and_no_feedback(self):
        rows = [frame(i, 110 if i==2 else 100) for i in range(5)]
        for _, _, mask, _ in rows:
            mask[:, :3] = 0
        result = list(centred(rows))
        self.assertTrue(np.all(result[2][1][:, 3:] == 102))
        self.assertTrue(np.all(result[2][1][:, :3] == 110))
        self.assertTrue(np.all(rows[2][1] == 110))
        self.assertTrue(np.array_equal(result[1][1],result[3][1]))


if __name__ == "__main__":
    unittest.main()
