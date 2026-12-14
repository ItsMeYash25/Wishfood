"""Menu assistant: retrieval from the vector store + an LLM (RAG). The LLM is the local Ollama server,
or a hosted OpenAI-compatible API (Groq) when LLM_API_KEY is set, e.g. on hosts too small for Ollama.

If the LLM isn't reachable, the assistant still answers with the best search matches.
"""
import json
import logging
import re
from decimal import Decimal

import requests
from django.conf import settings

from store.models.product import Product
from . import vectorstore

logger = logging.getLogger(__name__)

MAX_HISTORY = 6
MAX_MESSAGE_CHARS = 500
MAX_CONTEXT_PRODUCTS = 8

_BUDGET = re.compile(r'(?:under|below|less than|cheaper than|within|up ?to|max(?:imum)?)\s*(?:₹|rs\.?|inr)?\s*(\d+)',
                     re.IGNORECASE)

SYSTEM_PROMPT = """You are the friendly menu assistant for Wishfood, a restaurant that delivers food.
Answer the customer's latest question directly, in at most 3 short sentences. Never correct or second-guess
what the customer asked. Write plain text only: no Markdown, bold, bullets or headings. Prices are in Indian Rupees (use the ₹ symbol).
Only recommend dishes listed in MENU below, using their exact names, and never invent dishes or prices.
If nothing on the menu fits, say so and suggest the closest options.
If the question is not about food, the menu or ordering, politely steer back to the menu.

MENU:
{menu}"""


def _budget(message):
    """Price cap from phrases like 'under ₹150', 'below Rs 200', 'up to 99'."""
    match = _BUDGET.search(message)
    return Decimal(match.group(1)) if match else None


def _context_products(message):
    hits = vectorstore.search(message, limit=MAX_CONTEXT_PRODUCTS)
    products = Product.objects.select_related('category').filter(is_available=True).in_bulk([pid for pid, _ in hits])
    ranked = [products[pid] for pid, _ in hits if pid in products]

    # Apply budgets here rather than trusting the model with arithmetic: it never sees dishes over budget
    budget = _budget(message)
    if budget is not None:
        ranked = [p for p in ranked if p.price <= budget]
    matched = bool(ranked)

    if not ranked:
        # Greetings and general questions ("what do you have?") match nothing; show a menu sample
        sample = Product.objects.select_related('category').filter(is_available=True).order_by('price' if budget is not None else 'id')
        if budget is not None:
            sample = sample.filter(price__lte=budget)
        ranked = list(sample[:MAX_CONTEXT_PRODUCTS])
    return ranked, matched


def _menu_text(products):
    return '\n'.join(f'- {p.name} ({p.category.name}, ₹{p.price:.0f}): {p.description}' for p in products)


def _clean_history(history):
    cleaned = []
    for turn in (history or [])[-MAX_HISTORY:]:
        if isinstance(turn, dict) and turn.get('role') in ('user', 'assistant') and isinstance(turn.get('content'), str):
            cleaned.append({'role': turn['role'], 'content': turn['content'][:MAX_MESSAGE_CHARS]})
    return cleaned


def _messages(message, history, products):
    return [{'role': 'system', 'content': SYSTEM_PROMPT.format(menu=_menu_text(products))},
            *_clean_history(history),
            {'role': 'user', 'content': message}]


def _stream_llm(message, history, products):
    """Yield the reply piece by piece: from a hosted API when LLM_API_KEY is set (e.g. Groq on Render),
    otherwise from the local Ollama server."""
    if settings.LLM_API_KEY:
        yield from _stream_hosted(message, history, products)
    else:
        yield from _stream_ollama(message, history, products)


def _stream_ollama(message, history, products):
    with requests.post(
        f"{settings.OLLAMA_URL.rstrip('/')}/api/chat",
        json={'model': settings.OLLAMA_MODEL, 'messages': _messages(message, history, products),
              'stream': True, 'options': {'temperature': 0.3}},
        stream=True,
        timeout=(5, 90),
    ) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if not line:
                continue
            chunk = json.loads(line)
            if chunk.get('message', {}).get('content'):
                yield chunk['message']['content']
            if chunk.get('done'):
                return


def _stream_hosted(message, history, products):
    """OpenAI-compatible chat completions with server-sent events (Groq and similar providers)."""
    body = {'model': settings.LLM_MODEL, 'messages': _messages(message, history, products),
            'stream': True, 'temperature': 0.3, 'max_tokens': 400}
    if settings.LLM_MODEL.startswith('openai/gpt-oss'):
        body['reasoning_effort'] = 'low'  # reasoning model: keep chat replies quick
    with requests.post(
        f"{settings.LLM_API_URL.rstrip('/')}/chat/completions",
        headers={'Authorization': f'Bearer {settings.LLM_API_KEY}'},
        json=body,
        stream=True,
        timeout=(5, 60),
    ) as response:
        response.raise_for_status()
        response.encoding = 'utf-8'  # event streams often omit the charset; requests would guess Latin-1 and garble ₹
        for line in response.iter_lines(decode_unicode=True):
            if not line or not line.startswith('data:'):
                continue
            data = line[5:].strip()
            if data == '[DONE]':
                return
            choices = json.loads(data).get('choices') or [{}]
            text = (choices[0].get('delta') or {}).get('content')  # the answer only, never the model's reasoning
            if text:
                yield text


def _fallback_reply(products, matched):
    if not products:
        return "Sorry, nothing on our menu fits that right now."
    if not matched:
        return "I couldn't find a close match on our menu. Here are a few popular dishes you could try:"
    names = ', '.join(p.name for p in products[:3])
    return f"Here's what matches best on our menu: {names}."


def _product_cards(products):
    return [{'id': p.id, 'name': p.name, 'price': f'{p.price:.0f}', 'img': p.imgURL} for p in products[:4]]


def stream_reply(message, history=None):
    """Yield events: {'type': 'token', 'text'} ... then {'type': 'done', 'source', 'products'}."""
    message = message.strip()[:MAX_MESSAGE_CHARS]
    products, matched = _context_products(message)
    text = ''
    try:
        for piece in _stream_llm(message, history, products):
            text += piece
            yield {'type': 'token', 'text': piece}
    except (requests.RequestException, KeyError, ValueError) as exc:
        if text:
            # Dropped mid-answer: keep what was said and finish cleanly
            logger.warning('Ollama stream interrupted: %s', exc)
            yield {'type': 'token', 'text': ' ...'}
        else:
            logger.warning('Ollama unavailable, using search fallback: %s', exc)
            yield {'type': 'token', 'text': _fallback_reply(products, matched)}
            yield {'type': 'done', 'source': 'search', 'products': _product_cards(products)}
            return

    lowered = text.lower()
    suggested = [p for p in products if p.name.lower() in lowered] or products[:3]
    yield {'type': 'done', 'source': 'llm', 'products': _product_cards(suggested)}


def reply(message, history=None):
    """Non-streaming convenience wrapper around stream_reply."""
    text, done = '', {}
    for event in stream_reply(message, history):
        if event['type'] == 'token':
            text += event['text']
        else:
            done = event
    return {'reply': text.strip(), 'source': done['source'], 'products': done['products']}
