"""The Discord message that tells admins about a run that brought Lore Suggestions. It has a webhook
of its own (`integrations.lore_discord_webhook_url`), because it shows explanations in full.

One message per run with new or returned suggestions. Extended ones and Clips that joined gags are
only counted in it, and send none alone.
"""
import re
import threading

from flask import current_app
from flask_login import current_user

from .. import discord_notify, logger
from . import service, suggestions
from .models import CHANGE, CLIPS, EXTEND, NEW, REMOVAL, RETURN

THREAD = 'lore-notice'
WEBHOOK = 'lore_discord_webhook_url'  # in the config's `integrations`
PAGE = '/settings?tab=lore&view=suggestions'
WHAT = {NEW: '{}', CHANGE: 'change to a {}', REMOVAL: 'removal of a {}'}
# Discord's limits: the text of all embeds together, of one embed, and how many there are.
MAX_MESSAGE, MAX_EMBED, MAX_EMBEDS = 6000, 4096, 10
# Longer texts are shortened, so that one suggestion always fits into an embed.
MAX_EXPLANATION, MAX_REASON = 2600, 800


def hide_webhook(config):
    """Take the webhook out of a config that somebody else than an admin reads (demo mode lets them)."""
    if not current_user.admin:
        config.get('integrations', {}).pop(WEBHOOK, None)


def keep_webhook(config):
    """Make the config such a person is about to save carry the stored webhook: they never saw it."""
    if not current_user.admin:
        stored = discord_notify.load_config().get('integrations', {})
        config.setdefault('integrations', {})[WEBHOOK] = stored.get(WEBHOOK, '')


def after_run(items):
    """Tell Discord about the answered items of a stored run, in the background: neither the
    answer to the sender nor what was stored depends on it."""
    app = current_app._get_current_object()

    def tell():
        try:
            with app.app_context():
                _tell(items)
        except Exception as e:  # its text could hold the webhook's address
            logger.error(f'The Discord message about new Lore Suggestions failed: {type(e).__name__}')
    try:
        threading.Thread(target=tell, daemon=True, name=THREAD).start()
    except RuntimeError:
        logger.error('The Discord message about new Lore Suggestions failed: no thread to send it from')


def send_test(url):
    """Send a sample to a webhook -> the result of `discord_notify.send`."""
    page = _page(discord_notify.load_config())
    example = _block('New', 'gag', 'An example', page, 'Here stands the explanation, in full.',
                     'Here stands why the agent suggests it.')
    if page is None:
        example += '\n\nThe messages have no links until a shareable link domain is set in the settings.'
    return discord_notify.send(url, _payload(['🧪 **Test message**: this is how new Lore Suggestions will look.'],
                                             [example]))


def _tell(items):
    config = discord_notify.load_config()
    url = (config.get('integrations', {}).get(WEBHOOK) or '').strip()
    message = build_message(items, _page(config)) if url else None
    if message:
        discord_notify.send(url, message)


def _page(config):
    """The address of the Suggestions page, None while the server doesn't know its own."""
    base = discord_notify.base_url(config, current_app.config.get('DOMAIN'))
    return base and base + PAGE


def build_message(items, page):
    """The webhook payload for the answered items of a run, None when it brought nothing to judge."""
    taken = [i for i in items if i['ok']]
    new = [i for i in taken if i['type'] in WHAT]
    returned = [i for i in taken if i['type'] == RETURN]
    if not new and not returned:
        return None
    counts = [f'{len(those)} {word}' for those, word in ((new, 'new'), (returned, 'returned')) if those]
    counts[0] += ' Lore Suggestion' + 's' * (len(new or returned) != 1)
    lines = [f"**{', '.join(counts)}**"]
    extended = sum(i['type'] == EXTEND for i in taken)
    if extended:
        lines.append(f"{_count(extended, 'waiting suggestion')} extended")
    joined = [i for i in taken if i['type'] == CLIPS and i['added']]
    if joined:
        lines.append(f"{_count(sum(len(i['added']) for i in joined), 'clip')} joined "
                     f"{_count(len({i['entry_id'] for i in joined}), 'gag')}")
    blocks = [_suggestion(i, 'New', page) for i in new] + [_suggestion(i, 'Returned', page) for i in returned]
    return _payload(lines, _that_fit([b for b in blocks if b], page))


def _count(n, noun):
    return f"{n} {noun}{'' if n == 1 else 's'}"


def _payload(lines, embeds):
    return {
        'username': 'Fireshare',
        'avatar_url': discord_notify.AVATAR_URL,
        'content': '\n'.join(lines),
        'embeds': [{'description': text, 'color': discord_notify.DEFAULT_COLOR} for text in embeds],
        'allowed_mentions': {'parse': []},
    }


def _suggestion(item, mark, page):
    s = suggestions.get(item['suggestion_id'])
    if s is None:  # its clip was deleted in this very moment
        return None
    about = suggestions.kind_and_name(s)
    entry = service.get_entry(s.entry_id, deleted=True)
    explanation = s.parts.get('explanation') or (entry.explanation if entry else '')
    return _block(mark, WHAT[s.type].format(about['kind']), about['name'] or '',
                  page and f'{page}&suggestion={s.id}', explanation, s.reason)


def _block(mark, what, name, link, explanation, reason):
    name = _plain(name)
    lines = [f'{mark} {what}: ' + (f'**[{name}]({link})**' if link else f'**{name}**'),
             _shorten(_plain(explanation or ''), MAX_EXPLANATION),
             f'*Reason:* {_shorten(_plain(reason), MAX_REASON)}']
    return '\n'.join(line for line in lines if line)


def _plain(text):
    """Text that Discord shows as it is written, without reading Markdown in it."""
    return re.sub(r'(?m)^(\s*)(-?#|>)', r'\1\\\2', re.sub(r'([\\*_~`|\[\]])', r'\\\1', text))


def _size(text):
    """The length by which Discord's limits are kept to for sure: an emoji counts as two."""
    return len(text.encode('utf-16-le')) // 2


def _shorten(text, limit):
    if _size(text) <= limit:
        return text
    return text.encode('utf-16-le')[:2 * (limit - 1)].decode('utf-16-le', 'ignore').rstrip('\\ \n') + '…'


def _that_fit(blocks, page):
    """The texts of the embeds: as many blocks as one message holds, then how many are left."""
    for shown in range(len(blocks), 0, -1):
        left = len(blocks) - shown
        more = [f'[and {left} more]({page})' if page else f'and {left} more'] if left else []
        embeds = _packed(blocks[:shown] + more)
        if len(embeds) <= MAX_EMBEDS and sum(map(_size, embeds)) <= MAX_MESSAGE:
            return embeds
    return []


def _packed(blocks):
    embeds = []
    for block in blocks:
        if embeds and _size(embeds[-1]) + 2 + _size(block) <= MAX_EMBED:
            embeds[-1] += '\n\n' + block
        else:
            embeds.append(block)
    return embeds
