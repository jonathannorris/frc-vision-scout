# FRC Vision Scout

**Open scouting data for FIRST Robotics Competition, read from normal match broadcasts.** The software watches the "Full Field"
match videos of the 2026 game, REBUILT, and works out where each of the six robots went, which team each robot is, when it tried to
score, and roughly how much fuel it scored.

**[Website](https://frcscout.app)** · **[Download the data](https://frcscout.app/data)** · **[Trained models](https://huggingface.co/jonathannorris/frc-vision-scout)** · **[Training pictures](docs/training-data.md)** · **[Status and limits](docs/status.md)** · **[Help out](CONTRIBUTING.md)**

<p align="center">
  <a href="https://youtu.be/Covtbsz5g5w"><img src="docs/images/video-thumbnail.jpg" width="640" alt="Watch the video on YouTube: Match video to data. Left, robot 610 in a real broadcast with a box around it. Right, the same match as data, with every robot's path and the fuel"></a>
</p>
<p align="center"><a href="https://youtu.be/Covtbsz5g5w">▶ Watch the video (under 2 minutes)</a></p>

> [!WARNING]
> **The numbers are estimates.** Fuel per robot comes with a low and a high, and some team numbers are wrong. Read the
> [status and limits](docs/status.md) before you rely on them.
>
> **This is a young project that changes often.** Data formats and code can change without notice.
>
> **All of the code was written by AI,** with lots of direction and iteration.

## What it looks like

<p align="center">
  <img src="docs/images/clip-and-replay.webp" width="640" alt="Animation, eight seconds of one match. Above: the broadcast, with a box and a team number around each robot. Below: the same moment as the live 3D replay, seen from where the broadcast camera stood, with the robots in the same places and simulated fuel">
</p>

*Above, the broadcast with what the software finds in it. Below, the same seconds in the site's 3D replay: the robots drive where the video saw them, the fuel is simulated.*

<p align="center">
  <img src="docs/images/site-team-phone.jpg" width="240" alt="Team 610's page on a phone: its season in a few sentences, with fuel a match, zones, defence and its usual auto start, then the heat map of where it plays">
  <img src="docs/images/site-event-phone.jpg" width="240" alt="An event's Scouting tab on a phone: a row per robot with a dot for the fuel it scored in each match and its average">
  <img src="docs/images/site-teams-phone.jpg" width="240" alt="The Teams page on a phone: a hill with a dot for each of 1,325 teams, team 610 marked in yellow, and the top teams with their icons">
</p>

*A team, an event and the whole season.*

<p align="center">
  <img src="docs/images/site-match-phone.jpg" width="240" alt="A match's Playback tab on a phone: final score, the broadcast video, the score at that moment, the 3D field view and the timeline">
  <img src="docs/images/site-robots-phone.jpg" width="240" alt="A match's Robots tab on a phone: six robots compared by fuel, fuel in auto, scoring attempts, defence and time defended, and a heat map of where each robot was">
  <img src="docs/images/site-home-phone.jpg" width="240" alt="The homepage on a phone: the headline, the broadcast clip with a box around each robot, and the lines the software writes down for robot 610">
</p>

*One match (Playoff 7 at North Bay) as replay and robot by robot, and the homepage.*

<p align="center">
  <img src="docs/images/3d-red2-station-teleop.jpg" width="32%" alt="The 3D replay from the Red 2 driver station during teleop, fuel flying into the red hub">
  <img src="docs/images/3d-robot-selected.jpg" width="32%" alt="The 3D replay following one red robot, with the score bar and a card with its speed and estimated fuel">
  <img src="docs/images/3d-topdown-auto.jpg" width="32%" alt="The 3D replay seen from above during autonomous, with the fuel spread over the middle of the field">
</p>

*The 3D replay of Qualification 75 at the Ontario provincials: from a driver station, following a robot, and from above.*

<p align="center">
  <img src="docs/images/simulated-match.jpg" width="640" alt="A match drawn in Blender in the layout of the Houston championship broadcast: field, robots, fuel, crowd and score bar. A yellow label says: Simulated in Blender. Not a real match or result.">
</p>

*A match drawn in Blender, used to train and test the software because every robot's place is known exactly. [Videos and data to download](experiments/synthetic/DATA.md).*

<!-- Site pictures of 27 Dec 2026. To take them again: dashboard/screenshots.mjs (the Playback picture needs the match video as a file). -->

## What it produces

**Per match**

- where all six robots were, frame by frame, with estimated stretches marked, and which team each one is and how sure that is;
- about how much fuel each robot scored, with a low and a high, and its scoring attempts;
- distance, speed, time in each zone, time standing still, close defence and time defended;
- the score bar over the whole match: clock, scores, fuel counts, which hub is counting.

**Per event and season:** averages and rankings for every team, beside the official ranks and EPA ratings. Robot passes are not counted at present.

## How it works

```mermaid
flowchart TD
  v["Broadcast video"] --> sb["Score bar and results screen"]
  v --> cal["Camera fit"]
  cal --> one
  subgraph one["One reading of the video"]
    det["Robot detector"]
    av["Alliance views"]
    ms["Search for moving fuel"]
  end
  one -- "bumper pictures" --> nm["Team names: bumper reader + visual matcher"]
  nm --> trk["Tracker"]
  one -- "places" --> trk
  trk --> sh["Scoring counter and flight finder"]
  ms --> sh
  sh --> fu["Fuel split"]
  sb --> fu
  fu --> ex["Name grades and export"]
  ex --> site["Static site on Cloudflare"]
```

One model finds the robots. Two more work out which team each one is: one reads the bumper number, the other compares how the robot looks with photos
from other matches. The AprilTags and field lines place the camera, so a spot in the picture becomes a spot on the field. Fuel is followed through the
air back to the robot that sent it, and the alliance's official count is then split between its three robots.

- [Architecture](docs/architecture.md): every stage, its model or method, and how well it measures. There is an [illustrated version](https://claude.ai/artifact/UjrL9TJNk6RH7gGhd6r3hW) too.
- [How the 3D replay is made](https://claude.ai/artifact/AghFgbcMYTcJBcuiqyyt3w) ([its code](https://github.com/jonathannorris/frc-match-3d-replay) has its own repository), [the tracking drawn on real match videos](https://claude.ai/artifact/Fa1xqieDjpE6CW8d6sepD9), and [the simulated matches](https://claude.ai/artifact/74RF6hZog1WG9kdNo87tiM).
- [Next season](docs/seasons.md): what belongs to one year's game, and how to add the next.

## Events on the website

[Events](https://frcscout.app/events) opens the newest season with tracked matches. Choose
[2024](https://frcscout.app/events/2024), [2025](https://frcscout.app/events/2025),
[2026](https://frcscout.app/events/2026) or [2027](https://frcscout.app/events/2027)
for the full official schedule. The 2027 dates may change. Only 2026 has tracked matches so far.
Search covers all four seasons. Each event has its own address, even before it is played.

## Run it yourself

**The website, with real data.** No models, videos or keys needed:

```sh
git submodule update --init         # the 3D replay, from its own repository
python3 dashboard/get_data.py       # one event, about 40 MB
python3 dashboard/server.py         # then open http://127.0.0.1:8765/app
```

To include the [four event calendars](docs/seasons.md#event-calendars-on-the-website), run
`python3 dashboard/seasons.py path/to/saved/answers` after downloading the data and before starting the server.

**A match video.** Install the program and the models as [docs/models.md](docs/models.md) says, then:

```sh
uv run frc-vision-scout run <match>                              # one match
uv run python -m frc_vision_scout.batch run <event> --identity   # a whole event, with team names
```

You bring the match video (1920x1080, "Full Field" layout), a Blue Alliance read key in a file named `.tba_key`, and a camera fit for the event.
[docs/pipeline.md](docs/pipeline.md) explains each. A match takes 31 to 54 seconds on a Radeon RX 9070 XT, and a bit under 6 minutes on a Mac mini M4.

**The tests:** `uv run python -m pytest tests` (about 12 minutes) and `node --test tests/dashboard/*.mjs tests/hosting/*.mjs` (a second).

## What is not in the repository

- **The trained models:** a separate download from [Hugging Face](https://huggingface.co/jonathannorris/frc-vision-scout).
- **Match videos and our photo library:** the pictures belong to the broadcasters. The software fills a photo library of its own as it works through an event.
- **The scouting data:** on [frcscout.app/data](https://frcscout.app/data).

## More

[Helping out](CONTRIBUTING.md) · [All docs, and what is in which folder](docs/README.md) · [Training pictures](docs/training-data.md) · [The website's code](dashboard/README.md)

## License

Our own code is [MIT](LICENSE). **The program as a whole is under AGPL-3.0,** because it finds robots with [Ultralytics](https://github.com/ultralytics/ultralytics) YOLO.
If you share it, or let people use a changed version over a network, you have to offer the complete source under that licence.
[THIRD_PARTY.md](THIRD_PARTY.md) has the details, and lists what is not ours: broadcast pictures, FIRST's artwork, team icons and code written after others'.
Each trained model has [its own licence](docs/models.md).

This is not an official FIRST project.
