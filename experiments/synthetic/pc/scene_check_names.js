// The mesh objects ba lint should look at: everything but the crowd figures, with and without the fuel.
const all = [], robots = [];
for (const o of D.objects) {
  if (o.type !== 'MESH' || o.name.startsWith('arena_')) continue;
  all.push(o.name);
  if (!/^(fuel_|flight_)/.test(o.name)) robots.push(o.name);
}
fs.write('lint/names_all.json', JSON.stringify(all));
fs.write('lint/names_robots.json', JSON.stringify(robots));
return {all: all.length, robots_and_field: robots.length};
