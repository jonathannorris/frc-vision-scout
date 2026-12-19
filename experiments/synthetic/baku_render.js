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
//         id_engine (the engine): 'BLENDER_WORKBENCH' draws the ID mask with flat object colours instead of Cycles,
//           0.05 s a mask against 0.38 s on an RTX 4090; use it with order 'sequence' or 'pass' (the engine is
//           switched once per pass)
//         cad (true; false builds without the job's CAD field)   cad_join (true: one object, so a clip's passes stay cheap)
//         exposure in stops (-3: with the job's nine 9 kW lights this gives the real Waterloo picture's mean
//         brightness, 0.45 against 0.42, measured 12 Dec 2026)
//
// A params.json in the job folder is read too (the command line wins); it saves shell quoting.
//         views (true): also render the job's other cameras (job.views: the broadcast's two bottom views), beauty
//           pass only, Cycles only, as <name>_<i>.png; view_percentage sets their size (default: percentage)
// Writes <job_dir>/render_<tag>/beauty_<i>.png, id_<i>.png and timing.json, the layout finish.py reads.
// Knows nothing about the game: it draws the boxes, quads, balls, texts, lights and camera the job lists.

const P = Object.assign({engine: 'CYCLES', samples: 16, device: 'CPU', lens: 'pinhole', mode: 'full', blur: true, id: true,
                         denoise: true, frames: null, percentage: 100, persistent: false, direct: false, order: 'frame', via: 'baku', hub_off: null, tag: null, open: null, save: true, exposure: -3, cycles: {},
                         cad: true, cad_join: true, cad_probe: false, cad_twin: false, cad_split: false},
                        fs.exists('params.json') ? JSON.parse(fs.read('params.json')) : {}, params);
