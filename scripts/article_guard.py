"""
Calls Claude for an article and makes sure the article is not cut off.

The old scripts used max_tokens=4096 (neetgov 1500). Long articles hit that cap
and were published ending mid-sentence. This helper:
  - raises the cap to 16,000 tokens,
  - if Claude still stops because of the cap, tries once more,
  - if it is cut off again, stops the run with an error (red run in GitHub)
    so a half article is never published.
"""
import re
import sys

# 28 Dec 2026: neet2028 published an article with Claude's own working notes in it
# ("Hmm, this doesn't look clean. Let me recalculate"). Such text is now rejected.
_LEAK = re.compile(
    r"\bhmm\b|\blet me (?:re-?calculate|recheck|redo|try|just|check|fix|correct|rewrite|use a simpler|assume)"
    r"|\bI(?:'ve| have)? (?:made|introduced) (?:a|an) (?:\w+ )?(?:error|mistake)|as I(?:'ve| have) written it"
    r"|\bI need to (?:recalculate|recheck|redo)|\bwait,? (?:no|that|let|actually)\b|\bwait\s*[—–-]|still (?:messy|not clean)", re.I)

MAX_TOKENS = 16000


def create(client, **kwargs):
    kwargs["max_tokens"] = max(int(kwargs.get("max_tokens", 0)), MAX_TOKENS)
    for attempt in range(3):
        message = client.messages.create(**kwargs)
        if message.stop_reason == "max_tokens":
            print(f"Article was cut off at the length limit (attempt {attempt + 1}), retrying...")
            continue
        text = "".join(getattr(b, "text", "") for b in message.content)
        leak = _LEAK.search(re.sub(r"<[^>]+>", " ", text))
        if leak:
            print(f"Article contains working notes ({leak.group(0)!r}, attempt {attempt + 1}), retrying...")
            continue
        return message
    print("ERROR: no clean, complete article after 3 tries - not publishing.")
    sys.exit(1)
