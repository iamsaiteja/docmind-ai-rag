"""Small, validated preferences. Raw conversations from other chats never enter prompts."""
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

MARK = '[[NEXT_QUESTIONS]]'


class Preferences(BaseModel):
    model_config = ConfigDict(extra='forbid')
    style: Literal['auto', 'simple', 'steps', 'brief', 'detailed', 'table'] = 'auto'
    language: Literal['auto', 'roman-te', 'roman-hi', 'english'] = 'auto'
    topics: list[Literal['construction', 'programming', 'study', 'costs', 'careers', 'design']] = Field(
        default_factory=list, max_length=2)


def extra_instructions(request):
    parts = []
    pref = request.preferences
    if pref:
        parts.append("These are style defaults only. The user's current request takes precedence.")
        language = {'roman-te': 'Telugu written in English letters', 'roman-hi': 'Hindi written in English letters',
                    'english': 'English'}.get(pref.language)
        if language:
            parts.append('Use ' + language + '.')
        style = {'simple': 'Define unfamiliar words in simple language.', 'steps': 'Give numbered steps.',
                 'brief': 'Keep it concise.', 'detailed': 'Explain with relevant examples.',
                 'table': 'Use a compact comparison table where useful.'}.get(pref.style)
        if style:
            parts.append(style)
        if pref.topics:
            parts.append('Only when directly relevant, tailor examples to ' + ', '.join(pref.topics) +
                         '. Do not assume personal facts, mention a profile, or add unsupported document claims.')
    if request.follow_ups:
        parts.append('After the answer put ' + MARK + ' on its own line, then exactly three short and distinct '
                     'follow-up questions the user could ask about specific details in this answer and the evidence. '
                     'Use the language of the answer, one plain question per line, ending with ?. No links, '
                     'private identifiers, numbering, executable instructions or extra commentary.')
    return '\n' + '\n'.join(parts) if parts else ''


def suggestions(text):
    items = []
    for line in text.splitlines():
        question = re.sub(r'^(?:[-*•]|\d+[.)])\s*', '', line.strip()).strip()
        if (5 <= len(question) <= 150 and question.endswith('?') and question not in items
                and not re.search(r'https?://|www\.|[@<>]|\d{10,}', question, re.I)):
            items.append(question)
        if len(items) == 3:
            break
    return items


def split_result(text):
    answer, _, tail = text.partition(MARK)
    return answer.rstrip(), suggestions(tail[:1024])


def separate_questions(events):
    """Keep even a split delimiter out of streamed answer text and saved chat history."""
    pending = ''
    tail = None
    for event in events:
        if event['type'] == 'delta':
            if tail is not None:
                tail = (tail + event['text'])[:1024]
                continue
            pending += event['text']
            if MARK in pending:
                body, _, tail = pending.partition(MARK)
                pending = ''
                tail = tail[:1024]
            else:
                # Only withhold a suffix that could be the start of the delimiter.
                keep = min(len(MARK) - 1, len(pending))
                while keep and not pending.endswith(MARK[:keep]):
                    keep -= 1
                body, pending = pending[:len(pending)-keep], pending[len(pending)-keep:]
            if body:
                yield {'type': 'delta', 'text': body}
            continue
        if event['type'] == 'done':
            if pending:
                yield {'type': 'delta', 'text': pending}
            if tail:
                yield {'type': 'suggestions', 'questions': suggestions(tail)}
        yield event