if (!P.job_dir) throw new Error('params.job_dir (absolute path of the job folder) is required');
const JOB = JSON.parse(fs.read('job.json'));
for (const [k, v] of Object.entries(P.materials ?? {})) JOB.materials[k] = {...JOB.materials[k], ...v};   // try a surface without rebuilding the job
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
  if (spec.carpet) {                     // carpet: large soft patches and a fine speckle in the colour, pile as a bump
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
    nt.links.new(math('MAXIMUM', math('ADD', math('MULTIPLY', fac, 5.0), -1.5), 0.25), hsv.inputs.get('Value'));
    nt.links.new(hsv.outputs.get('Color'), b.inputs.get('Base Color'));
    const bump = nt.nodes.new('ShaderNodeBump');
    bump.inputs.get('Strength').default_value = 0.35;
    bump.inputs.get('Distance').default_value = 0.004;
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

function imageMaterial(name, path) {
  const m = D.materials.new(name);
  const [nt, b] = principled(m);
  const tex = nt.nodes.new('ShaderNodeTexImage');
  tex.image = D.images.load(path);
  tex.interpolation = /\/tag\d+\.png$/.test(path) ? 'Closest' : 'Linear';   // tags stay crisp; printed graphics are smoothed
  nt.links.new(tex.outputs.get('Color'), b.inputs.get('Base Color'));
  b.inputs.get('Roughness').default_value = 0.6;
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
  let obs = meshes;
  if (P.cad_join && meshes.length > 1) {
    // One mesh for the field, and with cad_split a second small one for the parts that give off light: Cycles lists
    // light-giving triangles afresh every frame by going through every triangle of any mesh that has such a surface.
    const groups = P.cad_split ? [['cad_field', meshes.filter(o => !glowing.has(o))], ['cad_lights', meshes.filter(o => glowing.has(o))]]
                               : [['cad_field', meshes]];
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

function build() {
  const scene = C.scene, col = scene.collection;
  const MATS = {};
  for (const [n, s] of Object.entries(JOB.materials)) MATS[n] = makeMaterial(n, s);
  for (const [n, c] of Object.entries(JOB.id_colors)) flatMaterial('id_' + n, c);
  flatMaterial('id_none', [0, 0, 0]);

  const cubeVerts = [];
  for (const x of [-.5, .5]) for (const y of [-.5, .5]) for (const z of [-.5, .5]) cubeVerts.push([x, y, z]);
  const cube = meshFrom('unit_cube', cubeVerts, [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]]);
  const sphere = sphereMesh();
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
  function addQuad(name, corners, mat, role, idkey) {
    const m = meshFrom(name, corners, [[3, 2, 1, 0]]);        // bl, br, tr, tl: counter-clockwise from the front
    const uv = m.uv_layers.new({name: 'uv'});
    const uvs = [[0, 0], [1, 0], [1, 1], [0, 1]];
    for (let i = 0; i < 4; i++) uv.data[i].uv = uvs[i];
    const ob = D.objects.new(name, m);
    col.objects.link(ob);
    register(ob, role, idkey ?? null, mat);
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
    register(ob, role, idkey, MATS[mat]);
    // opts.camera_only: seen by cameras but by no other ray, so it neither lights nor shades the rest (the hall
    // around the field, which only the bottom views look at)
    if (opts.views_only) ob['views_only'] = 1;     // drawn only in the job's other views (hidden while the field view renders)
    if (opts.camera_only) for (const k of ['visible_diffuse', 'visible_glossy', 'visible_transmission', 'visible_volume_scatter', 'visible_shadow']) attempt('camera_only ' + k, () => { ob[k] = false; });
    if (opts.instance) {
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

  const cadInfo = JOB.cad && P.cad ? importCad(JOB.cad, col, MATS) : null;
  for (const s of JOB.static) {
    if (s.kind === 'box') addBox(s.name, s.loc, s.size, s.yaw ?? 0.0, s.mat, s.role);
    else if (s.kind === 'quad') addQuad(s.name, s.corners, s.image ? imageMaterial(s.name, `${P.job_dir}/tags/${s.image}`) : MATS[s.mat], s.role, s.idkey);
    else if (s.kind === 'mesh') addMesh(s.name, s.verts, s.faces, s.mat, s.role, null, null, s);
    else if (s.kind === 'ball') addBall(s.name, s.loc, s.r, s.mat, s.role, 'none');
    else if (s.kind === 'text') addText(s.name, s.body, s.height, s.matrix, s.mat, s.role, null, null);
  }
  const fb = JOB.floor_balls;
  fb.points.forEach((p, i) => addBall(`fuel_${i}`, p, fb.r, fb.mat, 'ball'));
  const DYN = {};
  for (const r of JOB.robots) {
    const root = D.objects.new(r.name, null);
    col.objects.link(root);
    DYN[r.name] = root;
    r.parts.forEach((p, i) => {
      const nm = `${r.name}_${i}`;
      if (p.kind === 'box') addBox(nm, p.loc, p.size, 0.0, p.mat, 'robot', r.name, root);
      else if (p.kind === 'ball') addBall(nm, p.loc, p.r, p.mat, 'robot', r.name, root);
      else if (p.kind === 'text') addText(nm, p.body, p.height, p.matrix, p.mat, 'robot', r.name, root, p.bold);
      else if (p.kind === 'mesh') addMesh(nm, p.verts, p.faces, p.mat, 'robot', r.name, root, {smooth: p.smooth});
    });
  }
  for (const b of JOB.flight_balls) DYN[b.name] = addBall(b.name, [0, 0, -5], b.r, b.mat, 'ball');
  // people's moving pieces (job.movers): a mesh with several surfaces and its own place and turn at chosen frames,
  // straight lines between them. Each has a second user far below the floor, as addMesh's instance does, so Cycles
  // keeps one search structure per piece and only moves it. In the mask pass they are black, like the still venue.
  let moverKeys = 0, moverDev = null;
  for (const mv of JOB.movers ?? []) {
    const m = meshFrom(mv.name, mv.verts, mv.faces);             // comes with one surface slot
    for (let i = 1; i < mv.mats.length; i++) m.materials.append(null);
    m.polygons.foreach_set('material_index', mv.fmat);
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
    const ob = mk(mv.name);
    const twin = mk(mv.name + '_twin');
    twin.location = [0, 0, -500];
    twin.scale = [0.0001, 0.0001, 0.0001];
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
    for (const kd of mv.kids ?? []) addText(kd.name, kd.body, kd.height, kd.matrix, kd.mat, mv.role, null, ob);
  }
  if (moverDev !== null && moverDev > 0.002) notes.push(`people's keys do not run straight between frames: ${moverDev.toFixed(4)} m off at a midpoint`);
  // floor fuel that moves: keys [frame, x, y] written in bulk (a key on every frame of motion, so curve shape is moot);
  // jobs built with the fuel on the bumps (job.fuel_floor "bumps") key the height too: [frame, x, y, z]
  let movers = 0;
  for (const [i, ks] of Object.entries(fb.tracks ?? {})) {
    const ob = D.objects.get(`fuel_${i}`);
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
    }
    movers++;
  }

  JOB.lights.forEach((l, i) => {
    const ld = D.lights.new(`light_${i}`, 'AREA');
    ld.size = l.size;
    ld.energy = l.power;
    ld.color = l.color;
    const lo = D.objects.new(`light_${i}`, ld);
    lo.location = l.loc;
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
    curve('rotation_euler', 0, r => r[6] ?? 0.0);
    curve('rotation_euler', 1, r => r[5] ?? 0.0);
    curve('rotation_euler', 2, r => r[4]);
    nkeys += n;
  }
  for (const [name, ks] of (P.bulk_keys ? [] : Object.entries(JOB.keys))) {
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
    vd.clip_start = 0.05;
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
  await ba.session.reset({width: RES[0], height: RES[1], fps: Math.round(JOB.fps)});
  built = build();
  if (P.save) await ba.session.save({path: `${P.job_dir}/scene.blend`});
}
const build_s = (now() - T0) / 1000;

// ------------------------------------------------------------------------------------------------ render
const scene = C.scene, r = scene.render;
const OBJS = Array.from(D.objects).filter(o => o.keys().includes('role'));
const CADOBJS = OBJS.filter(o => o.keys().includes('mats')).map(o => [o, JSON.parse(o['mats'])]);   // several slots each
const SINGLE = OBJS.filter(o => !o.keys().includes('mats'));
const LIGHTS = Array.from(D.objects).filter(o => o.type === 'LIGHT');
const bgNode = scene.world.node_tree.nodes.get('Background');
const composite = P.mode === 'composite';
const VISIBLE = {};
for (const [n, v] of Object.entries(JOB.visible)) VISIBLE[n] = new Set(v);
const FLIGHT = JOB.flight_balls.map(b => D.objects.get(b.name));
// floor fuel a robot drove over is gone from that frame on: floor_balls.gone_at[i] is a blender frame or null
const GONE = (JOB.floor_balls.gone_at ?? []).map((g, i) => [g, D.objects.get(`fuel_${i}`)]).filter(e => e[0] !== null);

function setPass(idPass) {
  r.film_transparent = composite && !idPass;
  r.image_settings.color_mode = r.film_transparent ? 'RGBA' : 'RGB';
  r.use_motion_blur = P.blur && !idPass;
  scene.view_settings.view_transform = idPass ? 'Raw' : 'Standard';   // id colours must come out as written
  scene.view_settings.exposure = idPass ? 0 : P.exposure;
  for (const ob of SINGLE) {
    ob.material_slots[0].material = D.materials.get(idPass ? 'id_' + ob['idkey'] : ob['mat']);
    ob.is_holdout = composite && !idPass && (ob['role'] === 'field' || ob['role'] === 'venue');
  }
  for (const [ob, mats] of CADOBJS) {
    const none = D.materials.get('id_none');
    mats.forEach((n, i) => { ob.material_slots[i].material = idPass ? none : (n ? D.materials.get(n) : null); });
    ob.is_holdout = composite && !idPass;
  }
  bgNode.inputs.get('Strength').default_value = idPass ? 0.0 : JOB.world.strength;
  for (const o of LIGHTS) o.hide_render = idPass;
  const want = idPass ? (P.id_engine ?? P.engine) : P.engine;      // the mask can be drawn by a cheaper engine (id_engine)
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
    cy.pixel_filter_type = idPass ? 'BOX' : 'BLACKMAN_HARRIS';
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
// frame_range [a, b) lets a long clip be rendered in several runs: one run holds at most 2,000,000 live script
// objects in Baku, which a 3.5 MP frame of this scene reaches after about 286 frames.
const todo = P.frames ?? frames.map((_, i) => i).filter(i => !P.frame_range || (i >= P.frame_range[0] && i < P.frame_range[1]));
const times = [];
let device = null;
const pad = i => String(i).padStart(5, '0');
// What changes from frame to frame besides the keyframed motion. Returns which hubs are lit.
function applyFrame(i, idPass) {
  const bf = frames[i];
  scene.frame_set(bf);
  if (!KEYED) for (const ob of FLIGHT) ob.hide_render = !(VISIBLE[ob.name]?.has(bf));
  // A hub's lights are on only while it is active: JOB.hub_lights.off lists the frames each one is dark
  // (P.hub_off: ["red"] or ["blue"] forces one dark, to look at the dark state).
  const lit = {};
  if (JOB.hub_lights) {
    for (const [al, names] of Object.entries(JOB.hub_lights.mats)) {
      const dark = P.hub_off ? P.hub_off.includes(al) : JOB.hub_lights.off[al].includes(bf);
      lit[al] = !dark;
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
let KEYED = false;
// For an animation render nothing can be set by script between frames, so what appears and disappears is keyed:
// balls in flight (seen only while flying) and floor fuel a robot drove over (gone from then on).
function keyVisibility() {
  let n = 0;
  const first = frames[0];
  for (const ob of FLIGHT) {
    const vis = VISIBLE[ob.name] ?? new Set();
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
// What a script still has to set by hand at a frame: the timer's digits and which hubs are lit.
function stateOf(i) {
  const bf = frames[i];
  const text = Object.entries(JOB.dynamic_text ?? {}).map(([, by]) => by[bf] ?? null);
  const hubs = JOB.hub_lights ? Object.keys(JOB.hub_lights.mats).map(al => P.hub_off ? P.hub_off.includes(al) : JOB.hub_lights.off[al].includes(bf)) : [];
  return JSON.stringify([text, hubs]);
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
// The job's other cameras (the broadcast's bottom views): the same frames, beauty pass only.
const VIEWS = (P.views === false || P.engine !== 'CYCLES') ? [] : (JOB.views ?? []).filter(v => D.objects.get('cam_' + v.name));
const VIEW_PCT = P.view_percentage ?? P.percentage;
// What only those views show (the hall beyond the field camera's picture) stays hidden for the field view's passes.
const HALL = Array.from(D.objects).filter(o => o['views_only']);
for (const o of HALL) o.hide_render = true;
function setView(v) {                       // call after setPass; returns the function that puts the field camera back
  const keep = [scene.camera, r.resolution_x, r.resolution_y, r.resolution_percentage, r.pixel_aspect_x, r.pixel_aspect_y];
  scene.camera = D.objects.get('cam_' + v.name);
  r.resolution_x = v.lens.render_size[0];
  r.resolution_y = v.lens.render_size[1];
  r.resolution_percentage = VIEW_PCT;
  r.pixel_aspect_x = v.lens.pixel_aspect[0];
  r.pixel_aspect_y = v.lens.pixel_aspect[1];
  for (const o of HALL) o.hide_render = false;
  // view_samples (unset: the picture's samples): the views' own sample count; takes effect where the scene's settings
  // are used as they stand (order 'sequence', or direct)
  const keepSamples = scene.cycles.samples;
  if (P.view_samples) scene.cycles.samples = P.view_samples;
  return () => {
    if (P.view_samples) scene.cycles.samples = keepSamples;
    [scene.camera, r.resolution_x, r.resolution_y, r.resolution_percentage, r.pixel_aspect_x, r.pixel_aspect_y] = keep;
    for (const o of HALL) o.hide_render = true;
  };
}
async function renderView(i, v) {
  const rec = RECS[i] ??= {index: i, blender_frame: frames[i]};
  applyFrame(i, false);
  const t = now();
  const path = `${OUT}/${v.name}_${pad(i)}.png`;
  if (P.direct || P.via === 'ops') {
    r.filepath = path;
    bpy.ops.render.render({write_still: true});
  } else {
    await ba.render.frame({path, preset: 'scene', engine: P.engine, samples: P.samples, percentage: VIEW_PCT, device: P.device});
  }
  rec[v.name + '_s'] = Math.round(now() - t) / 1000;
}
async function renderViews() {
  for (const v of VIEWS) {
    setPass(false);
    const back = setView(v);
    for (const i of todo) await renderView(i, v);
    back();
  }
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
const kinds = P.field === false ? [] : P.id ? ['beauty', 'id'] : ['beauty'];
let seqInfo = null;
if (P.order === 'sequence') {
  // Every beauty picture, then every ID picture, each as animation renders: Blender keeps its evaluated scene and
  // Cycles its loaded data from frame to frame, which one render call per frame does not (measured: the CAD field
  // cost 0.43 s on every call, even with nothing changed). A run of frames ends where the script has to change
  // something by hand (the timer's digits, a hub's lights), so about once a second.
  if (P.engine !== 'CYCLES') throw new Error("order 'sequence' is for Cycles");
  P.direct = true;
  P.persistent = P.seq_persistent ?? true;   // seq_persistent (true): false lets Cycles load the scene afresh each frame
  const keys = keyVisibility();
  const runs = [];
  for (const i of todo) {
    const last = runs[runs.length - 1];
    const sig = stateOf(i);
    if (last && last.sig === sig && frames[i] === frames[last.items[last.items.length - 1]] + 1 && last.items.length < (P.run_frames ?? 1000)) last.items.push(i);
    else runs.push({sig, items: [i]});
  }
  const keep = [scene.frame_start, scene.frame_end, r.filepath];
  // One run of frames as one animation render. Baku 0.5 lets a script call Blender's own operator, which writes
  // <name>_b<blender frame>.png. Baku 0.6 refuses that call ("Use ba.render.frame or ba.render.sequence"), so there
  // the run goes through ba.render.sequence, which writes <name>/frame_<blender frame>.png. finish.py reads both.
  // seq_via: 'auto' (try the operator, fall back), 'ops', or 'baku'.
  let seqVia = P.seq_via ?? 'auto';
  const seqDevices = new Set();
  const renderRun = async (name, a, b) => {
    if (seqVia !== 'baku') {
      r.filepath = `${OUT}/${name}_b#####`;                       // named by Blender frame; finish.py renames to the index
      try { bpy.ops.render.render({animation: true}); return; }
      catch (e) {
        if (seqVia === 'ops' || !/ba\.render/.test(String(e))) throw e;
        seqVia = 'baku';
        notes.push(`animation renders go through ba.render.sequence: ${String(e).slice(0, 120)}`);
      }
    }
    const res = await ba.render.sequence({out_dir: `${OUT}/${name}`, frame_start: a, frame_end: b, chunk_size: b - a + 1,
                                          device: r.engine === 'CYCLES' ? P.device : 'AUTO'});
    seqDevices.add(`${res.engine ?? r.engine}:${res.device}`);
    for (const w of (res.warnings ?? []).slice(0, 3)) if (notes.length < 40) notes.push(`${name} ${a}-${b}: ${String(w).slice(0, 160)}`);
  };
  for (const kind of kinds) {
    const idPass = kind === 'id';
    setPass(idPass);
    for (const run of runs) {
      const lit = applyFrame(run.items[0], idPass);
      scene.frame_start = frames[run.items[0]];
      scene.frame_end = frames[run.items[run.items.length - 1]];
      const t = now();
      await renderRun(kind, scene.frame_start, scene.frame_end);
      const each = Math.round((now() - t) / run.items.length) / 1000;
      for (const i of run.items) {
        const rec = RECS[i] ??= {index: i, blender_frame: frames[i]};
        rec[kind + '_s'] = each;
        if (!idPass) rec.hub_lights = lit;
      }
    }
  }
  for (const v of VIEWS) {
    setPass(false);
    const back = setView(v);
    for (const run of runs) {
      applyFrame(run.items[0], false);
      scene.frame_start = frames[run.items[0]];
      scene.frame_end = frames[run.items[run.items.length - 1]];
      const t = now();
      await renderRun(v.name, scene.frame_start, scene.frame_end);
      const each = Math.round((now() - t) / run.items.length) / 1000;
      for (const i of run.items) (RECS[i] ??= {index: i, blender_frame: frames[i]})[v.name + '_s'] = each;
    }
    back();
  }
  [scene.frame_start, scene.frame_end, r.filepath] = keep;
  device = P.device;
  seqInfo = {runs: runs.length, visibility_keys: keys, named_by: 'blender_frame', via: seqVia === 'baku' ? 'ba.render.sequence' : 'bpy.ops.render.render',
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
for (const i of todo) times.push(RECS[i]);
setPass(false);

const scale = P.percentage / 100;
const info = {tag: TAG, engine: P.engine, device: device ?? P.device, samples: P.samples, lens: P.lens, mode: P.mode,
              motion_blur: P.blur, denoise: P.denoise, exposure: P.exposure, resolution: [Math.round(RES[0] * scale), Math.round(RES[1] * scale)],
              crop: P.lens === 'pinhole' ? null : lensPlan.crop, scale, blender: 'Baku 5.3', scene_build_s: Math.round(build_s * 100) / 100,
              built, sequence: seqInfo, order: P.order, views: VIEWS.map(v => v.name), view_scale: VIEW_PCT / 100, frames: times, total_s: Math.round(now() - T0) / 1000, notes};
fs.write(`render_${TAG}/timing.json`, JSON.stringify(info, null, 1));
const mean = k => times.length ? Math.round(times.reduce((s, t) => s + t[k], 0) / times.length * 1000) / 1000 : null;
return {out: OUT, frames: times.length, build_s: info.scene_build_s, built, device: info.device,
        beauty_s_mean: mean('beauty_s'), id_s_mean: P.id ? mean('id_s') : null,
        views_s_mean: Object.fromEntries(VIEWS.map(v => [v.name, mean(v.name + '_s')])), notes};
