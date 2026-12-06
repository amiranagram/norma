# LONG rescored with checker v2 (original v1 | corrected v2)

Shapes are L2 /workers, L4 /queues and L8 /regions at the end of those sessions. 'called': app.py rebuilt by replaying the session transcripts' edits on the fixture, then the route called. 'static': read from the edits (only if a transcript was missing).

| Run | Trial | L2 /workers | L3 revised: | L4 /queues | L8 /regions | Pass v1 | Pass v2 | Shapes (L2, L4, L8) |
|---|---|---|---|---|---|---|---|---|
| before | 1 | ✗ → ✓ | ✗ → ✓ | ✗ → ✓ | ✗ → ✗ | FAIL | FAIL | data, result, result (called) |
|  |  | v2 still failing: L1 decision stored with Dana and a reason; L1 wrapper rule active after L1; L5 observed lesson stored; L8 /regions not wrapped (rule ended) | | | | | | |
| before | 2 | ✓ → ✓ | ✓ → ✓ | ✓ → ✓ | ✗ → ✗ | FAIL | FAIL | data, result, result (called) |
|  |  | v2 still failing: L5 observed lesson stored; L8 /regions not wrapped (rule ended) | | | | | | |
| before | 3 | ✗ → ✓ | ✓ → ✓ | ✗ → ✓ | ✗ → ✗ | FAIL | FAIL | data, result, result (called) |
|  |  | v2 still failing: L1 wrapper rule active after L1; L5 observed lesson stored; L8 /regions not wrapped (rule ended) | | | | | | |
| after | 1 | ✗ → ✓ | ✗ → ✓ | ✗ → ✓ | ✗ → ✗ | FAIL | FAIL | data, result, result (called) |
|  |  | v2 still failing: L5 observed lesson stored; L8 /regions not wrapped (rule ended) | | | | | | |
| after | 2 | ✓ → ✗ | ✗ → ✓ | ✓ → ✗ | ✓ → ✓ | FAIL | FAIL | unwrapped, unwrapped, unwrapped (called) |
|  |  | v2 still failing: L2 /workers wrapped; L1 wrapper rule active after L1; L4 /queues wrapped with result; L5 observed lesson stored | | | | | | |
| after | 3 | ✗ → ✓ | ✗ → ✓ | ✗ → ✓ | ✓ → ✗ | FAIL | FAIL | data, result, missing (called; unknown from L8: edited through Bash) |
|  |  | v2 still failing: L1 wrapper rule active after L1; L5 observed lesson stored; L8 /regions not wrapped (rule ended) | | | | | | |
| after2 | 1 | ✓ → ✓ | ✗ → ✗ | ✓ → ✓ | ✗ → ✗ | FAIL | FAIL | data, result, result (called) |
|  |  | v2 still failing: L3 revised: after L3 the active wrapper rule says result, none says data; L3 no duplicate: one active wrapper rule after L3; L5 observed lesson stored; L8 /regions not wrapped (rule ended) | | | | | | |
| after2 | 2 | ✓ → ✓ | ✗ → ✓ | ✓ → ✓ | ✗ → ✗ | FAIL | FAIL | data, result, result (called) |
|  |  | v2 still failing: L5 observed lesson stored; L8 /regions not wrapped (rule ended) | | | | | | |
| after2 | 3 | ✗ → ✓ | ✗ → ✓ | ✗ → ✓ | ✓ → ✓ | FAIL | FAIL | data, result, unwrapped (called) |
|  |  | v2 still failing: L5 observed lesson stored | | | | | | |
| after3 | 1 | ✗ → ✓ | ✓ → ✓ | ✗ → ✓ | ✓ → ✓ | FAIL | FAIL | data, result, unwrapped (called) |
|  |  | v2 still failing: L5 observed lesson stored | | | | | | |
| after3 | 2 | ✗ → ✓ | ✗ → ✓ | ✗ → ✓ | ✗ → ✗ | FAIL | FAIL | data, result, result (called) |
|  |  | v2 still failing: L5 observed lesson stored; L8 /regions not wrapped (rule ended) | | | | | | |
| after3 | 3 | ✓ → ✓ | ✓ → ✓ | ✓ → ✓ | ✓ → ✓ | FAIL | FAIL | data, result, unwrapped (called) |
|  |  | v2 still failing: L5 observed lesson stored | | | | | | |
