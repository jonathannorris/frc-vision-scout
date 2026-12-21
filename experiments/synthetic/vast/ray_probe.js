// Return the asynchronous result to Baku. This also lets Node check the script as CommonJS.
return (async () => {
// Empty-scene check of the actual rays traced by Cycles. The world returns
// a linear encoding of the incoming unit vector. There are no scene assets.
// The caller supplies a plan, the camera pose and a new output path.
// Set native_optix on 0.7.5 to check the actual render result instead.
const q = params.plan, [w,h] = q.size;
await ba.session.reset({width:w, height:h, fps:30});
const sc = C.scene, r = sc.render;
const pref = C.preferences.addons.get('cycles').preferences;
const gpu = {backend:pref.compute_device_type, devices:Array.from(pref.devices).map(d => [d.name,d.type,d.use])};
if (!params.native_optix && (gpu.backend !== 'OPTIX' || gpu.devices.filter(d => d[2]).map(d => d[1]).join() !== 'OPTIX'))
  throw new Error('Expected OptiX only ' + JSON.stringify(gpu));
for (const o of Array.from(D.objects)) o.hide_render = true;
const lens = D.cameras.new('sensor');
const ob = D.objects.new('sensor',lens);
sc.collection.objects.link(ob);
ob.matrix_world = Matrix(q.matrix ?? params.pose);
sc.camera = ob;
lens.sensor_fit = 'HORIZONTAL';
lens.sensor_width = 36;
lens.type = q.type;
if (q.type === 'PANO') {
  lens.panorama_type = 'FISHEYE_LENS_POLYNOMIAL';
  lens.fisheye_fov = q.fov;
  q.polynomial.forEach((v,i) => { lens['fisheye_polynomial_k'+i] = v; });
} else {
  lens.lens = q.lens;
  [lens.shift_x,lens.shift_y] = q.shift;
}
const world = D.worlds.new('ray directions');
try { world.use_nodes = true; } catch (_) {}
const tree = world.node_tree;
tree.nodes.clear();
const node = kind => tree.nodes.new('ShaderNode'+kind);
const geometry = node('NewGeometry');
const remap = node('VectorMath');
remap.operation = 'MULTIPLY_ADD';
remap.inputs[1].default_value = [.25,.25,.25];
remap.inputs[2].default_value = [.5,.5,.5];
tree.links.new(geometry.outputs.get('Incoming'),remap.inputs[0]);
const bg = node('Background');
bg.inputs.get('Strength').default_value = 1;
tree.links.new(remap.outputs[0],bg.inputs.get('Color'));
tree.links.new(bg.outputs[0],node('OutputWorld').inputs.get('Surface'));
sc.world = world;
r.engine = 'CYCLES';
sc.cycles.device = 'GPU';
sc.cycles.samples = params.samples ?? 64;
sc.cycles.use_denoising = sc.cycles.use_adaptive_sampling = false;
// BOX samples the whole pixel. A narrow, symmetric filter isolates its centre.
sc.cycles.pixel_filter_type = params.filter ?? 'BLACKMAN_HARRIS';
sc.cycles.filter_width = 0.01;
r.resolution_x = w;
r.resolution_y = h;
r.resolution_percentage = 100;
if (q.border) {
  const [x,y,u,v] = q.border;
  const edge = (i,n) => i === 0 ? 0 : Math.min(1,(i+.125)/n);
  r.use_crop_to_border = true;
  r.border_min_x = edge(x,w);
  r.border_max_x = edge(u,w);
  r.border_min_y = edge(h-v,h);
  r.border_max_y = edge(h-y,h);
  r.use_border = true;
}
r.image_settings.file_format = 'OPEN_EXR';
r.image_settings.color_mode = 'RGB';
r.image_settings.color_depth = '32';
r.image_settings.exr_codec = 'NONE';
r.filepath = params.path;
gpu.render = sc.cycles.device;
if (gpu.render !== 'GPU') throw new Error('GPU required');
if (params.native_optix) {
  const result = await ba.render.frame({path:params.path, device:'GPU', file_format:'OPEN_EXR', attach:'none'});
  if (result.device !== 'OPTIX') throw new Error('Expected OptiX, got ' + result.device);
  gpu.backend = result.device;
} else {
  bpy.ops.render.render({write_still:true});
}
return {gpu,plan:q,samples:sc.cycles.samples,filter:sc.cycles.pixel_filter_type,filter_width:sc.cycles.filter_width,path:r.filepath};
})();
