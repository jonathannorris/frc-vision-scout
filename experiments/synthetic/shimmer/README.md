# Robot shimmer trials

These scripts support the report for the 21 December Waterloo and Georgian experiment. The render and finish options are in the parent directory. They work without this folder.

## Production switches

On a saved Ontario scene set the Baku sequence parameter `"field_aa":{"samples":16}`. Keep the launcher's base samples at eight. The field colour override is restored before IDs and end cameras. Add `--steady-robots` to the normal strict finish command for a 1920 × 540 field job. Both changes default off.

For existing packages, keep their original IDs, masks, end views and truth. A field-colour-only request can use `"views":false,"id":false,"field_aa":{"samples":16}`. Pair the result with the kept field IDs for the finish. The end cameras had some different IDs between the short ranges and the historic full sequences. See the report for the exact comparison. Never write back to the delivered job.

The filter runs after the event camera response and before PNGs, field encoding and broadcast composition. It uses visible robot codes and pose change in the job. It only accepts matching codes on both sides of the current image. It never uses its own output as input. On a partial sequence the support stops at the edge. For a comparison to the centre of a longer continuous sequence allow three neighbours on either side, two for filtering and one more for the movement check. It cannot change a mask or position. Run `"$P" -I -B shimmer/test_steady.py` for the in-memory tests.

## Repeating the short checks

Use the synthetic worktree as the current directory. Use the variables from the report, with W at the private experiment scratch root, E at events13, F at the original Waterloo render directory and D at the report directory. Set P to the main project's Python. Use only the two saved jobs and the existing private input copies.

1. Extract the positions_truth.json member for each match to W with the match key as the file stem. Run `bash shimmer/real.sh` **only on the Mac** for the four-second real samples. Run `"$P" -I -B shimmer/measure.py` and `"$P" -I -B shimmer/field.py prepare`. The results folder under W must exist. The pair rows give starting frame, team, dx, dy, yaw change, fine-detail change, direct change, spatial detail, fraction changing by ten levels and pixel count.
2. bundle.py packages only the verified job, saved scene, generated textures and tags. probe.py writes an instrumented copy of the worktree render script. It logs actual settings and has an isolated roughness diagnostic. suite.py prints bounded commands for the prepared rental's existing launchers. For example, `"$P" -I -B shimmer/suite.py wat 1740 300 5 control s16` prints the control and 16-sample commands. Never reuse a tag. The rental is temporary.
3. take.sh and pull.py retrieve specific passes with the repository's lossless RGB transfer and check every part and pixel digest. field.py applies the original integer raster lens maps and Ontario field finish, then measures raw and encoded colour. post.py applies only the optional local filter to a pull. The raw_filter.py experiment instead smooths before the camera, for comparison. moving.py checks moving boxes against recorded tracks. inspect_trials.py writes local diagnostic strips.
4. check_ids.py compares decoded ID pixels with the original and reconstructs packaged masks. Its default check fails on any difference and first writes out the mismatches. The explicit `keep-ends` argument checks a field-only update with the existing end IDs. compare_ids.py compares the two new six-pass runs directly for a given match.
5. integration.py invokes finish.py twice on a scratch copy and verifies the guarded route against the independent labels. Give `1798 12 --views` after the tag for the broadcast composition check, or `1740 300 --check-only` for the field PNG check without another video encode.
6. review.py makes the comparison on the Mac. check_review.py decodes it and samples the two fields and two enlarged details. prune.py releases only checked experiment images. table.py prints the measurement ledger and evidence.py saves per-worker and label evidence with the report.
