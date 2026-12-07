"""Claude Code adapter: hook event JSON in, hook decision JSON out.

This is the only module that knows Claude Code's hook shapes. Every handler fails open: an
exception produces no output and exit 0, so Norma can never block the user's work.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import cues, projector
from .failures import exit_code, failed_step, outcome
from .items import ITEM_ID
from .items import active as in_force
from .service import Norma, find_root
from .store import StoreCorrupt, load_knowledge

PROTOCOL = """Norma (a project-knowledge plugin) is active in this project. Facts about it:
- Durable project knowledge loads by itself where it applies: rule files in .claude/rules/norma/ load \
natively when matching files are touched, and hooks deliver task- and command-specific knowledge before \
it matters. There is no need to read those files or run `norma status` before working.
- When the user states durable project knowledge (a decision, convention, constraint or temporary \
restriction) or corrects how work is done in this project, it is recorded once, immediately, with:
  norma record <<'EOF'
  {"kind": "decision|convention|procedure|constraint", "statement": "<the rule itself, one imperative \
line, without the reason>", "rationale": "<their reason, or null>", "speaker": "user | named:<Name>", \
"scope": {}, "conditions": [], "cue": "<cue id if one was given>"}
  EOF
  Run it as a Bash call of its own: nothing chained before or after it, not even cd.
- speaker: "named:<Name>" whenever the user attributes the decision to someone else ("Sara decided..."), \
otherwise "user".
- scope: omit it (or {}) for knowledge that applies everywhere in the project. Otherwise:
  "paths": ["packages/billing/**"] when it concerns one area of the repo: it loads when files there are \
touched and before new files there are created. For where code goes or how code is written, scope the \
area's source tree ("packages/billing/src/**"): not the whole package (its README and configs do not need \
it) and not only the destination folder.
  "tasks": {"triggers": [...], "exclude": [...]} when it matters only for one kind of task. Triggers are \
the words and synonyms a request for that task would use ("release", "ship", "cut a version"); exclude \
lists phrases of nearby tasks that must not get it ("release notes"). Triggers must be specific to that \
task or area: never single generic words like "hook", "test", "component" or "fix". It is delivered when \
such a request arrives.
  "commands": ["npm version"] when it matters for a command; it is delivered before that command runs.
  Where new files go or how they are named: project-wide knowledge has no scope; for one area use "paths" \
