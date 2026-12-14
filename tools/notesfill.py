"""Template fill-in prompts left in a game's notes (`<why no approach failed this stage>`): ONE helper for the runner, stage_close
--dry-run and learncheck (nexclash/knowledge_page.py keeps its own list of the template's longer prompts)."""
import os
import re

TEMPLATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools', 'templates', 'game_notes.md')
PLACEHOLDER = re.compile(r'<(?!hex>|path>|blob>)[^<>\n]{2,}>')


def placeholder_lines(text, sections=None, width=90):
    """The lines of a notes text that still hold a template `<...>` placeholder (comments and `code` spans ignored). sections: only
    under `## ` headings starting with one of these; '' means the title line."""
    text = re.sub(r'<!--.*?-->', '', text.replace('\r\n', '\n'), flags=re.S)
    cur, out = '', []
    for line in text.splitlines():
        if line.startswith('#'):
            cur = line[3:].strip() if line.startswith('## ') else ''
        if sections is not None and not any(s == cur if s == '' else cur.startswith(s) for s in sections):
            continue
        if PLACEHOLDER.search(re.sub(r'`[^`]*`', '', line)):
            out.append(line.strip()[:width])
    return out


def template_tokens(template=None):
    """The `<...>` prompts the notes template itself holds (the text of tools/templates/game_notes.md unless given)."""
    if template is None:
        with open(TEMPLATE, encoding='utf-8') as f:
            template = f.read()
    text = re.sub(r'<!--.*?-->', '', template.replace('\r\n', '\n'), flags=re.S)
    found = {m for line in text.splitlines() for m in PLACEHOLDER.findall(re.sub(r'`[^`]*`', '', line))}
    return {m for m in found if re.search(r'[ |]', m)}        # a bare word (<game>, <reason>) is also ordinary prose


def left_over(text, tokens=None):
    """The lines of a notes text that still hold one of the template's own prompts (an untouched or half-filled template). Other
    `<...>` in prose or tables are not the template's and pass."""
    tokens = template_tokens() if tokens is None else tokens
    return [x[:90] for x in placeholder_lines(text, width=None) if any(t in re.sub(r'`[^`]*`', '', x) for t in tokens)]


def problem(rel, text, tokens=None):
    """None, or one line naming how many template lines are left in `rel` and the first of them."""
    left = left_over(text, tokens)
    if not left:
        return None
    return '%s: still holds the template\'s fill-in prompts (%d line%s), e.g. %s: write what happened in their place' % (
        rel, len(left), '' if len(left) == 1 else 's', left[0])
