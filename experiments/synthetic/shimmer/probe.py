"""Write a disposable render script with readback and one material diagnostic."""
from pathlib import Path
import os
src=Path('baku_render.js').read_text()
anchor="    const restore = !idPass && rayPlan ? setFieldLens(rayPlan.beauty) : null;"
assert src.count(anchor)==1
insert="""
    if (!idPass) {
      const readback = {};
      for (const key of ['samples','use_adaptive_sampling','adaptive_threshold','adaptive_min_samples','denoiser',
                   'denoising_use_gpu','denoising_input_passes','denoising_prefilter','use_denoising','use_animated_seed','seed',
                   'pixel_filter_type','filter_width','sampling_pattern','device'])
        readback[key]=scene.cycles[key];
      notes.push(JSON.stringify(readback));
      if (P.test_matte) {
        const changed = [];
        for (const name of ['machined','brushed','alu_tube','black_oxide','fabricator','motor','powder',
                              'clear_guard','frost','tinted']) {
          const shader = D.materials.get(name)?.node_tree.nodes.get('Principled BSDF');
          if (!shader) continue;
          const input=shader.inputs.get('Roughness');
          changed.push([name,input.default_value]);
          input.default_value=.82;
        }
        if (!changed.length) throw new Error('No materials changed');
        notes.push(JSON.stringify(changed));
      }
    }
"""
(Path(os.environ['W'])/'probe.js').write_text(src.replace(anchor,insert+anchor))
