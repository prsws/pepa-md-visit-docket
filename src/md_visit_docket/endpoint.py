"""The model endpoint: the local-network guard and the HTTP client (spec
sections 5 and 6). The only network traffic of the tool goes through here."""
import ipaddress
import json
import re
import socket
from urllib.parse import urlsplit

import httpx
from pydantic import ValidationError

# Spec section 6: loopback and private ranges only.
LOCAL_NETWORKS = [ipaddress.ip_network(n) for n in (
    "127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",
    "::1/128", "fc00::/7",
)]


class EndpointNotLocal(Exception):
    """The endpoint is not on the local network. Exit code 2."""


class EndpointUnreachable(Exception):
    """The endpoint could not be reached. Exit code 3."""


class ModelNotServed(Exception):
    """The server does not list the requested model. Exit code 2."""


class ModelOutputInvalid(Exception):
    """The model's reply did not fit the structure, twice."""


def _is_local(address: str) -> bool:
    ip = ipaddress.ip_address(address.split("%")[0])
    return any(ip in network for network in LOCAL_NETWORKS)


def check_local(url: str, resolve=socket.getaddrinfo) -> None:
    """Raise EndpointNotLocal unless every address the host resolves to is
    loopback or private. Makes no connection."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise EndpointNotLocal(f"{url}: not an http(s) address")
    port = parts.port or (443 if parts.scheme == "https" else 80)
    try:
        infos = resolve(parts.hostname, port)
    except OSError:
        raise EndpointUnreachable(
            f"{url}: the host name {parts.hostname} did not resolve") from None
    addresses = {info[4][0] for info in infos}
    if not addresses or not all(_is_local(a) for a in addresses):
        raise EndpointNotLocal(f"{url}: endpoint is not on the local network")


_THINKING = re.compile(r"<think>.*?</think>", re.DOTALL)


def parse_reply(text: str, structure):
    """The JSON object in the model's reply, validated against `structure`.
    A <think>...</think> block is dropped first; then anything before the
    first { or after the last } is ignored (a code fence, a sentence)."""
    text = _THINKING.sub("", text)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON object in the reply")
    return structure.model_validate(json.loads(text[start:end + 1]))


class ModelClient:
    """Talks to an OpenAI-compatible endpoint. Temperature 0; one retry when
    the reply does not fit the structure; never sends anything but the
    prompt and the page text it is given."""

    def __init__(self, base_url: str, model: str, http: httpx.Client | None = None,
                 before_asking=lambda: None):
        """before_asking: called before each question and before its second
        try. An error it raises ends the question."""
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.before_asking = before_asking
        self.http = http or httpx.Client(
            timeout=httpx.Timeout(600.0, connect=10.0),
            trust_env=False)  # straight to the endpoint, never through a proxy
        self.server_model: str | None = None  # as reported by the server
        self.prompt_ids: list[str] = []       # prompts actually sent

    def _send(self, method: str, path: str, **kwargs) -> httpx.Response:
        try:
            response = self.http.request(method, self.base_url + path, **kwargs)
        except httpx.HTTPError as e:
            raise EndpointUnreachable(
                f"{self.base_url}: {type(e).__name__}") from None
        if response.status_code >= 500:
            raise EndpointUnreachable(
                f"{self.base_url}: server answered {response.status_code}")
        return response

    def check_model(self) -> None:
        """Make sure the endpoint answers and serves the model."""
        response = self._send("GET", "/models")
        try:
            ids = [m["id"] for m in response.json()["data"]]
        except Exception:
            raise EndpointUnreachable(
                f"{self.base_url}: /models gave no model list") from None
        if self.model not in ids:
            raise ModelNotServed(
                f"model {self.model!r} is not served at {self.base_url}")

    def ask(self, prompt_id: str, prompt: str, message: str, structure):
        """One structured question. Retries once; raises ModelOutputInvalid
        when both replies fail to fit."""
        body = {
            "model": self.model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": prompt},
                {"role": "user", "content": message},
            ],
        }
        for _attempt in range(2):
            self.before_asking()
            if prompt_id not in self.prompt_ids:
                self.prompt_ids.append(prompt_id)
            response = self._send("POST", "/chat/completions", json=body)
            try:
                data = response.json()
                self.server_model = data.get("model") or self.server_model
                text = data["choices"][0]["message"]["content"]
                return parse_reply(text, structure)
            except (ValueError, KeyError, IndexError, TypeError,
                    ValidationError):
                continue
        raise ModelOutputInvalid(prompt_id)
