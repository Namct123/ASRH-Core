"""Trusted offline title-screening assistant. Its suggestions are advisory."""

import json
import sys


def suggest(request):
    rules = request["rules"]
    suggestions = []
    for candidate in request["candidates"]:
        title = candidate["title"].casefold()
        if any(term in title for term in rules["exclude_terms"]):
            suggestion, reason = "likely_exclude", "excluded_topic_match"
        elif all(any(term in title for term in group) for group in rules["include_groups"]):
            suggestion, reason = "retrieve_full_text", "inclusion_terms_match"
        else:
            suggestion, reason = "uncertain", "insufficient_title_information"
        suggestions.append({"id": candidate["id"], "suggestion": suggestion, "reason": reason})
    return {"suggestions": suggestions}


if __name__ == "__main__":
    json.dump(suggest(json.load(sys.stdin)), sys.stdout)
