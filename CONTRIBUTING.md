# Helping out

Thanks for looking. You don't need to write code to help, and most of the code can be worked on without the trained models.

## Without writing code

**Tell us what is wrong in a match you know.** Open an [issue](https://github.com/jonathannorris/frc-vision-scout/issues) with:

- the match's address on [frcscout.app](https://frcscout.app);
- which robot, and roughly when in the video;
- what the site says, and what really happened.

**Send fuel counts.** No real match has a true count of fuel per robot to check the estimates against. If your scouts counted fuel at an event on
the site, the counts help a lot, also rough ones. Say how they were counted, and leave out the names of the people who did it.

## What you can run

You need [uv](https://docs.astral.sh/uv/), Git, and Node for the website's tests. No keys, videos or models.

| | Works without the models | How |
|---|---|---|
| The website on your computer | yes | the commands below |
| The website's tests | yes, a second | `git submodule update --init`, then `node --test tests/dashboard/*.mjs tests/hosting/*.mjs` |
| The pipeline's tests | yes, about 12 minutes on a Mac mini (M4) | `uv sync`, then `uv run python -m pytest tests` |
| Your own analysis of the data | yes | [frcscout.app/data](https://frcscout.app/data) |
| Finding robots in a video, and every step after it | **no** | needs the trained models, a separate download: [docs/models.md](docs/models.md) |
| Naming robots by their looks | **no** | needs the matcher from the same download. Our photo library is not public; the software fills an empty one as it works through an event |

The website, with the real data of Einstein 2026 (16 matches, about 40 MB on disk):

```sh
git submodule update --init         # the 3D replay, from its own repository
python3 dashboard/get_data.py       # or another event: get_data.py 2026onham
python3 dashboard/server.py
```

Then open <http://127.0.0.1:8765/app>. The lists show every event, but only the matches you fetched open, and a team's field maps stay empty for
events you did not fetch. Robot photos are not fetched.

You can train a detector of your own from your own labelled pictures with `src/frc_vision_scout/detect_train.py`. What the steps need is in the
[README](README.md#what-is-not-in-the-repository) and in [docs/pipeline.md](docs/pipeline.md).

## Good places to start

- **The website** (`dashboard/`, plain JavaScript without a build step): the easiest part to change and see at once. Phones come first.
- **The fuel split and the statistics** (`src/frc_vision_scout/seasons/y2026/fuel*.py`, `src/frc_vision_scout/epa.py`): numbers in, numbers out, with tests.
- **Next season**: [docs/seasons.md](docs/seasons.md) says what belongs to one year's game and what does not.
- **Known limits**: [docs/status.md](docs/status.md).

## Sending a change

1. For anything bigger than a small fix, open an issue first, so that nobody does the work twice.
2. Fork the repository, make a branch, and send a pull request against `main`.
3. Run the tests of the part you changed. Add one if you fixed a bug.
4. Say what you checked and what you did not. For a change to the tracking or the fuel, give numbers from before and after.
5. Code written with AI is welcome, as all of the code here is. Read it and test it before you send it, and say so in the pull request.

Your change comes under the repository's [MIT licence](LICENSE).

Words used on the site: scoring, scoring attempts, passing and fuel. Speeds in feet per second, distances in feet.

**Please leave out:** match videos and pictures from broadcasts, FIRST's CAD, logos and photos, API keys, and anything that names a student.

## Security

Please don't put a security problem or a key you found in a public issue. Use "Report a vulnerability" on the repository's Security tab.
