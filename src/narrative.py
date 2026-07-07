"""Narrative generator for the site bulletin.

Default: deterministic, rule-based text (reproducible, no dependencies).
Optional: if --llm is passed AND the ANTHROPIC_API_KEY environment variable
is set by the user, the draft is rewritten by Claude for fluency. The key is
read from the environment only; it is never stored or logged.
"""
import json
import os
import urllib.request

STRESS, IMPROVE = -0.08, 0.08


def rule_based(site, stats):
    s = []
    s.append(f"Between {stats['cur_window']} the median NDVI over "
             f"{site} was {stats['ndvi_mean']:.2f}, compared with "
             f"{stats['ndvi_prev_mean']:.2f} for the same window one year "
             f"earlier (anomaly {stats['anom_mean']:+.2f}).")
    if stats["pct_stress"] >= 15:
        s.append(f"{stats['pct_stress']:.0f}% of the site shows a negative "
                 f"anomaly beyond {STRESS} — localises where vegetation "
                 "condition declined; worth a field check.")
    elif stats["pct_improve"] >= 15:
        s.append(f"{stats['pct_improve']:.0f}% of the site improved beyond "
                 f"+{IMPROVE} versus last year.")
    else:
        s.append("The interannual anomaly is small and spatially scattered — "
                 "no structural change signal at this resolution.")
    top = list(stats["composition"].items())[:3]
    s.append("Land cover (ESA WorldCover 2021): " +
             ", ".join(f"{k} {v:,.0f} ha" for k, v in top) + ".")
    s.append(f"Composites used {stats['n_scenes_cur']} current and "
             f"{stats['n_scenes_prev']} reference scenes; "
             f"{stats['valid_cur']:.0%} of pixels cloud-free after masking.")
    return " ".join(s)


def llm_polish(draft, site):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        return draft, "template (no ANTHROPIC_API_KEY set)"
    try:
        body = json.dumps({
            "model": "claude-haiku-4-5-20251001", "max_tokens": 400,
            "messages": [{"role": "user", "content":
                "Rewrite this vegetation-monitoring summary for a "
                "non-technical landowner. Keep every number exactly as is, "
                "3-4 sentences, plain professional English, no headers:\n\n"
                + draft}],
        }).encode()
        req = urllib.request.Request(
            "https://api.anthropic.com/v1/messages", data=body,
            headers={"x-api-key": key, "anthropic-version": "2023-06-01",
                     "content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            out = json.loads(r.read())
        return out["content"][0]["text"].strip(), "LLM-polished (Claude)"
    except Exception as exc:
        return draft, f"template (LLM unavailable: {str(exc)[:40]})"
