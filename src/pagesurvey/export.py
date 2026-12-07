"""Text-only exports; Markdown never embeds remote images or HTML."""
import html
import json
import re


def to_json(result: dict) -> str:
    return json.dumps(result, ensure_ascii=False, indent=2) + "\n"


def _text(value):
    value = html.escape(str(value), quote=False)
    return re.sub(r"([\\`*_{}\[\]()>#+.!|~-])", r"\\\1", value)


def to_markdown(result: dict) -> str:
    lines = ["# Page survey", "", f"Start URL: {_text(result['start_url'])}", ""]
    for page in result["pages"]:
        lines += [f"## {_text(page.get('title') or page['url'])}", "", f"URL: {_text(page['url'])}", ""]
        if page.get("error"):
            lines += [f"Status: {_text(page['error'])}", ""]
        if page.get("description"):
            lines += [_text(page["description"]), ""]
        if page.get("text"):
            lines += [_text(page["text"]), ""]
        if page.get("links"):
            lines += ["### Links", ""]
            lines += [f"- {_text(link['text'] or link['url'])}: {_text(link['url'])}" for link in page["links"]]
            lines += [""]
    lines += [f"Stop reason: {_text(result['stop_reason'])}", ""]
    return "\n".join(lines)
