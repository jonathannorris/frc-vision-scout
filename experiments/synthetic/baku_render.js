// Return the asynchronous result to Baku. This also lets Node check the script as CommonJS.
return (async () => {
// Render a job written by build_job.py with Baku (https://anoma.ly/baku/): a warm headless Blender 5.3 driven by
// JavaScript ("Psychoscript", the bpy API without Python). The Baku twin of blender_render.py.
//
//   JOB=/abs/path/to/job            (holds job.json and tags/)
//   ba --session synth script --timeout_ms 3600000 --root $JOB --params '{"job_dir":"'$JOB'","samples":16}' baku_render.js
//   ba --session synth session.shutdown
//
// params: job_dir (absolute, required)   engine CYCLES|BLENDER_EEVEE (CYCLES)   samples (16)   device CPU|GPU (CPU)
//         lens pinhole|polynomial (pinhole)   mode full|composite (full)   blur (true)   id (true)   denoise (true)
//         persistent (false): keep the scene on the card between frames
//         direct (false): put size, samples, engine and device on the scene and call the render with no overrides
//         via ('baku'): 'ops' renders with Blender's own operator instead of Baku's render.frame (Cycles only; needs direct)
//         order ('frame'): 'frame' renders beauty then ID for each frame; 'pass' renders every beauty, then every ID
//           'sequence' (Cycles; whole clips) renders each pass as animation renders, which is the fast way: use it
//           with cad_twin. Pictures come out named <kind>_b<blender frame>.png; finish.py renames them.
//         continuous (true for contiguous ranges): key the hub shaders and clocks. false restores manual updates
//         png_compression (saved setting, normally 15): 0 to 100 for Blender's PNG writer.
//           Baku 0.7.5's native sequence writer ignores this setting.
//         frame_step (1; sequence only): the clip's pictures are this many Blender frames apart. bumper_set.py puts moments that
//           have nothing to do with each other side by side this way, each with room for its own shutter
//         ray_plan: optional field-only fisheye from render_camera.py (sequence only)
//         fuel_slots (true with fuel_instances): when building, keep the number of balls drawn the same in every frame
//         people_instances (true with fuel_instances): when building, draw the people's moving pieces from tables, not as animated objects
//         sample_floor_curves (false): when building with fuel_instances, preserve the ungrouped floor keys
//         cad_path: the field mesh on this computer, in place of the path written in the job
//         cad_rules ([]): extra [part-name pattern, surface] rules for the CAD, tried before the job's own
//         materials ({}): changes to the job's surfaces by name, e.g. {"red_glow": {"emission": 6}}, for trying a look
//         cad_split (false): join the CAD's light-giving parts into a mesh of their own (see importCad)
//         cad_twin (false): give the CAD mesh a second user so Cycles keeps its search structure instead of
//           rebuilding it over every CAD triangle each frame
//         cad_probe (false): instead of frames, write probe.png: every CAD part in its own flat colour, seen from the
//           job's camera with the moving things and the clear parts out of the way (cad_cull.py reads it to find
//           the parts this camera never sees); the CAD's part names must start with p<number>
//         frames [indices into job.blender_frames] (all)   percentage (100)   tag   open (path of a saved scene.blend
//         to reuse instead of building)   save (true: writes <job_dir>/scene.blend after building)
//         cycles {name: value} extra Cycles settings for the beauty pass, e.g. {"denoising_use_gpu": true}
//         drop: a name pattern; matching objects are removed after opening; freeze: they stay but stand still; thin, plain: see there (timing tests only)
//         field_aa (sequence only, off by default): override samples and Cycles filter settings for field colour
//           alone, e.g. {"samples":16,"filter_width":2}. Restored before the ID and end cameras.
//         require_optix (false): fail closed before rendering if the active Cycles backend is not GPU-only OptiX.
//         id_engine (the engine): 'BLENDER_WORKBENCH' draws the ID mask with flat object colours instead of Cycles,
//           0.05 s a mask against 0.38 s on an RTX 4090; use it with order 'sequence' or 'pass' (the engine is
//           switched once per pass)
//         cad (true; false builds without the job's CAD field)   cad_join (true: one object, so a clip's passes stay cheap)
//         exposure in stops (-3: with the job's nine 9 kW lights this gives the real Waterloo picture's mean
//         brightness, 0.45 against 0.42, measured 12 Dec 2026)
//
// A params.json in the job folder is read too (the command line wins); it saves shell quoting.
//         views (true): also render the job's other cameras (job.views: the broadcast's two bottom views), beauty
//           Cycles only, as <name>_<i>.png. view_percentage sets their size (default: percentage)
//         view_id_engine ('CYCLES'): 'BLENDER_WORKBENCH' draws those masks as wide perspective pictures into
//           wide_view_<name>, view_id_over (2) times finer than the lens at its centre; vast/lens_masks.py then
//           looks every lens pixel up in them and writes id_view_<name> (sequence order, plain 'id_' names only)
//         view_ranges ({}): view name -> [first, end) of the job's pictures it is drawn for (sequence only; unset: all)
//         view_ids (false): single-sample masks through the end lenses. view_id_color and mask_views
//           use <name>_id. object_view_ids, fresh_view_ids and ids_only use id_<name>.
// Writes <job_dir>/render_<tag>/beauty_<i>.png, id_<i>.png and timing.json, the layout finish.py reads.
// Knows nothing about the game: it draws the boxes, quads, balls, texts, lights and camera the job lists.

const P = Object.assign({engine: 'CYCLES', samples: 16, device: 'CPU', lens: 'pinhole', mode: 'full', blur: true, id: true,
                         denoise: true, frames: null, percentage: 100, persistent: false, direct: false, order: 'frame', via: 'baku', hub_off: null, tag: null, open: null, save: true, exposure: -3, cycles: {},
                         cad: true, cad_join: true, cad_probe: false, cad_twin: false, cad_split: false},
                        fs.exists('params.json') ? JSON.parse(fs.read('params.json')) : {}, params);
if (!P.job_dir) throw new Error('params.job_dir (absolute path of the job folder) is required');
// Fewer objects for Cycles to pass over, and never one more than in the picture before: the default for grouped fuel.
P.people_instances ??= !!P.fuel_instances && !P.open;
P.fuel_slots ??= !!P.fuel_instances && !P.open;
if (P.fuel_slots && !P.fuel_instances) throw new Error('fuel_slots needs fuel_instances');
if (P.sample_floor_curves && (!P.fuel_instances || P.open))
  throw new Error('sample_floor_curves requires building a new fuel_instances scene');
const JOB = JSON.parse(fs.read('job.json'));
const LOOK = JOB.event_look ?? {};
// A per-event field exposure plus independent camera trims. The job is
// opt-in, so existing jobs keep the exact setting from the launcher.
const FIELD_EV = P.field_ev ?? LOOK.exposure ?? P.exposure;
for (const [k, v] of Object.entries(P.materials ?? {})) JOB.materials[k] = {...JOB.materials[k], ...v};   // try a surface without rebuilding the job
if (P.cad_path && JOB.cad) JOB.cad.path = P.cad_path;                // the field mesh is wherever this computer keeps it
if (P.cad_rules && JOB.cad) JOB.cad.rules = [...P.cad_rules, ...(JOB.cad.rules ?? [])];   // tried first, before the job's own
if (P.log_level) await ba.config.set({log_level: P.log_level});      // the daemon's log, for looking into a slow render
const TAG = P.tag || `baku_${P.engine === 'CYCLES' ? 'cycles' : 'eevee'}_${P.lens}_${P.mode}_s${P.samples}`;
const OUT = `${P.job_dir}/render_${TAG}`;
const now = () => Date.now();
const T0 = now();
const notes = [];
const attempt = (label, f) => { try { f(); return true; } catch (e) { notes.push(`${label}: ${String(e).slice(0, 160)}`); return false; } };

const lensPlan = P.lens === 'pinhole' ? JOB.camera.pinhole : JOB.camera.cycles_polynomial;
const RES = P.lens === 'pinhole' ? [lensPlan.width, lensPlan.height] : lensPlan.render_size;

// ------------------------------------------------------------------------------------------------ build
function nodesOf(idblock) {
  attempt('use_nodes', () => { idblock.use_nodes = true; });
  return idblock.node_tree;
}

function principled(m) {
  const nt = nodesOf(m);
  let b = nt.nodes.get('Principled BSDF');
  if (!b) {
    b = nt.nodes.new('ShaderNodeBsdfPrincipled');
    const o = nt.nodes.get('Material Output') || nt.nodes.new('ShaderNodeOutputMaterial');
    nt.links.new(b.outputs.get('BSDF'), o.inputs.get('Surface'));
  }
  return [nt, b];
}

// The floor and all eight strips share the same physical map. World
// positions keep the roll edges continuous across separate mesh objects.
const floorImages = new Map();
function wovenFloor(nt, b, spec) {
  const map = spec.weave_map;
  const geo = nt.nodes.new('ShaderNodeNewGeometry');
  const norm = nt.nodes.new('ShaderNodeVectorMath');
  norm.operation = 'MULTIPLY';
  norm.inputs[1].default_value = [1/map.span[0],1/map.span[1],1];
  nt.links.new(geo.outputs.get('Position'), norm.inputs[0]);
  const shift = nt.nodes.new('ShaderNodeVectorMath');
  shift.operation = 'ADD';
  shift.inputs[1].default_value = [.5-map.centre[0]/map.span[0],.5-map.centre[1]/map.span[1],0];
  nt.links.new(norm.outputs[0], shift.inputs[0]);
  const tex = nt.nodes.new('ShaderNodeTexImage');
  const path = P.job_dir + '/surfaces/' + map.image;
  if (!floorImages.has(path)) floorImages.set(path, D.images.load(path));
  tex.image = floorImages.get(path);
  tex.interpolation = 'Linear';
  tex.extension = 'EXTEND';
  nt.links.new(shift.outputs[0],tex.inputs.get('Vector'));
  let color = tex.outputs.get('Color');
  if (spec.occlusion && spec.occlusion[1] > 0) {
    const ao = nt.nodes.new('ShaderNodeAmbientOcclusion');
    ao.inputs.get('Distance').default_value = spec.occlusion[0];
    ao.samples = 2;
    const dark = nt.nodes.new('ShaderNodeMath');
    dark.operation = 'MULTIPLY_ADD';
    dark.inputs[1].default_value = spec.occlusion[1];
    dark.inputs[2].default_value = 1-spec.occlusion[1];
    nt.links.new(ao.outputs.get('AO'),dark.inputs[0]);
    const mult = nt.nodes.new('ShaderNodeVectorMath');
    mult.operation = 'SCALE';
    nt.links.new(dark.outputs[0],mult.inputs.get('Scale'));
    nt.links.new(color,mult.inputs[0]);
    color = mult.outputs[0];
  }
  nt.links.new(color, b.inputs.get('Base Color'));
  if (spec.sheen) b.inputs.get('Sheen Weight').default_value = spec.sheen;
  const bump = nt.nodes.new('ShaderNodeBump');
  bump.inputs.get('Strength').default_value = spec.pile;
  bump.inputs.get('Distance').default_value = spec.depth;
  nt.links.new(tex.outputs.get('Color'), bump.inputs.get('Height'));
  nt.links.new(bump.outputs.get('Normal'), b.inputs.get('Normal'));
}

function makeMaterial(name, spec) {
  const m = D.materials.new(name);
  const [nt, b] = principled(m);
  const rgba = [...spec.color, 1.0];
  b.inputs.get('Base Color').default_value = rgba;
  b.inputs.get('Roughness').default_value = spec.rough ?? 0.5;
  b.inputs.get('Metallic').default_value = spec.metallic ?? 0.0;
  if ((spec.alpha ?? 1.0) < 1.0) {
    b.inputs.get('Alpha').default_value = spec.alpha;
    attempt('surface_render_method', () => { m.surface_render_method = 'BLENDED'; });
  }
  if (spec.emission) {
    b.inputs.get('Emission Color').default_value = rgba;
    b.inputs.get('Emission Strength').default_value = spec.emission;
  }
  if (spec.wall_pool) {
    // A pool of light on a remote camera-only wall. Work in world
    // coordinates so both end cameras see it in the same place.
    const pool = spec.wall_pool;
    const geom = nt.nodes.new('ShaderNodeNewGeometry');
    const delta = nt.nodes.new('ShaderNodeVectorMath');
    delta.operation = 'SUBTRACT';
    nt.links.new(geom.outputs.get('Position'), delta.inputs[0]);
    delta.inputs[1].default_value = pool.center;
    const scaled = nt.nodes.new('ShaderNodeVectorMath');
    scaled.operation = 'MULTIPLY';
    nt.links.new(delta.outputs[0], scaled.inputs[0]);
    scaled.inputs[1].default_value = pool.radii.map(x => 1/x);
    const d = nt.nodes.new('ShaderNodeVectorMath');
    d.operation = 'DOT_PRODUCT';
    nt.links.new(scaled.outputs[0], d.inputs[0]);
    nt.links.new(scaled.outputs[0], d.inputs[1]);
    const curve = nt.nodes.new('ShaderNodeMath');
    curve.operation = 'POWER';
    curve.inputs[0].default_value = .606531;
    nt.links.new(d.outputs.get('Value'), curve.inputs[1]);
    const energy = nt.nodes.new('ShaderNodeMath');
    energy.operation = 'MULTIPLY_ADD';
    energy.inputs[1].default_value = pool.strength;
    energy.inputs[2].default_value = spec.emission;
    nt.links.new(curve.outputs[0], energy.inputs[0]);
    nt.links.new(energy.outputs[0], b.inputs.get('Emission Strength'));
  }
  if (spec.cloth) {
    // Soft scuffs at two scales, locked to the moving pad in metres.
    const coord = nt.nodes.new('ShaderNodeTexCoord');
    const wear = nt.nodes.new('ShaderNodeTexNoise');
    wear.inputs.get('Scale').default_value = 12.0;
    wear.inputs.get('Detail').default_value = 4;
    wear.inputs.get('Roughness').default_value = .68;
    nt.links.new(coord.outputs.get('Object'), wear.inputs.get('Vector'));
    const val = nt.nodes.new('ShaderNodeMath');
    val.operation = 'MULTIPLY_ADD';
    val.inputs[1].default_value = 1.85 * spec.cloth;
    val.inputs[2].default_value = 1.0 - .925 * spec.cloth;
    nt.links.new(wear.outputs.get('Fac'), val.inputs[0]);
    const hsv = nt.nodes.new('ShaderNodeHueSaturation');
    hsv.inputs.get('Color').default_value = rgba;
    nt.links.new(val.outputs[0], hsv.inputs.get('Value'));
    nt.links.new(hsv.outputs.get('Color'), b.inputs.get('Base Color'));
    const bump = nt.nodes.new('ShaderNodeBump');
    bump.inputs.get('Strength').default_value = .27;
    bump.inputs.get('Distance').default_value = .0017;
    nt.links.new(wear.outputs.get('Fac'), bump.inputs.get('Height'));
    nt.links.new(bump.outputs.get('Normal'), b.inputs.get('Normal'));
  }
  if (spec.tread) {
    // Shallow alternating raised lozenges on the station end panels. Use
    // the world YZ plane so mirrored parts and joined meshes agree. This
    // changes the shading normal only. The ID surface stays with the CAD.
    const {pitch, relief, strength} = spec.tread;
    if (!(pitch > 0 && relief >= 0 && strength >= 0)) throw new Error('Bad tread size');
    const geo = nt.nodes.new('ShaderNodeNewGeometry');
    const math = (op,a,c) => {
      const n = nt.nodes.new('ShaderNodeMath');
      n.operation = op;
      for (const [i,u] of [[0,a],[1,c]]) {
        if (u == null) continue;
        if (typeof u === 'number') n.inputs[i].default_value = u;
        else nt.links.new(u,n.inputs[i]);
      }
      return n.outputs[0];
    };
    const diagonal = sign => {
      const dot = nt.nodes.new('ShaderNodeVectorMath');
      dot.operation = 'DOT_PRODUCT';
      nt.links.new(geo.outputs.get('Position'),dot.inputs[0]);
      dot.inputs[1].default_value = [0,Math.SQRT1_2/pitch,sign*Math.SQRT1_2/pitch];
      return dot.outputs.get('Value');
    };
    const u = diagonal(1), v = diagonal(-1);
    const distance = (x,k,phase) => math('MULTIPLY',k,
      math('ABSOLUTE',math('SUBTRACT',math('FRACT',math('ADD',x,phase)),.5)));
    const ridge = (a,c,p) => math('SUBTRACT',1,
      math('ADD',distance(a,2.65,p),distance(c,11.5,p)));
    const profile = math('MAXIMUM',0,math('MAXIMUM',ridge(u,v,0),ridge(v,u,.5)));
    const bump = nt.nodes.new('ShaderNodeBump');
    bump.inputs.get('Distance').default_value = relief;
    bump.inputs.get('Strength').default_value = strength;
    nt.links.new(profile,bump.inputs.get('Height'));
    nt.links.new(bump.outputs.get('Normal'),b.inputs.get('Normal'));
    if (spec.tread.edge) {
      // The burnished tops also pick up more light than the dull face
      // when viewed almost edge on down the guardrail.
      const energy = math('ADD',spec.emission ?? 0,math('MULTIPLY',profile,spec.tread.edge));
      b.inputs.get('Emission Color').default_value = rgba;
      nt.links.new(energy,b.inputs.get('Emission Strength'));
    }
  }
  if (spec.weave_map) {
    wovenFloor(nt, b, spec);
  } else if (spec.carpet) {               // carpet: large soft patches and a fine speckle in the colour, pile as a bump
    const geo = nt.nodes.new('ShaderNodeNewGeometry');
    const mk = (scale, detail) => {
      const n = nt.nodes.new('ShaderNodeTexNoise');
      n.inputs.get('Scale').default_value = scale;
      n.inputs.get('Detail').default_value = detail;
      nt.links.new(geo.outputs.get('Position'), n.inputs.get('Vector'));
      return n;
    };
    const big = mk(1.3, 3.0), mid = mk(18.0, 3.0), fine = mk(45.0, 2.0);   // patches, scuffs about 2 in across, grain under 1 in
    const math = (op, a, b) => {
      const n = nt.nodes.new('ShaderNodeMath');
      n.operation = op;
      for (const [i, v] of [[0, a], [1, b]]) {
        if (typeof v === 'number') n.inputs[i].default_value = v;
        else nt.links.new(v, n.inputs[i]);
      }
      return n.outputs[0];
    };
    const fac = math('ADD', math('ADD', math('MULTIPLY', big.outputs.get('Fac'), 0.30), math('MULTIPLY', mid.outputs.get('Fac'), 0.35)),
                     math('MULTIPLY', fine.outputs.get('Fac'), 0.35));
    const hsv = nt.nodes.new('ShaderNodeHueSaturation');      // brightness of the carpet's colour follows the noise
    hsv.inputs.get('Color').default_value = [...spec.color, 1];
    // the noise is faint (about 0.05 either side of 0.5): 5 times that gives the grain a camera sees on worn carpet
    const gain = spec.grain ?? 5.0;
    nt.links.new(math('MAXIMUM', math('ADD', math('MULTIPLY', fac, gain), 1-.5*gain), 0.25), hsv.inputs.get('Value'));
    nt.links.new(hsv.outputs.get('Color'), b.inputs.get('Base Color'));
    const bump = nt.nodes.new('ShaderNodeBump');
    bump.inputs.get('Strength').default_value = spec.pile ?? 0.35;
    bump.inputs.get('Distance').default_value = spec.depth ?? 0.004;
    nt.links.new(fine.outputs.get('Fac'), bump.inputs.get('Height'));
    nt.links.new(bump.outputs.get('Normal'), b.inputs.get('Normal'));
  }
  if (spec.net) {                        // diamond mesh: cords along the two diagonals of every upright panel, open between
    const geo = nt.nodes.new('ShaderNodeNewGeometry');
    const k = 1 / (spec.net.cell * Math.SQRT2), w = spec.net.cord / spec.net.cell;
    const band = dir => {
      const dot = nt.nodes.new('ShaderNodeVectorMath');
      dot.operation = 'DOT_PRODUCT';
      nt.links.new(geo.outputs.get('Position'), dot.inputs[0]);
      dot.inputs[1].default_value = dir;
      const mul = nt.nodes.new('ShaderNodeMath');
      mul.operation = 'MULTIPLY';
      nt.links.new(dot.outputs.get('Value'), mul.inputs[0]);
      mul.inputs[1].default_value = k;
      const fr = nt.nodes.new('ShaderNodeMath');
      fr.operation = 'FRACT';
      nt.links.new(mul.outputs[0], fr.inputs[0]);
      const lt = nt.nodes.new('ShaderNodeMath');
      lt.operation = 'LESS_THAN';
      nt.links.new(fr.outputs[0], lt.inputs[0]);
      lt.inputs[1].default_value = w;
      return lt.outputs[0];
    };
    const mx = nt.nodes.new('ShaderNodeMath');
    mx.operation = 'MAXIMUM';
    nt.links.new(band([1, 1, 1]), mx.inputs[0]);
    nt.links.new(band([1, 1, -1]), mx.inputs[1]);
    nt.links.new(mx.outputs[0], b.inputs.get('Alpha'));
    attempt('surface_render_method', () => { m.surface_render_method = 'DITHERED'; });
  }
  if (spec.sheet) {
    // Polycarbonate: clear when seen square on, a mirror at a grazing angle,
    // slightly wavy, with a patchy haze of scuffs. alpha is the share kept
    // by dirt and tint alone, so a job without this block looks as before.
    const g = spec.sheet;
    const math = (op, a, c, clamp) => {
      const n = nt.nodes.new('ShaderNodeMath');
      n.operation = op;
      if (clamp) n.use_clamp = true;
      for (const [i, u] of [[0, a], [1, c]]) {
        if (u == null) continue;
        if (typeof u === 'number') n.inputs[i].default_value = u;
        else nt.links.new(u, n.inputs[i]);
      }
      return n.outputs[0];
    };
    const coord = nt.nodes.new('ShaderNodeTexCoord');
    const noise = (scale, detail) => {
      const n = nt.nodes.new('ShaderNodeTexNoise');
      n.inputs.get('Scale').default_value = scale;
      n.inputs.get('Detail').default_value = detail;
      nt.links.new(coord.outputs.get('Object'), n.inputs.get('Vector'));
      return n.outputs.get('Fac');
    };
    const facing = nt.nodes.new('ShaderNodeLayerWeight');
    facing.inputs.get('Blend').default_value = .5;
    const mirror = math('MULTIPLY', math('POWER', facing.outputs.get('Facing'), g.power ?? 4), g.gain);
    const haze = math('MULTIPLY', math('MAXIMUM', math('SUBTRACT', noise(g.haze_scale ?? 9, 3), .47), 0), g.haze);
    nt.links.new(math('ADD', math('ADD', mirror, haze), spec.alpha, true), b.inputs.get('Alpha'));
    const wave = nt.nodes.new('ShaderNodeBump');
    wave.inputs.get('Strength').default_value = g.wave;
    wave.inputs.get('Distance').default_value = .012;
    nt.links.new(noise(g.wave_scale ?? 5, 1), wave.inputs.get('Height'));
    nt.links.new(wave.outputs.get('Normal'), b.inputs.get('Normal'));
  }
  if (spec.worn) {
    // Handled metal and plastic: uneven polish and a little grime.
    const coord = nt.nodes.new('ShaderNodeTexCoord');
    const n = nt.nodes.new('ShaderNodeTexNoise');
    n.inputs.get('Scale').default_value = spec.worn.scale ?? 24;
    n.inputs.get('Detail').default_value = 3;
    nt.links.new(coord.outputs.get('Object'), n.inputs.get('Vector'));
    const span = (mid, gain) => {
      const m2 = nt.nodes.new('ShaderNodeMath');
      m2.operation = 'MULTIPLY_ADD';
      m2.use_clamp = false;
      m2.inputs[1].default_value = gain;
      m2.inputs[2].default_value = mid-.5*gain;
      nt.links.new(n.outputs.get('Fac'), m2.inputs[0]);
      return m2.outputs[0];
    };
    nt.links.new(span(spec.rough, spec.worn.rough ?? .3), b.inputs.get('Roughness'));
    if (spec.worn.tone) {
      const hsv = nt.nodes.new('ShaderNodeHueSaturation');
      hsv.inputs.get('Color').default_value = rgba;
      nt.links.new(span(1, spec.worn.tone), hsv.inputs.get('Value'));
      nt.links.new(hsv.outputs.get('Color'), b.inputs.get('Base Color'));
    }
  }
  if (spec.specular !== undefined) b.inputs.get('Specular IOR Level').default_value = spec.specular;   // .5 is Blender's own; cloth has next to none
  if (spec.sheen && !spec.weave_map) b.inputs.get('Sheen Weight').default_value = spec.sheen;
  if (spec.coat) {
    b.inputs.get('Coat Weight').default_value = spec.coat;
    b.inputs.get('Coat Roughness').default_value = spec.coat_rough ?? .1;
  }
  if (spec.foam) {
    // No two balls have the same age. The amount follows the instance, so a
    // ball keeps its shade for the whole match.
    const info = nt.nodes.new('ShaderNodeObjectInfo');
    const hsv = nt.nodes.new('ShaderNodeHueSaturation');
    hsv.inputs.get('Color').default_value = rgba;
    for (const [name, mid, gain, power] of [['Hue', .5, spec.foam.hue, 1], ['Value', 1, spec.foam.value, 1.6]]) {
      const curve = nt.nodes.new('ShaderNodeMath');
      curve.operation = 'POWER';
      curve.inputs[1].default_value = power;
      nt.links.new(info.outputs.get('Random'), curve.inputs[0]);
      const m2 = nt.nodes.new('ShaderNodeMath');
      m2.operation = 'MULTIPLY_ADD';
      m2.inputs[1].default_value = -gain;
      m2.inputs[2].default_value = mid+.5*gain;
      nt.links.new(curve.outputs[0], m2.inputs[0]);
      nt.links.new(m2.outputs[0], hsv.inputs.get(name));
    }
    nt.links.new(hsv.outputs.get('Color'), b.inputs.get('Base Color'));
    if (spec.foam.relief) {
      const coord = nt.nodes.new('ShaderNodeTexCoord');
      const n = nt.nodes.new('ShaderNodeTexNoise');
      n.inputs.get('Scale').default_value = 5;
      n.inputs.get('Detail').default_value = 2;
      nt.links.new(coord.outputs.get('Object'), n.inputs.get('Vector'));
      const bump = nt.nodes.new('ShaderNodeBump');
      bump.inputs.get('Strength').default_value = spec.foam.relief;
      bump.inputs.get('Distance').default_value = .004;
      nt.links.new(n.outputs.get('Fac'), bump.inputs.get('Height'));
      nt.links.new(bump.outputs.get('Normal'), b.inputs.get('Normal'));
    }
  }
  if (spec.person) {
    // A modelled person's skin or clothes. The picture's alpha marks cloth stored as grey folds (0.4 is its middle),
    // which takes the shirt's own colour. For loose hair the alpha is the gaps between the locks.
    const g = spec.person;
    const tex = nt.nodes.new('ShaderNodeTexImage');
    const path = P.job_dir + '/surfaces/' + g.image;
    if (!floorImages.has(path)) {
      const im = D.images.load(path);
      im.alpha_mode = 'CHANNEL_PACKED';
      floorImages.set(path, im);
    }
    tex.image = floorImages.get(path);
    let ink = tex.outputs.get('Color');
    const times = (a, k) => {
      const n = nt.nodes.new('ShaderNodeVectorMath');
      n.operation = 'MULTIPLY';
      nt.links.new(a, n.inputs[0]);
      n.inputs[1].default_value = k;
      return n.outputs[0];
    };
    if (g.dye) {
      const mix = nt.nodes.new('ShaderNodeMix');
      mix.data_type = 'VECTOR';
      const [fac, va, vb] = [0, 4, 5].map(i => mix.inputs[i]);     // Factor, A and B of the vector kind
      nt.links.new(tex.outputs.get('Alpha'), fac);
      nt.links.new(ink, va);
      nt.links.new(times(ink, g.dye.map(c => c/.4)), vb);
      ink = mix.outputs[1];
    }
    if (g.gain !== 1) ink = times(ink, [g.gain, g.gain, g.gain]);
    nt.links.new(ink, b.inputs.get('Base Color'));
    if (g.cut) nt.links.new(tex.outputs.get('Alpha'), b.inputs.get('Alpha'));
  }
  if (spec.crowd) {                      // blotchy coloured cells standing in for spectators
    const vor = nt.nodes.new('ShaderNodeTexVoronoi');
    vor.inputs.get('Scale').default_value = 3.0;
    const mix = nt.nodes.new('ShaderNodeMix');
    mix.data_type = 'RGBA';
    mix.blend_type = 'MULTIPLY';
    mix.inputs.get('Factor').default_value = 1.0;
    mix.inputs.get('B').default_value = [...spec.color, 1];
    nt.links.new(vor.outputs.get('Color'), mix.inputs.get('A'));
    nt.links.new(mix.outputs.get('Result'), b.inputs.get('Base Color'));
  }
  return m;
}

const TEXT = {};        // text objects by name, for the ones the job changes frame by frame (dynamic_text)

function imageMaterial(name, path, light = 0) {
  const m = D.materials.new(name);
  const [nt, b] = principled(m);
  const tex = nt.nodes.new('ShaderNodeTexImage');
  tex.image = D.images.load(path);
  tex.interpolation = /\/tag\d+\.png$/.test(path) ? 'Closest' : 'Linear';   // tags stay crisp; printed graphics are smoothed
  let ink = tex.outputs.get('Color');
  const printed = LOOK.detail?.field?.print;
  if (printed && /_(hub_graphic_|tower_graphic)/.test(name)) {
    // The signs are ink on matte vinyl. They do not have the gamut of
    // the artwork submitted for printing. Keep the marker textures intact.
    const key = name.includes('_hub_') ? 'hub' : 'tower';
    const tint = nt.nodes.new('ShaderNodeVectorMath');
    tint.operation = 'MULTIPLY_ADD';
    tint.inputs[1].default_value = printed[key];
    tint.inputs[2].default_value = printed.floor;
    nt.links.new(ink,tint.inputs[0]);
    ink = tint.outputs[0];
  }
  nt.links.new(ink, b.inputs.get('Base Color'));
  b.inputs.get('Roughness').default_value = 0.6;
  if (LOOK.tag_gain && /\/tag\d+\.png$/.test(path)) {
    nt.links.new(tex.outputs.get('Color'), b.inputs.get('Emission Color'));
    b.inputs.get('Emission Strength').default_value = LOOK.tag_gain;
  }
  if (light) {                               // cloth lit by a hall that is not lit itself (flags.py)
    nt.links.new(ink, b.inputs.get('Emission Color'));
    b.inputs.get('Emission Strength').default_value = light;
    attempt('emission_sampling', () => { m.cycles.emission_sampling = 'NONE'; });
  }
  return m;
}

function flatMaterial(name, rgb) {
  const m = D.materials.new(name);
  m.use_fake_user = true;                    // the id_ surfaces have no user while the scene is saved; without this a reopened scene's mask is black
  const nt = nodesOf(m);
  for (const n of Array.from(nt.nodes)) nt.nodes.remove(n);
  const e = nt.nodes.new('ShaderNodeEmission');
  e.inputs.get('Color').default_value = [...rgb, 1.0];
  e.inputs.get('Strength').default_value = 1.0;
  const o = nt.nodes.new('ShaderNodeOutputMaterial');
  nt.links.new(e.outputs.get('Emission'), o.inputs.get('Surface'));
  attempt('flat emission_sampling', () => { m.cycles.emission_sampling = 'NONE'; });   // a colour to read, not a light to sample
  return m;
}

function meshFrom(name, verts, faces) {
  const m = D.meshes.new(name);
  m.vertices.add(verts.length);
  m.vertices.foreach_set('co', verts.flat());
  const starts = [], idx = [];
  for (const f of faces) { starts.push(idx.length); idx.push(...f); }
  m.loops.add(idx.length);
  m.polygons.add(faces.length);
  m.polygons.foreach_set('loop_start', starts);
  m.loops.foreach_set('vertex_index', idx);
  m.update({calc_edges: true});
  m.validate();
  m.materials.append(null);
  return m;
}

// Texture coordinates, two numbers per face corner in the order of the faces.
function sheetOf(m, flat) {
  if (flat.length !== 2 * m.loops.length) throw new Error(`Texture coordinates do not fit ${m.name}: ${flat.length} for ${m.loops.length} corners`);
  m.uv_layers.new({name: 'uv'}).data.foreach_set('uv', new Float32Array(flat));
}

function sphereMesh(seg = 12, rings = 8) {
  const v = [[0, 0, 1]], f = [];
  for (let i = 1; i < rings; i++) {
    const t = Math.PI * i / rings;
    for (let j = 0; j < seg; j++) {
      const p = 2 * Math.PI * j / seg;
      v.push([Math.sin(t) * Math.cos(p), Math.sin(t) * Math.sin(p), Math.cos(t)]);
    }
  }
  v.push([0, 0, -1]);
  for (let j = 0; j < seg; j++) f.push([0, 1 + j, 1 + (j + 1) % seg]);
  for (let i = 0; i < rings - 2; i++) {
    for (let j = 0; j < seg; j++) {
      const a = 1 + i * seg + j, b = 1 + i * seg + (j + 1) % seg;
      f.push([a, a + seg, b + seg, b]);
    }
  }
  const last = v.length - 1, base = 1 + (rings - 2) * seg;
  for (let j = 0; j < seg; j++) f.push([last, base + (j + 1) % seg, base + j]);
  const m = meshFrom('unit_sphere', v, f);
  m.shade_smooth();
  return m;
}

// FIRST's field CAD, converted to glTF by step_to_glb.py: imported, moved into the field frame, joined into one
// object and given usable surfaces (the file carries colours only).
function importCad(cad, col, MATS) {
  const t = now();
  const before = new Set(Array.from(D.objects).map(o => o.name));
  const matsBefore = new Set(Array.from(D.materials).map(m => m.name));
  bpy.ops.import_scene.gltf({filepath: cad.path});
  const names = Array.from(D.objects).map(o => o.name).filter(n => !before.has(n));
  const root = D.objects.new('cad_root', null);
  col.objects.link(root);
  root.matrix_world = Matrix(cad.matrix);
  let meshes = [];
  for (const n of names) {
    const o = D.objects.get(n);
    if (!o.parent) o.parent = root;
    if (o.type === 'MESH') meshes.push(o);
  }
  C.view_layer.update();
  const info = {parts: meshes.length, import_s: (now() - t) / 1000, ruled: {}};
  // surfaces by part name, on the object so that other uses of the same part keep theirs
  const rules = (cad.rules ?? []).map(([rx, mat]) => [new RegExp(rx), mat]);
  const dropped = new Set();
  const glowing = new Set();             // parts given a surface that gives off light
  for (const o of meshes) {
    const rule = rules.find(([rx]) => rx.test(o.name));
    if (!rule) continue;
    let name = rule[1];
    if (name === null) {                   // a part the scene draws itself: left out
      dropped.add(o);
      info.ruled['(left out)'] = (info.ruled['(left out)'] ?? 0) + 1;
      continue;
    }
    if (name.includes('{al}')) {
      const bb = Array.from(o.bound_box).map(c => o.matrix_world.matmul(Vector(Array.from(c))));
      const x = bb.reduce((acc, v) => acc + v.x, 0) / bb.length;
      name = name.replace('{al}', x < cad.split_x ? 'blue' : 'red');
    }
    for (const sl of Array.from(o.material_slots)) {
      sl.link = 'OBJECT';
      sl.material = MATS[name];
    }
    info.ruled[name] = (info.ruled[name] ?? 0) + 1;
    if ((JOB.materials[name]?.emission ?? 0) > 0) glowing.add(o);
  }
  for (const o of dropped) D.objects.remove(o);
  meshes = meshes.filter(o => !dropped.has(o));
  if (P.cad_probe) {                     // each part in the colour of its number; clear parts step aside and are noted
    const clear = [];
    for (const o of meshes) {
      const idx = Number((/^p(\d+)\b/.exec(o.name) ?? [])[1] ?? -1);
      const isClear = Array.from(o.material_slots).some(sl => {
        const a = sl.material?.node_tree?.nodes.get('Principled BSDF')?.inputs.get('Alpha');
        return a && (a.is_linked || a.default_value < 0.999);
      });
      if (isClear || idx < 0) { o.hide_render = true; if (idx >= 0) clear.push(idx); continue; }
      const code = idx + 1;
      const flat = flatMaterial(`probe_${idx}`, [(code >> 16) & 255, (code >> 8) & 255, code & 255].map(v => v / 255));
      for (const sl of Array.from(o.material_slots)) { sl.link = 'OBJECT'; sl.material = flat; }
    }
    info.clear = clear;
    info.objects = meshes.length;
    info.total_s = (now() - t) / 1000;
    return info;
  }
  // Keep the CAD's transparent sheets separate before joining. Workbench
  // reads a single object colour and cannot see through a Principled shader.
  // Use the actual material slots *after* part-specific replacements.
  const clear = new Set();
  if (LOOK.clear_ids) {
    const glass = new Set(Array.from(D.materials).filter(m => {
      const a = m.node_tree?.nodes.get('Principled BSDF')?.inputs.get('Alpha');
      return a && !a.is_linked && a.default_value < .999;
    }).map(m => m.name));
    const names = {};
    for (const o of meshes) {
      const slots = Array.from(o.material_slots).map(s => s.material?.name);
      if (!slots.some(n => glass.has(n))) continue;
      if (!slots.every(n => glass.has(n))) throw new Error('Mixed CAD panel: ' + o.name);
      clear.add(o);
      for (const n of slots) names[n] = (names[n] ?? 0) + 1;
    }
    info.sheets = {count: clear.size, slots: names};
    if (!clear.size) throw new Error('No transparent CAD sheets found');
  }
  let obs = meshes;
  if (P.cad_join && meshes.length > 1) {
    // One mesh for the field, and with cad_split a second small one for the parts that give off light: Cycles lists
    // light-giving triangles afresh every frame by going through every triangle of any mesh that has such a surface.
    const solid = clear.size ? meshes.filter(o => !clear.has(o)) : meshes;
    const groups = P.cad_split ? [['cad_field', solid.filter(o => !glowing.has(o))], ['cad_lights', solid.filter(o => glowing.has(o))]]
                               : [['cad_field', solid]];
    if (clear.size) groups.push(['cad_sheets', Array.from(clear)]);
    const made = [];
    let ok = true;
    for (const [nm, group] of groups) {
      if (!group.length || !ok) continue;
      const target = D.objects.new(nm, D.meshes.new(nm));
      col.objects.link(target);
      made.push(target);
      ok = attempt('cad join ' + nm, () => { bpy.ops.object.join({}, {active_object: target, selected_objects: [target, ...group]}); });
    }
    if (ok) {
      obs = made;
      for (const n of [...names, 'cad_root']) {
        const o = D.objects.get(n);
        if (o) D.objects.remove(o);
      }
    } else {
      if (made.length > 1) throw new Error('CAD join failed part way: ' + notes.join('; '));
      for (const t of made) D.objects.remove(t);
    }
  }
  const mats = Array.from(D.materials).filter(m => !matsBefore.has(m.name));
  const looks = {};
  for (const m of mats) {
    const [, b] = principled(m);
    const c = Array.from(b.inputs.get('Base Color').default_value);
    const alpha = b.inputs.get('Alpha').default_value;
    const hi = Math.max(c[0], c[1], c[2]), lo = Math.min(c[0], c[1], c[2]);
    const swap = (cad.recolor ?? []).find(([rgb]) => rgb.every((v, i) => Math.abs(v - c[i]) < 0.02));
    if (swap && alpha > 0.999) {
      const spec = JOB.materials[swap[1]];
      b.inputs.get('Base Color').default_value = [...spec.color, 1.0];
      b.inputs.get('Metallic').default_value = spec.metallic ?? 0.0;
      b.inputs.get('Roughness').default_value = spec.rough ?? 0.5;
      looks[m.name] = ['as ' + swap[1]];
      continue;
    }
    let look = 'paint';
    if (alpha < 0.999) look = 'clear';
    else if (hi - lo < 0.03 && hi > 0.4 && hi < 0.85) look = 'metal';
    const [metal, rough] = {paint: [0.0, 0.5], clear: [0.0, 0.08], metal: [0.9, 0.35]}[look];
    b.inputs.get('Metallic').default_value = metal;
    b.inputs.get('Roughness').default_value = rough;
    if (look === 'clear') attempt('cad surface_render_method', () => { m.surface_render_method = 'BLENDED'; });
    if (look === 'clear' && LOOK.acrylic) {
      b.inputs.get('Alpha').default_value = Math.min(1, alpha*LOOK.acrylic.opacity);
      b.inputs.get('Base Color').default_value = [...LOOK.acrylic.tint, 1];
    }
    looks[m.name] = [look, ...c.slice(0, 3).map(v => Math.round(v * 1000) / 1000), Math.round(alpha * 100) / 100];
  }
  if (P.cad_twin && obs[0]?.name === 'cad_field') {
    // A mesh with one user has its position baked in and its triangles put straight into Cycles' top-level search
    // structure, which is built again whenever anything moves: all of the CAD, every frame. A second user makes it an
    // instance with a structure of its own that is built once. The twin is a speck far below the floor.
    const twin = D.objects.new('cad_field_twin', obs[0].data);
    col.objects.link(twin);
    twin.location = [0, 0, -500];
    twin.scale = [0.0001, 0.0001, 0.0001];
    obs.push(twin);
  }
  for (const ob of obs) {
    if (ob.name === 'cad_sheets' || clear.has(ob)) ob['through'] = 1;
    ob['role'] = 'field';
    ob['idkey'] = 'none';
    ob['mats'] = JSON.stringify(Array.from(ob.material_slots).map(sl => sl.material ? sl.material.name : null));
  }
  info.objects = obs.length;
  info.materials = looks;
  info.slots = obs.length === 1 || P.cad_twin ? obs[0].material_slots.length : null;
  info.triangles = obs.length === 1 || P.cad_twin ? obs[0].data.polygons.length : null;
  info.total_s = (now() - t) / 1000;
  return info;
}

// The original floor balls use Blender's default Bezier interpolation.
// Even very small changes over sparse keys can move a mask edge.
function floorAction(ob, i, ks, sample) {
  ob.animation_data_create();
  const act = D.actions.new(`fuel_${i}_a`);
  ob.animation_data.action = act;
  for (const axis of (ks[0].length > 3 ? [0, 1, 2] : [0, 1])) {
    const fc = act.fcurve_ensure_for_datablock(ob, 'location', {index: axis});
    const co = new Float32Array(ks.length * 2);
    ks.forEach((k, n) => { co[2 * n] = k[0]; co[2 * n + 1] = k[1 + axis]; });
    fc.keyframe_points.add(ks.length);
    fc.keyframe_points.foreach_set('co', co);
    fc.update();
    if (sample) sample(fc,axis);
  }
  return act;
}

// Optional fuel_instances. Keep a row of positions for every shutter
// sample's neighbouring frames on the input mesh. Evaluate only one row
// of instances on the output. Identity is the ball number throughout
// the match. Visibility is a separate attribute so a pickup never sends
// a sphere streaking off to some distant hiding place.
function fuelInstances(col, prototype, register, mat) {
  const t = now(), n = JOB.floor_balls.points.length+JOB.flight_balls.length;
  // Keep each buffer below a million coordinates on Baku's JS bridge.
  const width = Math.max(1,Math.floor(990000/(3*(JOB.blender_frames.length+2))));
  let groups = 0;
  if (P.fuel_slots) {
    const slots = fuelSlots(n);
    for (let at=0; at<slots.length; at+=width) fuelBatch(col,prototype,register,mat,0,Math.min(slots.length-at,width),groups++,slots.slice(at,at+width));
    return {balls:n,slots:slots.length,groups,seconds:(now()-t)/1000};
  }
  for (let offset=0; offset<n; offset+=width) {
    fuelBatch(col,prototype,register,mat,offset,Math.min(n-offset,width),groups++);
  }
  return {balls:n,groups,seconds:(now()-t)/1000};
}

// Optional fuel_slots. Cycles rebuilds everything it holds on the card when a picture has more objects than the one
// before (0.7 to 1.8 s for a frame, on about a third of the frames). So the number of balls drawn never changes: each
// slot is lent to one ball after another, and a slot without a ball waits as a speck far below the floor. A ball keeps
// its slot from the frame before it is seen to the frame after, so its blur is its own.
function fuelSlots(n) {
  const frames = JOB.blender_frames, floor = JOB.floor_balls.points.length;
  const start = frames[0]-1, end = frames[frames.length-1]+1, lives = [];
  for (let i=0; i<n; i++) {
    let a = start, b = end;
    if (i < floor) b = Math.min(end,(JOB.floor_balls.gone_at?.[i] ?? end+1)-1);
    else {
      const seen = JOB.visible[JOB.flight_balls[i-floor].name];
      a = Infinity; b = -Infinity;
      for (const f of seen) { if (f < a) a = f; if (f > b) b = f; }
    }
    a = Math.max(a,start); b = Math.min(b,end);
    if (a <= b) lives.push({i, from: Math.max(start,a-1), to: Math.min(end,b+1)});
  }
  lives.sort((x,y) => x.from-y.from || x.i-y.i);
  const slots = [];
  for (const life of lives) {
    const free = slots.find(s => s[s.length-1].to < life.from);
    if (free) free.push(life); else slots.push([life]);
  }
  return slots;
}

function fuelBatch(col,prototype,register,mat,offset,n,group,slots=null) {
  const fb = JOB.floor_balls, flights = JOB.flight_balls;
  const frames = JOB.blender_frames;
  const start = frames[0]-1, end = frames[frames.length-1]+1;
  const size = (end-start+1)*n;
  if (!(n > 0 && size < 16000000 && frames.every((f,i) => f === i+start+1) &&
        flights.every(b => b.mat === fb.mat && b.r === fb.r))) {
    throw new Error('Instancing requires a continuous clip, one size and less than 16M ball-frames');
  }
  const positions = new Float32Array(3*size), live = new Float32Array(size);
  function write(slot, i, keys, first, stop, visible, from=start, to=end) {
    if (!keys.length) throw new Error('Missing fuel path ' + i);
    const z0 = fb.points[i]?.[2] ?? fb.r;
    let k = 0;
    for (let f = from; f <= to; f++) {
      const j = (f-start)*n + slot;
      while (k+1 < keys.length && keys[k+1][0] <= f) k++;
      const a = keys[k], b = keys[k+1] ?? a;
      const blend = a === b ? 0 : Math.max(0,(f-a[0])/(b[0]-a[0]));
      for (let c = 0; c < 3; c++) {
        const x = a[c+1] ?? z0, y = b[c+1] ?? z0;
        positions[3*j+c] = x+blend*(y-x);
      }
      if (visible ? visible.has(f) : f>=first && f<stop) live[j] = 1;
    }
  }
  const temp = P.sample_floor_curves && offset < fb.points.length ? D.objects.new('fuel_sample',null) : null;
  const samples = temp && new Float32Array(2*(end-start+1));
  const lent = slots ? slots.flatMap((s,j) => s.map(b => [j,b.i,b.from,b.to])) : Array.from({length:n},(_,j) => [j,j+offset,start,end]);
  for (const [j,i,from,to] of lent) {
    if (i<fb.points.length) {
      const ks = fb.tracks?.[i];
      write(j,i,ks ?? [[start,...fb.points[i]]],start,fb.gone_at?.[i] ?? end+1,null,from,to);
      if (temp && ks) {
        const act = floorAction(temp,i,ks,(fc,axis) => {
          fc.convert_to_samples(start,end+1);
          const points = fc.sampled_points;
          if (points.length !== end-start+1) throw new Error('Incomplete fuel curve ' + i);
          points.foreach_get('co',samples);
          if (samples[0] !== start || samples[samples.length-2] !== end) throw new Error('Wrong fuel frame span');
          for (let k=from-start; k<=to-start; k++) positions[3*(k*n+j)+axis] = samples[2*k+1];
        });
        temp.animation_data.action = null;
        D.actions.remove(act);
      }
    } else {
      const b = flights[i-fb.points.length];
      if (JOB.keys[b.name].some(row => row.slice(4).some(Boolean))) throw new Error('Rotating fuel');
      write(j,i,JOB.keys[b.name],start,end+1,new Set(JOB.visible[b.name]),from,to);
    }
  }
  if (temp) D.objects.remove(temp);
  const data = D.meshes.new('fuel_table');
  data.vertices.add(size);
  data.vertices.foreach_set('co',positions);
  data.attributes.new('in_play','FLOAT','POINT').data.foreach_set('value',live);
  data.materials.append(null);
  data.update();
  const ob = D.objects.new('field_fuel',data);
  col.objects.link(ob);
  register(ob,'ball','ball',mat);
  const nt = D.node_groups.new('FuelSamples_'+group,'GeometryNodeTree');
  for (const way of ['INPUT','OUTPUT']) nt.interface.new_socket('Geometry',{in_out:way,socket_type:'NodeSocketGeometry'});
  const node = name => nt.nodes.new(name);
  const wire = (socket, value) => {
    if (typeof value === 'number') socket.default_value = value;
    else nt.links.new(value,socket);
  };
  const scalar = (op,a,b) => {
    const m = node('ShaderNodeMath');
    m.operation = op;
    wire(m.inputs[0],a);
    if (b !== undefined) wire(m.inputs[1],b);
    return m.outputs[0];
  };
  const vector = (op,a,b) => {
    const m = node('ShaderNodeVectorMath');
    m.operation = op;
    wire(m.inputs[0],a);
    wire(op==='SCALE' ? m.inputs.get('Scale') : m.inputs[1],b);
    return m.outputs[0];
  };
  const table = node('NodeGroupInput').outputs.get('Geometry');
  const index = node('GeometryNodeInputIndex').outputs.get('Index');
  const position = node('GeometryNodeInputPosition').outputs.get('Position');
  const flag = node('GeometryNodeInputNamedAttribute');
  flag.data_type = 'FLOAT';
  flag.inputs.get('Name').default_value = 'in_play';
  const sample = (type,row,value) => {
    const s = node('GeometryNodeSampleIndex');
    s.data_type = type;
    s.domain = 'POINT';
    wire(s.inputs.get('Geometry'),table);
    wire(s.inputs.get('Value'),value);
    wire(s.inputs.get('Index'),scalar('ADD',scalar('MULTIPLY',row,n),index));
    return s.outputs.get('Value');
  };
  const frame = scalar('SUBTRACT',node('GeometryNodeInputSceneTime').outputs.get('Frame'),start);
  const lower = scalar('FLOOR',frame);
  const a = sample('FLOAT_VECTOR',lower,position);
  const b = sample('FLOAT_VECTOR',scalar('ADD',lower,1),position);
  const p = vector('ADD',a,vector('SCALE',vector('SUBTRACT',b,a),scalar('FRACT',frame)));
  const active = sample('FLOAT',scalar('ROUND',frame),flag.outputs.get('Attribute'));
  const row = node('GeometryNodeMeshLine');
  row.inputs.get('Count').default_value = n;
  const set = node('GeometryNodeSetPosition');
  wire(set.inputs.get('Geometry'),row.outputs.get('Mesh'));
  const parked = slots && scalar('SUBTRACT',1,active);
  if (slots) {
    const down = node('ShaderNodeCombineXYZ');
    wire(down.inputs[2],scalar('MULTIPLY',parked,-500));
    wire(set.inputs.get('Position'),vector('ADD',vector('SCALE',p,active),down.outputs[0]));
  } else wire(set.inputs.get('Position'),p);
  const src = node('GeometryNodeObjectInfo');
  src.transform_space = 'ORIGINAL';
  src.inputs.get('Object').default_value = prototype;
  const shade = node('GeometryNodeSetMaterial');
  shade.name = 'FuelSurface';
  wire(shade.inputs.get('Geometry'),src.outputs.get('Geometry'));
  shade.inputs.get('Material').default_value = mat;
  const instances = node('GeometryNodeInstanceOnPoints');
  wire(instances.inputs.get('Points'),set.outputs.get('Geometry'));
  wire(instances.inputs.get('Instance'),shade.outputs.get('Geometry'));
  if (slots) wire(instances.inputs.get('Scale'),scalar('ADD',scalar('MULTIPLY',active,fb.r),scalar('MULTIPLY',parked,.0001)));
  else {
    wire(instances.inputs.get('Selection'),active);
    instances.inputs.get('Scale').default_value = [fb.r,fb.r,fb.r];
  }
  wire(node('NodeGroupOutput').inputs.get('Geometry'),instances.outputs.get('Instances'));
  ob.modifiers.new('Per frame','NODES').node_group = nt;
}

// Optional people_instances. Six hundred moving pieces cost far more as animated objects than as the picture they
// make: the time goes with the number of objects, not with what they do or how finely they are drawn. Here one object
// per 60 pieces holds their places and turns at every frame, as fuelBatch does for the balls, and draws the pieces as
// instances. The seated crowd is two more such objects, with one row each. No piece then needs a hidden second user.
// Places and turns run straight between whole frames, which is where all the keys are, so nothing moves.
function pieceGroups(col, pieces) {
  const frames = JOB.blender_frames, start = frames[0]-1, end = frames[frames.length-1]+1, span = end-start+1;
  if (!frames.every((f,i) => f === i+start+1)) throw new Error('people_instances requires a continuous clip');
  const width = Math.max(1,Math.floor(990000/(3*span)));       // coordinates on Baku's bridge, as for the fuel
  let groups = 0;
  for (let at=0; at<pieces.length; at+=width) pieceGroup(col,pieces.slice(at,at+width),groups++,start,span);
  return groups;
}

function pieceGroup(col, pieces, group, start, span) {
  const n = pieces.length, size = n*span;
  if (!n) throw new Error('Empty people group');
  const place = new Float32Array(3*size), turn = new Float32Array(3*size), last = new Float32Array(size);
  const sizes = new Float32Array(size).fill(1);
  const still = span === 1;
  const store = D.collections.new(`people_store_${group}`);
  C.scene.collection.children.link(store);
  pieces.forEach(([mv,ob],i) => {
    const name = `piece_${group}_${String(i).padStart(4,'0')}`;       // the nodes take them in the order of their names
    ob.name = name;
    if (ob.name !== name) throw new Error('Name taken: ' + name);
    ob.location = [0,0,0];
    ob.rotation_euler = [0,0,0];
    ob.scale = [1,1,1];
    sizes[i] = mv.size ?? 1;
    store.objects.link(ob);
    col.objects.unlink(ob);
    let k = 0;
    for (let f=0; f<span; f++) {
      const t = start+f, j = f*n+i;
      while (k+1 < mv.frames.length && mv.frames[k+1] <= t) k++;
      const l = Math.min(k+1,mv.frames.length-1);
      const u = l === k ? 0 : Math.max(0,(t-mv.frames[k])/(mv.frames[l]-mv.frames[k]));
      for (let c=0; c<3; c++) place[3*j+c] = mv.loc[k][c]+u*(mv.loc[l][c]-mv.loc[k][c]);
      const q = c => mv.quat[k][c]+u*(mv.quat[l][c]-mv.quat[k][c]);
      last[j] = q(0);
      for (let c=0; c<3; c++) turn[3*j+c] = q(c+1);
    }
  });
  const data = D.meshes.new('people_table');
  data.vertices.add(size);
  data.vertices.foreach_set('co',place);
  data.attributes.new('turn','FLOAT_VECTOR','POINT').data.foreach_set('vector',turn);
  data.attributes.new('size','FLOAT','POINT').data.foreach_set('value',sizes);
  data.attributes.new('turn_w','FLOAT','POINT').data.foreach_set('value',last);
  data.update();
  const ob = D.objects.new('people_group_'+group,data);
  ob.color = [0,0,0,1];                    // Workbench's mask takes an instance's colour from here: nobody
  col.objects.link(ob);
  const nt = D.node_groups.new('PeoplePieces_'+group,'GeometryNodeTree');
  for (const way of ['INPUT','OUTPUT']) nt.interface.new_socket('Geometry',{in_out:way,socket_type:'NodeSocketGeometry'});
  const node = name => nt.nodes.new(name);
  const wire = (socket, value) => { if (typeof value === 'number') socket.default_value = value; else nt.links.new(value,socket); };
  const scalar = (op,a,b) => {
    const m = node('ShaderNodeMath');
    m.operation = op;
    wire(m.inputs[0],a);
    if (b !== undefined) wire(m.inputs[1],b);
    return m.outputs[0];
  };
  const table = node('NodeGroupInput').outputs.get('Geometry');
  const index = node('GeometryNodeInputIndex').outputs.get('Index');
  const named = (type,name) => {
    const a = node('GeometryNodeInputNamedAttribute');
    a.data_type = type;
    a.inputs.get('Name').default_value = name;
    return a.outputs.get('Attribute');
  };
  const frame = still ? 0 : scalar('SUBTRACT',node('GeometryNodeInputSceneTime').outputs.get('Frame'),start);
  const lower = still ? 0 : scalar('FLOOR',frame), part = still ? 0 : scalar('FRACT',frame);
  const look = (type,value,at) => {
    const s = node('GeometryNodeSampleIndex');
    s.data_type = type;
    s.domain = 'POINT';
    wire(s.inputs.get('Geometry'),table);
    wire(s.inputs.get('Value'),value);
    wire(s.inputs.get('Index'),at);
    return s.outputs.get('Value');
  };
  const between = (type,value) => {
    if (still) return look(type,value,index);
    const [a,b] = [lower,scalar('ADD',lower,1)].map(row => look(type,value,scalar('ADD',scalar('MULTIPLY',row,n),index)));
    if (type === 'FLOAT') return scalar('ADD',a,scalar('MULTIPLY',scalar('SUBTRACT',b,a),part));
    const v = (op,x,y) => {
      const m = node('ShaderNodeVectorMath');
      m.operation = op;
      wire(m.inputs[0],x);
      wire(op === 'SCALE' ? m.inputs.get('Scale') : m.inputs[1],y);
      return m.outputs[0];
    };
    return v('ADD',a,v('SCALE',v('SUBTRACT',b,a),part));
  };
  const xyz = node('ShaderNodeSeparateXYZ');
  wire(xyz.inputs[0],between('FLOAT_VECTOR',named('FLOAT_VECTOR','turn')));
  const quat = node('FunctionNodeQuaternionToRotation');
  wire(quat.inputs.get('W'),between('FLOAT',named('FLOAT','turn_w')));
  for (const [i,c] of ['X','Y','Z'].entries()) wire(quat.inputs.get(c),xyz.outputs[i]);
  const row = node('GeometryNodeMeshLine');
  row.inputs.get('Count').default_value = n;
  const set = node('GeometryNodeSetPosition');
  wire(set.inputs.get('Geometry'),row.outputs.get('Mesh'));
  wire(set.inputs.get('Position'),between('FLOAT_VECTOR',node('GeometryNodeInputPosition').outputs.get('Position')));
  const src = node('GeometryNodeCollectionInfo');
  src.transform_space = 'ORIGINAL';
  src.inputs.get('Collection').default_value = store;
  src.inputs.get('Separate Children').default_value = true;
  src.inputs.get('Reset Children').default_value = true;
  const inst = node('GeometryNodeInstanceOnPoints');
  wire(inst.inputs.get('Points'),set.outputs.get('Geometry'));
  wire(inst.inputs.get('Instance'),src.outputs.get('Instances'));
  inst.inputs.get('Pick Instance').default_value = true;
  wire(inst.inputs.get('Instance Index'),index);
  wire(inst.inputs.get('Rotation'),quat.outputs.get('Rotation'));
  wire(inst.inputs.get('Scale'),look('FLOAT',named('FLOAT','size'),index));
  wire(node('NodeGroupOutput').inputs.get('Geometry'),inst.outputs.get('Instances'));
  ob.modifiers.new('Per frame','NODES').node_group = nt;
  // The pieces themselves are only the pattern: out of the view layer, so no picture passes over them.
  const layer = Array.from(C.scene.view_layers[0].layer_collection.children).find(c => c.name === store.name);
  layer.exclude = true;
  return ob;
}

// Cache exactly the imported and joined field. Keep the event lights,
// crowd, cameras, newly drawn marker images and animation out of the
// template. Fail closed on changes affecting the CAD or its materials.
async function preparedField() {
  if (!JOB.cad || !P.cad || P.cad_probe || !P.cad_join || (P.save_field && P.field_template)) {
    throw new Error('Choose one field cache mode with a joined CAD job');
  }
  const surfaces = {};
  for (const [,name] of [...(JOB.cad.rules ?? []),...(JOB.cad.recolor ?? [])]) {
    if (name == null) continue;
    for (const alliance of ['red','blue']) {
      const key = name.replace('{al}',alliance);
      if (!JOB.materials[key]) throw new Error('Missing CAD material ' + key);
      surfaces[key] = JOB.materials[key];
    }
  }
  const stamp = JSON.stringify([1,JOB.cad,LOOK.clear_ids,LOOK.acrylic,P.cad_split,P.cad_twin,surfaces]);
  const t = now();
  if (P.field_template) {
    await ba.session.open({path:P.field_template});
    const s = C.scene;
    if (!s.keys().includes('field_stamp') || s['field_stamp'] !== stamp ||
        !D.objects.get('cad_field') || D.objects.get('cam')) throw new Error('Mismatched field template');
    const info = JSON.parse(s['field_detail']);
    if (info.triangles && D.objects.get('cad_field').data.polygons.length !== info.triangles) {
      throw new Error('Incomplete field template');
    }
    return {surfaces,info:{...info,template:P.field_template,original_s:info.total_s,total_s:(now()-t)/1000}};
  }
  const mats = {};
  for (const [n,v] of Object.entries(surfaces)) mats[n] = makeMaterial(n,v);
  const info = importCad(JOB.cad, C.scene.collection, mats);
  if (!D.objects.get('cad_field')) throw new Error('Can only save a joined field');
  C.scene['field_stamp'] = stamp;
  C.scene['field_detail'] = JSON.stringify(info);
  await ba.session.save({path:`${P.job_dir}/field.template.blend`});
  info.save_s = (now()-t)/1000-info.total_s;
  return {surfaces,info};
}

// Applied AFTER opening or writing the geometry template. The template
// retains its original materials. The resulting scene contains the new
// shaders. Never merge a clear panel back into the opaque ID collection.
function finishField(info, look) {
  if (!info?.sheets) throw new Error('Panel finish requires separate transparent field sheets');
  // Recolour only the opaque CAD surfaces that the job already
  // identified as alliance paint. The bumpers have their own material.
  for (const [name,description] of Object.entries(info.materials)) {
    // Unnamed near-black CAD paint can share one entry: {"max":.., "color":.., "rough":..}.
    const night = look.paint?.dark;
    const paint = look.paint?.[description[0]] ??
      (night && description[0] === 'paint' && Math.max(...description.slice(1,4)) <= night.max ? night : null);
    if (!paint) continue;
    const [,b] = principled(D.materials.get(name));
    b.inputs.get('Base Color').default_value = [...paint.color,1];
    b.inputs.get('Roughness').default_value = paint.rough;
  }
  for (const name of Object.keys(info.sheets.slots)) {
    const m = D.materials.get(name);
    if (!m) throw new Error('Missing field sheet ' + name);
    const [nt,b] = principled(m);
    const glass = look.panels[name] ?? look.panels.other;
    if (!glass) continue;
    // Preserve straight sight lines. Use the true reflected rays at
    // grazing angles. Alpha is per face (two interfaces in each sheet).
    // A straight transparent bounce on the front never entered the
    // dielectric. A Fresnel node at the back would send it into
    // total internal reflection. Use the symmetric Schlick falloff.
    const facing = nt.nodes.new('ShaderNodeLayerWeight');
    facing.inputs.get('Blend').default_value = 0.5;
    const f = nt.nodes.new('ShaderNodeMath');
    f.operation = 'POWER';
    f.inputs[1].default_value = 5;
    nt.links.new(facing.outputs.get('Facing'),f.inputs[0]);
    const coverage = nt.nodes.new('ShaderNodeMath');
    coverage.operation = 'MULTIPLY_ADD';
    coverage.inputs[1].default_value = glass.gain;
    coverage.inputs[2].default_value = glass.base;
    coverage.use_clamp = true;
    nt.links.new(f.outputs[0],coverage.inputs[0]);
    nt.links.new(coverage.outputs[0],b.inputs.get('Alpha'));
    b.inputs.get('Base Color').default_value = [...glass.tint,1];
    b.inputs.get('Metallic').default_value = glass.metal;
    b.inputs.get('Roughness').default_value = glass.rough;
  }
}

function build(field = null) {
  const scene = C.scene, col = scene.collection;
  const MATS = {};
  for (const [n, s] of Object.entries(JOB.materials)) {
    MATS[n] = (field?.surfaces[n] && D.materials.get(n)) || makeMaterial(n, s);
  }
  for (const [n, c] of Object.entries(JOB.id_colors)) flatMaterial('id_' + n, c);
  flatMaterial('id_none', [0, 0, 0]);

  const cubeVerts = [];
  for (const x of [-.5, .5]) for (const y of [-.5, .5]) for (const z of [-.5, .5]) cubeVerts.push([x, y, z]);
  const cube = meshFrom('unit_cube', cubeVerts, [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]]);
  const sphere = sphereMesh(...(JOB.ball_mesh ?? []));
  let count = 0;

  // The role, id key and real material ride on the object as custom properties, so a reopened .blend can still
  // switch between the beauty and id passes.
  function register(ob, role, idkey, mat) {
    const slot = ob.material_slots[0];
    slot.link = 'OBJECT';
    slot.material = mat;
    ob['role'] = role;
    ob['idkey'] = idkey || 'none';
    ob['mat'] = mat.name;
    if (LOOK.clear_ids && (role === 'field' || role === 'robot') &&
        (JOB.materials[mat.name]?.alpha ?? 1) < .999) ob['through'] = 1;
    count++;
  }
  function place(ob, loc, yaw, scale, parent) {
    col.objects.link(ob);
    if (parent) ob.parent = parent;
    ob.location = loc;
    ob.rotation_euler = [0, 0, yaw];
    ob.scale = scale;
  }
  function addBox(name, loc, size, yaw, mat, role, idkey, parent) {
    const ob = D.objects.new(name, cube);
    place(ob, loc, yaw, size, parent);
    register(ob, role, idkey, MATS[mat]);
    return ob;
  }
  function addBall(name, loc, r, mat, role, idkey, parent) {
    const ob = D.objects.new(name, sphere);
    place(ob, loc, 0, [r, r, r], parent);
    register(ob, role, idkey ?? 'ball', MATS[mat]);
    return ob;
  }
  function addQuad(name, corners, mat, role, idkey, opts = {}) {
    const m = meshFrom(name, corners, [[3, 2, 1, 0]]);        // bl, br, tr, tl: counter-clockwise from the front
    const uv = m.uv_layers.new({name: 'uv'});
    const uvs = [[0, 0], [1, 0], [1, 1], [0, 1]];
    for (let i = 0; i < 4; i++) uv.data[i].uv = uvs[i];
    const ob = D.objects.new(name, m);
    col.objects.link(ob);
    register(ob, role, idkey ?? null, mat);
    if (opts.views_only) ob['views_only'] = 1;
    if (opts.camera_only) for (const k of ['visible_diffuse', 'visible_glossy', 'visible_transmission', 'visible_volume_scatter', 'visible_shadow']) attempt('camera_only ' + k, () => { ob[k] = false; });
    return ob;
  }
  // any solid given as corner points and faces. opts.smooth: rounded shading (people); opts.instance: a second user
  // far below the floor, so Cycles gives the mesh a search structure of its own, built once (as cad_twin does)
  function addMesh(name, verts, faces, mat, role, idkey, parent, opts = {}) {
    const m = meshFrom(name, verts, faces);
    if (opts.smooth) m.shade_smooth();
    const ob = D.objects.new(name, m);
    col.objects.link(ob);
    if (parent) ob.parent = parent;
    if (opts.mats) {
      if (opts.fmat.length !== faces.length) throw new Error('Mismatched mesh surfaces: ' + name);
      for (let i = 1; i < opts.mats.length; ++i) m.materials.append(null);
      m.polygons.foreach_set('material_index',opts.fmat);
      opts.mats.forEach((n,i) => {
        const slot = ob.material_slots[i];
        slot.link = 'OBJECT';
        slot.material = MATS[n];
      });
      ob['role'] = role;
      ob['idkey'] = idkey ?? 'none';
      ob['mats'] = JSON.stringify(opts.mats);
      count++;
    } else register(ob, role, idkey, MATS[mat]);
    // opts.camera_only: seen by cameras but by no other ray, so it neither lights nor shades the rest (the hall
    // around the field, which only the bottom views look at)
    if (opts.views_only) ob['views_only'] = 1;     // drawn only in the job's other views (hidden while the field view renders)
    if (opts.through) ob['through'] = 1;
    if (opts.camera_only) for (const k of ['visible_diffuse', 'visible_glossy', 'visible_transmission', 'visible_volume_scatter', 'visible_shadow']) attempt('camera_only ' + k, () => { ob[k] = false; });
    if (opts.instance && !P.people_instances) {      // the second user is one more object to pass over in every picture
      const twin = D.objects.new(name + '_twin', m);
      col.objects.link(twin);
      twin.location = [0, 0, -500];
      twin.scale = [0.0001, 0.0001, 0.0001];
      register(twin, role, idkey, MATS[mat]);
    }
    return ob;
  }
  // bold: metres added round every stroke (bumper numbers are heavier than the built-in font)
  function addText(name, body, height, matrix, mat, role, idkey, parent, bold) {
    const cu = D.curves.new(name, 'FONT');
    cu.body = body;
    if (bold) cu.offset = bold;
    TEXT[name] = cu;
    cu.align_x = 'CENTER';
    cu.align_y = 'CENTER';
    cu.size = height / 0.7;                 // capital height of the built-in font is about 0.7 of its size
    cu.materials.append(null);
    const ob = D.objects.new(name, cu);
    col.objects.link(ob);
    if (parent) ob.parent = parent;
    ob.matrix_local = Matrix(matrix);
    register(ob, role, idkey, MATS[mat]);
    return ob;
  }

  const fb = JOB.floor_balls;
  let packedFuel = null;
  if (P.fuel_instances) {
    const source = addBall('fuel_source', [0,0,-500], 1, fb.mat, 'ball');
    packedFuel = fuelInstances(col,source,register,MATS[fb.mat]);
    scene['fuel_instances'] = 1;
    if (P.sample_floor_curves) scene['sample_floor_curves'] = 1;
  }
  const cadInfo = field ? field.info : (JOB.cad && P.cad ? importCad(JOB.cad, col, MATS) : null);
  if (LOOK.detail?.field) finishField(cadInfo, LOOK.detail.field);
  for (const s of JOB.static) {
    if (s.kind === 'box') addBox(s.name, s.loc, s.size, s.yaw ?? 0.0, s.mat, s.role);
    else if (s.kind === 'quad') addQuad(s.name, s.corners, s.image ? imageMaterial(s.name, `${P.job_dir}/tags/${s.image}`, s.light) : MATS[s.mat], s.role, s.idkey, s);
    else if (s.kind === 'mesh') addMesh(s.name, s.verts, s.faces, s.mat, s.role, null, null, s);
    else if (s.kind === 'ball') addBall(s.name, s.loc, s.r, s.mat, s.role, 'none');
    else if (s.kind === 'text') addText(s.name, s.body, s.height, s.matrix, s.mat, s.role, null, null);
  }
  if (!packedFuel) fb.points.forEach((p, i) => addBall(`fuel_${i}`, p, fb.r, fb.mat, 'ball'));
  const DYN = {};
  for (const r of JOB.robots) {
    const root = D.objects.new(r.name, null);
    col.objects.link(root);
    DYN[r.name] = root;
    const joints = {};
    for (const j of r.joints ?? []) {
      const name = r.name + '_' + j.name;
      const ob = D.objects.new(name, null);
      place(ob, j.loc, 0, [1,1,1], root);
      DYN[name] = joints[j.name] = ob;
    }
    r.parts.forEach((p, i) => {
      const nm = `${r.name}_${i}`;
      const parent = p.joint ? joints[p.joint] : root;
      if (!parent) throw new Error('Missing joint on ' + nm);
      if (p.kind === 'box') addBox(nm, p.loc, p.size, 0.0, p.mat, 'robot', r.name, parent);
      else if (p.kind === 'ball') addBall(nm, p.loc, p.r, p.mat, 'robot', r.name, parent);
      else if (p.kind === 'text') addText(nm, p.body, p.height, p.matrix, p.mat, 'robot', r.name, parent, p.bold);
      else if (p.kind === 'mesh') addMesh(nm, p.verts, p.faces, p.mat, 'robot', r.name, parent, p);
    });
  }
  if (!packedFuel) for (const b of JOB.flight_balls) DYN[b.name] = addBall(b.name, [0, 0, -5], b.r, b.mat, 'ball');
  // Still people at the back of the hall share one mesh per body and pose. Their clothes sit on the object.
  const shapes = new Map(), seated = {};
  for (const s of JOB.static) {
    if (s.kind !== 'person') continue;
    if (!shapes.has(s.mesh)) {
      const body = JOB.people_bodies[s.mesh.split('~')[0]];
      const m = meshFrom(s.mesh, JOB.people_meshes[s.mesh], body.faces);
      for (let i = 1; i < s.mats.length; i++) m.materials.append(null);
      m.polygons.foreach_set('material_index', body.fmat);
      sheetOf(m, body.uv);
      m.shade_smooth();
      shapes.set(s.mesh, m);
    }
    for (const twin of shapes.get(s.mesh).users === 0 && !P.people_instances ? [false, true] : [false]) {
      const ob = D.objects.new(s.name + (twin ? '_twin' : ''), shapes.get(s.mesh));
      col.objects.link(ob);
      const names = s.mats.map((n, i) => { const sl = ob.material_slots[i]; sl.link = 'OBJECT'; sl.material = MATS[n]; return MATS[n].name; });
      ob['role'] = s.role;
      ob['idkey'] = 'none';
      ob['mats'] = JSON.stringify(names);
      ob.location = twin ? [0, 0, -500] : s.loc;
      ob.rotation_euler = [0, 0, s.yaw];
      ob.scale = twin ? [0.0001, 0.0001, 0.0001] : [s.scale, s.scale, s.scale];
      if (s.views_only) ob['views_only'] = 1;
      if (s.camera_only) for (const k of ['visible_diffuse', 'visible_glossy', 'visible_transmission', 'visible_volume_scatter', 'visible_shadow']) attempt('camera_only ' + k, () => { ob[k] = false; });
      count++;
      if (P.people_instances) {
        const kind = s.views_only ? 'hall' : 'arena';
        (seated[kind] ??= []).push([{frames: [0], loc: [s.loc], quat: [[Math.cos(s.yaw/2), 0, 0, Math.sin(s.yaw/2)]], size: s.scale}, ob]);
      }
    }
  }
  // people's moving pieces (job.movers): a mesh with several surfaces and its own place and turn at chosen frames,
  // straight lines between them. Each has a second user far below the floor, as addMesh's instance does, so Cycles
  // keeps one search structure per piece and only moves it. In the mask pass they are black, like the still venue.
  let moverKeys = 0, moverDev = null;
  const grouped = [];
  for (const mv of JOB.movers ?? []) {
    const m = meshFrom(mv.name, mv.verts, mv.faces);             // comes with one surface slot
    for (let i = 1; i < mv.mats.length; i++) m.materials.append(null);
    m.polygons.foreach_set('material_index', mv.fmat);
    if (mv.uv) sheetOf(m, mv.uv);
    m.shade_smooth();
    for (const i of mv.flat) m.polygons[i].use_smooth = false;
    const mk = (name) => {
      const ob = D.objects.new(name, m);
      col.objects.link(ob);
      const names = mv.mats.map((n, i) => { const sl = ob.material_slots[i]; sl.link = 'OBJECT'; sl.material = MATS[n]; return MATS[n].name; });
      ob['role'] = mv.role;
      ob['idkey'] = 'none';
      ob['mats'] = JSON.stringify(names);
      count++;
      return ob;
    };
    // people_instances: this piece itself waits far below the floor and a group object draws it where it belongs
    const inGroup = P.people_instances && !(mv.kids ?? []).length;
    const ob = mk(mv.name);
    if (inGroup) {
      (mv.frames.length > 1 ? grouped : seated.arena ??= []).push([mv, ob]);
      moverKeys += mv.frames.length;
      continue;
    }
    if (!P.single_movers && !P.people_instances) {
      const twin = mk(mv.name + '_twin');
      twin.location = [0, 0, -500];
      twin.scale = [0.0001, 0.0001, 0.0001];
    }
    ob.rotation_mode = 'QUATERNION';
    ob.location = mv.loc[0];
    ob.rotation_quaternion = mv.quat[0];
    const n = mv.frames.length;
    if (n > 1) {
      ob.animation_data_create();
      const act = D.actions.new(mv.name + '_a');
      ob.animation_data.action = act;
      const lin = new Int32Array(n).fill(1);                     // 1: straight line to the next key
      const put = (path, axes, rows) => {
        for (let ax = 0; ax < axes; ax++) {
          const fc = act.fcurve_ensure_for_datablock(ob, path, {index: ax});
          const co = new Float32Array(n * 2);
          for (let k = 0; k < n; k++) { co[2 * k] = mv.frames[k]; co[2 * k + 1] = rows[k][ax]; }
          fc.keyframe_points.add(n);
          fc.keyframe_points.foreach_set('co', co);
          try { fc.keyframe_points.foreach_set('interpolation', lin); }
          catch (e) { for (const kp of Array.from(fc.keyframe_points)) kp.interpolation = 'LINEAR'; }
          fc.update();
          if (moverDev === null && n > 2 && path === 'location' && Math.abs(rows[1][ax] - rows[0][ax]) > 0.01) {
            const f = (mv.frames[0] + mv.frames[1]) / 2;         // one check that a curve runs straight between its keys
            moverDev = Math.abs(fc.evaluate(f) - (rows[0][ax] + rows[1][ax]) / 2);
          }
        }
      };
      put('location', 3, mv.loc);
      put('rotation_quaternion', 4, mv.quat);
      moverKeys += n;
    }
    for (const kd of mv.kids ?? []) addText(kd.name, kd.body, kd.height, kd.matrix, kd.mat, mv.role, null, ob, kd.bold);
  }
  if (P.people_instances) {
    const groups = pieceGroups(col, grouped);
    for (const [kind, list] of Object.entries(seated)) {
      const ob = pieceGroup(col, list, kind, 0, 1);
      if (kind === 'hall') {
        ob['views_only'] = 1;
        for (const k of ['visible_diffuse', 'visible_glossy', 'visible_transmission', 'visible_volume_scatter', 'visible_shadow']) ob[k] = false;
      }
    }
    notes.push(`people_instances: ${grouped.length} moving pieces in ${groups} groups, still ones: ${Object.entries(seated).map(([k, l]) => l.length + ' ' + k)}`);
  }
  if (moverDev !== null && moverDev > 0.002) notes.push(`people's keys do not run straight between frames: ${moverDev.toFixed(4)} m off at a midpoint`);
  // floor fuel that moves: keys [frame, x, y] written in bulk (a key on every frame of motion, so curve shape is moot);
  // jobs built with the fuel on the bumps (job.fuel_floor "bumps") key the height too: [frame, x, y, z]
  let movers = 0;
  for (const [i, ks] of Object.entries(packedFuel ? {} : (fb.tracks ?? {}))) {
    floorAction(D.objects.get(`fuel_${i}`),i,ks);
    movers++;
  }

  JOB.lights.forEach((l, i) => {
    const ld = D.lights.new(`light_${i}`, 'AREA');
    ld.size = l.size;
    if (l.size_y) { ld.shape = 'RECTANGLE'; ld.size_y = l.size_y; }
    if (l.spread) ld.spread = l.spread;
    ld.energy = l.power;
    ld.color = l.color;
    const lo = D.objects.new(`light_${i}`, ld);
    lo.location = l.loc;
    if (l.angles) lo.rotation_euler = l.angles;
    col.objects.link(lo);
  });
  const world = D.worlds.new('world');
  const wt = nodesOf(world);
  let bg = wt.nodes.get('Background');
  if (!bg) {
    bg = wt.nodes.new('ShaderNodeBackground');
    const wo = wt.nodes.get('World Output') || wt.nodes.new('ShaderNodeOutputWorld');
    wt.links.new(bg.outputs.get('Background'), wo.inputs.get('Surface'));
  }
  bg.inputs.get('Color').default_value = [...JOB.world.color, 1.0];
  bg.inputs.get('Strength').default_value = JOB.world.strength;
  scene.world = world;

  // animation: location and rotation keys, straight lines between them
  let nkeys = 0;
  const tKeys = now();
  // bulk_keys (false): write each object's keys in bulk (all frames of a curve at once, straight lines between them)
  // instead of one keyframe_insert per key and then one interpolation write per key point: the same curves, but the
  // per-key calls were most of a whole match's build (about 1.1 million keys)
  for (const [name, ks] of (P.bulk_keys ? Object.entries(JOB.keys) : [])) {
    if (packedFuel && name.startsWith('flight_')) continue;
    const ob = DYN[name];
    ob.rotation_mode = 'XYZ';
    const byFrame = new Map();                 // keyframe_insert keeps one key a frame, the last written
    for (const k of ks) byFrame.set(k[0], k);
    const rows = [...byFrame.values()].sort((a, b) => a[0] - b[0]);
    const n = rows.length;
    if (!n) continue;
    const lastRow = rows[n - 1];
    ob.location = [lastRow[1], lastRow[2], lastRow[3]];
    ob.rotation_euler = [lastRow[6] ?? 0.0, lastRow[5] ?? 0.0, lastRow[4]];
    ob.animation_data_create();
    const act = D.actions.new(`${name}_keys`);
    ob.animation_data.action = act;
    const lin = new Int32Array(n).fill(1);     // 1: LINEAR
    const curve = (path, ax, val) => {
      const fc = act.fcurve_ensure_for_datablock(ob, path, {index: ax});
      const co = new Float32Array(n * 2);
      for (let j = 0; j < n; j++) { co[2 * j] = rows[j][0]; co[2 * j + 1] = val(rows[j]); }
      fc.keyframe_points.add(n);
      fc.keyframe_points.foreach_set('co', co);
      try { fc.keyframe_points.foreach_set('interpolation', lin); }
      catch (e) { for (const kp of Array.from(fc.keyframe_points)) kp.interpolation = 'LINEAR'; }
      fc.update();
    };
    for (let ax = 0; ax < 3; ax++) curve('location', ax, r => r[1 + ax]);
    if (!JOB.compact_flight || !name.startsWith('flight_') ||
        rows.some(r => r[4] || r[5] || r[6])) {
      curve('rotation_euler', 0, r => r[6] ?? 0.0);
      curve('rotation_euler', 1, r => r[5] ?? 0.0);
      curve('rotation_euler', 2, r => r[4]);
    }
    nkeys += n;
  }
  for (const [name, ks] of (P.bulk_keys ? [] : Object.entries(JOB.keys))) {
    if (packedFuel && name.startsWith('flight_')) continue;
    const ob = DYN[name];
    ob.rotation_mode = 'XYZ';
    for (const [bf, x, y, z, yaw, ry, rx] of ks) {      // robots also carry tilt: about y, then about x
      ob.location = [x, y, z];
      ob.rotation_euler = [rx ?? 0.0, ry ?? 0.0, yaw];
      ob.keyframe_insert('location', {frame: bf});
      ob.keyframe_insert('rotation_euler', {frame: bf});
      nkeys++;
    }
    const ad = ob.animation_data;
    const fcs = ad.action.layers.get(0).strips.get(0).channelbag(ad.action_slot).fcurves;
    for (const fc of Array.from(fcs)) {
      for (const kp of Array.from(fc.keyframe_points)) kp.interpolation = 'LINEAR';
      fc.update();
    }
  }
  const keysS = (now() - tKeys) / 1000;

  const cd = D.cameras.new('cam');
  const cam = D.objects.new('cam', cd);
  col.objects.link(cam);
  cam.matrix_world = Matrix(JOB.camera.matrix_world);
  scene.camera = cam;
  cd.clip_start = 0.5;
  cd.clip_end = 300.0;
  cd.sensor_fit = 'HORIZONTAL';
  cd.sensor_width = lensPlan.sensor_width_mm;
  if (P.lens === 'pinhole') {
    cd.type = 'PERSP';
    cd.lens = lensPlan.lens_mm;
  } else {
    cd.type = 'PANO';
    cd.panorama_type = 'FISHEYE_LENS_POLYNOMIAL';
    cd.fisheye_fov = lensPlan.fisheye_fov_rad;
    lensPlan.fisheye_polynomial.forEach((k, i) => { cd[`fisheye_polynomial_k${i}`] = k; });
    scene.render.pixel_aspect_x = lensPlan.pixel_aspect[0];
    scene.render.pixel_aspect_y = lensPlan.pixel_aspect[1];
  }
  // the job's other cameras: Cycles' polynomial fisheye, drawn at their final size
  for (const v of JOB.views ?? []) {
    const vd = D.cameras.new('cam_' + v.name);
    const vo = D.objects.new('cam_' + v.name, vd);
    col.objects.link(vo);
    vo.matrix_world = Matrix(v.matrix_world);
    vd.clip_start = v.clip_start ?? 0.05;
    vd.clip_end = 300.0;
    vd.sensor_fit = 'HORIZONTAL';
    vd.sensor_width = v.lens.sensor_width_mm;
    vd.type = 'PANO';
    vd.panorama_type = 'FISHEYE_LENS_POLYNOMIAL';
    vd.fisheye_fov = v.lens.fisheye_fov_rad;
    v.lens.fisheye_polynomial.forEach((k, i) => { vd[`fisheye_polynomial_k${i}`] = k; });
  }
  const r = scene.render;
  r.resolution_x = RES[0];
  r.resolution_y = RES[1];
  r.resolution_percentage = 100;
  r.image_settings.file_format = 'PNG';
  r.image_settings.compression = 15;
  r.motion_blur_shutter = 0.5;
  r.fps = Math.round(JOB.fps);
  r.dither_intensity = 0.0;
  scene.view_settings.view_transform = 'Standard';
  scene.view_settings.look = 'None';
  scene.frame_start = 1;
  scene.frame_end = Math.max(...JOB.blender_frames) + 1;
  const out = {objects: count, keys: nkeys, moving_fuel: movers, people: {pieces: (JOB.movers ?? []).length, keys: moverKeys}, cad: cadInfo};
  if (P.build_times) out.keys_s = keysS;     // build_times (false): also record how long the keys took
  if (packedFuel) out.fuel_instances = packedFuel;
  return out;
}

let built = null;
if (P.open) {
  await ba.session.open({path: P.open});
  // the timer's text objects are found by name again, so a reopened scene's digits still change (build() fills TEXT)
  for (const name of Object.keys(JOB.dynamic_text ?? {})) {
    const cu = D.curves.get(name);
    if (cu) TEXT[name] = cu; else notes.push(`open: no text curve ${name}; its digits will not change`);
  }
} else {
  if (!P.field_template) await ba.session.reset({width: RES[0], height: RES[1], fps: Math.round(JOB.fps)});
  const field = (P.save_field || P.field_template) ? await preparedField() : null;
  built = build(field);
  if (P.save && !P.cache_visibility) await ba.session.save({path: `${P.job_dir}/scene.blend`});
}
let build_s = (now() - T0) / 1000;

// drop: leave out objects whose name matches, to see what they cost. For timing only: the pictures are then wrong.
if (P.drop) {
  const gone = Array.from(D.objects).filter(o => new RegExp(P.drop).test(o.name));
  for (const o of gone) D.objects.remove(o);
  notes.push(`drop: ${gone.length} objects left out`);
}
// freeze: the same objects drawn but standing still
if (P.freeze) {
  let n = 0;
  for (const o of Array.from(D.objects)) if (new RegExp(P.freeze).test(o.name) && o.animation_data) { o.animation_data_clear(); n++; }
  notes.push(`freeze: ${n} objects stand still`);
}
// thin: [pattern, share]: fewer faces on matching meshes. plain: one grey surface on everything
if (P.thin) {
  let n = 0;
  for (const o of Array.from(D.objects)) if (o.type === 'MESH' && new RegExp(P.thin[0]).test(o.name)) { o.modifiers.new('thin','DECIMATE').ratio = P.thin[1]; n++; }
  notes.push(`thin: ${n} meshes`);
}
if (P.plain) {
  const m = D.materials.new('plain_grey');
  C.scene.view_layers[0].material_override = m;
}
// ------------------------------------------------------------------------------------------------ render
const scene = C.scene, r = scene.render;
if (P.png_compression != null) {
  if (!Number.isInteger(P.png_compression) || P.png_compression < 0 || P.png_compression > 100)
    throw new Error('png_compression must be an integer in [0,100]');
  r.image_settings.compression = P.png_compression;
}
const rasterPx = RES.map(v => Math.floor(v*P.percentage/100));
const borderPx = P.border_px ?? (JOB.border_plan?.percentage === P.percentage ? JOB.border_plan.border_px : null);
function setBorder(borderPx, rasterPx) {
  if (!borderPx) { r.use_border = false; return; }
  const [x,y,u,v] = borderPx, [w,h] = rasterPx;
  if (P.lens !== 'pinhole' || !borderPx.every(Number.isInteger) ||
      !(0 <= x && x < u && u <= w && 0 <= y && y < v && v <= h)) throw new Error('Invalid pinhole border');
  // Blender works up from the bottom and floors the window units.
  // A fractional guard keeps exact integer edges clear of roundoff.
  const edge = (i,n) => i === 0 ? 0.0 : Math.min(1,(i+.125)/n);
  r.use_crop_to_border = true;
  r.border_min_x = edge(x,w);
  r.border_max_x = edge(u,w);
  r.border_min_y = edge(h-v,h);
  r.border_max_y = edge(h-y,h);
  r.use_border = true;
}
if (borderPx) setBorder(borderPx,rasterPx);
// A separate camera leaves the saved pinhole untouched for Workbench.
// Apply after setPass/setView, which otherwise set the percentage again.
const rayPlan = P.ray_plan ?? (P.order === 'sequence' && JOB.ray_plan);
if (rayPlan && (P.order !== 'sequence' || P.lens !== 'pinhole' ||
                Object.keys(rayPlan).join() !== 'beauty' || rayPlan.beauty.type !== 'PANO'))
  throw new Error('ray_plan is for a separate fisheye field picture in a pinhole sequence');
function setFieldLens(plan) {
  const base = scene.camera;
  const pose = JOB.camera.matrix_world.map(([x,y,z,t]) => [y,-x,z,t]);
  if (JSON.stringify(pose) !== JSON.stringify(plan.matrix)) throw new Error('Wrong field pose in ray_plan');
  const keep = [base, r.resolution_x, r.resolution_y, r.resolution_percentage, r.pixel_aspect_x, r.pixel_aspect_y];
  const lens = D.cameras.new('field_fisheye');
  const camera = D.objects.new('field_fisheye',lens);
  scene.collection.objects.link(camera);
  camera.matrix_world = Matrix(plan.matrix);
  lens.clip_start = base.data.clip_start;
  lens.clip_end = base.data.clip_end;
  lens.sensor_fit = 'HORIZONTAL';
  lens.sensor_width = 36;
  lens.type = 'PANO';
  lens.panorama_type = 'FISHEYE_LENS_POLYNOMIAL';
  lens.fisheye_fov = plan.fov;
  plan.polynomial.forEach((v,i) => {
    const key = 'fisheye_polynomial_k' + i;
    lens[key] = v;
    if (lens[key] !== v) throw new Error('Unexpected render coefficient ' + key);
  });
  scene.camera = camera;
  r.pixel_aspect_x = r.pixel_aspect_y = 1;
  [r.resolution_x,r.resolution_y] = plan.size;
  r.resolution_percentage = 100;
  setBorder(plan.border,plan.size);
  return () => {
    [scene.camera,r.resolution_x,r.resolution_y,r.resolution_percentage,r.pixel_aspect_x,r.pixel_aspect_y] = keep;
    setBorder(borderPx,rasterPx);
  };
}
let checkedDevice = null;
if (P.require_optix) {
  const pref = C.preferences.addons.get('cycles').preferences;
  checkedDevice = {backend: pref.compute_device_type, devices: Array.from(pref.devices).map(d => [d.name, d.type, d.use])};
  const selected = checkedDevice.devices.filter(d => d[2]);
  if (P.engine !== 'CYCLES' || P.device !== 'GPU' || checkedDevice.backend !== 'OPTIX' ||
      !selected.some(d => d[1] === 'OPTIX') || selected.some(d => d[1] === 'CPU')) {
    throw new Error('OptiX required: ' + JSON.stringify(checkedDevice));
  }
}
const OBJS = Array.from(D.objects).filter(o => o.keys().includes('role'));
const CADOBJS = OBJS.filter(o => o.keys().includes('mats')).map(o => [o, JSON.parse(o['mats'])]);   // several slots each
const SINGLE = OBJS.filter(o => !o.keys().includes('mats'));
const LIGHTS = Array.from(D.objects).filter(o => o.type === 'LIGHT');
const bgNode = scene.world.node_tree.nodes.get('Background');
const composite = P.mode === 'composite';
const visSaved = P.open && scene.keys().includes('visibility_count');
if (visSaved && (scene['visibility_length'] !== JOB.blender_frames.length ||
    !!scene['visibility_tick'] !== !!P.vis_tick)) throw new Error('Incompatible saved visibility');
const VISIBLE = {};
if (!visSaved) for (const [n, v] of Object.entries(JOB.visible)) VISIBLE[n] = new Set(v);
const hasFuelInstances = scene.keys().includes('fuel_instances');
const FLIGHT = visSaved || hasFuelInstances ? [] : JOB.flight_balls.map(b => D.objects.get(b.name));
// Onboard balls and elastic covers belong to the robot in the ID pass.
// Use the same visibility changes for single frames and for keyed runs.
for (const r of JOB.robots) if (r.load && !visSaved) {
  const tray = r.tray_load ?? r.load;
  if (r.load.length !== JOB.blender_frames.length || tray.length !== r.load.length) throw new Error('Incomplete load history: ' + r.name);
  r.parts.forEach((p, j) => {
    if (p.load_from === undefined && !p.feed_at) return;
    const nm = r.name + '_' + j;
    const ob = D.objects.get(nm);
    if (!ob) throw new Error('Missing part ' + nm);
    FLIGHT.push(ob);
    VISIBLE[nm] = new Set(p.feed_at ? p.feed_at.map(i => JOB.blender_frames[i]) :
      JOB.blender_frames.filter((bf, i) =>
        tray[i] >= p.load_from && (p.load_until === undefined || tray[i] < p.load_until)));
  });
}
const THROUGH = OBJS.filter(o => o.keys().includes('through') && o['through']);
// floor fuel a robot drove over is gone from that frame on: floor_balls.gone_at[i] is a blender frame or null
const GONE = hasFuelInstances || visSaved ? [] : (JOB.floor_balls.gone_at ?? []).map((g, i) => [g, D.objects.get(`fuel_${i}`)]).filter(e => e[0] !== null);
// Glowing ink, robot lamps, phones and spectator props need to show
// to the camera. Test omitting them from direct light sampling. Keep
// the field lamps, active hub shaders and all physical lights.
const unsampled = [];
if (P.decorative_only) {
  for (const [name, spec] of Object.entries(JOB.materials)) {
    if (!spec.emission || !/^(hall_|far_|lamp_|led_|sleeve_|vinyl$|newsprint$|powder$|perforated$|laser$|rsl$|handheld_|screen|timer_led|bumper_number|red_led|blue_led|red_stack|blue_stack)/.test(name)) continue;
    const mat = D.materials.get(name);
    if (!mat) continue;
    mat.cycles.emission_sampling = 'NONE';
    if (mat.cycles.emission_sampling !== 'NONE') throw new Error('Emission setting failed on ' + name);
    unsampled.push(name);
  }
  if (!unsampled.length) throw new Error('No decorative emitters found');
}

function setPass(idPass, fisheyeId = false) {
  if (hasFuelInstances) {
    for (const nt of Array.from(D.node_groups).filter(g => g.name.startsWith('FuelSamples_'))) {
      const shade = nt.nodes.get('FuelSurface');
      shade.inputs.get('Material').default_value = D.materials.get(idPass ? 'id_ball' : JOB.floor_balls.mat);
    }
  }
  // a robot's elastic covers (held_load) stay in the mask, as the robot's own
  for (const ob of THROUGH) if (!ob.keys().includes('held_load')) ob.hide_render = idPass && !(P.solid_glass && ob['role'] === 'field');
  r.film_transparent = composite && !idPass;
  r.image_settings.color_mode = r.film_transparent ? 'RGBA' : 'RGB';
  r.use_motion_blur = P.blur && !idPass;
  scene.view_settings.view_transform = idPass ? 'Raw' : 'Standard';   // id colours must come out as written
  scene.view_settings.exposure = idPass ? 0 : FIELD_EV;
  for (const ob of SINGLE) {
    ob.material_slots[0].material = D.materials.get(idPass ? 'id_' + ob['idkey'] : ob['mat']);
    ob.is_holdout = composite && !idPass && (ob['role'] === 'field' || ob['role'] === 'venue');
  }
  for (const [ob, mats] of CADOBJS) {
    const id = D.materials.get('id_' + ob['idkey']);
    mats.forEach((n, i) => { ob.material_slots[i].material = idPass ? id : (n ? D.materials.get(n) : null); });
    ob.is_holdout = composite && !idPass && ob['role'] !== 'robot';
  }
  bgNode.inputs.get('Strength').default_value = idPass ? 0.0 : JOB.world.strength;
  for (const o of LIGHTS) o.hide_render = idPass;
  const want = idPass && !fisheyeId ? (P.id_engine ?? P.engine) : P.engine;
  if (r.engine !== want) r.engine = want;                          // writing it, even unchanged, makes Blender drop its loaded render data
  if (idPass && want === 'BLENDER_WORKBENCH') {
    // Flat object colours, no anti-aliasing: the same mask as the Cycles one to within a pixel or so a robot
    // (measured 14 Dec 2026: 0.0002% of pixels differ over 60 frames) at about a seventh of the time.
    const sh = scene.display.shading;
    for (const [k, v] of Object.entries({light: 'FLAT', color_type: 'OBJECT', show_cavity: false, show_shadows: false,
                                         show_specular_highlight: false, show_object_outline: false, show_xray: false,
                                         background_type: 'WORLD', use_dof: false})) attempt(`workbench ${k}`, () => { sh[k] = v; });
    attempt('workbench render_aa', () => { scene.display.render_aa = 'OFF'; });
    attempt('workbench world colour', () => { scene.world.color = [0, 0, 0]; });
    if (!setPass.coloured) {
      for (const ob of OBJS) attempt('id colour', () => { ob.color = [...(JOB.id_colors[ob['idkey']] ?? [0, 0, 0]), 1]; });
      setPass.coloured = true;
    }
  }
  if (r.use_persistent_data !== !!P.persistent) r.use_persistent_data = !!P.persistent;   // keep the scene on the card between frames
  if (P.direct) {
    if (r.resolution_percentage !== P.percentage) r.resolution_percentage = P.percentage;
    if (P.engine === 'CYCLES') {
      const dev = P.device === 'GPU' ? 'GPU' : 'CPU';
      if (scene.cycles.device !== dev) scene.cycles.device = dev;
      scene.cycles.samples = idPass ? 1 : P.samples;
    }
  }
  if (want === 'CYCLES') {
    const cy = scene.cycles;
    cy.use_adaptive_sampling = false;
    cy.use_denoising = !idPass && P.denoise;
    cy.max_bounces = idPass ? 0 : 4;
    cy.pixel_filter_type = fisheyeId && suffixIds ? 'GAUSSIAN' : idPass ? 'BOX' : 'BLACKMAN_HARRIS';
    cy.filter_width = idPass ? 0.01 : 1.5;
    if (!idPass) for (const [k, v] of Object.entries(P.cycles)) cy[k] = v;
  } else if (want === 'BLENDER_WORKBENCH') {
    r.filter_size = 0.01;
  } else {
    scene.eevee.taa_render_samples = idPass ? 1 : P.samples;
    scene.eevee.shadow_pool_size = '1024';      // the default 512 overflows with nine lights and 700 objects
    r.filter_size = idPass ? 0.01 : 1.5;
  }
}

if (P.cad_probe) {
  // The scene's own opaque still parts stay as black occluders; robots, balls and anything clear or netted step aside.
  setPass(true);
  for (const ob of OBJS) {
    const spec = JOB.materials[ob['mat']] ?? {};
    ob.hide_render = !(ob['role'] === 'field' || ob['role'] === 'venue') || (spec.alpha ?? 1.0) < 1.0 || !!spec.net;
  }
  for (const ob of SINGLE) ob.material_slots[0].material = D.materials.get('id_none');     // black: in the way, never counted
  scene.frame_set(1);
  const res = await ba.render.frame({path: `${OUT}/probe.png`, preset: 'scene', engine: 'CYCLES', samples: 1, percentage: P.percentage, device: P.device});
  const out = {probe: `${OUT}/probe.png`, percentage: P.percentage, parts: built.cad.objects, clear: built.cad.clear, render_ms: res.render_ms, notes};
  fs.write(`render_${TAG}/probe.json`, JSON.stringify(out));
  return out;
}

const frames = JOB.blender_frames;
const STEP = P.frame_step ?? 1;
if (STEP !== 1 && (P.order !== 'sequence' || !P.continuous || JOB.views?.length)) throw new Error('frame_step is for a continuous sequence without other views');
// frame_range [a, b) lets a long clip be rendered in several runs: one run holds at most 2,000,000 live script
// objects in Baku, which a 3.5 MP frame of this scene reaches after about 286 frames.
const todo = P.frames ?? frames.map((_, i) => i).filter(i => !P.frame_range || (i >= P.frame_range[0] && i < P.frame_range[1]));
const times = [];
let device = null;
const pad = i => String(i).padStart(5, '0');
const continuous = P.order === 'sequence' && todo.length > 0 && (P.continuous ??
  (!P.frames && todo.length > 1 && todo.every((i,k) => !k || frames[i] === frames[todo[k-1]] + 1)));
function hubState(bf) {
  const lit = {};
  for (const [al, off] of Object.entries(JOB.hub_lights?.off ?? {})) {
    lit[al] = !(P.hub_off ? P.hub_off.includes(al) : off.includes(bf));
  }
  return lit;
}

// Install after loading the scene. Only create the clock readings used by
// this worker. Keep the font, origin, material and letter spacing exactly
// as in the stills, even when a change alters the width of the whole string.
function animateDisplays() {
  const span = todo.map(i => frames[i]);
  if (span.some((f,i) => i && f <= span[i-1])) throw new Error('continuous needs increasing frames');
  const changes = value => {
    const rows = [];
    for (const f of span) {
      const v = value(f);
      if (!rows.length || rows[rows.length-1][1] !== v) rows.push([f,v]);
    }
    return rows;
  };
  let readings = 0, switches = 0;
  for (const [name, by] of Object.entries(JOB.dynamic_text ?? {})) {
    const ob = D.objects.get(name);
    const rows = changes(f => by[f]);
    if (!ob || rows.some(([,s]) => typeof s !== 'string')) throw new Error('Incomplete clock ' + name);
    const clocks = new Map();
    for (const [,s] of rows) {
      if (clocks.has(s)) continue;
      const clock = clocks.size ? ob.copy() : ob;
      if (clocks.size) {
        clock.data = ob.data.copy();
        scene.collection.objects.link(clock);
        SINGLE.push(clock);
        OBJS.push(clock);
      }
      clock.data.body = s;
      clocks.set(s,clock);
    }
    readings += clocks.size;
    for (const [s,clock] of clocks) {
      if (scene.keys().includes('held_sets')) {                 // built with fuel_slots: nothing comes or goes
        const steps = [];
        for (const [f,text] of rows) if (!steps.length || steps[steps.length-1][1] !== (s === text)) steps.push([f, s === text]);
        holdSteps(clock, steps);
        continue;
      }
      let hidden = null;
      for (const [f,text] of rows) {
        if (hidden === (s !== text)) continue;
        clock.hide_render = hidden = s !== text;
        clock.keyframe_insert('hide_render',{frame:f});
      }
    }
  }
  for (const [al,names] of Object.entries(JOB.hub_lights?.mats ?? {})) {
    const rows = changes(f => hubState(f)[al]);
    switches += rows.length-1;
    for (const name of names) {
      const tree = D.materials.get(name)?.node_tree;
      if (!tree) continue;  // an unused material may be absent from a saved scene
      const inputs = tree.nodes.get('Principled BSDF').inputs;
      const spec = JOB.materials[name];
      tree.animation_data_create();
      const action = D.actions.new(name + '_states');
      tree.animation_data.action = action;
      const key = (socket, index, on, off) => {
        const path = inputs.get(socket).path_from_id('default_value');
        const fc = action.fcurve_ensure_for_datablock(tree,path,{index});
        const keys = fc.keyframe_points;
        keys.add(rows.length);
        keys.foreach_set('co',rows.flatMap(([f,lit]) => [f,lit ? on : off]));
        for (const k of Array.from(keys)) k.interpolation = 'CONSTANT';
        fc.update();
      };
      key('Emission Strength',0,spec.emission,0);
      spec.color.forEach((v,i) => key('Base Color',i,v,JOB.hub_lights.off_color[i]));
    }
  }
  return {readings,switches};
}
// What changes from frame to frame besides the keyframed motion. Returns which hubs are lit.
function applyFrame(i, idPass) {
  const bf = frames[i];
  scene.frame_set(bf);
  if (continuous) return hubState(bf);
  if (!KEYED) for (const ob of FLIGHT) ob.hide_render = !(VISIBLE[ob.name]?.has(bf));
  // A hub's lights are on only while it is active: JOB.hub_lights.off lists the frames each one is dark
  // (P.hub_off: ["red"] or ["blue"] forces one dark, to look at the dark state).
  const lit = hubState(bf);
  if (JOB.hub_lights) {
    for (const [al, names] of Object.entries(JOB.hub_lights.mats)) {
      const dark = !lit[al];
      if (idPass || HUB_DARK[al] === dark) continue;         // the ID pass does not use these surfaces; no change, no write
      HUB_DARK[al] = dark;
      for (const n of names) {
        const pb = D.materials.get(n)?.node_tree.nodes.get('Principled BSDF');
        if (!pb) continue;
        pb.inputs.get('Emission Strength').default_value = dark ? 0.0 : JOB.materials[n].emission;
        pb.inputs.get('Base Color').default_value = [...(dark ? JOB.hub_lights.off_color : JOB.materials[n].color), 1.0];
      }
    }
  }
  if (!KEYED) for (const [g, ob] of GONE) { const h = bf >= g; if (ob.hide_render !== h) ob.hide_render = h; }
  for (const [name, by] of Object.entries(JOB.dynamic_text ?? {})) {
    if (TEXT[name] && by[bf] !== undefined && TEXT[name].body !== by[bf]) TEXT[name].body = by[bf];
  }
  return lit;
}
const HUB_DARK = {};
let KEYED = !!visSaved;
// Show and hide an object by moving it: always drawn, a speck far below the floor while it is not in use.
// steps: [first frame, shown], each held until the next. The change is half way between frames, outside every shutter,
// so nothing streaks.
function holdSteps(ob, steps) {
  if (steps.length === 1) { ob.hide_render = !steps[0][1]; return 0; }
  if (ob.animation_data?.action) throw new Error('Already animated: ' + ob.name);
  ob.animation_data_create();
  const act = D.actions.new(ob.name + '_steps');
  ob.animation_data.action = act;
  const flat = new Int32Array(steps.length);                             // 0: hold until the next key
  const key = (path, ax, on, off) => {
    const fc = act.fcurve_ensure_for_datablock(ob, path, {index: ax});
    const co = new Float32Array(steps.length*2);
    steps.forEach(([f,v],k) => { co[2*k] = f - .5; co[2*k+1] = v ? on : off; });
    fc.keyframe_points.add(steps.length);
    fc.keyframe_points.foreach_set('co', co);
    fc.keyframe_points.foreach_set('interpolation', flat);
    fc.update();
    if (Math.abs(fc.evaluate(steps[1][0] - .51) - (steps[0][1] ? on : off)) > 1e-6) throw new Error('The steps are not held');
  };
  key('delta_location', 2, 0, -500);
  for (let ax = 0; ax < 3; ax++) key('delta_scale', ax, 1, .0001);
  return steps.length;
}
// For an animation render nothing can be set by script between frames, so what appears and disappears is keyed:
// balls in flight (seen only while flying) and floor fuel a robot drove over (gone from then on).
function keyVisibility() {
  if (KEYED) return scene['visibility_count'];
  let n = 0;
  const first = frames[0];
  for (const ob of FLIGHT) {
    const vis = VISIBLE[ob.name] ?? new Set();
    // fuel_slots: a robot's load is many meshes of which a few show. Showing one that was hidden makes Cycles rebuild
    // everything it holds (see fuelSlots), so all are always drawn, and those not in use wait as specks far below.
    if (P.fuel_slots) {
      const steps = [];
      for (const bf of frames) { const on = vis.has(bf); if (!steps.length || steps[steps.length-1][1] !== on) steps.push([bf, on]); }
      ob['held_load'] = 1;
      n += holdSteps(ob, steps);
      continue;
    }
    let prev = null;
    for (const bf of frames) {
      const hide = !vis.has(bf);
      if (hide === prev) continue;
      ob.hide_render = hide;
      ob.keyframe_insert('hide_render', {frame: bf});
      prev = hide;
      n++;
    }
  }
  for (const [g, ob] of GONE) {
    if (g <= first) { ob.hide_render = true; continue; }
    ob.hide_render = false;
    ob.keyframe_insert('hide_render', {frame: first});
    ob.hide_render = true;
    ob.keyframe_insert('hide_render', {frame: g});
    n += 2;
  }
  // vis_tick (false): a speck far below the floor, shown on every other frame, so the set of objects Cycles renders
  // changes on every frame of an animation render. Measured 18 Dec 2026 (nob_qm2_v2): the black balls (a whole ball
  // drawn black, sometimes with a dark smear) never came on a frame where some object was shown or hidden, nor on the
  // first frame of a run, only on frames where nothing but places changed with the scene kept on the card.
  if (P.vis_tick) {
    const tick = D.objects.new('vis_tick', D.meshes.get('unit_sphere'));
    C.scene.collection.objects.link(tick);
    tick.location = [0, 0, -500];
    tick.scale = [0.0001, 0.0001, 0.0001];
    for (const bf of frames) { tick.hide_render = bf % 2 === 0; tick.keyframe_insert('hide_render', {frame: bf}); n++; }
  }
  KEYED = true;
  return n;
}
if (!P.open && P.cache_visibility) {
  const t = now();
  scene['visibility_count'] = keyVisibility();
  if (P.fuel_slots) scene['held_sets'] = 1;
  scene['visibility_length'] = frames.length;
  scene['visibility_tick'] = P.vis_tick ? 1 : 0;
  scene.frame_set(frames[0]);
  built.visibility_s = (now() - t) / 1000;
  if (P.save) await ba.session.save({path: `${P.job_dir}/scene.blend`});
  build_s = (now() - T0) / 1000;
}
// What a script still has to set by hand at a frame: the timer's digits and which hubs are lit.
function stateOf(i) {
  const bf = frames[i];
  const text = Object.entries(JOB.dynamic_text ?? {}).map(([, by]) => by[bf] ?? null);
  return JSON.stringify([text, hubState(bf)]);
}
const RECS = {};
async function renderOne(i, kind) {
  const idPass = kind === 'id';
  const rec = RECS[i] ??= {index: i, blender_frame: frames[i]};
  const lit = applyFrame(i, idPass);
  if (!idPass) rec.hub_lights = lit;
  const t = now();
  const path = `${OUT}/${kind}_${pad(i)}.png`;
  // P.direct: size, samples, engine and device are the scene's own settings (setPass), so the call overrides nothing.
  // Baku restores every override after a call, and "switching device drops Blender's persistent render data, so the
  // next render in the session prepares the scene again": with overrides the scene was loaded afresh for every picture.
  const call = P.direct ? {path, preset: 'scene'}
    : {path, preset: 'scene', engine: idPass ? (P.id_engine ?? P.engine) : P.engine, samples: idPass ? 1 : P.samples, percentage: P.percentage};
  if (!P.direct && call.engine === 'CYCLES') call.device = P.device;    // EEVEE and Workbench always run on the graphics card
  let res;
  if (P.via === 'ops') {                 // Blender's own render operator: no statistics or preview made of each picture
    r.filepath = path;
    bpy.ops.render.render({write_still: true});
    res = {render_ms: null, device: P.device};
  } else {
    res = await ba.render.frame(call);
  }
  rec[kind + '_s'] = Math.round(now() - t) / 1000;
  rec[kind + '_render_ms'] = res.render_ms;
  if (!idPass) {
    device = res.device ?? device;
    rec.mean_luma = res.stats?.mean_luma;
    rec.clipped_pct = res.stats?.clipped_pct;
  }
}
// Optional view_ids uses the identical Cycles polynomial camera and raster with flat ID materials.
const VIEWS = (P.views === false || P.engine !== 'CYCLES') ? [] : (JOB.views ?? []).filter(v => D.objects.get('cam_' + v.name));
// District jobs use either suffixes with a Gaussian filter, or prefixes
// with a box filter. The latter is also the championship file convention.
const maskViews = P.mask_views;
// Masks drawn by Workbench all come out under the plain names, so every event has one format from now on.
const plainIds = !!P.view_ids && P.view_id_engine === 'BLENDER_WORKBENCH';
const suffixIds = !plainIds && !!(maskViews || P.view_id_color || P.view_id_persistent != null ||
  ['2026onham','2026onnob','2026ontor','2026onosh'].includes(LOOK.event));
const districtPrefix = !plainIds && ['2026onwat','2026onwin','2026onbar','2026onwel'].includes(LOOK.event);
const viewPasses = P.ids_only || maskViews ? [] : VIEWS.map(v => [v, v.name, false]);
if (P.view_ids && !suffixIds) for (const v of VIEWS) {
  const name = 'id_' + v.name;
  const camera = districtPrefix ? {...v, sourceCamera:v.name, name} : v;
  viewPasses.push([camera, name, true]);
}
const VIEW_PCT = P.view_percentage ?? P.percentage;
// What only those views show (the hall beyond the field camera's picture) stays hidden for the field view's passes.
// Shutter duration in frame intervals. Keep the samples centred on the
// same instant as the ID image. Each end camera has its own exposure time.
const fieldShutter = P.shutter ?? LOOK.shutter;
function checkedShutter(value) {
  if (!(Number.isFinite(value) && value > 0 && value <= 1)) throw new Error('Shutter must be in (0,1] frames');
  return value;
}
if (fieldShutter != null) r.motion_blur_shutter = checkedShutter(fieldShutter);
const viewShutter = v => P.view_shutter?.[v.name] ?? LOOK.view_shutter?.[v.name];
const HALL = Array.from(D.objects).filter(o => o['views_only']);
for (const o of HALL) o.hide_render = true;
function setView(v) {                       // call after setPass; returns the function that puts the field camera back
  if (borderPx) r.use_border = false;
  const keep = [scene.camera, r.resolution_x, r.resolution_y, r.resolution_percentage, r.pixel_aspect_x, r.pixel_aspect_y];
  scene.camera = D.objects.get('cam_' + (v.sourceCamera ?? v.name));
  scene.view_settings.exposure = v.sourceCamera ? 0 : P.view_ev?.[v.name] ?? LOOK.view_exposure?.[v.name] ?? FIELD_EV;
  const keepShutter = r.motion_blur_shutter;
  const shutter = viewShutter(v);
  if (shutter != null) r.motion_blur_shutter = checkedShutter(shutter);
  r.resolution_x = v.lens.render_size[0];
  r.resolution_y = v.lens.render_size[1];
  r.resolution_percentage = VIEW_PCT;
  r.pixel_aspect_x = v.lens.pixel_aspect[0];
  r.pixel_aspect_y = v.lens.pixel_aspect[1];
  for (const o of HALL) o.hide_render = false;
  // v.hide: a pattern of object names this camera does not draw (what it is mounted on)
  const without = v.hide ? Array.from(D.objects).filter(o => !o.hide_render && new RegExp(v.hide).test(o.name)) : [];
  for (const o of without) o.hide_render = true;
  // view_samples (unset: the picture's samples): the views' own sample count; takes effect where the scene's settings
  // are used as they stand (order 'sequence', or direct)
  const keepSamples = scene.cycles.samples;
  if (v.sourceCamera) scene.cycles.samples = 1;
  else if (P.view_samples) scene.cycles.samples = P.view_samples;
  return () => {
    if (borderPx) r.use_border = true;
    if (P.view_samples || v.sourceCamera) scene.cycles.samples = keepSamples;
    if (shutter != null) r.motion_blur_shutter = keepShutter;
    scene.view_settings.exposure = FIELD_EV;
    [scene.camera, r.resolution_x, r.resolution_y, r.resolution_percentage, r.pixel_aspect_x, r.pixel_aspect_y] = keep;
    for (const o of HALL) o.hide_render = true;
    for (const o of without) o.hide_render = false;
  };
}
// One shared shader reads the object ID for every end-view ray. Use a
// nonzero neutral background so a missing emission cannot pass as scenery.
function objectMaskShader() {
  if (objectMaskShader.material) return objectMaskShader.material;
  const mat = flatMaterial('end_mask_override', [1,1,1]);
  const nt = mat.node_tree;
  const object = nt.nodes.new('ShaderNodeObjectInfo');
  nt.links.new(object.outputs.get('Color'), nt.nodes.get('Emission').inputs.get('Color'));
  for (const ob of OBJS) ob.color = [...(JOB.id_colors[ob['idkey']] ?? [.25,.25,.25]), 1];
  objectMaskShader.material = mat;
  return mat;
}
// Workbench has no polynomial lens. Give it a straight one at the same place that holds every ray of the real lens.
const FLAT_IDS = plainIds;
if (FLAT_IDS && (maskViews || P.view_id_color || P.order !== 'sequence' || P.id_engine !== 'BLENDER_WORKBENCH' ||
                 P.object_view_ids || P.fresh_view_ids || VIEW_PCT !== 100))
  throw new Error('view_id_engine needs the plain id_view masks, order sequence, id_engine BLENDER_WORKBENCH and full size');
const wideLens = {};
function setWide(v) {
  const L = v.lens, [w, h] = L.render_size, mm = L.sensor_width_mm / w;
  if (L.pixel_aspect[0] !== 1 || Math.abs(L.pixel_aspect[1] - 1) > 1e-9) throw new Error('Wide masks need square pixels');
  const angle = x => -L.fisheye_polynomial.reduceRight((a, k) => a*x + k, 0);
  let tx = 0, ty = 0;
  for (let i = 0; i <= 200; i++) for (const [x, y] of [[(i/200 - .5)*w, h/2], [w/2, (i/200 - .5)*h]]) {
    const d = Math.hypot(x, y), t = Math.tan(angle(d*mm))/d;
    tx = Math.max(tx, Math.abs(x*t)); ty = Math.max(ty, Math.abs(y*t));
  }
  if (!(tx > 0 && ty > 0 && tx < 4 && ty < 4)) throw new Error('This lens is too wide for a straight mask');
  const over = P.view_id_over ?? 2, f = over / (-L.fisheye_polynomial[1]*mm);
  const size = [2*Math.ceil(tx*f + 2), 2*Math.ceil(ty*f + 2)];
  const cd = D.cameras.new('wide_' + v.name), cam = D.objects.new('wide_' + v.name, cd), eye = D.objects.get('cam_' + v.name);
  scene.collection.objects.link(cam);
  cam.matrix_world = Matrix(v.matrix_world);
  cd.clip_start = eye.data.clip_start; cd.clip_end = eye.data.clip_end;
  cd.sensor_fit = 'HORIZONTAL'; cd.sensor_width = 36; cd.type = 'PERSP'; cd.lens = f*36/size[0];
  scene.camera = cam;
  [r.resolution_x, r.resolution_y] = size;
  // the lens as Blender stores it (32-bit), so the lookup uses the very same one
  wideLens['id_' + v.name] = {size, f_px: cd.lens*size[0]/36, from: 'wide_' + v.name, lens: L};
}
function beginView(v, mask) {
  setPass(mask, mask && !FLAT_IDS);
  if (mask && FLAT_IDS) {
    const back = setView(v);
    scene.view_settings.exposure = 0;
    setWide(v);
    return back;
  }
  if (mask && P.fresh_view_ids) r.use_persistent_data = false;
  const back = setView(v);
  if (mask) {
    scene.view_settings.exposure = 0;
    scene.cycles.samples = 1;
    if (P.object_view_ids) {
      const layer = scene.view_layers[0];
      layer.material_override = objectMaskShader();
      bgNode.inputs.get('Color').default_value = [.25,.25,.25,1];
      bgNode.inputs.get('Strength').default_value = 1;
      return () => {
        layer.material_override = null;
        bgNode.inputs.get('Color').default_value = [...JOB.world.color,1];
        bgNode.inputs.get('Strength').default_value = 0;
        back();
      };
    }
  }
  return back;
}
async function renderView(i, v, pass, mask) {
  const rec = RECS[i] ??= {index: i, blender_frame: frames[i]};
  applyFrame(i, mask);
  const t = now();
  const path = `${OUT}/${pass}_${pad(i)}.png`;
  if (P.direct || P.via === 'ops') {
    r.filepath = path;
    bpy.ops.render.render({write_still: true});
  } else {
    const result = await ba.render.frame({path, preset: 'scene', engine: P.engine, samples: mask ? 1 : P.samples, percentage: VIEW_PCT, device: P.device});
    if (mask && P.native_optix && result.device !== 'OPTIX') throw new Error('Expected OptiX for ' + pass);
  }
  rec[pass + '_s'] = Math.round(now() - t) / 1000;
}
async function renderViews() {
  for (const [v, pass, mask] of viewPasses) {
    const back = beginView(v, mask);
    for (const i of todo) await renderView(i, v, pass, mask);
    back();
  }
}

// All opaque surfaces share the same shader. A grey field makes a lost
// shader visible in the label audit. Only the object supplies a team code.
let objectIdInk = null;
function colourViewObjects() {
  if (!objectIdInk) {
    objectIdInk = flatMaterial('camera_object_ink', [1, 1, 1]);
    const nt = objectIdInk.node_tree;
    const e = Array.from(nt.nodes).find(n => n.type === 'EMISSION');
    const info = nt.nodes.new('ShaderNodeObjectInfo');
    nt.links.new(info.outputs.get('Color'), e.inputs.get('Color'));
  }
  for (const ob of OBJS) {
    ob.color = [...(JOB.id_colors[ob['idkey']] ?? [.25, .25, .25]), 1];
    for (const slot of Array.from(ob.material_slots)) slot.material = objectIdInk;
  }
}

// view_ids uses the very same polynomial lens, framing and camera for a
// single flat sample at shutter centre. Workbench cannot trace this lens.
function setViewId(v) {
  setPass(true, true);
  if (P.view_id_color) colourViewObjects();
  const restore = setView(v);
  scene.view_settings.exposure = 0;
  scene.cycles.samples = 1;
  for (const ob of THROUGH) if (!ob.keys().includes('held_load') && (!P.solid_glass || ob['role'] !== 'field')) ob.hide_render = true;
  return restore;
}
if (P.profile) {
  // Where a frame's time goes: the same picture rendered again and again with one thing changed at a time.
  P.direct = true;
  const out = [];
  const bf0 = JOB.blender_frames[P.profile_frame ?? 100];
  let n = 0;
  const shot = (label, pre) => {
    if (pre) pre();
    const t = now();
    r.filepath = `${OUT}/profile_${String(n++).padStart(2, '0')}.png`;
    bpy.ops.render.render({write_still: true});
    out.push([label, Math.round(now() - t) / 1000]);
  };
  const cy = scene.cycles;
  const bvh = {};
  for (const k of ['debug_bvh_type', 'debug_use_spatial_splits', 'debug_use_compact_bvh', 'debug_bvh_time_steps', 'use_auto_tile', 'tile_size'])
    attempt('read ' + k, () => { bvh[k] = cy[k]; });
  const moving = OBJS.filter(o => o['role'] !== 'field' && o['role'] !== 'venue');
  const cadObs = CADOBJS.map(e => e[0]);
  if (P.profile === 'sweep') {
    // The same run of frames rendered as an animation once per variant in P.sweep, each a change to the beauty
    // settings: [{name, samples?, cycles?: {...}, render?: {...}, image?: {...}, view_layer?: {...}}]. Seconds per frame each.
    P.persistent = true;
    const i0 = P.profile_frame ?? 100, n = P.profile_frames ?? 12;
    const keys = keyVisibility();
    const res = [];
    for (const v of P.sweep) {
      setPass(false);
      applyFrame(i0, false);
      const undo = [];
      const put = (target, obj) => { for (const [k, val] of Object.entries(obj ?? {})) attempt(`${v.name} ${k}`, () => { const old = target[k]; target[k] = val; undo.push(() => { target[k] = old; }); }); };
      put(cy, v.cycles); put(r, v.render); put(r.image_settings, v.image); put(C.view_layer, v.view_layer);
      if (v.samples) cy.samples = v.samples;
      if (v.still) {                     // nothing moves: every object's keys are taken off for this variant (put back after)
        for (const ob of Array.from(D.objects)) {
          const ad = ob.animation_data;
          if (!ad || !ad.action) continue;
          const act = ad.action, slot = ad.action_slot;
          attempt(`${v.name} still`, () => { ad.action = null; undo.push(() => { ad.action = act; attempt('slot back', () => { ad.action_slot = slot; }); }); });
        }
      }
      scene.frame_start = JOB.blender_frames[i0];
      scene.frame_end = JOB.blender_frames[i0] + n - 1;
      r.filepath = `${OUT}/${v.name}_b#####`;
      const t = now();
      bpy.ops.render.render({animation: true});
      res.push([v.name, Math.round((now() - t) / n) / 1000]);
      for (const u of undo.reverse()) u();
    }
    const out = {sweep: res, frames: n, visibility_keys: keys, bvh, notes};
    fs.write(`render_${TAG}/profile.json`, JSON.stringify(out, null, 1));
    return out;
  }
  if (P.profile === 'seq') {
    // The same frames as one animation render per pass (Baku's render.sequence), where Blender keeps its evaluated
    // scene from frame to frame.
    const seq = {};
    for (const persistent of (P.profile_persistent ?? [true, false])) {
      P.persistent = persistent;
      for (const kind of ['id', 'beauty']) {
        setPass(kind === 'id');
        const t = now();
        const res = await ba.render.sequence({out_dir: `${OUT}/seq_${kind}_${persistent ? 'kept' : 'fresh'}`, frame_start: bf0,
                                              frame_end: bf0 + (P.profile_frames ?? 12) - 1, chunk_size: P.profile_frames ?? 12, detail: true});
        seq[`${persistent ? 'kept' : 'fresh'} ${kind}`] = {wall_s: Math.round(now() - t) / 1000, first_frame_ms: res.first_frame_ms,
          steady_frame_ms: res.steady_frame_ms, device: res.device, samples: res.samples, resolution: res.resolution,
          chunks: res.chunks, warnings: res.warnings};
      }
    }
    const res = {seq, bvh, notes};
    fs.write(`render_${TAG}/profile.json`, JSON.stringify(res, null, 1));
    return res;
  }
  for (const persistent of (P.profile_persistent ?? [true, false])) {
    P.persistent = persistent;
    const tag = persistent ? 'kept ' : 'fresh ';
    scene.frame_set(bf0);
    setPass(true);
    shot(tag + 'id first');
    shot(tag + 'id again, nothing changed');
    shot(tag + 'id again, nothing changed');
    shot(tag + 'id same frame set again', () => scene.frame_set(bf0));
    shot(tag + 'id next frame', () => scene.frame_set(bf0 + 1));
    shot(tag + 'id next frame', () => scene.frame_set(bf0 + 2));
    shot(tag + 'id next frame, CAD hidden', () => { for (const o of cadObs) o.hide_render = true; scene.frame_set(bf0 + 3); });
    shot(tag + 'id next frame, CAD hidden', () => scene.frame_set(bf0 + 4));
    shot(tag + 'id next frame, CAD back, movers hidden', () => { for (const o of cadObs) o.hide_render = false; for (const o of moving) o.hide_render = true; scene.frame_set(bf0 + 5); });
    shot(tag + 'id next frame, movers hidden', () => scene.frame_set(bf0 + 6));
    for (const o of moving) o.hide_render = false;
    setPass(false);
    scene.frame_set(bf0);
    shot(tag + 'beauty first');
    shot(tag + 'beauty again, nothing changed');
    shot(tag + 'beauty next frame', () => scene.frame_set(bf0 + 1));
    shot(tag + 'beauty next frame', () => scene.frame_set(bf0 + 2));
    shot(tag + 'beauty next frame, no motion blur', () => { r.use_motion_blur = false; scene.frame_set(bf0 + 3); });
    shot(tag + 'beauty next frame, no motion blur', () => scene.frame_set(bf0 + 4));
    shot(tag + 'beauty next frame, no blur, no denoise', () => { cy.use_denoising = false; scene.frame_set(bf0 + 5); });
    shot(tag + 'beauty next frame, no blur, no denoise, 1 sample', () => { cy.samples = 1; scene.frame_set(bf0 + 6); });
    shot(tag + 'beauty next frame, 1 sample, movers hidden', () => { for (const o of moving) o.hide_render = true; scene.frame_set(bf0 + 7); });
    shot(tag + 'beauty next frame, 1 sample, movers hidden', () => scene.frame_set(bf0 + 8));
    for (const o of moving) o.hide_render = false;
  }
  const res = {profile: out, bvh, moving: moving.length, cad_objects: cadObs.length, percentage: P.percentage, notes};
  fs.write(`render_${TAG}/profile.json`, JSON.stringify(res, null, 1));
  return res;
}

// field (true): false renders only the job's other views (for timing them on their own)
// Repeat the field ID and selected end masks from an existing sequence.
if (maskViews && (!P.view_ids || !P.open || P.order !== 'sequence' ||
    !maskViews.length || !maskViews.every(n => VIEWS.some(v => v.name === n)))) {
  throw new Error('mask_views needs named cameras in a saved view_ids sequence');
}
const kinds = maskViews ? ['id'] : P.field === false ? [] : P.ids_only ? ['id'] : P.id ? ['beauty', 'id'] : ['beauty'];
let seqInfo = null;
if (P.order === 'sequence') {
  // Every beauty picture, then every ID picture, each as animation renders: Blender keeps its evaluated scene and
  // Cycles its loaded data from frame to frame, which one render call per frame does not (measured: the CAD field
  // cost 0.43 s on every call, even with nothing changed). Keying the displays avoids cutting each pass
  // at every clock or light change.
  if (P.engine !== 'CYCLES') throw new Error("order 'sequence' is for Cycles");
  P.direct = true;
  P.persistent = P.seq_persistent ?? true;   // seq_persistent (true): false lets Cycles load the scene afresh each frame
  const setupTime = now();
  const keys = keyVisibility();
  const visTime = (now()-setupTime)/1000;
  const displays = continuous ? animateDisplays() : null;
  const runs = [];
  for (const i of todo) {
    const last = runs[runs.length - 1];
    const sig = continuous ? null : stateOf(i);
    if (last && last.sig === sig && frames[i] === frames[last.items[last.items.length - 1]] + STEP && last.items.length < (P.run_frames ?? (continuous ? todo.length : 1000))) last.items.push(i);
    else runs.push({sig, items: [i]});
  }
  // The ID pass can only join adjacent frames. The changing timer and
  // hub colours are on black geometry in that pass. Leave cuts elsewhere.
  const idRuns = [];
  if (P.group_id && !continuous) for (const i of todo) {
    const last = idRuns[idRuns.length-1];
    if (last && frames[i] === frames[last.items[last.items.length-1]] + 1 &&
        last.items.length < (P.run_frames ?? 1000)) last.items.push(i);
    else idRuns.push({items:[i]});
  }
  const keep = [scene.frame_start, scene.frame_end, r.filepath];
  if (STEP !== 1) scene.frame_step = STEP;
  // One run of frames as one animation render. Baku 0.5 lets a script call Blender's own operator, which writes
  // <name>_b<blender frame>.png. Baku 0.6 refuses that call ("Use ba.render.frame or ba.render.sequence"), so there
  // the run goes through ba.render.sequence, which writes <name>/frame_<blender frame>.png. finish.py reads both.
  // seq_via: 'auto' (try the operator, fall back), 'ops', or 'baku'.
  let seqVia = P.seq_via ?? 'auto';
  const seqDevices = new Set();
  const renderRun = async (name, a, b) => {
    if (checkedDevice && name !== 'id') {
      if (r.engine !== 'CYCLES' || scene.cycles.device !== 'GPU') throw new Error('Expected Cycles GPU for ' + name);
      checkedDevice.render = scene.cycles.device;
    }
    if (seqVia !== 'baku') {
      r.filepath = `${OUT}/${name}_b#####`;                       // named by Blender frame; finish.py renames to the index
      try { bpy.ops.render.render({animation: true}); return; }
      catch (e) {
        if (seqVia === 'ops' || !/ba\.render/.test(String(e))) throw e;
        seqVia = 'baku';
        notes.push(`animation renders go through ba.render.sequence: ${String(e).slice(0, 120)}`);
      }
    }
    const res = await ba.render.sequence({out_dir: `${OUT}/${name}`, frame_start: a, frame_end: b, chunk_size: b - a + 1, ...(STEP !== 1 ? {frame_step: STEP} : {}),
                                          device: r.engine === 'CYCLES' ? P.device : 'AUTO'});
    if (P.native_optix && (res.engine !== r.engine || res.device !== (r.engine === 'CYCLES' ? 'OPTIX' : 'GPU')))
      throw new Error('Unexpected sequence device ' + res.engine + ':' + res.device);
    seqDevices.add(`${res.engine ?? r.engine}:${res.device}`);
    for (const w of (res.warnings ?? []).slice(0, 3)) if (notes.length < 40) notes.push(`${name} ${a}-${b}: ${String(w).slice(0, 160)}`);
  };
  for (const kind of kinds) {
    const idPass = kind === 'id';
    setPass(idPass);
    const fieldSettings = {};
    if (!idPass && P.field_aa) {
      for (const [key, value] of Object.entries(P.field_aa)) {
        if (!['samples', 'pixel_filter_type', 'filter_width'].includes(key))
          throw new Error('Unknown field_aa option ' + key);
        fieldSettings[key] = scene.cycles[key];
        scene.cycles[key] = value;
      }
    }
    const restore = !idPass && rayPlan ? setFieldLens(rayPlan.beauty) : null;
    for (const run of (idPass && idRuns.length ? idRuns : runs)) {
      const lit = applyFrame(run.items[0], idPass);
      scene.frame_start = frames[run.items[0]];
      scene.frame_end = frames[run.items[run.items.length - 1]];
      const t = now();
      await renderRun(kind, scene.frame_start, scene.frame_end);
      const each = Math.round((now() - t) / run.items.length) / 1000;
      for (const i of run.items) {
        const rec = RECS[i] ??= {index: i, blender_frame: frames[i]};
        rec[kind + '_s'] = each;
        if (!idPass) rec.hub_lights = continuous ? hubState(frames[i]) : lit;
      }
    }
    if (restore) restore();
    for (const [key, value] of Object.entries(fieldSettings)) scene.cycles[key] = value;
  }
  for (const [v, pass, mask] of viewPasses) {
    const back = beginView(v, mask);
    const span = P.view_ranges?.[v.name];                     // a view that is on the air for part of the match only
    for (const run of span ? runs.map(q => ({...q, items: q.items.filter(i => i >= span[0] && i < span[1])})).filter(q => q.items.length) : runs) {
      applyFrame(run.items[0], mask);
      scene.frame_start = frames[run.items[0]];
      scene.frame_end = frames[run.items[run.items.length - 1]];
      const t = now();
      await renderRun(mask && FLAT_IDS ? wideLens[pass].from : pass, scene.frame_start, scene.frame_end);
      const each = Math.round((now() - t) / run.items.length) / 1000;
      for (const i of run.items) (RECS[i] ??= {index: i, blender_frame: frames[i]})[pass + '_s'] = each;
    }
    back();
  }
  if (P.view_ids && suffixIds) for (const v of VIEWS) {
    if (maskViews && !maskViews.includes(v.name)) continue;
    if (P.view_id_persistent != null) P.persistent = P.view_id_persistent;
    const back = setViewId(v);
    const name = v.name + '_id';
    for (const run of (idRuns.length ? idRuns : runs)) {
      applyFrame(run.items[0], true);
      scene.frame_start = frames[run.items[0]];
      scene.frame_end = frames[run.items[run.items.length - 1]];
      const t = now();
      await renderRun(name, scene.frame_start, scene.frame_end);
      const each = Math.round((now() - t) / run.items.length) / 1000;
      for (const i of run.items) RECS[i][name + '_s'] = each;
    }
    back();
  }
  [scene.frame_start, scene.frame_end, r.filepath] = keep;
  device = P.device;
  seqInfo = {runs: runs.length, id_runs: idRuns.length || runs.length,
             ...(displays ? {displays} : {}),
             visibility_keys: keys, cached_visibility: !!visSaved, visibility_s: visTime,
             named_by: 'blender_frame', via: seqVia === 'baku' ? 'ba.render.sequence' : 'bpy.ops.render.render',
             devices: [...seqDevices]};
} else if (P.order === 'pass') {
  // every beauty picture, then every ID picture: surfaces are swapped once per run, not twice per frame, and the
  // scene stays loaded on the card from one frame to the next (with P.persistent)
  for (const kind of kinds) {
    setPass(kind === 'id');
    for (const i of todo) await renderOne(i, kind);
  }
  await renderViews();
} else {
  for (const i of todo) {
    for (const kind of kinds) {
      setPass(kind === 'id');
      await renderOne(i, kind);
    }
  }
  await renderViews();
}
if (P.view_ids && suffixIds && P.order !== 'sequence') for (const v of VIEWS) {
  const back = setViewId(v);
  const name = v.name + '_id';
  for (const i of todo) {
    applyFrame(i, true);
    const t = now();
    const res = await ba.render.frame({path: `${OUT}/${name}_${pad(i)}.png`, preset: 'scene',
      engine: 'CYCLES', samples: 1, percentage: VIEW_PCT, device: 'GPU'});
    if (res.device !== 'OPTIX') throw new Error('Expected OptiX for ' + name);
    RECS[i][name + '_s'] = Math.round(now() - t) / 1000;
  }
  back();
}
for (const i of todo) times.push(RECS[i]);
setPass(false);

const scale = P.percentage / 100;
const info = {tag: TAG, engine: P.engine, device: device ?? P.device, samples: P.samples, lens: P.lens, mode: P.mode,
              motion_blur: P.blur, denoise: P.denoise, exposure: FIELD_EV, resolution: [Math.round(RES[0] * scale), Math.round(RES[1] * scale)],
              view_exposure: Object.fromEntries(VIEWS.map(v => [v.name,P.view_ev?.[v.name] ?? LOOK.view_exposure?.[v.name] ?? FIELD_EV])),
              through_id: THROUGH.map(o => o.name), solid_glass: !!P.solid_glass,
              crop: P.lens === 'pinhole' ? null : lensPlan.crop, scale, blender: 'Baku 5.3', scene_build_s: Math.round(build_s * 100) / 100,
              ...(P.view_ids && !suffixIds && districtPrefix ? {view_ids: VIEWS.map(v => 'id_'+v.name)} : {}),
              built, sequence: seqInfo, order: P.order, views: VIEWS.map(v => v.name), view_scale: VIEW_PCT / 100, frames: times, total_s: Math.round(now() - T0) / 1000, notes};
if (FLAT_IDS) info.wide_ids = wideLens;
if (P.view_ids && suffixIds) info.view_ids = (maskViews ?? VIEWS.map(v => v.name)).map(n => n + '_id');
if (maskViews) info.mask_views = maskViews;
if (P.view_ids && suffixIds) info.view_id_persistent = P.view_id_persistent ?? !!P.persistent;
if (P.view_id_color) info.view_id_color = true;
if (checkedDevice) info.compute = checkedDevice;
if (P.field_aa && P.order === 'sequence' && kinds.includes('beauty')) info.field_aa = P.field_aa;
if (P.ids_only) info.ids_only = true;
if (P.object_view_ids) info.object_view_ids = true;
if (P.fresh_view_ids) info.fresh_view_ids = true;
if (fieldShutter != null || VIEWS.some(v => viewShutter(v) != null)) {
  info.shutter = r.motion_blur_shutter;
  info.view_shutter = Object.fromEntries(VIEWS.map(v => [v.name, viewShutter(v) ?? r.motion_blur_shutter]));
}
if (hasFuelInstances) info.fuel_instances = true;
if (scene.keys().includes('sample_floor_curves')) info.sample_floor_curves = true;
info.png_compression = r.image_settings.compression;
if (seqInfo?.via === 'ba.render.sequence' && P.png_compression != null)
  notes.push('png_compression is the Blender setting. Native 0.7.5 sequence PNGs still use level 15.');
if (rayPlan) info.ray_plan = rayPlan;
if (borderPx) {
  info.border_px = borderPx;
  info.raster_px = rasterPx;
}
if (P.require_optix) {
  info.cycles_settings = {};
  for (const k of ['denoiser','denoising_use_gpu','denoising_prefilter','max_bounces','diffuse_bounces',
                   'glossy_bounces','transmission_bounces','transparent_max_bounces','volume_bounces',
                   'caustics_reflective','caustics_refractive']) info.cycles_settings[k] = scene.cycles[k];
  info.unsampled = unsampled;
}
fs.write(`render_${TAG}/timing.json`, JSON.stringify(info, null, 1));
const mean = k => times.length ? Math.round(times.reduce((s, t) => s + t[k], 0) / times.length * 1000) / 1000 : null;
return {out: OUT, frames: times.length, build_s: info.scene_build_s, built, device: info.device,
        beauty_s_mean: mean('beauty_s'), id_s_mean: P.id ? mean('id_s') : null,
        views_s_mean: Object.fromEntries(VIEWS.map(v => [v.name, mean(v.name + '_s')])), notes};
})();
