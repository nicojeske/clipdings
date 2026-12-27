"""The Discord message about a run that brings Lore Suggestions, as a receiver on this machine gets it."""
import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from conftest import lore_change, lore_more, lore_removal, new_lore, quoting, verdict
from fireshare.group_lore import notice

SECRET = "the-secret-part-of-the-address"
PAGE = "https://clips.example/settings?tab=lore&view=suggestions"


@pytest.fixture
def receiver():
    """Stands in for Discord on localhost: `messages()` once all sending is done; `status` it answers with."""
    got = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            got.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            self.send_response(fake.status)
            self.end_headers()

        def log_message(self, *args):
            pass

    def messages(path=f"/lore/{SECRET}"):
        for t in threading.enumerate():
            if t.name == notice.THREAD:
                t.join(10)
        return [body for to, body in got if to == path]

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    fake = SimpleNamespace(status=204, messages=messages, url=f"http://127.0.0.1:{server.server_port}")
    yield fake
    server.shutdown()
    server.server_close()


@pytest.fixture
def configure(admin_client):
    def put(**integrations):
        config = admin_client.get("/api/admin/config").get_json()
        config["integrations"].update(integrations)
        assert admin_client.put("/api/admin/config", json={"config": config}).status_code == 200
    return put


@pytest.fixture
def webhook(app, receiver, configure):
    app.config["DOMAIN"] = "clips.example"
    configure(lore_discord_webhook_url=f"{receiver.url}/lore/{SECRET}",
              discord_webhook_url=f"{receiver.url}/videos")
    return receiver


def told(name, **more):
    """A new fact that rests on a human's words."""
    return new_lore("fact", name, words=[{"text": f"{name}, they wrote.", "origin": "brief"}], **more)


def text_of(message):
    return "\n".join([message["content"], *(e["description"] for e in message["embeds"])])


def test_new_suggestions_are_one_message_with_kind_name_explanation_reason_and_link(agent, webhook):
    lamp, desk = agent.send(told("Lamp", explanation="It is green.", reason="Said twice."), told("Desk"))
    [message] = webhook.messages()
    text = text_of(message)
    assert "2 new Lore Suggestions" in text and "returned" not in text
    assert f"New fact: **[Lamp]({PAGE}&suggestion={lamp['suggestion_id']})**\nIt is green.\n*Reason:* Said twice." in text
    assert f"[Desk]({PAGE}&suggestion={desk['suggestion_id']})" in text
    assert "they wrote" not in text  # no quotes
    assert message["allowed_mentions"] == {"parse": []}
    assert webhook.messages("/videos") == []


def later_words(text="Now it is one."):
    return [{"text": text, "origin": "brief", "written_at": "2100-01-01T00:00:00+00:00"}]


def dismissed(agent, name):
    s = agent.sent(told(name))
    [judged] = agent.judge(verdict(s, "not_yet"))
    return judged["suggestion"]


def test_a_returned_suggestion_is_marked_and_comes_after_the_new_ones(agent, webhook):
    lamp = dismissed(agent, "Lamp")
    agent.send(lore_more("return", lamp, words=later_words()), told("Desk"))
    text = text_of(webhook.messages()[-1])
    assert "1 new Lore Suggestion, 1 returned" in text
    assert text.index("New fact: **[Desk]") < text.index(f"Returned fact: **[Lamp]({PAGE}&suggestion={lamp['id']})**")


def test_a_run_of_only_returned_suggestions_sends_a_message(agent, webhook):
    lamp = dismissed(agent, "Lamp")
    before = len(webhook.messages())
    agent.send(lore_more("return", lamp, words=later_words()))
    [message] = webhook.messages()[before:]
    assert "1 returned Lore Suggestion" in message["content"] and "new" not in message["content"]


def test_extended_suggestions_and_clips_of_gags_are_counts_and_no_message_alone(agent, webhook, add_lore, lore_clip):
    lamp, desk = (agent.sent(told(name)) for name in ("Lamp", "Desk"))
    gags = [add_lore("gag", name, explanation="A joke.") for name in ("Stairs", "Chair")]
    clips = [lore_clip(f"c{n}", "mind the step", night=n) for n in (1, 2, 3)]

    def joins(gag, *ids):
        return {"type": "clips", "entry_id": gag["id"], "clips": [quoting(i, "the step") for i in ids]}
    before = len(webhook.messages())
    agent.send(lore_more("extend", lamp, words=later_words()))
    agent.send(joins(gags[0], clips[0]))
    assert len(webhook.messages()) == before
    agent.send(told("Door"), lore_more("extend", desk, words=later_words()), joins(gags[0], clips[1], clips[2]),
               joins(gags[1], clips[0]))
    [message] = webhook.messages()[before:]
    assert message["content"].splitlines()[1:] == ["1 waiting suggestion extended", "3 clips joined 2 gags"]
    assert "Desk" not in text_of(message)


def test_changes_and_removals_are_new_suggestions_about_their_entry(agent, webhook, add_lore):
    lamp = agent.entry(add_lore("fact", "Lamp", explanation="It is green.")["id"])
    desk = agent.entry(add_lore("fact", "Desk", explanation="It is old.")["id"])
    words = [{"text": "No.", "origin": "brief"}]
    agent.send(lore_change(lamp, words=words, explanation="It is blue."), lore_removal(desk, words=words))
    [message] = webhook.messages()
    text = text_of(message)
    assert "New change to a fact: **[Lamp]" in text and "It is blue." in text and "It is green." not in text
    assert "New removal of a fact: **[Desk]" in text and "It is old." in text


