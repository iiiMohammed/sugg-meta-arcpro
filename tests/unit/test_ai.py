# SPDX-License-Identifier: Apache-2.0
"""What may leave the computer and what may come back, against an invented service on this computer."""
import http.server
import json
import threading
import time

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
            while server.drip and not server.closing:
                self.wfile.write(b" ")
                time.sleep(0.05)
            self.wfile.write(content)

        do_GET = do_POST

        def log_message(self, *_):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Service)
    server.seen, server.wait, server.handle_error = [], None, lambda *_: None
    server.drip = server.closing = False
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


def workers():
    return [thread for thread in threading.enumerate() if "work" in thread.name]


@pytest.mark.parametrize("drip", [False, True])
def test_a_slow_service_can_be_cancelled_and_leaves_no_thread(service, monkeypatch, drip):
    service.wait = threading.Event()
    if drip:
        service.wait, service.drip = None, True

    def cancel():
        raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        ai.ask(service.url, "invented", TOKEN, "{}", cancel)
    monkeypatch.setattr(ai, "SECONDS", 0.1)
    with pytest.raises(ai.Failed, match="in time|could not be reached"):
        ai.ask(service.url, "invented", TOKEN, "{}")
    for thread in workers():
        thread.join(2)
    assert not workers() and len(service.seen) >= 1
    service.closing = True
    if service.wait:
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
    assert ai.table("Visits", [("d", "", "String")], 1) == ai.table("gisdb.owner.Visits", [("d", "", "String")], 1)
    assert json.loads(ai.table("https://example.com/x", [("d", "", "String")], 3)[0])["table"] == "Table 3"
    assert json.loads(ai.table("Visits", [("d", "", "String")], 3, named=False)[0])["table"] == "Table 3"
    assert ai.table("Visits", [], 1) is None


@pytest.mark.parametrize("text", [
    "", None, 7, ["Date of the visit"], "ok", "unknown", "N/A", "Date\nof the visit", "Date of <b>visit</b>", "See https://example.com for the date",
    "Date of the visit " * 10, "Telephone is +966500000000", "me@example.com of the visit", "token=abc of the visit", "\u062a\u0627\u0631\u064a\u062e",
    "Name of the " + TOKEN, "Fecha de la visita del inspector", "**Date** of the visit", "Date\u202e of the visit",
    "Details of the visit at bit.ly/abc", "The path is D:/data/roads", "See evil.io/login for the date of the visit",
    "State of the gate &lt;b&gt;", "Fecha visita", "FECHA DE LA VISITA", "AHMED ALI", "123", "???", "AADT", "Estado actual", "Route principale", "Nombre site", "Code FECHA DE LA VISITA",
    "Date of the visit at example.io", "Date of the visit at sq.io", "Date of the visit at sq.km/roads", "The _name_ of the road", "Date of the visit at EXAMPLE.IO/path"])
def test_dropped_answers(text):
    assert ai.meaning(text, TOKEN) == ""


@pytest.mark.parametrize("text, shown", [("date of the visit.", "Date of the visit"), ("Area of the parcel in square metres (m\u00b2)", None),
                                         ("Whether the road is paved, yes or no", None), ("Height above sea level", None), ("pH value of the water", None), ("AADT count", None),
    ("Length of the road segment [m]", None), ("Population per sq. km", None), ("Longitude in EPSG:4326", None), ("HEIGHT", None),
    ("Area of the plot in sq.km", None), ("Value of road_id", None)])
def test_kept_answers(text, shown):
    assert ai.meaning(text, TOKEN) == (shown or text)
    assert ai.meaning(shown or text) == (shown or text)


@pytest.mark.parametrize("wrap", ["{}", "```json\n{}\n```", "<think>The id {{1}} is a date.</think>\n{}", "Here it is: {}"])
def test_only_fields_that_were_sent_count(wrap):
    text = wrap.format(json.dumps({"1": "Date of the visit", "2": "", "9": "Name of the road", "owner": "Name of the road"}))
    assert ai.read_answer(text, {"1": "dt", "2": "x", "3": "y"}) == {"dt": "Date of the visit"}


@pytest.mark.parametrize("text", ["", "no", "{", "}{", '{"1": }', "[1]", '{"error": "unable to answer"}'])
def test_an_answer_without_a_list_fails(text):
    with pytest.raises(ai.Failed):
        ai.read_answer(text, {"1": "dt"})


