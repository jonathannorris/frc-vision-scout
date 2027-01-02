"""The version of the results. Raise it with every change that gives a match other numbers (not for speed, texts or the site): date of the freeze, and a count within the day.

Recorded by every stage of the batch (status.json stages.<stage>.version), in track_report.json and fuel_report.json, and by the export in meta.json made_with
{"tracks", "fuel"}. An event is made with one version: experiments/vast_rematch/check_event.py calls two in one event a fault. Results from before 2 Jan 2027 have no mark."""

RESULTS = "2027.01.02-1"
