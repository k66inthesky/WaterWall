from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Iterable

import httpx
from pysui import SuiConfig, SyncClient
from pysui.sui.sui_builders.exec_builders import DryRunTransaction
from pysui.sui.sui_types.scalars import SuiTxBytes

MAINNET_RPC = "https://fullnode.mainnet.sui.io:443"
SUI_COIN_TYPE = "0x2::sui::SUI"


class SecurityError(RuntimeError):
    """Raised when WaterWall blocks a transaction."""


@dataclass
class SafetyVerdict:
    ok: bool
    reason: str
    sui_outflow_mist: int = 0
    blocked_shared_objects: tuple[str, ...] = ()
    walrus_receipt: dict[str, Any] | None = None


@dataclass
class WaterWallConfig:
    max_sui_outflow_mist: int = 0
    shared_object_whitelist: frozenset[str] = frozenset()
    block_on_uninspectable: bool = True
    walrus_publisher_url: str | None = None
    walrus_api_key: str | None = None
    walrus_timeout_seconds: float = 10.0


class WaterWallProxy:
    """
    Proxy for a real pysui client.

    It intercepts transaction execution calls and runs safety checks before forwarding.
    """

    def __init__(self, client: Any, config: WaterWallConfig | None = None) -> None:
        self._client = client
        self._config = config or WaterWallConfig()

    def __getattr__(self, name: str) -> Any:
        return getattr(self._client, name)

    def execute(self, builder: Any, *args: Any, **kwargs: Any) -> Any:
        # Avoid recursive checks if caller explicitly invokes dry-run.
        if isinstance(builder, DryRunTransaction):
            return self._client.execute(builder, *args, **kwargs)

        if self._should_check(builder=builder, method_name="execute"):
            tx_bytes = self._extract_tx_bytes(builder, args, kwargs)
            self._enforce_safety(tx_bytes=tx_bytes, method_name="execute")

        return self._client.execute(builder, *args, **kwargs)

    def sign_and_execute(self, *args: Any, **kwargs: Any) -> Any:
        tx_bytes = self._extract_tx_bytes(None, args, kwargs)
        self._enforce_safety(tx_bytes=tx_bytes, method_name="sign_and_execute")

        if not hasattr(self._client, "sign_and_execute"):
            raise AttributeError("Wrapped client does not provide sign_and_execute")
        return self._client.sign_and_execute(*args, **kwargs)

    def check_safety(self, tx_bytes: str | SuiTxBytes | None, method_name: str) -> SafetyVerdict:
        if not tx_bytes:
            if self._config.block_on_uninspectable:
                return SafetyVerdict(ok=False, reason="Cannot inspect tx_bytes")
            return SafetyVerdict(ok=True, reason="Skipped inspection: tx_bytes unavailable")

        dry_run = DryRunTransaction(tx_bytes=self._as_sui_tx_bytes(tx_bytes))
        dry_result = self._client.execute(dry_run)

        if dry_result.is_err():
            reason = f"Dry-run failed: {dry_result.result_string}"
            if self._config.block_on_uninspectable:
                return SafetyVerdict(ok=False, reason=reason)
            return SafetyVerdict(ok=True, reason=f"Bypass after dry-run error: {reason}")

        dry_data = dry_result.result_data

        balance_changes = self._extract_balance_changes(dry_data)
        sui_outflow_mist = self._calculate_sui_outflow_mist(balance_changes)

        shared_object_ids = self._extract_shared_object_ids(dry_data)
        blocked_shared = tuple(
            sorted(obj for obj in shared_object_ids if obj not in self._config.shared_object_whitelist)
        )

        if sui_outflow_mist > self._config.max_sui_outflow_mist:
            return SafetyVerdict(
                ok=False,
                reason=(
                    f"SUI outflow {sui_outflow_mist} mist exceeds "
                    f"limit {self._config.max_sui_outflow_mist} mist"
                ),
                sui_outflow_mist=sui_outflow_mist,
                blocked_shared_objects=blocked_shared,
            )

        if blocked_shared:
            return SafetyVerdict(
                ok=False,
                reason=f"Unapproved shared objects detected: {', '.join(blocked_shared)}",
                sui_outflow_mist=sui_outflow_mist,
                blocked_shared_objects=blocked_shared,
            )

        return SafetyVerdict(
            ok=True,
            reason="Dry-run passed",
            sui_outflow_mist=sui_outflow_mist,
            blocked_shared_objects=blocked_shared,
        )

    def _enforce_safety(self, tx_bytes: str | SuiTxBytes | None, method_name: str) -> None:
        verdict = self.check_safety(tx_bytes=tx_bytes, method_name=method_name)
        if verdict.ok:
            return

        receipt = self._upload_block_log(
            method_name=method_name,
            tx_bytes=tx_bytes,
            verdict=verdict,
        )
        verdict.walrus_receipt = receipt

        msg = verdict.reason
        if receipt:
            msg = f"{msg} | Walrus receipt: {receipt}"
        raise SecurityError(msg)

    def _upload_block_log(
        self,
        method_name: str,
        tx_bytes: str | SuiTxBytes | None,
        verdict: SafetyVerdict,
    ) -> dict[str, Any] | None:
        if not self._config.walrus_publisher_url:
            return None

        tx_bytes_text = str(tx_bytes) if tx_bytes is not None else ""
        payload = {
            "source": "waterwall",
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "rpc_url": getattr(getattr(self._client, "config", None), "rpc_url", None),
            "method": method_name,
            "tx_bytes_prefix": tx_bytes_text[:100],
            "verdict": asdict(verdict),
        }
        return upload_log_to_walrus(
            payload,
            publisher_url=self._config.walrus_publisher_url,
            api_key=self._config.walrus_api_key,
            timeout_seconds=self._config.walrus_timeout_seconds,
        )

    @staticmethod
    def _should_check(builder: Any, method_name: str) -> bool:
        if method_name == "sign_and_execute":
            return True

        builder_method = getattr(builder, "method", "")
        # Only guard submit-style execution calls on execute(...).
        return builder_method in {"sui_executeTransactionBlock", "sui_signAndExecuteTransactionBlock"}

    @staticmethod
    def _as_sui_tx_bytes(value: str | SuiTxBytes) -> SuiTxBytes:
        if isinstance(value, SuiTxBytes):
            return value
        return SuiTxBytes(str(value))

    @staticmethod
    def _extract_tx_bytes(builder: Any, args: tuple[Any, ...], kwargs: dict[str, Any]) -> str | SuiTxBytes | None:
        for key in ("tx_bytes", "txb", "transaction_bytes", "txn_bytes"):
            if key in kwargs and kwargs[key] is not None:
                return kwargs[key]

        if builder is not None:
            maybe_tx_bytes = getattr(builder, "tx_bytes", None)
            if maybe_tx_bytes is not None:
                return maybe_tx_bytes

        for arg in args:
            maybe_tx_bytes = getattr(arg, "tx_bytes", None)
            if maybe_tx_bytes is not None:
                return maybe_tx_bytes
            if isinstance(arg, (str, SuiTxBytes)):
                return arg

        return None

    @staticmethod
    def _extract_balance_changes(dry_data: Any) -> list[dict[str, Any]]:
        if hasattr(dry_data, "balance_changes"):
            return list(getattr(dry_data, "balance_changes") or [])
        if isinstance(dry_data, dict):
            return list(dry_data.get("balanceChanges", []) or dry_data.get("balance_changes", []))
        return []

    @staticmethod
    def _calculate_sui_outflow_mist(balance_changes: Iterable[dict[str, Any]]) -> int:
        total_outflow = 0
        for change in balance_changes:
            coin_type = (
                change.get("coinType")
                or change.get("coin_type")
                or ""
            )
            amount = change.get("amount", 0)

            if str(coin_type).lower() != SUI_COIN_TYPE.lower():
                continue

            try:
                amount_int = int(str(amount))
            except (ValueError, TypeError):
                continue

            if amount_int < 0:
                total_outflow += abs(amount_int)

        return total_outflow

    @classmethod
    def _extract_shared_object_ids(cls, dry_data: Any) -> set[str]:
        roots: list[Any] = []

        if hasattr(dry_data, "input"):
            roots.append(getattr(dry_data, "input"))
        if isinstance(dry_data, dict):
            roots.append(dry_data.get("input", {}))
            roots.append(dry_data.get("inputObjects", []))
            roots.append(dry_data.get("input_objects", []))

        shared_ids: set[str] = set()
        for root in roots:
            for item in cls._walk(root):
                if not isinstance(item, dict):
                    continue

                if cls._is_shared_descriptor(item):
                    maybe_id = cls._extract_object_id(item)
                    if maybe_id:
                        shared_ids.add(maybe_id)

        return shared_ids

    @classmethod
    def _walk(cls, node: Any) -> Iterable[Any]:
        if isinstance(node, dict):
            yield node
            for value in node.values():
                yield from cls._walk(value)
        elif isinstance(node, list):
            for item in node:
                yield from cls._walk(item)

    @staticmethod
    def _is_shared_descriptor(item: dict[str, Any]) -> bool:
        if "Shared" in item or "SharedObject" in item or "sharedObject" in item:
            return True

        owner = item.get("owner")
        if isinstance(owner, dict) and "Shared" in owner:
            return True

        kind = str(item.get("kind", "")).lower()
        input_type = str(item.get("type", "")).lower()
        return ("shared" in kind) or ("shared" in input_type)

    @staticmethod
    def _extract_object_id(item: dict[str, Any]) -> str | None:
        for key in ("objectId", "object_id", "id", "address"):
            value = item.get(key)
            if isinstance(value, str) and value.startswith("0x"):
                return value

        for nested_key in ("Shared", "SharedObject", "sharedObject", "owner"):
            nested = item.get(nested_key)
            if isinstance(nested, dict):
                nested_id = WaterWallProxy._extract_object_id(nested)
                if nested_id:
                    return nested_id

        return None


class WaterWall:
    """Convenience factory that creates a protected mainnet client."""

    def __init__(
        self,
        *,
        rpc_url: str = MAINNET_RPC,
        prv_keys: list[str] | None = None,
        config: WaterWallConfig | None = None,
    ) -> None:
        sui_config = SuiConfig.user_config(rpc_url=rpc_url, prv_keys=prv_keys or [])
        client = SyncClient(sui_config)
        self.client = WaterWallProxy(client=client, config=config)


def upload_log_to_walrus(
    log_payload: dict[str, Any],
    *,
    publisher_url: str,
    api_key: str | None = None,
    timeout_seconds: float = 10.0,
) -> dict[str, Any]:
    """
    Upload interception log to Walrus publisher endpoint.

    Example publisher_url (set by your infra):
    - https://<your-walrus-publisher>/v1/blobs
    """

    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    with httpx.Client(timeout=timeout_seconds) as client:
        response = client.post(publisher_url, headers=headers, content=json.dumps(log_payload))
        response.raise_for_status()

    try:
        return response.json()
    except ValueError:
        return {"status_code": response.status_code, "text": response.text}
