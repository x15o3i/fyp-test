#!/usr/bin/env python3
"""
Demo script showing how to use the auto-configuration API.
Run this after starting the server with: uv run uvicorn main:app --reload
"""

import requests
from pathlib import Path

# API base URL
BASE_URL = "http://localhost:8000"

def demo_auto_config():
    print("=" * 70)
    print("🚀 Document Authentication API - Auto-Configuration Demo")
    print("=" * 70)
    
    # 1. List available templates
    print("\n📋 Step 1: Checking available templates...")
    response = requests.get(f"{BASE_URL}/templates")
    print(f"✅ Available banks: {response.json()['available_banks']}")
    
    # 2. Auto-configure a template
    print("\n🔍 Step 2: Auto-configuring ROI for a template...")
    
    # Check if we have any templates to configure
    templates_dir = Path("templates")
    templates = list(templates_dir.glob("*.jpeg"))
    
    if not templates:
        print("❌ No templates found in templates/ directory")
        print("   Add a template first: cp your_receipt.jpeg templates/bankname.jpeg")
        return
    
    # Use the first template as an example
    template_path = templates[0]
    bank_id = template_path.stem
    
    print(f"   Using template: {template_path}")
    print(f"   Bank ID: {bank_id}")
    
    with open(template_path, 'rb') as f:
        files = {'file': (template_path.name, f, 'image/jpeg')}
        response = requests.post(
            f"{BASE_URL}/configure-auto/{bank_id}",
            files=files
        )
    
    if response.status_code == 200:
        result = response.json()
        print(f"\n✅ Auto-detection successful!")
        print(f"\n📊 Detected ROI Configuration:")
        print(f"   Bank: {result['bank_id']}")
        print(f"   Image size: {result['image_size']}")
        print(f"\n   Header region:")
        print(f"     Relative: {result['roi_config']['header']}")
        print(f"     Pixels: {result['preview']['header']['absolute_pixels']}")
        print(f"\n   Amount region:")
        print(f"     Relative: {result['roi_config']['amount']}")
        print(f"     Pixels: {result['preview']['amount']['absolute_pixels']}")
        
        # 3. Optionally save to runtime
        print(f"\n💾 Step 3: Saving configuration to runtime memory...")
        save_response = requests.post(
            f"{BASE_URL}/save-config/{bank_id}",
            json=result['roi_config']
        )
        
        if save_response.status_code == 200:
            save_result = save_response.json()
            print(f"✅ {save_result['message']}")
            print(f"⚠️  {save_result['note']}")
            print(f"\n📝 All configured banks:")
            for bank, config in save_result['all_configs'].items():
                print(f"   - {bank}")
        else:
            print(f"❌ Error saving config: {save_response.json()}")
    else:
        print(f"❌ Error: {response.json()}")
    
    print("\n" + "=" * 70)
    print("✅ Demo complete!")
    print("=" * 70)
    print("\n📚 Next steps:")
    print("   1. Review the detected regions")
    print("   2. Test authentication with: POST /authenticate/{bank_id}")
    print("   3. Add ROI config to main.py for persistence")
    print("\n📖 See AUTO_CONFIG_GUIDE.md for detailed instructions")
    

if __name__ == "__main__":
    try:
        demo_auto_config()
    except requests.exceptions.ConnectionError:
        print("❌ Error: Could not connect to API")
        print("   Make sure the server is running:")
        print("   uv run uvicorn main:app --reload")
    except Exception as e:
        print(f"❌ Error: {e}")
