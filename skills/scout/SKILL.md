---
name: scout
description: Research AI harness engineering from outside sources and compare it with the nerve center's own practice. Point it at one paper, post or URL to distill it into a one-pager with ranked suggestions, or run a web sweep of current approaches, insights and research directions. Writes to research/ for the user to review; suggestions reach the improve queue only when the user promotes them. Use when the user says "scout", "read this paper", "distill this", "what's new in harness engineering", or asks how the nerve center compares with others.
---

# scout: outside research → reviewable suggestions

Invoke with `/scout <url-or-path>` (paper) or `/scout sweep [topic]` (sweep) in Claude Code, `$scout` in Codex. Each run is one `learn` session: brief it with `/drive`, e.g. `Done = one-pager in research/papers/, suggestions ranked, index updated`.

Hub root: the folder `nerve root` prints (paths below are relative to it).

## 1. Check the index
Read `research/README.md`. If the source is already listed, say so and ask whether to re-read it or stop. For a sweep, note the date of the last sweep: it is the baseline for "what's new".

## 2. Read the source
- **Paper:** fetch the URL or read the file (PDFs: use the pdf skill). Read the whole thing, not just the abstract.
- **Sweep:** search the web for AI harness engineering: context engineering, agent scaffolds and loops, evals and verification, memory and handoffs, multi-agent coordination, human-in-the-loop practice. Prefer primary sources (papers, engineering blogs, repos) over roundups. If you can spawn subagents, fan out one per theme. Keep a source list with links.

## 3. Ground the comparison in the hub as it is now
Read `AGENTS.md`, `protocols/drive.md`, `protocols/global.md` and skim `skills/`. Compare against what these files say, not against memory. Never quote or summarize anything from `ledger/`: `research/` is in git and the ledger may hold client context.

## 4. Write the note
Paper: `research/papers/<short-slug>.md`. Sweep: `research/sweeps/YYYY-MM-DD.md`. Use this template and keep a paper note to about one page:

```markdown
# <title>
- **Source:** <authors, venue/site, year> · <link>
- **Read:** YYYY-MM-DD · **Status:** draft
- **Verdict:** <one line: why it matters to us, or doesn't>

## TL;DR
<≤3 lines>

## Core claims
- <claim> (evidence: benchmark | experiment | case study | anecdote | opinion)

## Against the nerve center
- **Shared:** <what it does that we already do, and where (file)>
- **Missing:** <what it does that we don't>
- **Contradicts:** <where it argues against our approach>
Tie each point to a DRIVE stage (Decide/Request/Iterate/Validate/Evolve) where it fits.

## Suggestions
1. **<change>** · level: note | memory | rule | skill | hook · cost: S | M | L
   Evidence: <what in the source supports it>
   Decision: open

### Also noted
- A. <one-line idea> · level · cost · Decision: open

## Sources
<sweep only: the link list>
```

A sweep replaces "Core claims" with **Common approaches**, **Interesting insights** and **Research directions**, each a short bulleted list with links.

Suggestions: write up the strongest (usually 1–3) in full, ranked; put every other idea worth a look under **Also noted**, one line each. Don't drop ideas to keep the note short: the user is the filter. Prefer pruning or sharpening an existing rule to adding a new one, and pitch each at the lowest ladder level that could work (`protocols/drive.md`). "No suggestions" is a valid result. Don't touch protocols, skills or the improve queue yourself.

## 5. Update the index
Add one line to the table in `research/README.md`: date, kind, title linked to the note, status `draft`.

## 6. Hand over for review
Give the user the note path, the verdict and the suggestions in one line each. Stop there: the user reviews.

## Review → promote (only on the user's say)
When the user reviews a note and says which suggestions to promote (e.g. "promote 1, 3 and B, drop the rest"):
1. For each promoted one, run
   `nerve improve "<suggestion> (research/papers/<slug>.md #N)" --from user`
   (`#B` for an Also-noted item; `--from user`: the user chose it). Use the id it prints.
2. In the note, set each suggestion's `Decision:` to `promoted <id>` or `dropped (<reason>)`, and set **Status** to `reviewed`.
3. Update the note's status in the index.

Never promote without the user naming the suggestions. The weekly retro decides promoted items with everything else in the queue.
