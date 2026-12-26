"""Scoring heads in the coordinates used by the robot builders (metres, degrees)."""
import numpy as np
import field25 as field

# Joint, carried centre, last driven axle. The difference to the trailing
# rim is the available feed, not the distance from the claw to the reef.
HEAD = {
    "3683": ("outlet", .265, .227),
    "4476": ("claw", .206, .170),
    "1285": ("claw", .172, .105),
    "7902": ("claw", .205, .102),
    "2056": ("outlet", .079, .012),
    "4678": ("wrist", .183, .120),
    "2910": ("wrist", .293, .257),
    "1323": ("wrist", .215, .163),
    "4272": ("wrist", .249, .215),
    "2073": ("wrist", .195, .121),
    "4414": ("wrist", .203, .140),
    "1690": ("wrist", .121, .064),
}
# From low to high. Down pitch, roller speed, insertion at loss of
# contact (negative for a shot), frames of follow-through, recovery.
# For the vacuum wand speed is the motion of the cup at venting.
SCORES = {
    "3683": [None, (23, 2.35, .048, 1, 11), (25, 2.55, .040, 1, 10), (32, 2.50, -.020, 1, 10)],
    "4476": [(10, 1.55, 0, 2, 13), (29, 2.2, .046, 2, 12), (29, 2.4, .038, 2, 12), (41, 2.1, -.032, 2, 13)],
    "1285": [(14, 1.6, 0, 3, 14), (25, 2.4, -.050, 2, 14), (25, 2.5, -.054, 2, 13), (35, 2.7, -.095, 3, 14)],
    "7902": [None, None, (27, 1.65, .069, 4, 13), (42, 2.1, -.022, 3, 14)],
    "2056": [(40, .95, 0, 1, 12), (34, 1.1, .158, 1, 11), (37, 1.2, .149, 1, 11), (77, 1.0, .151, 1, 10)],
    "4678": [(32, 1.25, 0, 2, 15), (28, 1.8, .135, 3, 14), (31, 1.95, .122, 2, 13), (66, 1.65, .088, 2, 13)],
    "2910": [(19, 1.15, 0, 1, 12), (33, 1.6, .14, 1, 12), (39, 1.7, .14, 1, 12), (71, 1.6, .12, 1, 12)],
    "1323": [(28, 1.1, 0, 1, 12), (32, 1.35, .153, 1, 13), (35, 1.55, .149, 1, 13), (74, 1.35, .135, 1, 12)],
    "4272": [(13, 1.55, 0, 2, 14), (22, 2.6, .030, 2, 13), (22, 2.75, .020, 2, 13), (63, 2.1, .034, 1, 12)],
    "2073": [(24, 1.35, 0, 2, 14), (31, 2.05, .088, 2, 13), (31, 2.15, .071, 2, 13), (65, 1.85, .072, 2, 14)],
    "4414": [(48, 1.15, 0, 1, 11), (38, 1.7, .144, 1, 11), (39, 1.75, .146, 1, 11), (73, 1.55, .118, 1, 11)],
    "1690": [(35, .4, 0, 0, 10), (46, 1.15, .095, 0, 10), (47, 1.3, .092, 0, 10), (76, 1.65, .115, 0, 10)],
}
# Estimates at the slide, including the additional travel above the old L4 preset.
TOP = {"3683": 1.77, "1285": 1.76, "4476": 1.68, "7902": 1.56, "2056": 1.31, "4678": .74,
       "2910": 1.63, "1323": 1.61, "4272": 1.87, "4414": 1.21}

# First lane to try in the seeded L1 search, with optional local offsets
# (out, along, up, pitch, speed). Replaying the whole pile selected the
# three lanes that leave space and a lower final drop. All are re-tested.
LANES = {"2025cmptx_f1m1": {
    ("4414", 3635): (104,), ("4414", 3878): (77,), ("4414", 4425): (993,),
    ("1690", 4519): (312, -.034, -.030, -.015, 3.305, -.075),
}}


def feed(team, across):
    _, x, nip = HEAD[team]
    if team == "1690":
        return 0.
    return .026 if across else nip + field.CORAL_L / 2 - x


def grip(team, across):
    joint, x, _ = HEAD[team]
    if across:
        return joint, (.231 if team == "2910" else x, 0, 0), (0, 1, 0)
    return joint, (x, 0, 0), (0, 0, -1) if team == "1690" else (1, 0, 0)


def articulate(team, joints, pitch):
    """Pitch is positive nose down. Rotate the actual head, including both jaws."""
    name = HEAD[team][0]
    if team == "2056":
        x, _, z, _, a, _ = joints["arm"]
        pivot = (x + .47*np.cos(a), 0., z - .47*np.sin(a))
    elif team == "3683":
        pivot = (.106, 0., .404 + joints["lift"][2])
    else:
        pivot = joints[name][:3]
    joints[name] = (*pivot, 0., np.radians(pitch), 0.)
    if team == "2073":
        joints["intake"] = joints[name]


def grip_at(team, across, slide):
    name, (x, y, z), ax = grip(team, across)
    return name, (x + slide, y, z), ax


def pose(model, team, lift, arm, intake, loc):
    out = model.pose(team, lift, arm, intake, loc)
    # Some Einstein presets clamp the slide before a full tube can
    # clear the top. Extend along the existing rail, not world z.
    extra = lift - model.TOP_LIFT[team]
    if extra > 0 and hasattr(model, "LIMITS"):
        direction = model.pitch(arm) if team in ("2910", "1323") else np.array([-.058 if team == "4414" else 0., 0., 1.])
        for j, (share, _) in model.MOTION[team].items():
            out[j] = (*(out[j][:3] + share*extra*direction), *out[j][3:])
    return out
