// Family Chalk Planner's latest release, read from GitHub when the site is built (so the project page
// never shows an old version by hand). The Pages workflow passes its GITHUB_TOKEN so the request isn't
// limited; if GitHub can't be reached the build still works, and the page links to the latest release.
const REPO = "joshua-d-miller/family-chalk-planner";

export default async function () {
  try {
    const headers = { Accept: "application/vnd.github+json", "User-Agent": "joshua-d-miller.com build" };
    if (process.env.GITHUB_TOKEN) headers.Authorization = `Bearer ${process.env.GITHUB_TOKEN}`;
    const r = await fetch(`https://api.github.com/repos/${REPO}/releases/latest`, { headers });
    if (!r.ok) throw new Error(`GitHub said ${r.status}`);
    const rel = await r.json();
    return { version: String(rel.tag_name || "").replace(/^v/, "") || null, url: rel.html_url };
  } catch (e) {
    console.warn(`[chalkPlanner] couldn't read the latest release (${e.message}): linking to it instead`);
    return { version: null, url: `https://github.com/${REPO}/releases/latest` };
  }
}
