// "Run Holiday Workflow" — Santa's Pipeline.
//   1 Orchestrator dispatches a task from HQ        2 Researcher gathers context at the Archive
//   3 Coder + Writer collaborate (gift on the belt)  4 QA inspects it with a green check-beam
//   5 Dispatcher loads the sleigh → launch + fireworks
// Written as plain async steps over a *simulation clock*, so the 1x / 2x / 5x speed switch affects
// walking, waiting, the conveyor and the sleigh together. Each step can also be run on its own.
import * as THREE from "three";
import { CONVEYOR, SHOTS } from "./config.js";
import { pick } from "./util.js";

const v3 = (x, y, z) => new THREE.Vector3(x, y, z);
const CANCEL = Symbol("cancel");
export const STEPS = [
  { id: "dispatch", title: "Orchestrator dispatches the task", who: "jarvis", place: "North Pole HQ" },
  { id: "research", title: "Researcher gathers context", who: "sam", place: "Archive & Lore Library" },
  { id: "build", title: "Coder + Writer build & wrap the gift", who: "max", place: "Foundry → Studio" },
  { id: "qa", title: "QA inspects with the green check-beam", who: "iris", place: "QA pad" },
  { id: "ship", title: "Dispatcher loads the sleigh", who: "rudy", place: "Sleigh Dispatch Tower" },
];
const TASKS = ["Holiday Edge Report", "Gift #1042: MNQ eval summary", "Sleigh-ready Risk Digest", "North Pole Morning Brief", "Kalshi Sports Stocking-Stuffer"];

export class Workflow {
  constructor(ctx, agents, rig, bus) {
    this.ctx = ctx; this.agents = agents; this.rig = rig; this.bus = bus; this.town = ctx.town;
    this.time = 0; this.timers = []; this.running = false; this.cancelled = false; this.stepIdx = -1; this.runs = 0; this.task = "";
  }
  /* sim clock */
  update(dt) {
    this.time += dt;
    if (!this.timers.length) return;
    const due = this.timers.filter((t) => t.at <= this.time); if (!due.length) return;
    this.timers = this.timers.filter((t) => t.at > this.time); due.forEach((t) => t.res());
  }
  wait(sec) { return this.guard(new Promise((res) => this.timers.push({ at: this.time + sec, res }))); }
  async guard(p) { const r = await p; if (this.cancelled) throw CANCEL; return r; }
  until(fn, max = 90) { return this.guard(new Promise((res) => { const at = this.time + max, tick = () => (this.cancelled || fn() || this.time >= at ? res() : this.timers.push({ at: this.time + 0.1, res: tick })); tick(); })); }
  A(k) { return this.agents.byKey[k]; }
  go(k, spotId) { const a = typeof k === "string" ? this.A(k) : k; const s = typeof spotId === "string" ? this.town.byId[spotId] : spotId; return this.guard(this.agents.go(a, s)); }
  st(k, state, task, msg) { return this.agents.setState(this.A(k), state, { task, message: msg, noMove: true }); }
  say(k, text, dur = 4.2) { this.agents.say(this.A(k), text, dur, true); }
  log(k, text, level) { this.agents.logEvent(this.A(k), text, level); }
  link(a, b, on) { this.agents.link(this.A(a), this.A(b), on); }
  cam(p, dur) { if (this.rig.auto) this.rig.flyTo(p, dur); }
  emitStep(i, extra = {}) { this.stepIdx = i; this.bus.emit("wf", { running: this.running, step: i, total: STEPS.length, title: i >= 0 ? STEPS[i].title : "", task: this.task, ...extra }); }
  burst(pos, n, speed) { this.ctx.fx.bursts.firework(pos, n, undefined, speed); }

