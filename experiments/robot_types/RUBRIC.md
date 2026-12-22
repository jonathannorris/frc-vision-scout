# How the pictures are read (written 12:25, before any held-back team was looked at)
One line per number: `<no> <type> <sure h|m|l> <hopper c|n|k|u> <frame colour> <accent colour> [note]`
- wide: one long roller or drum with wheels, or a hood, across most of the robot's width; balls leave side by side.
- single: one narrow hood or one flywheel channel, about a ball wide, fixed to the frame.
- turret: a small shooter on a round base or ring on top, standing at different angles to the chassis in different pictures. Two of them: twin.
- hopper: n when a net or mesh holds the balls (also a net over clear walls when it is clearly part of the hopper), c clear sheets, k black or solid, u not seen.
- plain when nothing of the shooter can be made out.
- h only when the part itself is seen in two or more pictures; m when seen once or half hidden; l a guess.

# How picture and angle are joined (fixed 12:25; angle thresholds chosen on 29 development teams)
Angle, from bursts of launches with the chassis angle past exp 95's gate: S = share of bursts with the hub within 15 deg of a chassis axis.
- FIXED: S >= 0.65 and at least 8 bursts. TURRET: S <= 0.45 and at least 10 bursts. Otherwise silent.
- wide or single: FIXED -> h and m become high, l medium; silent -> h high, m medium, l low; TURRET -> h medium, else low.
- turret or twin: TURRET -> h and m high, l medium; silent -> h high, m medium, l low; FIXED -> h medium, else low.
- plain: TURRET with S <= 0.35 and at least 15 bursts -> turret, medium; else plain.
- twin is called only at h or m.
- fires front or back (fixed kinds): net-frame shares of the bursts, front (hub within 45 deg of the front) against back; the larger one when it has at least twice the other's share, at least 45 % and 6 bursts; else the picture's word if there is one, else unknown.
