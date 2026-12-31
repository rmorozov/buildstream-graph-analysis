// `UX-4650`: the parts of the page in the order it reads, the question each answers and the sections it holds.

export const CHAPTERS = [
  {
    id: "decide",
    title: "What should I do?",
    // `UX-207`'s first screen, plus the diagnosis that justifies it.
    // `UX-372` put `readers` directly after the decision panel whose
    // picker narrows it; `UX-822` (styleguide §5b) took the section
    // back out - the picker already says the five labels, in the
    // header, and `readers` is `sections.js`'s `DRAWN_ELSEWHERE` now.
    // Ahead of `findings` because `UX-285`'s geometry - nothing but
    // the diagnosis between the findings and the blast control -
    // is a claim about what sits *after* them.
    sections: ["decision", "findings", "headline"],
  },
  {
    id: "change",
    title: "What if I change this?",
    // The queries rather than the measurements: what one edit rebuilds
    // (`UX-172`), what fixing a set would be worth (`UX-219`), and the
    // questions to ask the timeline once you leave this page.
    // `UX-285` put the blast control next to `findings`; a chapter
    // boundary is where that belongs, one heading below it.
    // `UX-348`: `blast-offline` is gone - the export draws the same
    // `blast` section, with the command instead of the search box.
    // `UX-414`: `restructuring` is a list of dependency edges nothing
    // ever read - the answer to "what if I change this" written as
    // edges to delete rather than as a query to run. `UX-407`
    // published it and it landed in "Everything else", because the
    // chapters guard's fixture is a single-plane run and this section
    // only exists when Plane 2 is present.
    sections: ["rebuilds", "findings-change", "resource_blast", "blast", "blast-tree", "restructuring",
               "perfetto-questions"],
  },
  {
    id: "compare",
    title: "What changed since last time?",
    // Only rendered when there is something to compare against, so the
    // chapter is absent on a first run rather than empty.
    sections: ["culprits", "band", "rebuilt-for-nothing", "store-trend"],
  },
  {
    id: "time",
    title: "Where did the time go?",
    // `UX-344`: the tables `signals` held that are about *time* rather
    // than about an element - each its own section since the namespace
    // was lifted, and each named here rather than left to its rail,
    // because "act" reaches this chapter and "prove" does not.
    sections: ["overview", "attribution", "attribution_hints",
               // `UX-4490`: a block that repeats a drawing stands under it, `TWINS`.
               "critical-path-drawn", "critical_path_detail",
               // `UX-414`, `UX-4631`: where the time went *inside* the elements, one program a row.
               "binary_cost", "cpu_time", "findings-time", "horizon",
               "optimization_horizon", "joint_saving", "latent_heavies",
               "cache", "fetch_build_overlap", "wall_clock_share_us", "task_durations_us",
               "element_duration_distribution", "pipeline_overhead"],
  },
  {
    id: "machine",
    title: "Was the machine used well?",
    // `UX-275` published `capacity_recommendation` into this document,
    // and an unchaptered section is one the guard reddens on - which is
    // what put it here rather than at the foot of the page under
    // "Everything else".
    // UX-1254, `UX-4622`: the builders first, with the sizing card under them - the chapter's answer for an agent's operator.
    sections: ["capacity_recommendation", "agent_sizing", "findings-machine", "occupancy", "utilisation", "floors", "capacity_verdict",
               // `UX-344`: how much was runnable and not running is a
               // fact about the machine, not about an element - the one
               // lifted table whose rail points at the wrong chapter.
               "ready_queue",
               // `UX-676`: the same chapter's question asked in cores
               // rather than job slots, and the two populations of
               // window that answer it. Here and not in "investigate":
               // "were the cores the binding resource" *is* "was the
               // machine used well", and splitting the two would put
               // the verdict and its evidence in different chapters.
               "utilization_envelope", "underutilized_intervals",
               "overcommitted_intervals",
               // UX-847: the pool's own record - "was the machine used
               // well" is what tokens idle/starved answer; `act` rail
               // alone would route it to "Where did the time go?"
               // instead, beside attribution categories it is not one of.
               "jobserver"],
  },
  {
    id: "elements",
    title: "Which elements, and how do they connect?",
    // `UX-344`: `structural`'s nine tables, and the element population
    // itself. The namespace was one section holding nine; these are the
    // nine, in the order the document publishes them.
    sections: ["elements", "graph_metrics", "findings-elements", "graph_summary", "bottleneck",
               "parallelism", "sensitivity", "deferrability",
               "batch_opportunities", "consolidation_candidates",
               "serialization_point_risks", "leaf_analysis",
               "blast_radius_distribution",
               // `UX-681`: the blast distribution's mirror, in the
               // chapter that already holds it - same question, other
               // direction.
               "fan_in_distribution", "element_join"],
    // `UX-216`'s one section per element, and `UX-278`'s built on
    // demand: there is one per element the report names, so they are
    // matched by prefix rather than listed.
    prefix: "element-",
  },
  {
    id: "believe",
    title: "How much of this can I believe?",
    sections: ["confidence", "findings-believe", "violations", "evidence", "timestamp_agreement",
               // `UX-344`: every claim's chain, published once. It is
               // this chapter's question by construction.
               "provenance",
               "plane2_coverage", "element_join_coverage",
               // `UX-4635`: which run it is, and on what, is what its trust rests on; `UX-344`: `document_shape` is a fact about the document.
               "summary", "run_instance", "producer", "document_shape"],
  },
];

// Where a section the table does not name goes, by its published
// `bga:rail`. The contract still places it: a payload key added later
// lands in the chapter its rail already says it belongs to.
export const RAIL_CHAPTER = {
  decide: "decide",
  act: "time",
  investigate: "elements",
  prove: "believe",
  raw: "believe",
};

// The last chapter, for a section with no entry and no rail. It is not
// a hiding place: `test_the_report_has_chapters` asserts it is empty on
// both runs, so a section that lands here reddens a guard rather than
// disappearing into a bucket.
//
// `UX-414`: "both runs" used to mean two boots of the *same*
// single-plane fixture, which is no runs at all for a section that
// only exists when Plane 2 is present. It is the single-plane and the
// two-plane export now. And the fallback is only half the question -
// a section with a `bga:rail` always has *a* chapter, so being under
// the wrong heading is invisible here; that is asserted by name.
export const UNCHAPTERED = { id: "more", title: "Everything else" };