  /* ───────── public ───────── */
  /** run the whole pipeline (or `only` a single step id) */
  async run(payload = {}, only = null) {
    if (this.running) return false;
    this.running = true; this.cancelled = false; this.task = payload.task || pick(TASKS); this.runs++;
    const keys = ["jarvis", "sam", "max", "mia", "iris", "rudy"], prev = {};
    keys.forEach((k) => { const a = this.A(k); prev[k] = { state: a.state, task: a.task, duty: a.isDuty }; a.locked = true; });
    this.bus.emit("wf", { running: true, step: -1, total: STEPS.length, title: "Starting", task: this.task, start: true });
    const { gift, station } = this.town;
    try {
      const list = only ? STEPS.filter((s) => s.id === only) : STEPS;
      for (const s of list) { this.emitStep(STEPS.indexOf(s)); await this[s.id](payload); }
      await this.finale(!only);
      this.bus.emit("wf", { running: false, step: STEPS.length, total: STEPS.length, title: "Delivered", task: this.task, done: true, ok: true });
    } catch (e) {
      if (e !== CANCEL) { console.warn("workflow error", e); this.bus.emit("wf", { running: false, step: this.stepIdx, total: STEPS.length, title: "Error", task: this.task, done: true, ok: false }); }
      else this.bus.emit("wf", { running: false, step: this.stepIdx, total: STEPS.length, title: "Cancelled", task: this.task, done: true, ok: false });
    } finally {
      this.running = false; this.cancelled = false; this.agents.links = []; station.reset(); gift.hide();
      keys.forEach((k) => { const a = this.A(k); a.locked = false; a.av.carrying = false; a.partner = null; a.hold = 0; this.agents.setState(a, prev[k].duty ? "idle" : prev[k].state, prev[k].duty ? { quiet: true } : { task: prev[k].task, quiet: true }); });
      if (this.rig.auto && this.rig.mode !== "sleigh") this.cam("overview", 2.6);
      this.emitStep(-1);
    }
    return true;
  }
  cancel() {
    if (!this.running) return; this.cancelled = true; this.timers.splice(0).forEach((t) => t.res());
    this.agents.list.forEach((a) => { if (a.resolve) { const r = a.resolve; a.resolve = null; r(false); } });
  }

