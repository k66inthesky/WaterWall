from pysui import SuiConfig, SyncClient
# 關鍵修正：從 get_builders 子模組匯入
from pysui.sui.sui_builders.get_builders import GetReferenceGasPrice

def test_connection():
    print("🔄 初始化 Sui Client (In-memory mode)...")
    
    cfg = SuiConfig.user_config(
        rpc_url="https://fullnode.mainnet.sui.io:443",
        prv_keys=[]
    )
    
    client = SyncClient(cfg)
    print(f"✅ Sui Client Ready!")
    
    try:
        # 建立指令
        cmd = GetReferenceGasPrice()
        
        # 執行指令
        result = client.execute(cmd)
        
        if result.is_ok():
            print(f"💰 Current Gas Price: {result.result_data} MIST")
            print("\n🎉 環境測試大成功！Sui Client 運作正常！")
        else:
            print(f"❌ 執行失敗: {result.result_string}")
            
    except Exception as e:
        print(f"❌ 發生錯誤: {e}")

if __name__ == "__main__":
    test_connection()
