# Docs

| Page | Read it for |
|---|---|
| [architecture.md](architecture.md) | The system end to end: the broadcast frame, each pipeline stage and how well it measures, the machines and data flow, the website, hosting, the 3D replay, lessons learned, where things stand |
| [pipeline.md](pipeline.md) | Running the pipeline: setup, commands, per-match inputs, output files, screen layouts, detector, scoring attempts and fuel, the batch runner, the data folder, known limits |
| [identity.md](identity.md) | Which robot is which team: the bumper reader, the visual matcher, how the two are combined, name certainty grades, and the experiments behind them |
| [headings.md](headings.md) | Which way each robot points: the optional heading step, its settings and how well it measures |
| [models.md](models.md) | The trained models: where to download them, which licence each has, and what is not on the page |
| [seasons.md](seasons.md) | What belongs to one year's game, how to add the next, and how to teach the robot detector a new game |
| [season-queue.md](season-queue.md) | Whole events as a background job on the batch PC: status, pause, adding an event or a new venue |
| [vast-rematch.md](vast-rematch.md) | Whole events on rented machines: the recipe, how equal the results are, time and cost, the quality check |
| [training-data.md](training-data.md) | The public training pictures of the bumper-number reader: what is in them, how to download them |
| [keeping-docs-current.md](keeping-docs-current.md) | Which fact lives where, what to update when something changes, and the script that writes the site's counts into the docs |
| [architecture/index.html](architecture/index.html) | Source of the public [architecture explainer](https://claude.ai/artifact/UjrL9TJNk6RH7gGhd6r3hW), the living version with the run-by-run history |

Elsewhere in the repository: [dashboard/README.md](../dashboard/README.md) (the website), [hosting/README.md](../hosting/README.md)
(Cloudflare hosting and publishing), [experiments/pc_rematch/README.md](../experiments/pc_rematch/README.md) (whole events on the home PC, and the checks before one goes out), and [experiments/replay3d/docs/index.html](../experiments/replay3d/docs/index.html)
(source of the [3D replay explainer](https://claude.ai/artifact/AghFgbcMYTcJBcuiqyyt3w)).

The explainer pages are the living, illustrated versions; these Markdown pages are the in-repo summary and can lag
behind them.
