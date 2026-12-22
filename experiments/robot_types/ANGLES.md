# Angle tables, for experiment 95 (team offsets)
Written by a Claude agent (experiment 96), 22 Dec 2026. Measured from field-camera crops at launch moments with experiment 95's networks d4a and d12. Real matches only, names graded confirmed.

- `team_angles.csv`: one row per team. `team_event_angles.csv`: one row per team and event.
  - `matches`, `launches`; `bursts`: launches of one robot closer than 1.5 s count as one burst; every share below weighs bursts.
  - `share_on_axis`: bursts with the hub within 15 deg of any chassis axis (chance 33 %). `concentration_mod90`, `mean_offset_mod90_deg`: the same as a circular mean, modulo a quarter turn.
  - `share_front`, `share_back`, `share_sideways`: where the hub is in the network's own 360 deg heading (within 45 deg of the front, of the back, else). `concentration_360`: the same as a circular length.
  - `verdict`: does_not_turn (share_on_axis >= 0.65, 8 bursts or more), turns (<= 0.45, 10 bursts or more), else not_clear.
  - `fires`: the larger of front and back when it is at least 45 % and twice the other, with 6 bursts or more. Only means something for a shooter that does not turn.
- `launch_angles.csv`: one row per measured launch: match, slot, frame, robot place (x, y in m), bearing to its hub, distance, speed, chassis angle mod 90 with its share, and the full heading of both networks (empty where only d4a ran).
  Where both networks ran, `chassis_mod90_deg` is their mean and `share_mod90` is 0 when they differ by more than 12 deg.

Filters behind the two team tables: `share_mod90` >= 0.70, speed under 1.6 m/s, more than 1 m from the hub. The bearing is robot to hub, not the ball's measured direction, so a moving robot that leads its shot adds a few degrees.
How far to trust it: turning or not is right for 47 of 48 described teams where it speaks (7480 wrong, 2609 and 2702 set aside). `fires` is right for 27 of 36: that is the network's front, not the angle.
The networks' own front is steady per team but not always the described front, so an offset per team should help exactly there.
7058 is a warning: the angle says it turns (31 % of 16 bursts), the pictures show a shooter built into the frame.
