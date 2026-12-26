"""Ontario provincial final 2, 2024. Select with robots_from in clip24."""
from y2024 import robots24 as first, robots24_1310 as blue2

MATERIALS = {**first.MATERIALS, **blue2.MATERIALS}
_TEAMS = {'2056': first, '9785': first, '4678': first,
          '4476': first, '1310': blue2, '4039': first}


def _join(name):
    return {team: getattr(module, name)[team] for team, module in _TEAMS.items()}


BUILDERS = _join('BUILDERS')
MOTION = _join('MOTION')
LIMITS = _join('LIMITS')
HOLD = _join('HOLD')
EXIT = _join('EXIT')
INTAKE_SIDE = _join('INTAKE_SIDE')


def build(team):
    return BUILDERS[str(team)]().finish()


def pose(team, lift=0., arm=0., intake=0., joints=None):
    return _TEAMS[str(team)].pose(team, lift, arm, intake, joints)


posed = first.posed