@pytest.mark.parametrize("content", ["", "[]", "{}", '{"suggestions": []}', '["suggestions"]', '{"format": "suggest-metadata suggestions 1", "suggestions": {"a/b": 1, "a/c": {"meaning": "<b>x</b>", "ticket": "1"}}}'])
def test_a_changed_file_can_only_lose_entries(tmp_path, content):
    path = tmp_path / "Park.suggestions"
    path.write_text(content, encoding="utf-8")
    assert ai.load(path)["suggestions"] == {}


@pytest.mark.parametrize("layer, title", [
    ("gisprod.dbo.Roads 2024", "Roads 2024"), ("gisdb.owner.Roads-2024", "Roads-2024"), ("gisprod.dbo.Roads (copy)", "Roads (copy)"),
    ("2024db.dbo.Roads", "Roads"), ("Roads (gisprod.dbo.Roads)", "Roads (Roads)"), ('gisdb."CORP\\invented".Roads', "Roads"), ("gisdb.sde.Roads", "Roads"),
    ("Area\\gisdb.dbo.Roads", "Roads"), ("Roads.shp", "Roads"), ("Roads 1.5 km", "Roads 1.5 km"), ("Roads 31.12.2025", "Roads 31.12.2025"),
    ("St. Louis", "St. Louis"), ("[gisdb].[dbo].[Roads]", "[Roads]"), ("gisdb..Roads", "Roads"), ("St.Louis parks", "St.Louis parks"), ("Roads:10", "Roads:10"),
    ("D:/work/Roads", "Table 1"), ("Roads on server1:5432", "Table 1")])
def test_the_source_is_taken_out_of_the_name_of_a_layer(layer, title):
    assert json.loads(ai.table(layer, [("d", "", "String")], 1)[0])["table"] == title


@pytest.mark.parametrize("name, alias, shown", [
    ('gisdb."CORP\\invented".Roads.STATUS', 'gisdb."CORP\\invented".Roads.STATUS', ""), ("gisprod.dbo.Roads 2024.STATUS", "gisprod.dbo.Roads 2024.STATUS", ""),
    ("gisdb.dbo.Roads.STATUS", "State", "State"), ("STATUS", "State\u202e of it", "State of it"), ("STATUS", "Length/Width", "Length/Width"),
    ("STATUS", "Scale 1:5000", "Scale 1:5000"), ("STATUS", "Min.temperature", "Min.temperature"), ("STATUS", "EPSG:4326", "EPSG:4326"),
    ("STATUS", "Value /km/", "Value /km/"), ("STATUS", "Avg.speed/day", "Avg.speed/day"), ("STATUS", "Width [m]. Mean", "Width [m]. Mean"), ("STATUS", "Q1:25", "Q1:25"), ("STATUS", "State\U000e0061\u200b", "State")])
def test_the_source_is_taken_out_of_the_name_of_a_field(name, alias, shown):
    content, known = ai.table("Roads", [(name, alias, "String")], 1)
    assert json.loads(content)["fields"] == [{"id": "1", "name": "STATUS", "alias": shown, "type": "String"}] and known == {"1": name}


@pytest.mark.parametrize("alias", ["from D:/projects/roads", "see D:\\data\\roads", "/mnt/gisdata/roads", "Status on SERVER1\\GIS", "Server=s1;Database=gis",
                                   "AccountKey=abc", "localhost:5432", "gis.example.sa/rest", "me\u200b@example.com", "me\u034f@example.com", "fe80:0:0:1::2"])
def test_an_alias_with_a_place_or_a_key_leaves_its_field_out(alias):
    assert ai.table("Roads", [("STATUS", alias, "String")], 1) is None


def test_a_token_in_the_entry_of_the_model_is_refused():
    for text in (TOKEN, "sk-invented"):
        with pytest.raises(ai.Refused, match="looks like a token"):
            ai.model_name(text, TOKEN)


def test_a_form_from_the_history_needs_the_token_again():
    with pytest.raises(ai.Refused, match="Type the token again"):
        ai.token_text("*****")
    assert ai.token_text("") == "" and ai.token_text(" " + TOKEN) == TOKEN


def test_another_person_has_not_seen_the_list(monkeypatch):
    first = ai.digest("u", "m", ["t"])
    assert first == ai.digest("u", "m", ["t"])
    monkeypatch.setenv("USERNAME", "invented")
    assert first != ai.digest("u", "m", ["t"])


def test_names_of_models():
    for text in ("Meta Llama 3.1", "gpt-4o[1m]", "~openai/gpt", "org/model:tag"):
        assert ai.model_name(f" {text} ", TOKEN) == text
    with pytest.raises(ai.Refused):
        ai.model_name("two\nlines")
