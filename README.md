# WaterWall

WaterWall is a Python proxy for `pysui` clients.
It intercepts `execute`/`sign_and_execute`, runs dry-run safety checks,
and blocks suspicious transactions.

## Install

```bash
pip install .
```

## Quick Use

```python
from pysui import SuiConfig, SyncClient
from waterwall import WaterWallProxy, WaterWallConfig

cfg = SuiConfig.user_config(
    rpc_url="https://fullnode.mainnet.sui.io:443",
    prv_keys=["<your-private-key>"],
)
raw_client = SyncClient(cfg)

protected = WaterWallProxy(
    raw_client,
    config=WaterWallConfig(
        max_sui_outflow_mist=0,
        shared_object_whitelist=frozenset({
            "0x6",
        }),
        block_on_uninspectable=True,
        walrus_publisher_url="https://<your-walrus-publisher>/v1/blobs",
        walrus_api_key="<optional-token>",
    ),
)
```