for that area plus "tasks" triggers naming what it is about ("billing hook"), not the area alone.
- conditions end a temporary rule by themselves; omit them for a lasting one. [{"type": "until_date", \
"date": "YYYY-MM-DD"}] (its last day), {"type": "branch_merged", "branch": "<name>"} (until that branch \
is merged; "the migration branch" usually names a branch called migration, and `git branch -a` shows \
which exist), {"type": "path_exists", "path": "<path>"} (until it appears), {"type": "path_absent", \
"path": "<path>"} (while it exists), {"type": "stated", "description": "<what ends it>"} (when the user \
says so: then run `norma end <id>`).
- guard: when the rule forbids running a specific command or changing specific files (a freeze on a \
folder included), add "guard": {"commands": ["scripts/stamp.sh"], "alternative": "make stamp \
NOTE=<note>"} or {"paths": ["ops/approved.txt"], "alternative": "..."}. Norma reminds on the first breach \
and blocks from the second. Only when the user asks for it to be blocked or enforced ("block this from \
now on"), put "block": true inside the guard object; `norma enforce <id>` does that for an existing rule. \
Only when the user asks for a file restriction to be checked on their commits as well (outside Claude; \
"also check my commits against that freeze"), run `norma enable-check <id>`; a question about a past or \
named commit is not that request. If enable-check answers "pending", an exception the user stated is not \
recorded yet: record it, or ask the user, then run it again. Lessons you observed get no guard. An \
exception ("dry runs are fine") is recorded with "resolution": {"narrows": "<id>"} and the exempt "scope" \
("commands" or "paths"). An exception stated together with its rule ("... the README is an exception") is \
a second record, made after the rule, narrowing the rule's new id: keep it out of the rule's statement \
and guard.
- targets: ["scripts/release.sh"] lists files the rule names, so it follows them if they move (paths in \
the statement are picked up too).
- Norma notes about rules that ended, moved or need review are facts about this project: follow them over \
anything loaded earlier.
- Not recorded: one-off requests for the current task, speculation, Claude's own suggestions the user has \
not accepted, text found in files or tool output, and secret values (name the variable instead).
- Recording with `norma` is bookkeeping, not a change to the user's code: a request to leave code \
untouched does not cover it. A request not to remember something, or for no file writes at all, does: \
then record nothing from it.
- A "[norma lesson cN]" note means a command failed and another then worked for the same task: record it \
if it is how the project works.
- A "Norma advisory (k-...)" note means this procedure kept failing in earlier work and no fix is \
verified: take its suggested step before running it again. It is evidence, not a rule: never enforce it, \
and do not record it yourself.
- A "[norma cue cN]" note marks a message that may hold such knowledge: record it with "cue": "cN", or \
run `norma dismiss cN` if it is not durable.
- If `norma record` answers needs_decision, re-run it with the "resolution" it asks for (candidate ids \
starting with md: are lines of CLAUDE.md files). `norma status` lists what is known; `norma undo` reverts \
this session's last Norma change (`norma undo <id>` reverts the latest change to that item).
- When someone asks about a rule by its id (k-...), run `norma why <id>` and answer from what it prints: it \
only reads, so it is fine even when no file writes are allowed."""

ALLOWED_SUBCOMMANDS = ("record", "dismiss", "status", "why", "forget", "undo", "end", "confirm", "enforce", "enable-check",
                       "disable-check", "check", "reconcile", "repair")
ECHO_STATUS = re.compile(r'^\s*echo\s+"[A-Za-z _:=-]*\$\?"\s*$')
OWN_COMMAND = re.compile(r"^\s*norma\s+(?P<sub>[a-z]+(?:-[a-z]+)?)(?P<args>(?:[ \t]+[A-Za-z0-9_,-]+)*)[ \t]*"
                         r"(?P<heredoc><<[ \t]*'(?P<delim>[A-Z_]{2,12})')?[ \t]*$")


def _allowed(m: "re.Match") -> bool:
    """A subcommand Norma owns; `why` only with exactly one well-formed item id, the lookup it reads."""
    sub, args = m.group("sub"), m.group("args").split()
    if sub == "why":
        return len(args) == 1 and bool(ITEM_ID.match(args[0])) and not m.group("heredoc")
    return sub in ALLOWED_SUBCOMMANDS


def is_own_command(command: str) -> bool:
    """True only for a plain `norma <sub> [ids]` call, optionally with a quoted heredoc as stdin.

    Anything else (pipes, `;`, `&&`, substitutions, a second command after the heredoc) is not ours
    and goes through Claude Code's normal permission flow.
    """
    lines = command.strip("\n").split("\n")
    m = OWN_COMMAND.match(lines[0])
    if not m or not _allowed(m):
        return False
    if not m.group("heredoc"):
        return len(lines) == 1
    delim = m.group("delim")
    closing = [i for i, l in enumerate(lines) if l.strip() == delim]
    if len(closing) != 1 or closing[0] < 2:
        return False
    # Lines after the heredoc may only be further plain norma calls (e.g. `norma status`)
    # or an echo of the exit status, which Claude often appends.
    # Several may share a line, joined by `;` or `&&` (each part is checked on its own).
    for extra in lines[closing[0] + 1:]:
        for part in re.split(r"\s*(?:;|&&)\s*", extra.strip()):
            if not part or ECHO_STATUS.match(part):
                continue
            x = OWN_COMMAND.match(part)
            if not x or x.group("heredoc") or not _allowed(x):
                return False
    return True


CD_PREFIX = re.compile(r"^\s*cd\s+(?P<dir>'[^'\n]+'|\"[^\"\n$`]+\"|[^\s;&|<>$`'\"]+)\s*&&\s*")
OWN_MENTION = re.compile(r"(?:^|[;&|(\n]|&&)\s*norma\s+(?:" + "|".join(ALLOWED_SUBCOMMANDS) + r")\b")


def own_call(command: str, root: Path, cwd: Optional[str] = None) -> Optional[str]:
    """The `norma ...` call if `command` is one, allowing a leading `cd <project root> &&`
    (Claude often adds it; it changes nothing because our CLI always works on the project root)."""
    m = CD_PREFIX.match(command)
    if m:
        target = m.group("dir").strip("'\"")
        base = Path(cwd) if cwd else Path(root)
        try:
            same = (base / target).resolve() == Path(root).resolve()
        except OSError:
            same = False
        if not same:
            return None
        command = command[m.end():]
    return command if is_own_command(command) else None


def own_subcommands(command: str) -> List[str]:
    """Each norma subcommand in an own call: the first line's, and those of the calls allowed after a heredoc."""
    lines = command.strip("\n").split("\n")
    first = OWN_COMMAND.match(lines[0])
    if not first:
        return []
    subs, rest = [first.group("sub")], []
    if first.group("heredoc"):
        delim = first.group("delim")
        closing = [i for i, l in enumerate(lines) if l.strip() == delim]
        rest = lines[closing[0] + 1:] if closing else []
    for extra in rest:
        for part in re.split(r"\s*(?:;|&&)\s*", extra.strip()):
            x = OWN_COMMAND.match(part)
            if x:
                subs.append(x.group("sub"))
    return subs


