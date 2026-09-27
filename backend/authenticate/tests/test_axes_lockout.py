"""django-axes lockout parameters (``SECURITY.md`` §3).

Regression (2026-09-27 audit): ``AXES_LOCKOUT_PARAMETERS = ["username",
"ip_address"]`` reads, in axes 8, as two *independent* lockouts — the username
alone and the IP alone. Five wrong passwords for a username from anywhere then
locked that account everywhere, so anyone could keep the superadmin out of the
store indefinitely. The setting is now ``[["username", "ip_address"],
"ip_address"]``: the pair locks, an IP alone locks, a username alone never does.
"""

from __future__ import annotations

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from authenticate import services
from authenticate.constants import AuthorityType, ErrorCode

STRONG_PW = "Str0ng-Passphrase-17"
IP_A = "203.0.113.10"
IP_B = "198.51.100.20"


class TestAxesLockoutParameters(APITestCase):
    def setUp(self) -> None:
        services.create_account(
            username="storeadmin",
            password=STRONG_PW,
            authority_type=AuthorityType.ADMIN,
            provisioned_via="admin_created",
            must_change_password=False,
            display_name="U",
        )

    def _login(self, ip: str, *, username: str = "storeadmin", password: str = STRONG_PW, device: str = "d") -> object:
        return self.client.post(
            reverse("v1:auth:login"),
            {"username": username, "password": password, "device_id": device},
            format="json",
            REMOTE_ADDR=ip,
        )

    def _fail(self, ip: str, times: int = 5, *, username: str = "storeadmin") -> None:
        for _ in range(times):
            resp = self._login(ip, username=username, password="incorrect-password")
            self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_failures_from_one_ip_do_not_lock_the_username_elsewhere(self) -> None:
        self._fail(IP_A)
        resp = self._login(IP_B)
        self.assertEqual(resp.status_code, status.HTTP_200_OK, resp.data)

    def test_the_username_and_ip_pair_still_locks(self) -> None:
        self._fail(IP_A)
        resp = self._login(IP_A)
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(resp.data["error"]["code"], ErrorCode.CREDENTIALS_INVALID)

    def test_an_ip_alone_locks_after_failures_across_usernames(self) -> None:
        for index in range(5):
            self._fail(IP_A, times=1, username=f"guess{index}")
        locked = self._login(IP_A)  # a right password for a username this IP never tried
        self.assertEqual(locked.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(locked.data["error"]["code"], ErrorCode.CREDENTIALS_INVALID)
        self.assertEqual(self._login(IP_B).status_code, status.HTTP_200_OK)
