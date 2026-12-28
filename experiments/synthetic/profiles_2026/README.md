# Robots of 22 more matches (27 December 2026)

One folder a match. `robot_profiles.json` holds the robots that are new in that match or differ from the event's
`../robot_profiles_<event>.json`; teams not listed use the event file. The seven Houston divisions also have
`event_looks.json` (cameras, colours) and `refine_event.json` (an extra block for `../refine_2026.json`).

The shapes are built by `batch_hardware.py`, `district_hardware.py`, `lakes_hardware.py`, `pit_hardware.py`,
`division_hardware.py`, `division_detail.py` and `championship_hardware.py`. They were modelled by GPT-6.3 Astra from
broadcast pictures: what no camera shows is a guess, and panels carry plain marks where the real robot has names.
The same team can look different at two events, so use the folder of the match you build.