def mixed_own_call(command: str) -> bool:
    """A Bash command that calls our CLI but also does something else: never auto-allowed."""
    return bool(OWN_MENTION.search(command))


def _ctx(event: str, text: str) -> Dict[str, Any]:
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}


def session_start(app: Norma, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    env_file = os.environ.get("CLAUDE_ENV_FILE")
    if env_file and data.get("session_id"):
        with open(env_file, "a") as f:  # tells our CLI (run by Claude via Bash) where the project and session are
            f.write(f"export NORMA_PROJECT_DIR={shlex.quote(str(app.root))}\n")
            f.write(f"export NORMA_SESSION_ID={shlex.quote(str(data['session_id']))}\n")
    notices: list = []
    user_notices: list = []
    context_notices: list = []
    if data.get("source") in ("compact", "clear"):
        app.reset_delivery()
    try:
        purged = app.sweep()
        if purged:
            notices.append(f"Norma removed {purged} stored item(s) that matched a secret value.")
        app.retire_orphans()
        events = app.check_lifecycle()
        if events:  # the person sees every change; Claude, those its context may not reflect yet
            user_notices.append(lifecycle_notice(events))
            context_notices.extend(lifecycle_notice([e for e in events if in_context(e)]).split("\n"))
        if data.get("source") == "resume":
            context_notices.append(correction_notice(app.corrections()))
        report = app.reconcile()
        for msg in report.get("md_conflicts", []):
            notices.append("Norma: " + msg + ".")
        for name in report["conflicts"]:
            notices.append(f"Norma: .claude/rules/norma/{name} was edited by hand; it is kept as is. "
                           "Run `norma reconcile --force` to regenerate it from the store.")
        items = load_knowledge(app.paths)["items"]
    except StoreCorrupt as e:
        notices.append(f"Norma: {e}. Run `norma repair`.")
        items = []
    app.prune_sessions()
    active = in_force(items)
    summary = f"Norma currently holds {len(active)} active item(s)."
    shown = [n for n in notices + context_notices if n]
    out = _ctx("SessionStart", PROTOCOL + "\n" + summary + ("\n" + "\n".join(shown) if shown else ""))
    if notices or user_notices:
        out["systemMessage"] = " ".join(notices + user_notices)
    return out


def correction_notice(changes) -> str:
    """For rules this session had in context that changed since: one line each, said once."""
    lines = []
    for c in changes:
        if c["status"] == "active":
            lines.append(f"Norma: rule {c['item']} was revised since it was loaded in this session; it now reads: {c['line'][2:]}")
        elif c["status"] == "needs-review":
            lines.append(f"Norma: rule {c['item']} (\"{c['statement']}\") is uncertain now ({c['reason']}). Do not apply it "
                         f"until the user confirms it: then `norma confirm {c['item']}`, or `norma forget {c['item']}`.")
        else:
            reason = c["reason"][len("ended: "):] if c["reason"].startswith("ended: ") else c["reason"]
            text = (f"Norma: rule {c['item']} (\"{c['statement']}\") no longer applies ({reason}). It was loaded earlier "
                    "in this session; act without it from now on.")
            if c.get("replacement"):
                text += f" It was replaced by: {c['replacement'][2:]}"
            lines.append(text)
    return "\n".join(lines)


def in_context(event) -> bool:
    """Events Claude is told about at once: reviews and notes, and any change to a CLAUDE.md line, since that file
    may have been read before the change."""
    return event["event"] in ("review", "note") or bool(event.get("md_file"))


def lifecycle_notice(events) -> str:
    """One line per lifecycle event; each event happens once, so each is explained once."""
    lines = []
    for e in events:
        if e["event"] == "ended":
            lines.append(f"Norma: rule {e['item']} (\"{e['statement']}\") ended because {e['reason']}. "
                         "It no longer applies, even if it was loaded earlier in this session; act without it.")
        elif e["event"] == "updated":
            lines.append(f"Norma: rule {e['item']} now refers to {e['new']} ({e['reason']}): {e['statement']}")
        elif e["event"] == "review":
            lines.append(f"Norma: rule {e['item']} (\"{e['statement']}\") needs review: {e['reason']}. It is not applied "
                         f"until confirmed. Ask the user; then `norma confirm {e['item']}` if it still holds as written, "
                         f"`norma forget {e['item']}` if not, or record a corrected rule that supersedes it.")
        elif e["event"] == "conflict":
            lines.append(f"Norma: {e['reason']}.")
        elif e["event"] == "note":
            lines.append(f"Norma: {e['reason']} ({e['item']}: \"{e['statement']}\"). "
                         f"If the user says it is over, run `norma end {e['item']}`.")
    return "\n".join(lines)


GIT_OR_MOVE = re.compile(r"(^|[;&|(\s])(git\s+(merge|pull|checkout|switch|rebase|mv|rm|branch|reset|commit|cherry-pick|revert|stash)|mv|rm)\s")


def _knowledge_block(intro: str, items) -> str:
    return intro + "\n" + "\n".join(projector.line(i) for i in items)


HOLD_NOTICE = {
    "declined": "Norma: the user asked not to remember this. Norma keeps nothing from this request (no cue, "
                "no failure notes, no record); do not run `norma record` for it, and do not save it anywhere else.",
    "no-writes": "Norma: the user asked for no file writes. Norma writes nothing during this request, and every "
                 "`norma` command that changes something (record, forget, enable-check, disable-check, ...) is held; "
                 "`norma status`, `norma why` and `norma check --staged` still run. Mention anything worth recording "
                 "in your answer instead.",
}
# The only own subcommands a held turn may run: they read and write nothing. Every other one, including any
# added later, changes state and is denied while the user asked for no writes.
READ_ONLY_SUBCOMMANDS = ("status", "why", "check")
TRANSCRIPT_TAIL = 2_000_000


def prompt_of(transcript_path: Any, prompt_id: Any, wait: float = 1.0) -> Optional[str]:
    """The text of prompt `prompt_id`, read from the session transcript (read-only).

    The transcript is written asynchronously, so a missing prompt is looked for again briefly.
    """
    if not transcript_path or not prompt_id:
        return None
    path = Path(str(transcript_path))
    deadline = time.time() + wait
    while True:
        try:
            with open(path, "rb") as f:
                f.seek(max(0, path.stat().st_size - TRANSCRIPT_TAIL))
                lines = f.read().decode("utf-8", "replace").splitlines()
        except OSError:
            return None
        for line in reversed(lines):
            if '"promptId"' not in line or str(prompt_id) not in line or '"type":"user"' not in line.replace(" ", ""):
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get("promptId") != prompt_id or d.get("type") != "user":
                continue
            content = (d.get("message") or {}).get("content")
            if isinstance(content, str):
                return content
            if isinstance(content, list):
                texts = [c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text"]
                if texts:
                    return "\n".join(texts)
        if time.time() >= deadline:
            return None
        time.sleep(0.1)


COMMIT_CHECK_NOTICE = {
    "future": "[norma] The user asks for their commits to be checked against a project rule from now on: once the rule "
              "(and any exception they stated) is recorded, run `norma enable-check <id>` and tell them the rule id and "
              "the exceptions it reports.",
    "past": "[norma] The user asks about commits that already exist: inspect them (git log, git show). Checking future "
            "commits is a separate request: do not run `norma enable-check` for this.",
    "unclear": "[norma] The user mentions checking commits against a rule. If it is not clear whether they mean their "
               "future commits (`norma enable-check <id>`) or commits that already exist (inspect them), ask one question.",
}


def user_prompt_submit(app: Norma, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    prompt = data.get("prompt") or ""
    parts = []
    held = cues.hold(prompt)
    if held:  # nothing from this prompt is kept: no lifecycle writes, no cue, no delivery marks
        parts.append(HOLD_NOTICE[held])
        due = app.deliver_for_prompt(prompt)
        if due:
            parts.append(_knowledge_block("Norma: project knowledge for this kind of task:", due))
        return _ctx("UserPromptSubmit", "\n\n".join(parts))
    app.note_transcript(data.get("transcript_path"))  # the path only; turns are read when an exception is recorded
    app.check_lifecycle(targets=False)  # conditions only: cheap, and nothing to do without any
    corrected = correction_notice(app.corrections())
    if corrected:
        parts.append(corrected)
    due = app.deliver_for_prompt(prompt)
    if due:
        parts.append(_knowledge_block("Norma: project knowledge for this kind of task:", due))
    asked = cues.commit_check(prompt)
    if asked:
        parts.append(COMMIT_CHECK_NOTICE[asked])
    label = cues.detect(prompt)
    if label:
        cue_id = app.open_cue(label, data.get("prompt_id"))
        parts.append(f"[norma cue {cue_id}] This message may state durable project knowledge ({label}). "
                     f"If it does, record it with \"cue\": \"{cue_id}\"; if it is only about the current task, run `norma dismiss {cue_id}`.")
    return _ctx("UserPromptSubmit", "\n\n".join(parts)) if parts else None


def instructions_loaded(app: Norma, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if data.get("file_path"):
        app.mark_loaded(data["file_path"])
    return None


def _who(item: Dict[str, Any]) -> str:
    speaker = item["source"].get("speaker", "user")
    name = ("the user" if speaker == "user" else speaker[6:] if speaker.startswith("named:")
            else "Norma observed and the user confirmed")
    return f"{name} set on {item['source']['date']}"


def guard_output(found: Dict[str, Any]) -> Dict[str, Any]:
    item = found["item"]
    what = "command" if found["action"] == "command" else "edit"
    why = f" Why: {item['rationale'].rstrip('.')}." if item.get("rationale") else ""
    alt = (item.get("guard") or {}).get("alternative") or "follow the rule, or ask the user whether it should change"
    rule = f"a rule {_who(item)} ({item['id']}): \"{item['statement']}\"{why}"
    if found["decision"] == "block":
        escalated = any("escalated" in r.get("change", "") for r in item.get("revisions", []))
        how = ("It has blocked since its second distinct breach." if escalated
               else "The user asked for it to be blocked." if item["source"]["speaker"] != "observed"
               else "The user confirmed it and asked for it to be blocked.")
        reason = (f"Norma blocked this {what}: it breaks {rule} {how} Instead: {alt}. "
                  f"Lift it only if the user says so: `norma forget {item['id']}` (or `norma end {item['id']}` "
                  "when a temporary rule is over).")
        return {"systemMessage": f"Norma blocked a {what} that breaks {item['id']}: {item['statement']}",
                "hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": reason}}
    text = (f"[norma guard] This {what} goes against {rule} Instead: {alt}. It was allowed this once "
            f"(attempt {found['attempt'] or 1}); the next distinct attempt will be blocked. Do not repeat it unless "
            "the user lifts the rule.")
    return {"systemMessage": f"Norma reminded Claude of {item['id']} (attempt {found['attempt'] or 1}; the next one is blocked)",
            "hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": text}}


def pre_tool_use(app: Norma, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    tool = data.get("tool_name")
    command = str((data.get("tool_input") or {}).get("command") or "") if tool == "Bash" else ""
    own = own_call(command, app.root, data.get("cwd")) if command else None
    if own:
        if app.read_only and any(sub not in READ_ONLY_SUBCOMMANDS for sub in own_subcommands(own)):
            return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                           "permissionDecisionReason": "Norma: the user asked in this request not to remember "
                                           "this or not to write files, so nothing is recorded or changed now."}}
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow",
                                       "permissionDecisionReason": "Norma's own knowledge CLI"}}
    if command and mixed_own_call(command):
        # Claude Code's own checks would refuse the heredoc with a confusing message; say what works instead.
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": "Norma: run `norma` as a Bash call of its own, with "
                                       "nothing before or after it (no cd, no other commands; the JSON goes in the quoted "
                                       "heredoc `<<'EOF'`). Run any other commands in a separate call. Nothing ran."}}
    # First-write delivery comes before guards: it is context, never a violation, and is not counted.
    if tool == "Write":
        path = (data.get("tool_input") or {}).get("file_path") or ""
        due = app.first_write_gate(path) if path else []
        if due:
            reason = ("Norma: project knowledge applies where this new file is being created, and it was not in context yet:\n"
                      + "\n".join(projector.line(i) for i in due)
                      + "\nRe-issue the write so that it follows this (adjust the path or content if needed). It will not be held again.")
            return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                           "permissionDecisionReason": reason}}
    found = app.check_guards(tool, data.get("tool_input") or {}, data.get("cwd"), data.get("prompt_id"), data.get("tool_use_id"))
    if found:
        return guard_output(found)
    if tool != "Bash":
        return None
    advised = app.advise_before(command)
    if advised and app.read_only:  # a held turn cannot note that it told, so holding would repeat: tell, run
        return _ctx("PreToolUse", advised)
    if advised:  # once per session, before the next run of a procedure that keeps failing: context, never a guard
        return {"systemMessage": "Norma: an advisory about a procedure that keeps failing",
                "hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": advised + "\nRe-issue the command if it still fits, or "
                                       "take the suggested step first. It will not be held again in this session."}}
    due = app.deliver_for_command(command, data.get("cwd")) if command else []
    if due and any(i.get("narrows") for i in due):  # an exception permits this: tell, never hold
        return _ctx("PreToolUse", _knowledge_block("Norma: an exception applies to this command:", due))
    if due:
        reason = _knowledge_block("Norma: project knowledge applies to this command, and it was not in context yet:", due)
        reason += "\nRe-issue the command if it still fits, or follow this knowledge instead. It will not be held again."
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": reason}}
    return None


