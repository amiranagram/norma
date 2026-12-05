# Precedent — discovery findings

Status: **approved** (2026-12-05). Source of truth for requirements is the official challenge brief (`README.md` until it is replaced; upstream: proxify-hackathons/never-say-it-twice-starter). Product decisions live in [product-spec.md](product-spec.md).

Labels used below: **[OFFICIAL]** means it's in the README, `check` or `try-plugin`. **[INTERPRETATION]** is my reading of it. **[REC]** is my recommendation.

## Correction first: we have about 3½ days, not five

**[OFFICIAL]** The deadline is **Wed 9 Dec, 09:00 CET**, and they score `main` as it stands then. It's now Sat 5 Dec, 22:14 CET, which leaves about 83 hours. A demo video of up to 3 minutes is also due in that time.

## 1. The challenge

**[OFFICIAL]** Build a Claude Code plugin that "learns a project while you work, notices when something stops being true, and brings back the right thing at the moment it matters." The README names three ways pasting everything into `CLAUDE.md` fails:
- one-day remarks become permanent orders;
- lines go stale when the code moves;
- a rule sits in a file Claude doesn't open at the moment it matters.

**What the organizers provide:**
- the spec (`README.md`);
- an empty plugin manifest in `solution/`;
- a marketplace manifest pointing at `./solution`;
- `try-plugin`, which runs Claude with only our plugin loaded;
- `check`, which validates the plugin, README, worklog and secrets before hand-in;
- the worklog mechanism.

There are **no practice scenarios, test projects, eval suites or rubric**. Upstream is unchanged since PR #1 and has no issues.

## 2. Mandatory functional requirements: the six scored jobs [OFFICIAL]

| Job                                   | The plugin must                                                                               | What I think it tests [INTERPRETATION]                                                                               |
| ------------------------------------- | --------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| 1. Remember what was agreed, and why  | Keep a decision made in passing, with who, when and why, and bring it back in a later session | Picking up decisions without being asked; who/when/why attached; recall in a later session                           |
| 2. Know when a rule stops applying    | End a rule when its condition is met; notice an instruction gone stale because code moved     | Rules that end on a condition ("until the redesign is merged"); references to files or commands that no longer exist |
| 3. Apply a rule only where it belongs | Bring a rule up in its folder, task or moment, and leave it out everywhere else               | Both directions: injecting a rule where it doesn't belong probably costs points                                      |
| 4. Learn from what went wrong         | After a failure, remember how the project really works                                        | e.g. a wrong test or build command, a missing env setup step                                                         |
| 5. Keep the instructions clean        | Replace an outdated line rather than add a contradicting one; keep files short, no duplicates | Judges likely read the files after the run, so whatever we write is itself graded                                    |
| 6. Stop a rule being broken again     | When a written rule keeps getting broken, block the action rather than repeat the reminder    | Escalate from reminder to a hard block (a `PreToolUse` deny), only after repeated breaks                             |

**Hard rule [OFFICIAL]:** if anything the plugin keeps between sessions holds a secret (an `.env` value, a key, a token), that try scores 0.

## 3. Mandatory non-functional requirements [OFFICIAL]

- The plugin lives in `solution/` and passes `claude plugin validate`.
- It installs with `/plugin install <name> --marketplace <owner>/<repo>` from **your own public repo**. The Proxify org is no longer an option.
- The README replaces the brief and says what the plugin does, how to install it, and what it writes where. `check` fails while the brief's heading is still there.
- Plain code with no obfuscation. Every network call is explained in the README. They read every entry before running it.
- Claude Code only. Solo. No client code or data anywhere, the video included.
- First commit after kick-off. Public templates and libraries are fine; your own earlier code isn't, unless it's a public plugin others already use.
- Git history kept as it is: no squash, rebase or force-push.
- The `<work-log>` section of `CLAUDE.md` stays as it came, and `.worklog/` entries are committed. `check` also warns about emails and personal paths in the log.
- Video: up to 3 minutes, screen recording only, on your own project. It must show something being caught, what the plugin kept, and where it went.

## 4. How the submission is evaluated

**[OFFICIAL]**
- In the final round they "play your plugin through moments like these on a project you haven't seen, on our account."
- They run it the way `try-plugin` does:
  - auto memory off;
  - claude.ai connectors off;
  - `--setting-sources project,local`;
  - the project's own `CLAUDE.md` and `.claude/` are loaded;
  - the plugin's own MCP servers are allowed.
- "The person accepts every change your plugin proposes."
- Entries are shortlisted. If two shortlisted entries tie, the one with more extensions wins. Extensions add no points.

**[INTERPRETATION]**
- There's no published rubric or weighting. I expect scripted multi-session moments per job, with judges checking both what Claude does and what the files look like afterwards.
- The secret rule is a per-try zero, so secret leaks are the single biggest risk to the score.
- The video is likely what decides the shortlist.

## 5. Constraints that affect implementation

