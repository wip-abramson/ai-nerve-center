# Harness Engineering for Coding Agent Users
- **Source:** Birgitta Böckeler (Thoughtworks), martinfowler.com, 2026-04-02 · https://martinfowler.com/articles/harness-engineering.html
- **Read:** 2026-10-02 · **Status:** reviewed
- **Verdict:** a useful lens rather than new practice: it splits our controls into guides vs sensors and shows the hub is heavy on guides and light on cheap, deterministic sensors.

## TL;DR
The harness is "everything in an agent except the model". You steer it with **guides** (feedforward: AGENTS.md, scaffolds) and **sensors** (feedback: linters, tests, review agents), each either **computational** (deterministic, cheap) or **inferential** (LLM judgment, costly). When an issue recurs, fix the guide or the sensor. The harness is ongoing engineering, not one-time config.

## Core claims
- Feedback alone repeats the same errors; feedforward alone never learns whether the rules worked. You need both (opinion).
- Put cheap computational checks early ("keep quality left") and expensive inferential ones later or on a drift schedule (opinion; Stripe pre-push hooks, OpenAI's recurring "garbage collection" as case studies).
- Three things to regulate: maintainability (well tooled), architecture fitness (partly), behaviour ("the elephant in the room": AI-written tests aren't enough) (opinion).
- Harnessability: some environments are easier to harness (types, clear boundaries, "ambient affordances"). Committing to a few topologies makes reusable **harness templates** possible (opinion, citing Ashby's law).
- Humans carry an implicit harness (conventions, taste, accountability). A good harness directs human input to where it matters most rather than removing it (opinion).
- Open problems: keeping a growing harness coherent (contradictory guides and sensors), and measuring harness coverage (opinion).

## Against the nerve center
- **Shared:**
  - Guides: `protocols/global.md`, `AGENTS.md`, the mode playbooks and the brief itself (**Decide/Request**).
  - Sensors: debrief validation and the `rating.md` scores (**Validate**), plus start-hook nudges about briefs and focus blocks.
  - Steering loop = the promotion ladder in `protocols/drive.md` (**Evolve**).
  - "Direct human input where it matters" = tiers T0–T3.
  - Agents improve the harness through debrief `promote` → `nerve improve`.
- **Missing:**
  - Most of our sensors are inferential (AI self-scoring at debrief) and come late. Few computational sensors check the practice early; for example, `nerve brief` records any brief without checking it.
  - The ladder (note → memory → rule → skill → hook) climbs guides only; it never asks "what would tell us this rule worked?"
  - No check that the guidance spread across global.md, AGENTS.md, skills and playbooks stays coherent.
- **Contradicts:** mildly. Her default is to add sensors whenever an issue recurs; ours is "prefer pruning" and to climb only after the lower rung fails. These fit together if a sensor counts as the cheap way to show whether a rule fires, which is also what "prune rules that never fire" needs.

## Suggestions
1. **Pair every promoted rule with its sensor.** Add one clause to the ladder in `protocols/drive.md`: a promotion names how we'd see it firing or failing (a rating criterion, a stats count, a test). It costs no new machinery and makes "prune rules that never fire" checkable. · level: rule · cost: S
   Evidence: feedforward-only "never validates effectiveness"; steering loop = improve guides *and* sensors.
   Decision: promoted b854ea
2. **A coherence pass in the retro.** Add a retro step: skim global.md, AGENTS.md, skills and playbooks for duplicated or contradictory guidance and prune it. Pruning is cheaper than a new tool. · level: note (retro ritual line in `AGENTS.md`) · cost: S
   Evidence: she names keeping a growing harness coherent as a main open problem; the hub's guidance already sits in 4+ places.
   Decision: promoted 70804f
3. **Shift the brief check left with a computational sensor.** `nerve brief` warns (never blocks) on a vague Done, no success criteria or more than 4, or a mode/Done mismatch, so the check happens at Decide and not only at debrief. · level: hook/CLI · cost: S
   Evidence: "keep quality left": cheap deterministic checks belong at the start. Caveat: by our ladder, promote only if retros show weak briefs actually recur.
   Decision: dropped (not chosen at review)

### Also noted
- A. Behaviour harness for build sessions: each success criterion carries the command or fixture that proves it (like "approved fixtures"), so Validate re-runs it rather than recalls it. · rule (build playbook) · S · Decision: dropped (not chosen at review)
- B. A harness template for new initiatives: a starter AGENTS.md (guides) plus a test/lint command (sensors), applied by `nerve map`. Close to her "harness templates". · skill · M · Decision: dropped (not chosen at review)
- C. Measure rule firing: tag rules with ids and count hits in transcripts at retro, to show harness coverage. · note→tool · M · Decision: dropped (not chosen at review)
- D. A drift sensor on a schedule: a periodic check for stale parks, open sessions and untriaged ideas (her "garbage collection"). The start hook partly does this already. · hook · S · Decision: dropped (not chosen at review)
- E. Ambient affordances for the hub itself: keep `nerve show/board` output terse and machine-legible so agents orient fast. · note · S · Decision: dropped (not chosen at review)
