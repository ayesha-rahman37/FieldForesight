"""Bound replayed chat history; report only provider-supplied token metrics."""
import logging

log = logging.getLogger(__name__)
MAX_HISTORY = 6
MAX_HISTORY_CHARS = 6000
MAX_TURN_CHARS = 2400
TRIM_MARKER = ' […] '


def bounded_history(history):
    """Retain recent context; never apply to the current user message."""
    turns = []
    remaining = MAX_HISTORY_CHARS
    for turn in reversed((history or [])[-MAX_HISTORY:]):
        role, content = turn.get('role', 'user'), turn.get('content', '')
        if role not in ('user', 'assistant') or not isinstance(content, str) or not content.strip():
            continue
        cap = min(MAX_TURN_CHARS, remaining)
        if cap <= len(TRIM_MARKER):
            break
        if len(content) > cap:
            head = (cap - len(TRIM_MARKER)) // 2
            tail = cap - len(TRIM_MARKER) - head
            content = content[:head] + TRIM_MARKER + content[-tail:]
        turns.append({'role': role, 'content': content})
        remaining -= len(content)
    return list(reversed(turns))


def provider_counts(message):
    usage = getattr(message, 'usage_metadata', None)
    if not usage:
        response = getattr(message, 'response_metadata', None) or {}
        usage = response.get('token_usage')
    if not isinstance(usage, dict):
        return None
    prompt = usage.get('input_tokens', usage.get('prompt_tokens'))
    completion = usage.get('output_tokens', usage.get('completion_tokens'))
    if any(type(value) is not int or value < 0 for value in (prompt, completion)):
        return None
    return prompt, completion


def log_provider_usage(mode, messages):
    for message in messages:
        counts = provider_counts(message)
        if counts is not None:
            log.info('agri_model_tokens mode=%s input=%s output=%s', mode, *counts)
