#!/usr/bin/env python3
"""
Quick test script to verify auto-configuration is working correctly.
"""

import cv2
import numpy as np
from pathlib import Path
import sys

# Add parent directory to path to import from main
sys.path.insert(0, str(Path(__file__).parent))

from main import auto_detect_roi

def test_auto_detection():
    """Test the auto_detect_roi function on existing templates."""
    
    templates_dir = Path("templates")
    
    if not templates_dir.exists():
        print("❌ Templates directory not found")
        return
    
    templates = list(templates_dir.glob("*.jpeg"))
    
    if not templates:
        print("❌ No template files found")
        return
    
    print("=" * 70)
    print("🧪 Testing Auto-Detection on Existing Templates")
    print("=" * 70)
    
    for template_path in templates:
        bank_id = template_path.stem
        print(f"\n📄 Testing: {bank_id}")
        print("-" * 70)
        
        # Load image
        img = cv2.imread(str(template_path))
        if img is None:
            print(f"   ❌ Could not read image")
            continue
        
        h, w = img.shape[:2]
        print(f"   Image size: {w}x{h}")
        
        # Auto-detect
        try:
            roi_config = auto_detect_roi(img)
            
            print(f"\n   ✅ Detection successful!")
            print(f"\n   Header:")
            print(f"     y: {roi_config['header']['y1']:.2f} - {roi_config['header']['y2']:.2f}")
            print(f"     x: {roi_config['header']['x1']:.2f} - {roi_config['header']['x2']:.2f}")
            print(f"     pixels: y[0, {int(h * roi_config['header']['y2'])}] x[0, {w}]")
            
            print(f"\n   Amount:")
            print(f"     y: {roi_config['amount']['y1']:.2f} - {roi_config['amount']['y2']:.2f}")
            print(f"     x: {roi_config['amount']['x1']:.2f} - {roi_config['amount']['x2']:.2f}")
            y1 = int(h * roi_config['amount']['y1'])
            y2 = int(h * roi_config['amount']['y2'])
            x1 = int(w * roi_config['amount']['x1'])
            x2 = int(w * roi_config['amount']['x2'])
            print(f"     pixels: y[{y1}, {y2}] x[{x1}, {x2}]")
            
            # Generate JSON snippet
            print(f"\n   📝 Config to add to roi_configs.json:")
            print(f'   "{bank_id}": {{')
            print(f'       "header": {roi_config["header"]},')
            print(f'       "amount": {roi_config["amount"]},')
            print(f'   }},')
            
        except Exception as e:
            print(f"   ❌ Error: {e}")
    
    print("\n" + "=" * 70)
    print("✅ Test complete!")
    print("=" * 70)

if __name__ == "__main__":
    test_auto_detection()
