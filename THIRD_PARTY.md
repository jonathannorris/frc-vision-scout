# Licences, and what is not ours

The code written for this project is MIT: see [LICENSE](LICENSE). You may reuse any of our own files under it.

**The program as a whole is under AGPL-3.0.** It finds robots with [Ultralytics](https://github.com/ultralytics/ultralytics) YOLO, which is
AGPL-3.0, and so are the robot detectors trained with it. If you share the whole program, or something built on it with
the detector in it, or let people use a changed version over a network, AGPL-3.0 applies: offer the complete source under
that licence. Ultralytics' [licence page](https://www.ultralytics.com/license) goes further and asks for your entire project under AGPL-3.0, or its
paid Enterprise licence. Read it before you use the detector in your own project.

Only `detect.py`, `detect_train.py` and `detect_compiled.py` in `src/frc_vision_scout/` and `experiments/orientation/detcpu95.py`
use Ultralytics. The website does not run it.

Not ours, so not covered by the MIT licence:

- **Pictures and clips from broadcasts** (`docs/images/`, `dashboard/img/landing/clip*`, `experiments/synthetic/images/`), and the score bar
  characters cut from them (the `*_templates.npz` files, `tests/nccab_shift_box.png`), belong to the event broadcasters.
- **FIRST's REBUILT artwork** belongs to FIRST. It can be seen in the broadcast pictures and in the simulated matches
  (`experiments/synthetic/sim_matches_images/`, `dashboard/img/landing/sim_*.jpg`, `docs/images/simulated-match.jpg`).
- **Team icons** (on the website, not in this repository) belong to the teams. They come from The Blue Alliance.
- **`src/frc_vision_scout/epa.py`** follows the code of [Statbotics](https://github.com/avgupta456/statbotics) (MIT, Copyright (c) 2020 Abhijit Gupta): its licence is [below](#statbotics).
- **`experiments/synthetic/baku_hip.diff`** changes files of [Baku](https://github.com/anomalyco/baku) and is under its licence, GPL-3.0-or-later.

**The trained models** are not in this repository. They are on [Hugging Face](https://huggingface.co/jonathannorris/frc-vision-scout): the number reader and the angle model
under MIT, the robot finders under AGPL-3.0, the matcher's checkpoint under Apache-2.0 ([docs/models.md](docs/models.md)). The scouting data is not covered by the
code's licence.

## Code from others

Parts of this repository are written after other people's code. Their licences, in full:

### Statbotics

`src/frc_vision_scout/epa.py` works out the EPA ratings with the method of [Statbotics](https://www.statbotics.io), rewritten from
its public code (<https://github.com/avgupta456/statbotics>, `backend/src/models/epa` and `backend/src/data`, read on 24 December 2026).

```text
MIT License

Copyright (c) 2020 Abhijit Gupta

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
