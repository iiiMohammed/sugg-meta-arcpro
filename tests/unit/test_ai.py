# SPDX-License-Identifier: Apache-2.0
"""What may leave the computer and what may come back, against an invented service on this computer."""
import http.server
import json
import threading

import pytest

from metadata_author import ai

TOKEN = "invented-secret-0123456789"


@pytest.fixture
def service():
    """Answer each request with the next entry of replies: a status, headers and a body."""
    class Service(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            server.seen.append((self.path, dict(self.headers), json.loads(body)))
            status, headers, content = server.reply
            if server.wait:
                server.wait.wait(5)
            self.send_response(status)
            for pair in headers.items():
                self.send_header(*pair)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        do_GET = do_POST

        def log_message(self, *_):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Service)
    server.seen, server.wait, server.handle_error = [], None, lambda *_: None
    server.reply = 200, {}, reply('{"1": "Date of the visit"}')
    server.url = f"http://127.0.0.1:{server.server_port}/v1/chat/completions"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


def reply(text):
    return json.dumps({"choices": [{"message": {"role": "assistant", "content": text}}]}).encode()


def test_the_request_holds_the_list_and_the_token_only_in_its_header(service, monkeypatch):
    # A proxy of the network must not see a request to this computer.
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:9")
    content, _ = ai.table("Visits", [("dt", "", "Date")], 1)
    assert ai.ask(service.url, "invented", TOKEN, content) == '{"1": "Date of the visit"}'
    (path, headers, body), = service.seen
    assert path == "/v1/chat/completions" and headers["Authorization"] == "Bearer " + TOKEN
    assert body == {"model": "invented", "stream": False, "messages": [
        {"role": "system", "content": ai.INSTRUCTIONS}, {"role": "user", "content": content}]}
    ai.ask(service.url, "invented", "", content)
    assert "Authorization" not in service.seen[1][1]


@pytest.mark.parametrize("status, headers, body, words", [
    (302, {"Location": "/other"}, b"", "another address"), (307, {"Location": "/other"}, b"", "another address"),
    (401, {}, TOKEN.encode(), "refused the token"), (429, {}, b"", "busy"), (500, {}, TOKEN.encode(), "could not be reached"),
    (200, {}, b"<html>" + TOKEN.encode(), "OpenAI format"), (200, {}, b'{"choices": []}', "OpenAI format"),
    (200, {}, b"[" * 100_000, "OpenAI format"), (200, {}, b"x" * (ai.MOST_BYTES + 1), "could not be reached")])
def test_a_failure_says_what_to_check_and_nothing_of_the_service(service, status, headers, body, words):
    service.reply = status, headers, body
    with pytest.raises(ai.Failed, match=words) as caught:
        ai.ask(service.url, "invented", TOKEN, "{}")
    assert TOKEN not in str(caught.value) and "127.0.0.1" not in str(caught.value)
    assert caught.value.__cause__ is None and len(service.seen) == 1


def test_a_slow_service_can_be_cancelled_and_has_a_limit(service, monkeypatch):
    service.wait = threading.Event()

    def cancel():
        raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        ai.ask(service.url, "invented", TOKEN, "{}", cancel)
    monkeypatch.setattr(ai, "SECONDS", 0.1)
    with pytest.raises(ai.Failed, match="in time|could not be reached"):
        ai.ask(service.url, "invented", TOKEN, "{}")
    service.wait.set()


@pytest.mark.parametrize("text, url", [
    ("https://example.com/v1/", "https://example.com/v1/chat/completions"),
    ("https://example.com/v1/chat/completions", "https://example.com/v1/chat/completions"),
    ("http://localhost:11434/v1", "http://localhost:11434/v1/chat/completions"), ("http://[::1]:1/v1", "http://[::1]:1/v1/chat/completions")])
def test_accepted_addresses(text, url):
    assert ai.address(text) == url


