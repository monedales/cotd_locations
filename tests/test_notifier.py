"""Testes do notifier sem mandar nada pro Discord.

Regra de segurança: em TODOS os testes deste arquivo, `httpx.post` e
`load_dotenv` são trocados por dublês (fixture `autouse`). Assim nenhum
teste lê o webhook real do `.env` nem faz requisição de verdade.
"""
import httpx
import pytest

import notifier
from exceptions import MissingImageError, SpotTableError
from notifier import get_webhook_url, notify_monster, send_notification

FAKE_URL = "https://discord.test/webhook"


@pytest.fixture(autouse=True)
def no_real_env_or_network(monkeypatch):
    monkeypatch.setattr(notifier, "load_dotenv", lambda: None)

    def forbidden_post(*args, **kwargs):
        raise AssertionError("httpx.post real chamado num teste!")

    monkeypatch.setattr(notifier.httpx, "post", forbidden_post)


@pytest.fixture
def fake_post(monkeypatch):
    """Substitui httpx.post e guarda os argumentos de cada chamada."""
    calls = []
    status = {"code": 200}

    def post(url, data, files, timeout):
        calls.append({"url": url, "data": data, "files": files})
        request = httpx.Request("POST", url)
        return httpx.Response(status["code"], request=request, text="resp")

    monkeypatch.setenv("DISCORD_WEBHOOK_URL", FAKE_URL)
    monkeypatch.setattr(notifier.httpx, "post", post)
    return calls, status


def test_get_webhook_url_reads_env_variable(monkeypatch):
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", FAKE_URL)

    assert get_webhook_url() == FAKE_URL


def test_get_webhook_url_raises_when_variable_missing(monkeypatch):
    monkeypatch.delenv("DISCORD_WEBHOOK_URL", raising=False)

    with pytest.raises(ValueError):
        get_webhook_url()


@pytest.mark.parametrize("empty_value", ["", "   "])
def test_get_webhook_url_raises_when_variable_empty(monkeypatch, empty_value):
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", empty_value)

    with pytest.raises(ValueError):
        get_webhook_url()


def test_send_notification_without_images(fake_post):
    calls, _ = fake_post

    response = send_notification("Hello", [])

    assert response.status_code == 200
    assert calls[0]["url"] == FAKE_URL
    assert calls[0]["data"] == {"payload_json": '{"content": "Hello"}'}
    assert calls[0]["files"] == {}


def test_send_notification_attaches_images_in_order(fake_post, tmp_path):
    calls, _ = fake_post
    first = tmp_path / "a.png"
    second = tmp_path / "b.png"
    first.write_bytes(b"AAA")
    second.write_bytes(b"BBB")

    send_notification("msg", [str(first), str(second)])

    files = calls[0]["files"]
    assert files["files[0]"] == ("a.png", b"AAA", "image/png")
    assert files["files[1]"] == ("b.png", b"BBB", "image/png")


def test_send_notification_raises_missing_image_error(fake_post, tmp_path):
    calls, _ = fake_post

    with pytest.raises(MissingImageError):
        send_notification("msg", [str(tmp_path / "nao_existe.png")])

    assert calls == []


def test_send_notification_turns_http_error_into_value_error(fake_post):
    _, status = fake_post
    status["code"] = 500

    with pytest.raises(ValueError, match="HTTP 500"):
        send_notification("msg", [])


def test_send_notification_turns_connection_error_into_value_error(
    monkeypatch,
):
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", FAKE_URL)

    def failing_post(*args, **kwargs):
        raise httpx.ConnectError("sem internet")

    monkeypatch.setattr(notifier.httpx, "post", failing_post)

    with pytest.raises(ValueError, match="Falha de conexão"):
        send_notification("msg", [])


@pytest.fixture
def captured_send(monkeypatch):
    """Substitui send_notification dentro do notifier e guarda as chamadas."""
    calls = []

    def fake_send(message, image_paths):
        calls.append((message, image_paths))
        return "resposta"

    monkeypatch.setattr(notifier, "send_notification", fake_send)
    return calls


def test_notify_monster_builds_message_with_spot(monkeypatch, captured_send):
    monkeypatch.setattr(notifier, "get_spot_for_map", lambda idx, date: 4)

    result = notify_monster(
        ("Great Lakes", "Bessie"), ["ctx.png", "main.png"], 1, "2026-12-08"
    )

    assert result == "resposta"
    message, paths = captured_send[0]
    assert message == "Great Lakes - Bessie\nSpot: 4"
    assert paths == [
        "main.png",
        "ctx.png",
        "../media/monster_locations/bessie.jpeg",
    ]


def test_notify_monster_passes_map_index_and_date_to_spot_lookup(
    monkeypatch, captured_send
):
    received = []

    def fake_spot(map_index, date_str):
        received.append((map_index, date_str))
        return 2

    monkeypatch.setattr(notifier, "get_spot_for_map", fake_spot)

    notify_monster(("Amazon", "Boiuna"), ["c.png", "m.png"], 7, "2026-12-08")

    assert received == [(7, "2026-12-08")]


def test_notify_monster_sends_without_spot_when_table_fails(
    monkeypatch, captured_send
):
    def failing_spot(map_index, date_str):
        raise SpotTableError("data não encontrada")

    monkeypatch.setattr(notifier, "get_spot_for_map", failing_spot)

    notify_monster(("Alaska", "Kraken"), ["c.png", "m.png"], 3, "2026-12-08")

    message, _ = captured_send[0]
    assert message == "Alaska - Kraken"


def test_notify_monster_sends_without_context_when_it_is_none(
    monkeypatch, captured_send
):
    monkeypatch.setattr(notifier, "get_spot_for_map", lambda idx, date: 1)

    notify_monster(("Scotland", "Nessie"), [None, "m.png"], 5, "2026-12-08")

    _message, paths = captured_send[0]
    assert paths == ["m.png", "../media/monster_locations/nessie.jpeg"]
