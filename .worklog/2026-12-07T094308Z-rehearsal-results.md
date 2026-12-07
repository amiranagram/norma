**Their words:**

(no new messages since the last entry; this turn reported the results of the rehearsal they requested)

**What I did:**

- I let all six copies finish (three pairs, Norma on/off, each a teaching session then a fresh follow-up session). Every session exited 0.
- I parsed the stream-json transcripts. The first reader path was app/PartnerFeeds/RefundSheetReader.php in all three Norma copies. The baselines wrote app/Services/PartnerRefundCsvReader.php, app/Services/RefundCsvReader.php and app/Services/RefundCsvReader.php.
- In all three Norma stores the item has speaker named:Lina and the rationale "Support looks them up by class name".
- I traced one deviation in pair 2 (Norma on). The prompt hook injected nothing because the item was scoped to app/PartnerFeeds/**, and deliver_for_prompt (service.py:1286-1291) requires the prompt to name that area. The PreToolUse hook then held the first Write once and delivered the rule. The re-issued write went to the same correct path. I did not fix anything.
- I did not edit prompts or retry anything. The product repo, demo and remote were untouched.

**Files changed:** none in the repo; fixture, configs and transcripts are in /tmp/claude-1000/s/398498202795/scratchpad/rehearsal

**Where it stands:** done: results reported, and the pair-2 delivery gap is identified but not fixed, as asked.
