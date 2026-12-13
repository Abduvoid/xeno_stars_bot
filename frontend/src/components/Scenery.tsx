/**
 * The winter night behind the whole app: one still picture (≈45 KB) on a fixed layer, painted once.
 * It is rendered by scripts/render_winter_backdrop.py, so it is our own artwork.
 */
export function Scenery() {
  return <div aria-hidden className="scenery" />;
}