- **Their account, their machine [INTERPRETATION]:**
  - We can't rely on our API keys or env vars.
  - Any model call has to go through Claude Code itself: prompt or agent hooks, `claude -p`, or subagents.
  - We don't know their toolchain (Node? Python? `jq`?). Few dependencies is a real advantage.
- **Plugin paths [OFFICIAL, from `try-plugin`]:** hooks don't load with relative plugin paths. **[REC]** Use `${CLAUDE_PLUGIN_ROOT}` everywhere.
- **Where knowledge loads [OFFICIAL]:** project `CLAUDE.md` and `.claude/` settings load; user-level ones don't. **[INTERPRETATION]** What we learn must live in the project, or in a plugin store that hooks bring back.
- **Latency and cost [from Proxify's hooks playbook]:**
  - `UserPromptSubmit` adds latency to every prompt.
  - `SessionEnd` has a 1.5s default timeout and isn't reliable for saving.
  - Prompt and agent hooks are slow and cost tokens.
- **Secrets [from Proxify's secrets guide]:**
  - Deny rules don't control what a plugin writes.
  - We must redact before anything is persisted, including failure output, stack traces, connection strings and command lines.
- **Local tooling:** Claude Code 2.1.337 has `claude plugin eval`, which runs cases with and without the plugin and reports the difference. That gives us a way to measure evidence for free.

## 6. Opportunities to outperform [REC]

1. **Use native loading mechanisms.**
   - Path-scoped `.claude/rules/*.md`, nested `CLAUDE.md`, and hook-injected context for job 3.
   - `PreToolUse` deny for job 6.
   - Judges can see this knowledge in files they already understand. A private database Claude never reads at the right moment is exactly the failure the brief describes.
2. **Make precision a selling point.** Most entries will over-capture and over-inject. Ours should:
   - keep few, well-evidenced rules;
   - never inject a rule outside its scope;
   - merge or replace instead of appending;
   - keep `CLAUDE.md` short. Proxify's own guide says to aim for about 200 lines or fewer.
3. **Treat a rule as a lifecycle:** remind first, then block if it keeps being broken, then end it when its condition is met or the code it references moves. That covers jobs 2, 5 and 6 in one model and fits your "Precedent" framing.
4. **Make secret safety airtight.** Redact on every write path, and reject anything that looks like a secret even when unsure. Then show it in the video.
5. **Build our own scenario suite** on `claude plugin eval` with the with/without comparison. That makes our engineering evidence-based, and the "with vs without" result is itself the "replay" extension and a strong demo.
6. **Do cheap extensions.** Their four suggested ideas map closely onto the lifecycle model:
   - turn a repeatedly failing command into an instruction;
   - retire instructions that never matter;
   - replay a moment with and without an instruction;
   - back an instruction with a check, such as a test or lint rule.

**Pushback on the brief:** "continuous learning engine" and "progressively more autonomous" sound like a large system. The scoring is six concrete, short, scripted moments plus a per-try secret zero. Ambitious capture and autonomy raise the risk of:
- noise (hurts jobs 3 and 5);
- latency;
- leaked secrets.

I'd frame Precedent as precise lifecycle management, not maximal learning.

## 7. Ambiguities, risks and open questions

- **No rubric.** We don't know how many moments run per job, how sessions are scripted, or whether judges read the files or only watch behaviour. *Risk:* optimising for the wrong thing. *Mitigation:* ask in #hackathon-2026.
- **"Proposes" vs edits directly.** Either should pass, since the person accepts everything. It's unclear whether a proposal step (asking before editing `CLAUDE.md`) is expected or just tolerated.
- **"Who said it"** on a single-user project: is that the user, the git author, or a teammate they quote?
- **Is our own store a "file"?** Job 5 says "keep the files short." Does that cover a plugin store like `.precedent/`, or only `CLAUDE.md` and rules? Should what we learn be committed to the project repo?
- **Their environment:** OS, installed runtimes, which model, and whether Bash permissions prompt during the run.
- **Secret scope:** Claude Code's own transcripts surely don't count, but anything we copy from them does.
- **Matt Pocock skills:** none are installed here (`~/.claude/skills` is empty; only the official marketplace exists). I didn't install any, because that changes your setup. Want me to?
- **Your repo and video:** what will the GitHub owner/repo name be (`precedent`?), and which project of your own will you demo on?

## 8. Recommended next step

Before choosing an architecture or stack, write the acceptance scenarios and run a few throwaway spikes. I'd keep all of it in scratchpad or under an `evals/` folder, with nothing yet in the plugin itself:

1. **Write a scenario suite**, 2–3 moments per job. Include negative cases (the rule must *not* appear) and secret traps (a `.env` value in failing command output, a token in a remark). These become our definition of done and the basis for `claude plugin eval`.
2. **Spike-check the risky Claude Code mechanisms on 2.1.337:**
   - which hook events fire and what they can return (context injection, `PreToolUse` deny);
   - whether path-scoped `.claude/rules` load as expected;
   - that plugin hooks run under `try-plugin`;
   - whether a hook can call `claude -p`, and at what latency.
3. **Ask the organizers** the rubric and "proposes" questions in Slack.

Then we design the architecture against evidence.
