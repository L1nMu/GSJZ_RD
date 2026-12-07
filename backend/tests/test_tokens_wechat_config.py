import io
import json
from datetime import timedelta

import pytest
from pydantic import ValidationError

from app.adapters import wechat
from app.adapters.wechat import MockWeChatAuth, RealWeChatAuth, WeChatLoginError
from app.core import clock
from app.core.config import Settings
from app.core.errors import UnauthorizedError
from app.core.tokens import Audience, decode, encode, issue_access_token
from tests.conftest import prod_settings


class TestTokens:
    def test_roundtrip(self):
        issued = issue_access_token(7, 3, Audience.ADMIN)
        claims = decode(issued.token, Audience.ADMIN)
        assert (claims["sub"], claims["ver"], claims["aud"]) == ("7", 3, "admin")
        assert issued.expires_in == 8 * 3600

    def test_wrong_audience(self):
        token = issue_access_token(7, 0, Audience.MP).token
        with pytest.raises(UnauthorizedError) as exc_info:
            decode(token, Audience.ADMIN)
        assert exc_info.value.code == "TOKEN_INVALID"

    def test_expired(self, monkeypatch):
        past = clock.now() - timedelta(days=31)
        monkeypatch.setattr(clock, "now", lambda: past)
        token = encode(Audience.MP, {"sub": "1", "ver": 0}).token
        monkeypatch.undo()
        with pytest.raises(UnauthorizedError) as exc_info:
            decode(token, Audience.MP)
        assert exc_info.value.code == "TOKEN_EXPIRED"

    def test_tampered(self):
        token = issue_access_token(7, 0, Audience.MP).token
        with pytest.raises(UnauthorizedError):
            decode(token[:-2] + "xx", Audience.MP)


class TestWeChat:
    @pytest.mark.parametrize(
        ("code", "openid"), [("mock:dev-1", "dev-1"), ("abc", "mock-abc"), ("mock:", "mock-mock:")]
    )
    def test_mock(self, code, openid):
        assert MockWeChatAuth().code_to_openid(code) == openid

    def test_mock_empty_code(self):
        with pytest.raises(WeChatLoginError):
            MockWeChatAuth().code_to_openid("  ")

    def _fake_urlopen(self, monkeypatch, payload=None, error=None):
        calls = []

        def fake(url, timeout):
            calls.append(url)
            if error:
                raise error
            return io.BytesIO(json.dumps(payload).encode())

        monkeypatch.setattr(wechat.urllib.request, "urlopen", fake)
        return calls

    def test_real_success(self, monkeypatch):
        calls = self._fake_urlopen(monkeypatch, {"openid": "o-real", "session_key": "k"})
        assert RealWeChatAuth("wxid", "sec").code_to_openid("c1") == "o-real"
        assert "js_code=c1" in calls[0] and "appid=wxid" in calls[0]

    def test_real_error_response(self, monkeypatch):
        self._fake_urlopen(monkeypatch, {"errcode": 40029, "errmsg": "invalid code"})
        with pytest.raises(WeChatLoginError):
            RealWeChatAuth("wxid", "sec").code_to_openid("bad")

    def test_real_network_error(self, monkeypatch):
        self._fake_urlopen(monkeypatch, error=OSError("timeout"))
        with pytest.raises(WeChatLoginError):
            RealWeChatAuth("wxid", "sec").code_to_openid("c1")


class TestConfig:
    def test_prod_valid(self):
        assert prod_settings().app_env == "prod"

    @pytest.mark.parametrize(
        "overrides",
        [{"jwt_secret": Settings().jwt_secret}, {"jwt_secret": "short"}, {"wechat_mode": "mock"}],
    )
    def test_prod_rejects_insecure(self, overrides):
        with pytest.raises(ValidationError):
            prod_settings(**overrides)

    def test_real_wechat_requires_credentials(self):
        with pytest.raises(ValidationError):
            Settings(wechat_mode="real", wechat_appid="")
