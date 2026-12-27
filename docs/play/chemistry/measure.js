// Always use the source coordinates. The camera and display radii have no physical units.
export function distance(atoms, a, b) {
  return Math.hypot(...[2, 3, 4].map((axis) => atoms[a][axis] - atoms[b][axis]));
}
