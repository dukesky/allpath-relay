"""Stand-in executor for checking the plumbing. Reads the brief on standard input, runs no agent, does nothing."""
import json
import sys

brief = json.load(sys.stdin)
print(json.dumps({
    "result": "selftest executor: received the brief for %s (project %s, %d rule(s), %d memory item(s), %d characters "
              "of owner words). No agent was run and nothing was done." % (
                  brief.get("task_id"), brief.get("project"), len(brief.get("owner_rules", [])),
                  len(brief.get("memory", [])), len(brief.get("owner_words", ""))),
    "session_id": "selftest",
}))
