// The facts box's version comes from the latest release (_data/chalkPlanner.js), never typed in by hand.
export default {
  eleventyComputed: {
    facts: (data) =>
      (data.facts || []).map((f) =>
        f.label === "Version"
          ? { ...f, value: `<a href="${data.chalkPlanner.url}">${data.chalkPlanner.version || "The latest release"}</a>` }
          : f
      ),
  },
};
