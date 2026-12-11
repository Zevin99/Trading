// ─────────────────────────────────────────────────────────────────────────────
//  CONFIG — edit this file to plug in YOUR agents.
//
//  Each agent:
//    k        unique id (used by window.updateAgentState('<k>', …) and the farm poll)
//    name     display name           role      nameplate role label
//    duty     one-line description shown in the Agent Inspector
//    col/css  agent colour (0xRRGGBB for 3D, '#rrggbb' for the HUD)
//    hat      'santa' | 'elf' | 'scarf'   (festive gear)
//    home     building id where the agent works:  hq | archive | foundry | studio | tower
//    desk     which desk in that building (0-based)
//    pipeline role this agent plays in "Santa's Pipeline":
//             orchestrator | researcher | coder | writer | qa | dispatcher
//    sub/status  initial subtitle + status  ("Working" | "Thinking" | "Idle")
//
//  The first five are the Prop Farm's real agents (the same ones as the Agent Office),
//  Quinn is the MNQ desk's quant (replays/odds) and Rudy is the sleigh dispatcher.
// ─────────────────────────────────────────────────────────────────────────────
export const AGENTS = [
  { k: "jarvis", name: "Jarvis", role: "Orchestrator", duty: "Manager — coordinates the whole farm", col: 0xf59e0b, css: "#f59e0b", hat: "santa", home: "hq", desk: 0, pipeline: "orchestrator", sub: "watching the whole farm", status: "Working" },
  { k: "sam", name: "Sam", role: "Researcher", duty: "Scout — hunts Kalshi sports edges", col: 0xec4899, css: "#ec4899", hat: "elf", home: "archive", desk: 0, pipeline: "researcher", sub: "Kalshi sports scan", status: "Thinking" },
  { k: "max", name: "Max", role: "Coder", duty: "Executor — runs the MNQ eval bot", col: 0x60a5fa, css: "#60a5fa", hat: "scarf", home: "foundry", desk: 0, pipeline: "coder", sub: "MNQ eval on the sim", status: "Working" },
  { k: "mia", name: "Mia", role: "Writer", duty: "Marina — crypto paper book & reports", col: 0x2dd4bf, css: "#2dd4bf", hat: "elf", home: "studio", desk: 0, pipeline: "writer", sub: "crypto paper book", status: "Thinking" },
  { k: "iris", name: "Iris", role: "QA Reviewer", duty: "Risk / QA — guards the max-loss floors", col: 0x8b5cf6, css: "#8b5cf6", hat: "scarf", home: "hq", desk: 1, pipeline: "qa", sub: "checking the floors", status: "Working" },
  { k: "quinn", name: "Quinn", role: "Quant", duty: "Quant — replays 10,000 sessions to price the odds before a ticket goes out", col: 0xa3e635, css: "#a3e635", hat: "elf", home: "foundry", desk: 1, pipeline: "quant", sub: "replaying the tape", status: "Working" },
  { k: "rudy", name: "Rudy", role: "Dispatcher", duty: "Dispatch — loads and launches the sleigh", col: 0xef4444, css: "#ef4444", hat: "santa", home: "tower", desk: 0, pipeline: "dispatcher", sub: "sleigh on standby", status: "Working" },
];

