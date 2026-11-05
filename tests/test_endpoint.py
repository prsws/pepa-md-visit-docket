"""M2: the local-network guard and the model client (spec sections 5 and 6).
No test here reaches the network: names are resolved by stand-ins and the
server is the fake one from conftest.py."""
import socket

import httpx
import pytest
from pydantic import BaseModel, ValidationError

from conftest import CLASSIFY_LAB
from md_visit_docket.endpoint import (
    EndpointNotLocal,
    EndpointUnreachable,
    ModelClient,
    ModelNotServed,
    ModelOutputInvalid,
    check_local,
    parse_reply,
)
from md_visit_docket.schemas import Classification


def resolver(*addresses):
    """A stand-in for socket.getaddrinfo that answers these addresses."""
    asked = []

    def resolve(host, port):
        asked.append(host)
        return [(socket.AF_INET6 if ":" in a else socket.AF_INET,
                 socket.SOCK_STREAM, 6, "", (a, port)) for a in addresses]
    resolve.asked = asked
    return resolve


def failing_resolver(host, port):
    raise socket.gaierror("name does not resolve")


@pytest.mark.parametrize("address", [
    "192.168.10.5", "10.0.0.7", "172.16.0.1", "172.31.255.254", "127.0.0.1",
    "::1", "fd12:3456::1",
])
def test_local_addresses_pass(address):
    check_local("http://studio.lan:7999/v1", resolver(address))


@pytest.mark.parametrize("address", [
    "8.8.8.8", "172.32.0.1", "100.64.0.1", "169.254.1.1", "2606:4700::1111",
])
def test_other_addresses_are_refused(address):
    with pytest.raises(EndpointNotLocal, match="not on the local network"):
        check_local("https://api.example.com/v1", resolver(address))


def test_one_public_address_among_private_ones_is_refused():
    with pytest.raises(EndpointNotLocal):
        check_local("http://mixed.lan/v1", resolver("192.168.10.5", "8.8.8.8"))


def test_host_name_is_what_gets_resolved():
    resolve = resolver("192.168.10.5")
    check_local("http://macstudio.local:7999/v1", resolve)
    assert resolve.asked == ["macstudio.local"]


def test_not_http_is_refused():
    with pytest.raises(EndpointNotLocal):
        check_local("ftp://192.168.10.5/v1", resolver("192.168.10.5"))
    with pytest.raises(EndpointNotLocal):
        check_local("192.168.10.5:7999", resolver("192.168.10.5"))


def test_name_that_does_not_resolve_is_unreachable():
    with pytest.raises(EndpointUnreachable, match="did not resolve"):
        check_local("http://nowhere.lan/v1", failing_resolver)


class Small(BaseModel):
    word: str


def test_parse_reply_finds_the_object():
    assert parse_reply('{"word": "a"}', Small).word == "a"
    assert parse_reply('```json\n{"word": "b"}\n```', Small).word == "b"
    assert parse_reply('<think>{x}</think>\n{"word": "c"}', Small).word == "c"


def test_parse_reply_refuses_what_does_not_fit():
    with pytest.raises(ValueError):
        parse_reply("no object here", Small)
    with pytest.raises(ValidationError):
        parse_reply('{"other": "a"}', Small)
    with pytest.raises(ValidationError):
        parse_reply('{"word": 5}', Small)


def _client(fake):
    return ModelClient("http://192.168.10.5:7999/v1", "test-model", fake.client())


def test_ask_sends_temperature_zero_and_the_model_name(fake_model):
    fake = fake_model()
    reply = _client(fake).ask("p-1", "PROMPT", "MESSAGE", Classification)
    assert reply.doc_type == "lab_result"
    body = fake.chat_bodies[0]
    assert body["temperature"] == 0
    assert body["model"] == "test-model"
    assert body["messages"] == [
        {"role": "system", "content": "PROMPT"},
        {"role": "user", "content": "MESSAGE"},
    ]
    assert str(fake.requests[0].url) == "http://192.168.10.5:7999/v1/chat/completions"


def test_ask_records_server_model_and_prompt_ids_once(fake_model):
    client = _client(fake_model())
    client.ask("p-1", "PROMPT", "M", Classification)
    client.ask("p-1", "PROMPT", "M", Classification)
    client.ask("p-2", "PROMPT", "M", Classification)
    assert client.server_model == "fake-model-1"
    assert client.prompt_ids == ["p-1", "p-2"]


def test_ask_retries_once(fake_model):
    fake = fake_model(replies=["not json at all", CLASSIFY_LAB])
    reply = _client(fake).ask("p-1", "PROMPT", "M", Classification)
    assert reply.patient_name == "PERSONA DE PRUEBA"
    assert len(fake.chat_bodies) == 2


def test_ask_gives_up_after_two_bad_replies(fake_model):
    fake = fake_model(replies=["not json", {"doc_type": "invoice"}])
    with pytest.raises(ModelOutputInvalid):
        _client(fake).ask("p-1", "PROMPT", "M", Classification)
    assert len(fake.chat_bodies) == 2


def test_check_model(fake_model):
    _client(fake_model()).check_model()
    with pytest.raises(ModelNotServed, match="test-model"):
        _client(fake_model(models=["other-model"])).check_model()


def test_server_down_is_unreachable(fake_model):
    with pytest.raises(EndpointUnreachable):
        _client(fake_model(down=True)).check_model()
    with pytest.raises(EndpointUnreachable):
        _client(fake_model(down=True)).ask("p-1", "P", "M", Classification)


def test_server_error_is_unreachable(fake_model):
    fake = fake_model()

    def broken(request):
        fake.requests.append(request)
        return httpx.Response(503, text="busy")
    fake.handler = broken
    with pytest.raises(EndpointUnreachable, match="503"):
        _client(fake).ask("p-1", "P", "M", Classification)
