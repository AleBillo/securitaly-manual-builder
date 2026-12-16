"""Lossless Markdown blocks: existing source remains authoritative.

The visual editor changes individual blocks; unfamiliar syntax is preserved.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from functools import lru_cache
import re
import string
from urllib.parse import quote, unquote

from markdown_it import MarkdownIt
from markdown_it.tree import SyntaxTreeNode


def markdown_parser():
    # Support only inline markup; engine escapes all HTML other than basic bold/italic.
    return MarkdownIt('commonmark', {'html': True}).enable('table').disable('html_block')


def tree(source):
    return SyntaxTreeNode(markdown_parser().parse(source))


def plain(node):
    if node.type in ('text', 'text_special', 'code_inline'):
        return node.content
    if node.type in ('softbreak', 'hardbreak'):
        return ' '
    if node.type == 'html_inline':
        return '' if node.content in ('<b>','</b>','<i>','</i>') else node.content
    return ''.join(plain(c) for c in node.children)


def escape_text(value):
    return ''.join('\\' + c if c in string.punctuation and c not in "',:;/?@\"=~" else c for c in value)


def inline_runs(node, tags=()):
    """Editable text, bold and italic. Other inline constructs stay advanced."""
    kind = node.type
    if kind in ('text','text_special'):
        return [(node.content, tags)]
    if kind in ('softbreak', 'hardbreak'):
        return [(' ' if kind == 'softbreak' else '\n', tags)]
    if kind == 'strong':
        tags = tuple(sorted(set(tags + ('bold',))))
    elif kind == 'em':
        tags = tuple(sorted(set(tags + ('italic',))))
    elif kind not in ('paragraph', 'inline', 'blockquote'):
        raise ValueError('Formattazione avanzata')
    runs = []
    stack = []
    for child in node.children:
        if child.type == 'html_inline':
            value = child.content
            if value in ('<b>','<i>'):
                stack.append('bold' if value=='<b>' else 'italic')
            elif value in ('</b>','</i>') and stack and stack[-1]==('bold' if value=='</b>' else 'italic'):
                stack.pop()
            else:
                raise ValueError('Formattazione avanzata')
        else:
            runs.extend(inline_runs(child, tuple(sorted(set(tags+tuple(stack))))))
    if stack:
        raise ValueError('Formattazione avanzata')
    return runs


def rich_markdown(runs):
    """Use ordinary Markdown where lossless; fall back to safe inline b/i tags.

    Markdown cannot express all adjacent/overlapping formatting ranges.
    HTML tags are restricted to b/i and interpreted as text by other inputs.
    """
    combined = []
    for value, tags in runs:
        tags = tuple(sorted(set(tags)))
        if combined and combined[-1][1] == tags:
            combined[-1] = (combined[-1][0] + value, tags)
        else:
            combined.append((value, tags))
    def encode(html=False):
        parts = []
        for value, tags in combined:
            for i, line in enumerate(value.split('\n')):
                if i: parts.append('\\\n')
                if not line.strip():
                    parts.append(line); continue
                lead = line[:len(line) - len(line.lstrip())]
                tail = line[len(line.rstrip()):]
                body = escape_text(line.strip())
                if html:
                    for tag in tags:
                        mark = 'b' if tag=='bold' else 'i'
                        body = f'<{mark}>{body}</{mark}>'
                    parts.append(lead + body + tail)
                else:
                    marker = ('**' if 'bold' in tags else '') + ('*' if 'italic' in tags else '')
                    parts.append(lead + marker + body + marker + tail)
        return ''.join(parts).rstrip('\n')
    def signature(seq):
        return [(c,tuple(t) if not c.isspace() else ()) for v,t in seq for c in v]
    result=encode()
    try:
        nodes=tree(result).children
        if len(nodes)==1 and nodes[0].type=='paragraph' and signature(inline_runs(nodes[0]))==signature(combined):
            return result
    except ValueError:
        pass
    return encode(html=True)


def image_markdown(images):
    return ' '.join(f'![{escape_text(caption)}](<{quote(path, safe="/._-~")}>)' for path, caption in images)


def table_markdown(rows, alignments):
    def cell(text):
        # Existing inline Markdown is supported; protect literal unescaped pipes.
        return re.sub(r'(?<!\\)\|', r'\\|', text.replace('\n', ' ')).strip()
    sep = {'left': ':---', 'right': '---:', 'center': ':---:', '': '---'}
    return '\n'.join(['| ' + ' | '.join(cell(v) for v in rows[0]) + ' |',
                      '| ' + ' | '.join(sep.get(a, '---') for a in alignments) + ' |'] +
                     ['| ' + ' | '.join(cell(v) for v in row) + ' |' for row in rows[1:]])


@dataclass
class Block:
    raw: str
    gap: str = '\n\n'

    def info(self):
        return classify(self.raw)


@lru_cache(maxsize=2048)
def classify(raw):
    nodes = tree(raw).children
    if len(nodes) != 1:
        return 'raw', {'text': raw}
    node = nodes[0]
    kind = node.type
    if kind == 'heading' and node.tag in ('h1','h2','h3'):
        return 'heading', {'level': int(node.tag[1]), 'text': plain(node)}
    if kind == 'paragraph':
        items = [c for c in node.children[0].children if c.type not in ('softbreak','hardbreak') and not (c.type == 'text' and not c.content.strip())]
        if items and len(items) <= 3 and all(c.type == 'image' for c in items):
            return 'images', {'images': [(unquote(c.attrs.get('src', '')), plain(c)) for c in items]}
        try:
            return 'text', {'runs': inline_runs(node)}
        except ValueError:
            pass
    if kind == 'blockquote' and len(node.children) == 1:
        try:
            return 'warning', {'runs': inline_runs(node)}
        except ValueError:
            pass
    if kind in ('bullet_list','ordered_list'):
        if all(len(item.children)==1 and item.children[0].type=='paragraph' for item in node.children):
            entries = [item.children[0].children[0].content for item in node.children]
            if all('\n' not in e for e in entries):
                return 'list', {'ordered': kind=='ordered_list', 'items': entries, 'start': int(node.attrs.get('start', 1))}
    if kind == 'table':
        rows = []
        alignment = []
        for section in node.children:
            for row in section.children:
                rows.append([c.children[0].content for c in row.children])
                if not alignment:
                    alignment = [c.attrs.get('style', '').replace('text-align:', '') for c in row.children]
        if rows and rows[0]:
            return 'table', {'rows': rows, 'align': alignment}
    if kind == 'hr':
        return 'separator', {}
    return 'raw', {'text': raw}


class Document:
    def __init__(self, source=''):
        self.prefix = ''
        self.blocks = []
        lines = source.splitlines(keepends=True)
        # Partition original source using AST line maps; no reconstruction of unedited blocks.
        cursor = 0
        for node in tree(source).children:
            if node.map is None:
                continue
            start, end = node.map
            self._append_gap(''.join(lines[cursor:start]))
            raw = ''.join(lines[start:end])
            content = raw.rstrip('\r\n')
            self.blocks.append(Block(content, raw[len(content):]))
            cursor = end
        self._append_gap(''.join(lines[cursor:]))

    def _append_gap(self, value):
        if not value:
            return
        if value.strip():
            raw = value.rstrip('\r\n')
            self.blocks.append(Block(raw, value[len(raw):]))
        elif self.blocks:
            self.blocks[-1].gap += value
        else:
            self.prefix += value

    def source(self):
        return self.prefix + ''.join(b.raw + b.gap for b in self.blocks)

    def normalize(self):
        for b in self.blocks:
            b.gap = '\n\n'
        if self.blocks:
            self.blocks[-1].gap = '\n'

    def insert(self, index, raw):
        self.blocks.insert(index, Block(raw))
        self.normalize()

    def move(self, old, new):
        self.blocks.insert(new, self.blocks.pop(old))
        self.normalize()

    def delete(self, index):
        del self.blocks[index]
        self.normalize()

    def heading_level(self, index):
        kind, data = self.blocks[index].info()
        return data['level'] if kind == 'heading' else None

    def group_end(self, index):
        level = self.heading_level(index)
        if level is None:
            return index + 1
        for j in range(index + 1, len(self.blocks)):
            next_level = self.heading_level(j)
            if next_level is not None and next_level <= level:
                return j
        return len(self.blocks)

    def heading_insert_after(self, index, level):
        current = self.heading_level(index)
        if current is None:
            return index + 1
        if current <= level:
            return self.group_end(index)
        for j in range(index - 1, -1, -1):
            previous = self.heading_level(j)
            if previous is not None and previous <= level:
                return self.group_end(j)
        return index + 1

    def move_group(self, index, direction):
        level = self.heading_level(index)
        if level is None:
            target = index + direction
            if 0 <= target < len(self.blocks):
                self.move(index, target)
                return target
            return index
        end = self.group_end(index)
        if direction == 1:
            if end >= len(self.blocks) or self.heading_level(end) != level:
                return index
            next_end = self.group_end(end)
            self.blocks[index:next_end] = self.blocks[end:next_end] + self.blocks[index:end]
            self.normalize()
            return index + next_end - end
        for previous in range(index - 1, -1, -1):
            pl = self.heading_level(previous)
            if pl is not None and pl < level:
                break
            if pl == level:
                self.blocks[previous:end] = self.blocks[index:end] + self.blocks[previous:index]
                self.normalize()
                return previous
        return index

    def duplicate_group(self, index):
        end = self.group_end(index)
        self.blocks[end:end] = [Block(b.raw, b.gap) for b in self.blocks[index:end]]
        self.normalize()
        return end

    def delete_group(self, index):
        del self.blocks[index:self.group_end(index)]
        self.normalize()

    def outline(self):
        counters = [0,0,0]
        labels = []
        for b in self.blocks:
            kind, data = b.info()
            if kind == 'heading':
                level = data['level']
                counters[level-1] += 1
                for i in range(level, 3): counters[i] = 0
                number = '.'.join(map(str,counters[:level]))
                labels.append((kind, number + '  ' + data['text'], level))
            elif kind in ('text','warning'):
                labels.append((kind, ''.join(v for v,t in data['runs']).replace('\n',' '), 0))
            elif kind == 'images':
                labels.append((kind, '  /  '.join(Path(p).name for p,c in data['images']), 0))
            elif kind == 'table':
                labels.append((kind, f"{len(data['rows'])-1} righe × {len(data['rows'][0])} colonne", 0))
            elif kind == 'list':
                labels.append((kind, f"{len(data['items'])} elementi", 0))
            else:
                labels.append((kind, 'Separatore' if kind=='separator' else (b.raw.splitlines() or ['Blocco vuoto'])[0], 0))
        return labels

    def node_indices(self):
        """Associate editor block indices to AST indices for actual PDF page lookup."""
        indices = {}
        position = len(self.prefix)
        source = self.source()
        nodes = tree(source).children
        starts = [n.map[0] if n.map else -1 for n in nodes]
        for i,b in enumerate(self.blocks):
            # Count physical lines in the complete source up to the block.
            line = source[:position].count('\n')
            if line in starts:
                indices[i] = starts.index(line)
            position += len(b.raw+b.gap)
        return indices
