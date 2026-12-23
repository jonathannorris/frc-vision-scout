"""noshow_stills: a video that starts after the match did has no frame at the match start."""
from frc_vision_scout import noshow_stills as NS


def test_a_late_video_starts_at_its_first_frame():
    count = {f: 3 for f in range(-90, 4900)}
    late = NS.pick_frames(count, -90, 4840, 30.0)
    assert late[0] == (0, "start") and late[-1][1] == "end" and all(f >= 0 for f, _ in late)
    usual = NS.pick_frames({f + 200: 3 for f in range(4930)}, 200, 5130, 30.0)
    assert usual[0][1] == "start" and usual[0][0] > 200      # as before