  /* ───────── the five steps ───────── */
  async dispatch(P) {
    const { fx } = this.ctx; this.cam("hq", 2.4);
    this.st("jarvis", "working", `Dispatching “${this.task}”`);
    this.A("jarvis").av.carrying = false;
    await this.go("jarvis", "hq.desk0");
    this.say("jarvis", `New task: ${this.task}`, 4); this.log("jarvis", `Orchestrator: new task “${this.task}”`, "wf"); await this.wait(2.2);
    this.st("sam", "thinking", "Awaiting a brief"); this.link("jarvis", "sam", true);
    fx.bursts.sparkle(this.agents.chest(this.A("jarvis"), v3(0, 0, 0)), "#ffd166", 70, 4, 0.45);
    this.say("jarvis", "Sam — research this, please.", 4); this.log("jarvis", "→ Researcher: dispatched task brief", "wf"); await this.wait(2.8);
    this.say("sam", "Copy that — off to the Archive!", 3.5); this.log("sam", "← received brief from Jarvis", "wf"); await this.wait(1.4);
    this.link("jarvis", "sam", false); this.st("jarvis", "working", "Watching the pipeline");
  }
  async research() {
    this.cam("archive", 2.8); this.st("sam", "working", `Researching “${this.task}”`);
    await this.go("sam", "archive.shelf0"); this.say("sam", "Pulling sources…", 3.5); this.log("sam", "Searching the archive: 3 shelves", "wf"); await this.wait(3.6);
    await this.go("sam", "archive.shelf2"); this.say("sam", "Cross-checking the odds…", 3.5); await this.wait(3.2);
    await this.go("sam", "archive.desk0"); this.say("sam", "Context ready: 3 sources, 1 edge.", 4); this.log("sam", "Context packet compiled (3 sources)", "wf"); await this.wait(2.8);
  }
  async build() {
    const T = this.town, { gift, stops } = T; this.st("max", "working", "Building the gift"); this.st("mia", "working", "Heading to the wrapping gantry");
    this.link("sam", "max", true); this.say("sam", "Sending my context packet to Max.", 3.5); this.log("sam", "→ Coder: context packet", "wf");
    this.cam("foundry", 2.6);
    await this.go("max", "foundry.bench"); this.say("max", "Got it — compiling the toy…", 4); this.log("max", "Compiling the gift in the Foundry", "wf"); await this.wait(3.4);
    this.link("sam", "max", false);
    // the gift appears and rides the belt; the Writer meets it under the wrapping gantry
    gift.spawn(); this.say("max", "Gift #1 assembled — onto the belt!", 4); this.log("max", "Gift assembled → conveyor", "wf");
    this.st("max", "collab", "Handing the gift to Mia"); this.st("mia", "collab", "Wrapping Max's build");
    this.link("max", "mia", true); gift.goTo(stops.wrap, 0.1);
    const mia = this.go("mia", "studio.wrap");
    await this.wait(2.2); this.cam(SHOTS.belt, 3.2);
    await Promise.all([mia, this.until(() => gift.arrived, 60)]);
    this.cam(SHOTS.wrap, 2.4);
    this.say("mia", "Wrapping with a bow…", 3.5); this.log("mia", "Wrapping + ribbon", "wf"); await this.wait(2.6);
    gift.bow.visible = true; this.ctx.fx.bursts.sparkle(gift.group.position, "#ff7b8a", 80, 4.6, 0.5); this.say("mia", "Wrapped! Off to QA.", 3.5); await this.wait(1.8);
    this.link("max", "mia", false); this.st("max", "working", "Next build queued"); this.st("mia", "working", "Wrapped ✓");
    gift.goTo(stops.qa, 0.1);
  }
  async qa() {
    const T = this.town, { gift, station, stops } = T; if (!gift.group.visible) { gift.spawn(); gift.p = 0.9; gift.bow.visible = true; gift.goTo(stops.qa, 0.1); }
    this.st("iris", "working", "Inspecting the gift"); this.cam(SHOTS.qa, 2.8);
    await this.go("iris", "studio.qa"); station.scanStart(); this.say("iris", "Inspecting…", 4); this.log("iris", "QA scan started", "wf");
    await this.until(() => gift.arrived, 60); await this.wait(3.4);
    station.pass(); this.ctx.fx.bursts.sparkle(T.station.pos.clone().add(v3(0, 1, 0)), "#7cf5a8", 90, 4, 0.45);
    this.say("iris", "All checks green — approved ✓", 4.5); this.log("iris", "QA passed: all checks green", "wf"); await this.wait(2.8);
  }
  async ship() {
    const T = this.town, { gift, station } = T, tw = T.B.tower, R = this.A("rudy"), cx = CONVEYOR.qaPad.x, cz = CONVEYOR.qaPad.z;
    if (!gift.group.visible) { gift.spawn(); gift.bow.visible = true; gift.p = 1; gift.target = 1; }
    this.st("rudy", "working", "Fetching the approved gift"); this.cam("tower", 2.6);
    const pick_ = { id: "pickup", loc: "qa", kind: "stand", pose: "load", pos: v3(cx - 1.35, 0.12, cz + 0.2), yaw: Math.atan2(1.35, -0.2), tags: [], building: null, route: [], occupant: null };
    this.say("rudy", "On my way for the gift!", 3.2);
    const fly = this.go("rudy", pick_); this.rig.auto && this.rig.followAgent("rudy");
    await fly; this.cam(SHOTS.qa, 1.6);
    gift.carryBy(R.av.carryAnchor); R.av.carrying = true; station.reset();
    this.say("rudy", "Gift secured — to the sleigh!", 3.5); this.log("rudy", "Picked up the approved gift", "wf"); await this.wait(1.4);
    const up = this.go("rudy", "tower.deck"); this.rig.auto && this.rig.followAgent("rudy");
    await up; this.cam(SHOTS.deck, 2.2);
    gift.carryBy(tw.sleigh.cargo); R.av.carrying = false; R.av.setPose("load", {}); this.ctx.fx.bursts.sparkle(tw.sleigh.group.position.clone().add(v3(0, 1.6, 0)), "#ffe9a8", 90, 4, 0.5);
    this.say("rudy", "Loaded! Sleigh is cleared for launch!", 4.5); this.log("rudy", "Gift loaded → sleigh launch", "wf"); await this.wait(2.0);
    R.av.setPose("cheer", {});
    this.burst(v3(0, 36, 30), 260, 11);
    let done = false; tw.sleigh.launch(26, () => (done = true)); if (this.rig.auto) this.rig.sleighRide(true); // drone chase-cam while it flies
    // fireworks over the town while the sleigh does its loop
    const shots = [[0, 40, 2, 4], [-14, 36, 10, 7.5], [16, 38, -8, 10.5], [0, 44, -4, 15]]; let n = 0;
    const t0 = this.time;
    await this.until(() => { while (n < shots.length && this.time - t0 >= shots[n][3]) { const s = shots[n++]; this.burst(v3(s[0], s[1], s[2]), 300, 12); } return done; }, 80);
  }
  async finale() {
    const { fx } = this.ctx; this.cam("square", 2.6);
    this.agents.list.forEach((a) => { if (a.mode === "at") { const sit = a.spot && (a.spot.kind === "sit" || a.spot.kind === "desk"); a.av.setPose("cheer", { sit: !!sit, seatH: (a.spot && a.spot.seatH) || 0.52 }); } });
    this.burst(v3(0, 34, 2), 420, 13); await this.wait(0.8); this.burst(v3(-9, 30, 6), 260, 10); this.burst(v3(10, 31, -2), 260, 10);
    this.say("jarvis", "Delivered! Great work, team.", 5); this.log("jarvis", `Pipeline complete: “${this.task}”`, "wf"); await this.wait(4.5);
  }
}