@pytest.mark.parametrize("text", [
    "", None, "example.com/v1", "http://example.com/v1", "http://localhost.example.com/v1", "http://127.0.0.1@example.com/v1",
    "https://me:word@example.com/v1", "https://@example.com", "https://example.com/v1?key=1", "https://example.com/v1#x", "https://example.com/a b",
    "https://example.com\\@localhost/v1", "ftp://example.com", "file:///c:/x", "https://example.com:port/v1", "https://[::1/v1", "https://\u0435xample.com/v1"])
def test_refused_addresses(text):
    with pytest.raises(ai.Refused):
        ai.address(text)


def test_the_list_leaves_out_private_names_and_the_place_of_the_data():
    content, known = ai.table("Group\\gisdb.owner.Visits", [
        ("gisdb.owner.Visits.STATUS", "gisdb.owner.Visits.STATUS", "String"), ("a", "Call +966500000000", "String"),
        ("b", "password=x", "String"), ("c", "https://example.com/x", "String"), ("d", "\u0627\u0644\u062d\u0627\u0644\u0629", "String")], 3)
    assert json.loads(content) == {"table": "Visits", "fields": [
        {"id": "1", "name": "STATUS", "alias": "", "type": "String"}, {"id": "2", "name": "d", "alias": "\u0627\u0644\u062d\u0627\u0644\u0629", "type": "String"}]}
    assert known == {"1": "gisdb.owner.Visits.STATUS", "2": "d"}
    assert json.loads(ai.table("https://example.com/x", [("d", "", "String")], 3)[0])["table"] == "Table 3"
    assert json.loads(ai.table("Visits", [("d", "", "String")], 3, named=False)[0])["table"] == "Table 3"
    assert ai.table("Visits", [], 1) is None


@pytest.mark.parametrize("text", [
    "", None, 7, ["Date of the visit"], "ok", "unknown", "N/A", "Date\nof the visit", "Date of <b>visit</b>", "See https://example.com for the date",
    "Date of the visit " * 10, "Telephone is +966500000000", "me@example.com of the visit", "token=abc of the visit", "\u062a\u0627\u0631\u064a\u062e",
    "Name of the " + TOKEN, "Fecha de la visita del inspector", "**Date** of the visit", "Date\u202e of the visit"])
def test_dropped_answers(text):
    assert ai.meaning(text, TOKEN) == ""


@pytest.mark.parametrize("text, shown", [("date of the visit.", "Date of the visit"), ("Area of the parcel in square metres (m\u00b2)", None),
                                         ("Whether the road is paved, yes or no", None), ("Height above sea level", None)])
def test_kept_answers(text, shown):
    assert ai.meaning(text, TOKEN) == (shown or text)
    assert ai.meaning(shown or text) == (shown or text)


@pytest.mark.parametrize("wrap", ["{}", "```json\n{}\n```", "<think>The id {{1}} is a date.</think>\n{}", "Here it is: {}"])
def test_only_fields_that_were_sent_count(wrap):
    text = wrap.format(json.dumps({"1": "Date of the visit", "2": "", "9": "Name of the road", "owner": "Name of the road"}))
    assert ai.read_answer(text, {"1": "dt", "2": "x", "3": "y"}) == {"dt": "Date of the visit"}


@pytest.mark.parametrize("text", ["", "no", "{", "}{", '{"1": }', "[1]"])
def test_an_answer_without_a_list_fails(text):
    with pytest.raises(ai.Failed):
        ai.read_answer(text, {"1": "dt"})


@pytest.mark.parametrize("content", ["", "[]", "{}", '{"suggestions": []}', '{"suggestions": {"a/b": 1, "a/c": {"meaning": "<b>x</b>", "ticket": "1"}}}'])
def test_a_changed_file_can_only_lose_entries(tmp_path, content):
    path = tmp_path / "Park.suggestions"
    path.write_text(content, encoding="utf-8")
    assert ai.load(path)["suggestions"] == {}
