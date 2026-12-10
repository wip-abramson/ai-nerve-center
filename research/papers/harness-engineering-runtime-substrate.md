# AI Harness Engineering: A Runtime Substrate for Foundation-Model Software Agents
- **Source:** Hailin Zhong, Shengxin Zhu · arXiv preprint (cs.SE), May 2026 · https://arxiv.org/abs/2605.13357
- **Read:** 2026-10-02 · **Status:** draft
- **Verdict:** Gives us a vocabulary that fits closely. Its best idea for us: treat every human intervention as a signal of which support was missing, and label it, rather than leaving "steer" as free text. The empirical part is thin.

## TL;DR
An agent's capability comes from the model, the harness and the environment together, not from the model alone. The paper names 11 harness responsibilities and a ladder (H0–H3) that adds them one class at a time. It also proposes judging each run by the evidence it leaves (an "episode package"), not just by whether the patch works.

## Core claims
- Failures usually blamed on the model are often missing runtime support: wrong context, unread test output, no verification, leftover residue (evidence: opinion, backed by practitioner reports from OpenAI and Microsoft).
- **Human intervention is a diagnostic signal.** Each intervention maps to a missing component (e.g. "told it which file" → context manager; "checked the result for it" → verification). The paper defines a missing-harness human intervention rate (M-HIR); the intervention log records how avoidable each intervention was and which gap it points to (evidence: opinion / framework).
- Five design principles: explicit runtime resources, traceable mediation, **requirement-level verification** (done is tied to evidence, not to a claim), **attribution before recovery** (classify a failure before editing again), and **entropy awareness** (track the maintenance burden the agent leaves behind) (evidence: opinion).
- **Memory is auditable only when its use is traced.** A context trace records which memory or guide was consulted and whether it changed a decision (evidence: opinion).
- A five-label outcome taxonomy separates "the task works" from "the evidence is good": autonomous verified, assisted verified, unverified success, failed, unsafe/invalid (evidence: framework).
- Higher harness levels produce richer evidence (evidence: case study. One toy login bug, one run per level, and all four levels produced a working patch. Oddly, H0 is labelled `autonomous_verified_success` although the paper's own rule says a patch without an internal verification protocol is `unverified_success`. Treat the results as an illustration, not a finding.)

## Against the nerve center
The paper's harness wraps one agent working on one repo. The nerve center is a harness one level up, wrapping a human working with many agent sessions. Most components still map across.

- **Shared:**
  - *Task interface* = the brief (Decide/Request; `protocols/drive.md`).
  - *Task state* = the park handoff with state, next and questions (Evolve; `skills/park`).
  - *Project memory* = `AGENTS.md`, the memory files, the mode playbooks.
  - *Verification protocol* = Validate's pass / fail / not verified with evidence (`global.md`, `skills/debrief`). "Verified by user" is close to their `assisted_verified_success`.
  - *Attribution before recovery* = the debug playbook: reproduce first, hypothesis log, no fix without a stated cause (`protocols/modes/debug.md`).
  - *Intervention logging*, in partial form: the debrief's `steer` field, and rating criteria A3 (redirects) and A2 (`protocols/rating.md`).
  - *Entropy*, in partial form: the debrief's git cleanup step, and "prune rules that never fire".
- **Missing:**
  - Interventions aren't classified (Iterate/Evolve). `steer` is free text, so a retro can't count which gap keeps causing redirects.
  - Memory and rule use isn't traced (Evolve). The ladder says "prune rules that never fire", but nothing records whether a rule fired or was broken. That has to be reconstructed from transcripts at retro time.
  - There's no entropy check beyond git status (Validate). Stale docs, skill lists or CHANGELOG lines that a change left out of date aren't checked for. This session had to update README, AGENTS and install by hand when it added /scout.
  - Debrief outcomes (`done | abandoned | superseded`) record how a session ended, not how good its evidence was.
  - Rule changes aren't measured (Evolve). The paper measures a support class by switching it on and off; the hub promotes without before/after comparison.
- **Contradicts:**
  - The paper treats human intervention as a cost to drive toward zero (autonomy). The nerve center treats the human as a collaborator: some interventions are the user rightly making the call (rating U3; improve item 2cbe0b, "we are working together"). Any intervention labelling here must keep the paper's avoidability field, so that a decision the user should make isn't counted as a gap.

## Suggestions
1. **Tag each debrief `steer` with the gap it reveals**, e.g. `context | instructions | verification | scope | decision-rightful`, with avoidable yes/no. · level: rule (debrief skill wording) · cost: S
   Evidence: missing-harness interventions and M-HIR, and the intervention log's avoidability and harness-gap fields. It turns the retro's "where did friction show up" from transcript sampling into a count.
   Decision: open
2. **Add a "rules touched" line to debrief**: which hub rules or playbook lines this session leaned on, and which it broke. · level: rule (debrief skill) · cost: S
   Evidence: "memory is auditable only when its use is traced" (the context trace). Gives the ladder's "prune rules that never fire" the data it currently lacks.
   Decision: open
3. **Add an entropy check to debrief's cleanup step**: did this change leave docs, skill lists, CHANGELOG or install wiring stale? · level: rule (debrief skill) · cost: S
   Evidence: P5 entropy awareness, and the entropy audit categories (documentation, file residue, workflow).
   Decision: open

### Also noted
- A. Record the evidence quality in the debrief outcome (verified / verified by user / unverified) next to done|abandoned|superseded, so `stats` can report a verified-done rate. · level: rule + CLI · cost: M · Decision: open
- B. Add "attribution before recovery" to build mode: when a check fails mid-build, state the cause before the next edit. Today only debug says this. · level: rule (`modes/build.md`) · cost: S · Decision: open
- C. Before/after a practice change, compare `nerve stats` on the criteria it targets, so each CHANGELOG line can say whether it helped. A lightweight version of the paper's ablation. · level: note (retro habit) · cost: S · Decision: open
- D. Use the paper's 11 responsibilities as a coverage checklist at a retro: which does the hub cover, which belong to Claude Code or Codex (tools, permissions), and which are unowned. · level: note · cost: S · Decision: open
- E. Research direction: the paper's long-horizon question (does memory age well or rot across many episodes?) applies directly to `AGENTS.md` and memory files. A periodic staleness review of memory could be a retro item. · level: note · cost: S · Decision: open