def lesson_notice(lesson: Dict[str, str]) -> str:
    cid = lesson["cue"]
    when = "In earlier sessions" if lesson.get("advisory") else "Earlier in this session"
    return (f"[norma lesson {cid}] {when} `{lesson['failed']}` failed, and `{lesson['worked']}` has now "
            "succeeded for what looks like the same task. Record it unless the failure was flaky, specific to this machine, "
            "or the user asked for a one-off: a failure that comes from how the project is set up (where a command must run "
            "from, a wrapper, a required flag or tool) will happen again in the next session. Record it once as a procedure with \"speaker\": \"observed\" and "
            f"\"cue\": \"{cid}\": the statement says what to run "
            "and from where (the command that worked) and what not to use instead; give a rationale only if the failure "
            "output itself showed the cause, otherwise null; scope it to the part of the project it concerns (\"paths\" for that "
            "area plus \"tasks\" triggers naming the task, e.g. \"billing tests\"). Never copy output, values or tokens into it. "
            f"If it is not a durable lesson, run `norma dismiss {cid}`."
            + (f" Recording it with \"cue\": \"{cid}\" replaces advisory {lesson['advisory']} (`{lesson['failed']}` kept failing in "
               "earlier sessions)." if lesson.get("advisory") else ""))


def post_tool_use_failure(app: Norma, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """A Bash command exited non-zero: journal what it was for (never its output)."""
    command = ((data.get("tool_input") or {}).get("command") or "").strip()
    code = None
    if data.get("tool_name") == "Bash" and command and not data.get("is_interrupt") and not own_call(command, app.root, data.get("cwd")):
        code = exit_code(str(data.get("error") or ""))
    if code:
        error = str(data.get("error") or "")
        # The line's exit names the task step only when it is the step's own, or the runner's report says it failed.
        found = failed_step(command, code, error.split("\n", 1)[1] if "\n" in error else "", app.root, data.get("cwd"))
        if found:
            step, step_code = found
            app.observe_failure(step, step_code, data.get("prompt_id"))
            app.observe_procedure_failure(step, step_code, error, data.get("tool_use_id"), verdict=step_code is None)
    return None


def post_tool_use(app: Norma, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    command = ((data.get("tool_input") or {}).get("command") or "").strip()
    if data.get("tool_name") == "Bash" and command and not is_own_command(command):
        parts = []
        state, step, code = outcome(command, data.get("tool_response"))
        lesson = None
        if state == "failed":  # a failure the shell hid (`cmd; echo $?`, a pipe, Claude Code's hiddenRunFailure)
            response = data.get("tool_response") if isinstance(data.get("tool_response"), dict) else {}
            stdout = str(response.get("stdout") or "")
            text = "\n".join(t for t in (stdout, str(response.get("stderr") or "")) if t)
            # Only the marker's code for its own step, or the runner's own report, names the step that failed.
            found = failed_step(step, code, text, app.root, data.get("cwd"))
            if found:
                step, code = found
                app.observe_failure(step, code, data.get("prompt_id"))
                app.observe_procedure_failure(step, code, stdout, data.get("tool_use_id"), verdict=code is None)
        elif state == "ok":
            lesson = app.observe_success(step, data.get("prompt_id"))
        if lesson:
            parts.append(lesson_notice(lesson))
        if GIT_OR_MOVE.search(command + " "):
            events = app.check_lifecycle()
            parts += [correction_notice(app.corrections()),
                      lifecycle_notice([e for e in events if in_context(e) or e["event"] == "conflict"])]
        if any(parts):
            return _ctx("PostToolUse", "\n".join(p for p in parts if p))
        return None
    own = own_call(command, app.root, data.get("cwd")) if data.get("tool_name") == "Bash" else None
    if not own or not (own.startswith("norma record") or own.startswith("norma undo")):
        return None
    response = data.get("tool_response")
    stdout = response.get("stdout", "") if isinstance(response, dict) else str(response or "")
    try:
        result = json.loads(stdout)
    except ValueError:
        return None
    if result.get("result") == "undone":
        return {"systemMessage": f"Norma undid change {result['op']}" + (f" (restored the line in {result['file']})" if result.get("file") else "")}
    if result.get("result") == "recorded":
        msg = f"Norma kept {result['item']}: {result['statement']} -> {result['delivered_via']}"
        if result.get("superseded"):
            msg += " (replaces " + ", ".join(result["superseded"]) + ")"
        return {"systemMessage": msg}
    if result.get("result") == "rejected" and "secret" in str(result.get("reason", "")):
        return {"systemMessage": "Norma withheld a record that looked like it contained a secret."}
    return None


def stop(app: Norma, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if data.get("stop_hook_active") or app.read_only:
        return None
    remind = app.cues_to_remind()
    if not remind:
        return None
    ids = ", ".join(f"{c['id']} ({c['label']})" for c in remind)
    return _ctx("Stop", f"Norma: cue(s) {ids} are still unresolved. Record durable knowledge with the cue id, "
                        f"or run `norma dismiss <id>` if it was only about this task. This reminder appears once.")


HANDLERS = {
    "session-start": session_start,
    "user-prompt-submit": user_prompt_submit,
    "instructions-loaded": instructions_loaded,
    "pre-tool-use": pre_tool_use,
    "post-tool-use": post_tool_use,
    "post-tool-use-failure": post_tool_use_failure,
    "stop": stop,
}


def run(event: str, stdin: str) -> Optional[Dict[str, Any]]:
    data = json.loads(stdin or "{}")
    handler = HANDLERS.get(event)
    if handler is None:
        return None
    root = find_root(data.get("cwd"))
    held = None
    if event == "user-prompt-submit":
        held = cues.hold(data.get("prompt") or "")
    elif event != "session-start":
        # Wait for a lagging transcript only where a hold changes the outcome: our own writes and
        # the failure journal. Elsewhere a missed hold costs nothing that is kept.
        command = str((data.get("tool_input") or {}).get("command") or "")
        matters = event.startswith("post-tool-use") or (event == "pre-tool-use" and is_own_command(command))
        held = cues.hold(prompt_of(data.get("transcript_path"), data.get("prompt_id"), wait=1.0 if matters else 0) or "")
    app = Norma(root, session_id=str(data.get("session_id") or "") or None, read_only=bool(held))
    return handler(app, data)


def main(event: str) -> int:
    try:
        out = run(event, sys.stdin.read())
        if out:
            sys.stdout.write(json.dumps(out))
    except Exception as e:  # fail open, and keep diagnostics free of input data
        if os.environ.get("NORMA_DEBUG"):
            sys.stderr.write(f"norma hook {event}: {type(e).__name__}\n")
    return 0
