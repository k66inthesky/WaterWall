import os
import json

def fix_sui_config():
    # 1. 找出你的 Home 目錄路徑
    user_home = os.path.expanduser("~")
    sui_dir = os.path.join(user_home, ".sui", "sui_config")
    
    # 2. 建立資料夾 (如果不存在)
    if not os.path.exists(sui_dir):
        os.makedirs(sui_dir)
        print(f"📁 Created directory: {sui_dir}")
    
    # 3. 建立 keystore (空的鑰匙圈)
    keystore_path = os.path.join(sui_dir, "sui.keystore")
    if not os.path.exists(keystore_path):
        with open(keystore_path, "w") as f:
            f.write("[]") # 寫入一個空的 JSON 陣列
        print("🔑 Created empty keystore.")

    # 4. 建立 client.yaml (設定檔，連線到 Mainnet)
    config_path = os.path.join(sui_dir, "client.yaml")
    if not os.path.exists(config_path):
        # 這是標準的 YAML 格式
        yaml_content = f"""keystore:
  File: {os.path.join(sui_dir, 'sui.keystore')}
envs:
  - alias: mainnet
    rpc: "https://fullnode.mainnet.sui.io:443"
    ws: "wss://fullnode.mainnet.sui.io:443"
active_env: mainnet
"""
        with open(config_path, "w") as f:
            f.write(yaml_content)
        print("✅ Created client.yaml config.")
    else:
        print("ℹ️ Config already exists.")

    print("\n🎉 修復完成！現在請再執行一次 test_sui.py")

if __name__ == "__main__":
    fix_sui_config()
