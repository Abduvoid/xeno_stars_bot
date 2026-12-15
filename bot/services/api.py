"""Thin async client for the RMR STARS backend. The bot holds no business logic or balances."""
import time

import httpx


class ApiError(Exception):
    def __init__(self, code: str, message: str, status: int):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


class ApiClient:
    TOKEN_TTL = 3600  # backend tokens live 24h; refresh hourly

    def __init__(self, base_url, bot_secret, transport=None):
        self.bot_secret = bot_secret
        self._http = httpx.AsyncClient(base_url=base_url, timeout=15, transport=transport)
        self._secret = bot_secret
        self._tokens: dict[int, tuple[str, float]] = {}
        self._phones: set[int] = set()  # users known to have shared their phone number
        self._settings: tuple[dict, float] | None = None

    async def close(self):
        await self._http.aclose()

    async def _request(self, method, path, token=None, **kw):
        headers = kw.pop("headers", {})
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            r = await self._http.request(method, path, headers=headers, **kw)
        except httpx.HTTPError as e:
            raise ApiError("network", "Backend unavailable", 503) from e
        if r.status_code >= 400:
            try:
                err = r.json().get("error", {})
                raise ApiError(err.get("code", "error"), err.get("message", "Error"), r.status_code)
            except ValueError:
                raise ApiError("error", "Error", r.status_code)
        return r.json() if r.content else None

    async def token_for(self, tg_user) -> str:
        cached = self._tokens.get(tg_user.id)
        if cached and cached[1] > time.time():
            return cached[0]
        data = await self._request("POST", "/api/bot/auth/", headers={"X-Bot-Secret": self._secret},
                                   json={"telegram_id": tg_user.id, "username": tg_user.username or "",
                                         "first_name": tg_user.first_name or ""})
        self._remember(tg_user.id, data)
        return data["token"]

    def _remember(self, tid, data):
        self._tokens[tid] = (data["token"], time.time() + self.TOKEN_TTL)
        if (data.get("profile") or {}).get("phone"):
            self._phones.add(tid)

    async def has_phone(self, tg_user) -> bool:
        if tg_user.id not in self._phones:
            self._tokens.pop(tg_user.id, None)  # re-read the profile: the number may have been saved meanwhile
            await self.token_for(tg_user)
        return tg_user.id in self._phones

    async def save_phone(self, tg_user, phone: str):
        """Only for a contact Telegram attached to the sender's own account (checked by the caller)."""
        data = await self._request("POST", "/api/bot/auth/", headers={"X-Bot-Secret": self._secret},
                                   json={"telegram_id": tg_user.id, "username": tg_user.username or "",
                                         "first_name": tg_user.first_name or "", "phone": phone})
        self._remember(tg_user.id, data)

    async def start_with_ref(self, tg_user, ref: str):
        """/start from an invite link: the backend links the account to the inviter only if it is brand new."""
        data = await self._request("POST", "/api/bot/auth/", headers={"X-Bot-Secret": self._secret},
                                   json={"telegram_id": tg_user.id, "username": tg_user.username or "",
                                         "first_name": tg_user.first_name or "", "ref": ref})
        self._remember(tg_user.id, data)

    async def call(self, tg_user, method, path, **kw):
        return await self._request(method, path, token=await self.token_for(tg_user), **kw)

    async def public_settings(self) -> dict:
        if self._settings and self._settings[1] > time.time():
            return self._settings[0]
        data = await self._request("GET", "/api/public/settings/")
        self._settings = (data, time.time() + 30)  # short cache; prices stay admin-editable
        return data

    async def theme(self) -> dict:
        return await self._request("GET", "/api/public/theme/")

    async def update_theme(self, tg_user, patch: dict) -> dict:
        return await self.call(tg_user, "PUT", "/api/admin/theme/", json=patch)