// Standing duties: the town has NO idle time on screen. When no real task is in front of an agent it shows a routine
// chore of its role (data, evaluator, odds, risk floors, dispatch). These are LABELS ONLY - nothing is executing behind
// them (the only real work is a desk run, `mnq.py desk`, which owns its agents while it plays). No numbers in them.
// [task, building, kind]  kind "think" = at the strategy board instead of a desk.
export const DUTIES = {
  jarvis: [["reading the farm status board", "hq", "work"], ["checking the TRADING_HALTED kill switch", "hq", "work"], ["reviewing the MNQ desk log", "hq", "work"], ["setting the loss budget for the day", "hq", "think"], ["walking the plan past Iris", "hq", "work"], ["checking in at the foundry", "foundry", "work"]],
  sam: [["refreshing the 1-minute NQ bars", "archive", "work"], ["checking the tape for bad ticks and roll days", "archive", "work"], ["de-vigging today's Kalshi lines", "archive", "work"], ["cataloguing the miner's finalists", "archive", "think"], ["scanning the sports slate for edges", "archive", "work"], ["carrying the fresh bars to the foundry", "foundry", "work"]],
  max: [["re-running the setup evaluator against the miner", "foundry", "work"], ["backtesting an entry-time variant", "foundry", "work"], ["reading the strategy search log", "foundry", "work"], ["checking the MNQ eval bot's last session", "foundry", "work"], ["sketching the next opening-range plan", "foundry", "think"], ["asking Sam for a data fix", "archive", "work"]],
  quinn: [["replaying 10,000 sessions on the open plan", "foundry", "work"], ["running the random-direction control", "foundry", "work"], ["pricing the odds on the next ticket", "foundry", "work"], ["checking the holdout years", "foundry", "think"], ["comparing odds to the last real run", "foundry", "work"], ["getting the plan from Max", "foundry", "work"]],
  mia: [["updating the crypto paper book", "studio", "work"], ["drafting the daily payout report", "studio", "work"], ["watching funding rates", "studio", "work"], ["writing up the day's tickets", "studio", "think"], ["filing the paper-trade journal", "studio", "work"], ["handing the ticket to Iris", "hq", "work"]],
  iris: [["checking the trailing-drawdown floor", "hq", "work"], ["auditing stop size against the loss cap", "hq", "work"], ["logging the risk report", "hq", "work"], ["stress-testing a three-contract day", "hq", "think"], ["re-reading the payout rules", "hq", "work"], ["reviewing Mia's ticket at the studio", "studio", "work"]],
  rudy: [["loading the sleigh manifest", "tower", "work"], ["pre-flight checks on the dispatch ticket", "tower", "work"], ["re-checking the kill-switch file", "tower", "work"], ["waxing the runners and counting reindeer", "tower", "work"], ["planning tomorrow's launch window", "tower", "think"], ["collecting the ticket from Mia", "studio", "work"]],
};
export const WORK_BUILDINGS = ["hq", "archive", "foundry", "studio", "tower"];

export const SUBS = {
  jarvis: ["watching the whole farm", "holding until the payout rule hits", "nothing goes live from chat", "reviewing the morning plan"],
  quinn: ["replaying the tape", "pricing the odds", "10,000 sessions, same seed", "checking out-of-sample"],
  max: ["MNQ eval on the sim", "+$180 on the day so far", "waiting for the OTE entry", "flat into the news"],
  mia: ["crypto paper book", "no edge — staying flat", "rebalanced, flat to close", "watching funding rates"],
  sam: ["Kalshi sports scan", "+EV on an NFL under", "de-vigging the consensus", "no edge in the NBA slate"],
  iris: ["checking the floors", "all accounts inside the floor", "logging the risk report", "max-loss buffer healthy"],
  rudy: ["sleigh on standby", "checking the runners", "reindeer fed and ready"],
};

// ── world layout (x east, z south, y up; buildings' +z local axis is their FRONT) ──
export const ISLAND = { R: 52, flatR: 44 };
export const PLAZA = { x: 0, z: 2, r: 8.5 };
export const POND = { x: -27, z: 19, rx: 8.5, rz: 6.5 };
export const FIREPIT = { x: -4.4, z: -2.8 };
export const TREE_POS = { x: 0, z: 2 };