def test_a_trial_a_repeated_run_and_refused_items_send_nothing(agent, webhook):
    agent.send(told("Lamp"), trial=True)
    agent.send({"type": "nonsense"})
    agent.send()
    assert webhook.messages() == []
    body = {"run": "again", "items": [told("Lamp")]}
    first, second = (agent.post("/api/lore/runs", body) for _ in range(2))
    assert second["repeated"] and first["items"] == second["items"]
    assert len(webhook.messages()) == 1


def test_without_a_webhook_no_message_is_sent_not_even_to_the_one_for_videos(agent, receiver, configure):
    configure(discord_webhook_url=f"{receiver.url}/videos")
    agent.send(told("Lamp"))
    assert receiver.messages() == receiver.messages("/videos") == []


def size(text):
    return len(text.encode("utf-16-le")) // 2


def test_a_run_too_long_for_one_message_is_cut_between_suggestions_and_says_how_many_are_left(agent, webhook):
    agent.send(*(told(f"Thing {n}", explanation=f"{n} begins. {'🙂 long ' * 60}ends {n}.") for n in range(30)))
    [message] = webhook.messages()
    embeds = [e["description"] for e in message["embeds"]]
    assert 4500 < sum(map(size, embeds)) <= 6000 and max(map(size, embeds)) <= 4096 and len(embeds) <= 10
    text = text_of(message)
    shown = text.count("New fact")
    assert all(f"{n} begins." in text and f"ends {n}." in text for n in range(shown))
    assert "30 new Lore Suggestions" in text
    assert text.endswith(f"[and {30 - shown} more]({PAGE})")


def test_a_suggestion_too_long_for_any_message_is_shortened(agent, webhook):
    agent.send(told("Lamp", explanation="*" * 9000, reason="r" * 9000), told("Desk"))
    [message] = webhook.messages()
    embed = message["embeds"][0]
    assert size(embed["description"]) <= 4096 and "…\n*Reason:* rrr" in embed["description"]


def test_markdown_in_the_lore_shows_as_it_was_written(agent, webhook):
    agent.send(told("a [b](c) *d*", explanation="# No heading\nsnake_case ~~x~~"))
    [message] = webhook.messages()
    assert r"**[a \[b\](c) \*d\*](" in text_of(message)
    assert "\n\\# No heading\nsnake\\_case \\~\\~x\\~\\~\n" in text_of(message)


def test_without_a_domain_the_message_comes_without_links(app, agent, webhook):
    app.config["DOMAIN"] = ""
    agent.send(told("Lamp"))
    assert "New fact: **Lamp**\n" in text_of(webhook.messages()[0])


@pytest.fixture
def log(app, caplog):
    logger = logging.getLogger("fireshare")
    logger.disabled = False  # the migrations of the app fixture turn it off
    logger.addHandler(caplog.handler)
    yield caplog
    logger.removeHandler(caplog.handler)


@pytest.mark.parametrize("failure", ["refuses", "unreachable", "no address"])
def test_a_failing_webhook_changes_nothing_and_is_logged_without_its_address(agent, webhook, configure, log, failure):
    if failure == "refuses":
        webhook.status = 404
    else:
        configure(lore_discord_webhook_url=f"{'http://127.0.0.1:1' if failure == 'unreachable' else 'nonsense'}/{SECRET}")
    [answer] = agent.send(told("Lamp"))
    webhook.messages()
    assert answer["ok"] and agent.suggestion(answer["suggestion_id"])["state"] == "waiting"
    assert "Discord" in log.text and SECRET not in log.text
    assert ("404" in log.text) == (failure == "refuses")


def test_the_test_button_sends_to_the_address_in_the_field(admin_client, receiver):
    def test(body, client=admin_client):
        return client.post("/api/admin/group-lore/test-webhook", json=body)
    assert test({"webhook_url": f"{receiver.url}/other"}).status_code == 200
    [message] = receiver.messages("/other")
    assert "Test message" in text_of(message)
    receiver.status = 404
    failed = test({"webhook_url": f"{receiver.url}/{SECRET}"})
    assert failed.status_code == 500 and "404" in failed.get_json()["error"] and SECRET not in failed.get_json()["error"]
    assert test({}).status_code == test({"webhook_url": 5}).status_code == 400


def test_the_address_is_only_for_admins(app, agent, webhook, admin_client, user_client):
    assert SECRET in admin_client.get("/api/admin/config").get_data(as_text=True)
    assert user_client.get("/api/admin/config").status_code == 403
    assert user_client.post("/api/admin/group-lore/test-webhook", json={"webhook_url": webhook.url}).status_code == 403
    assert agent.client.get("/api/admin/config", headers=agent.headers).status_code == 401
    for path in ("/api/config", "/api/loggedin"):
        assert SECRET not in user_client.get(path).get_data(as_text=True)


def test_a_demo_instance_neither_shows_the_address_to_others_nor_lets_them_change_it(app, webhook, admin_client, user_client):
    app.config["DEMO_MODE"] = True
    seen = user_client.get("/api/admin/config")
    assert seen.status_code == 200 and SECRET not in seen.get_data(as_text=True)
    config = seen.get_json()
    config["integrations"]["lore_discord_webhook_url"] = "http://elsewhere.example"
    user_client.put("/api/admin/config", json={"config": config})
    stored = admin_client.get("/api/admin/config").get_json()["integrations"]
    assert stored["lore_discord_webhook_url"] == f"{webhook.url}/lore/{SECRET}"
