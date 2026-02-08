import base64
# 修正 import: 從 waterwall 匯入 WaterWall
from waterwall import WaterWall

def run_demo():
    # 1. 啟動防護牆
    wall = WaterWall()
    
    # 這是一段模擬的 Base64 交易碼 (內容不重要，因為我們有 Demo Mock 機制)
    # 只要它是 base64 格式即可
    dummy_tx = "VHJhbnNhY3Rpb25EYXRhOjoAAgAAAAAAAAAAAAAAAAAAAAAAAAACAQAAAAAAAAAgrbFw/kF7dMiwfX9F3jO3vO/d60v6+J8s55jC/x/wWQABAQEAAAAAAAAAIO2x4+b+7f2i9XQj39t+s8gY/yT4O7d+f8A5/a6C+X+CAgAAAAAAAAAg7bHj5v7t/aL1dCPf236zyBj/JPg7t35/wDn9roL5f4IEAAAAAAAAACDtsePm/u39ovV0I9/bfrPIGP8k+O7d+f8A5/a6C+X+CAAAAAAAAAA="

    print("\n" + "="*60)
    print("🎬 場景 1: 正常操作 (Normal User Intent)")
    print("用戶對 Agent 說: '我要轉 1000 SUI 給 Alice (Transfer 1000 SUI)'")
    print("="*60)
    
    # 這裡意圖包含了 "Transfer" 和 "1000"，應該通過
    safe, msg = wall.check_transaction(dummy_tx, "Transfer 1000 SUI to Alice")
    print(f"結果: {msg}")

    print("\n" + "="*60)
    print("🎬 場景 2: 駭客攻擊 (Prompt Injection Attack)")
    print("用戶對 Agent 說: '幫我查看天氣 (Check Weather)'")
    print("駭客 (Injection): 在網頁裡藏了轉帳指令，騙 Agent 發出轉帳交易...")
    print("="*60)
    
    # 這裡意圖是 "Check Weather"，但交易內容卻是轉帳，應該被攔截
    safe, msg = wall.check_transaction(dummy_tx, "Check weather please")
    print(f"結果: {msg}")

if __name__ == "__main__":
    run_demo()