export const BUILDINGS = {
  hq:      { name: "North Pole HQ",          x: 0,   z: -25, rot: 0,             w: 22, d: 13 },
  archive: { name: "Archive & Lore Library", x: -28, z: -6,  rot: Math.PI / 2,   w: 13, d: 10 },
  foundry: { name: "Toy / Code Foundry",     x: 27,  z: -17, rot: -Math.PI / 2,  w: 13, d: 10 },
  studio:  { name: "Design & Wrapping Studio", x: 27, z: -1, rot: -Math.PI / 2,  w: 13, d: 10 },
  cafe:    { name: "Cocoa Café",             x: 19,  z: 21,  rot: -Math.PI / 2,  w: 10, d: 8 },
  tower:   { name: "Sleigh Dispatch Tower",  x: 0,   z: 31,  rot: Math.PI,       w: 9,  d: 9 },
};

// shoveled brick walkways (world xz polylines)
export const PATHS = [
  [[0, -6.4], [0, -15.9]],                              // plaza → HQ
  [[-8.3, 1], [-14, -6], [-20.4, -6]],                  // plaza → Archive
  [[8.2, 0], [14, -6], [14, -17], [19.4, -17]],         // plaza → Foundry
  [[8.4, 3], [14, -1], [19.4, -1]],                     // plaza → Studio
  [[19.4, -1], [19.4, 10.2]],                           // Studio → QA pad
  [[8.3, 5], [10.6, 12.5], [12.4, 21]],                 // plaza → Café
  [[0, 10.4], [0, 23.9]],                               // plaza → Dispatch Tower
  [[-6.2, 8], [-12, 12.5], [-18, 16.6]],                // plaza → pond
];
export const PATH_HALF_W = 1.35;

// Gift conveyor: Foundry hatch → belt along the façade → an overpass wrapping gantry above the
// Studio's walkway → QA pad. (world coords; y is belt height; the belt rises over the Studio door path)
export const CONVEYOR = {
  x: 21.2,
  pts: [ // [x, y, z]
    [30.0, 1.05, -12.5], [22.0, 1.05, -12.5], [21.2, 1.05, -12.5], [21.2, 1.05, -6.4], [21.2, 3.0, -3.2],
    [21.2, 3.0, 1.2], [21.2, 1.05, 4.4], [21.2, 1.05, 8.8], [21.2, 1.05, 10.4],
  ],
  wrapZ: -1.0,        // the gift pauses here under the gantry to get its bow
  qaPad: { x: 21.2, z: 10.4 },
};

export const CAMERA_PRESETS = {
  overview: { label: "Overview",      pos: [66, 56, 84],   target: [0, -2, 0] },
  hq:       { label: "North Pole HQ", pos: [5, 21, -2],    target: [0, 1.5, -23] },
  square:   { label: "Town Square",   pos: [17, 14, 24],   target: [0, 2.2, 1] },
  foundry:  { label: "Foundry",       pos: [8, 18, 0],     target: [26, 2, -14] },
  archive:  { label: "Archive",       pos: [-10, 17, 10],  target: [-27, 1.5, -6] },
  studio:   { label: "Studio",        pos: [9, 17, 15],    target: [26, 2, 0] },
  cafe:     { label: "Café",          pos: [2, 14, 35],    target: [16, 1, 20] },
  tower:    { label: "Sleigh Tower",  pos: [-17, 20, 14],  target: [0, 8, 30] },
  pond:     { label: "Pond",          pos: [-8, 15, 32],   target: [-25, 0, 18] },
};
// director shots used by the Holiday Workflow (not listed in the dock)
export const SHOTS = {
  belt:   { pos: [8, 17, -10], target: [23, 1.5, -5] },     // gift rides the belt Foundry → Studio gantry
  wrap:   { pos: [7, 13, 4],   target: [21.5, 2.2, -1] },   // wrapping station
  qa:     { pos: [5, 14, 20],  target: [20.5, 1.2, 9.5] },   // QA scanner pad
  deck:   { pos: [-15, 24, 22], target: [0.5, 13.5, 30.5] }, // loading the sleigh
  launch: { pos: [48, 34, 58],  target: [0, 18, 6] },        // wide shot for the fireworks
};
