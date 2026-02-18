#!/usr/bin/env python3
"""
Quick CLI tool to add a new bank template and auto-configure ROI.

Usage:
    python add_bank.py <bank_id> <template_image_path>

Example:
    python add_bank.py zenith ~/Downloads/zenith_statement.jpeg
"""

import sys
import shutil
import re
from pathlib import Path
import cv2
import numpy as np

# Import the auto_detect_roi function from main
from main import auto_detect_roi


def add_bank_template(bank_id: str, template_path: str):
    """Add a new bank template and auto-configure ROI."""
    
    # 0. Sanitize bank_id to prevent path traversal
    if not re.match(r"^[a-zA-Z0-9_\-]+$", bank_id):
        print(f"❌ Error: Invalid bank_id '{bank_id}'. Only alphanumeric characters, underscores, and hyphens are allowed.")
        return False

    template_path = Path(template_path)
    if not template_path.exists():
        print(f"❌ Error: Template file '{template_path}' not found")
        return False
    
    # 1. Copy template to templates directory
    templates_dir = Path("templates")
    templates_dir.mkdir(exist_ok=True)
    
    dest_path = templates_dir / f"{bank_id}.jpeg"
    print(f"📋 Copying template to {dest_path}...")
    shutil.copy(template_path, dest_path)
    print(f"✅ Template saved")
    
    # 2. Auto-detect ROI
    print(f"🔍 Auto-detecting ROI regions...")
    img = cv2.imread(str(dest_path))
    if img is None:
        print(f"❌ Error: Could not read image")
        return False
    
    roi_config = auto_detect_roi(img)
    print(f"✅ ROI detected:")
    print(f"   Header: {roi_config['header']}")
    print(f"   Amount: {roi_config['amount']}")
    
    # 3. Generate code to add to ROI_CONFIGS
    print(f"\n📝 Add this to ROI_CONFIGS in main.py:")
    print(f"    \"{bank_id}\": {{")
    print(f"        \"header\": {roi_config['header']},")
    print(f"        \"amount\": {roi_config['amount']},")
    print(f"    }},")
    
    # 4. Optional: Visualize the regions
    print(f"\n📊 Would you like to visualize the detected regions? (y/n): ", end="")
    response = input().strip().lower()
    
    if response == 'y':
        visualize_roi(img, roi_config, bank_id)
    
    print(f"\n✅ Done! Restart the server to load the new template.")
    print(f"🔄 Then test with: POST /authenticate/{bank_id}")
    
    return True


def visualize_roi(img: np.ndarray, roi_config: dict, bank_id: str):
    """Draw ROI regions on the template image and display it."""
    # Sanitize bank_id for defense-in-depth
    if not re.match(r"^[a-zA-Z0-9_\-]+$", bank_id):
        raise ValueError(f"Invalid bank_id: {bank_id}")

    h, w = img.shape[:2]
    display = img.copy()
    
    colors = {
        "header": (0, 255, 0),    # Green
        "amount": (0, 0, 255),    # Red
    }
    
    for region_name, config in roi_config.items():
        y1 = int(h * config["y1"])
        y2 = int(h * config["y2"])
        x1 = int(w * config["x1"])
        x2 = int(w * config["x2"])
        
        color = colors.get(region_name, (255, 255, 255))
        cv2.rectangle(display, (x1, y1), (x2, y2), color, 3)
        cv2.putText(
            display, 
            region_name.upper(), 
            (x1 + 10, y1 + 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            1,
            color,
            2
        )
    
    # Save visualization
    output_path = f"roi_preview_{bank_id}.jpeg"
    cv2.imwrite(output_path, display)
    print(f"✅ Visualization saved to {output_path}")
    
    # Try to display (if running with display)
    try:
        cv2.imshow(f"ROI Preview - {bank_id}", display)
        print("Press any key to close the preview window...")
        cv2.waitKey(0)
        cv2.destroyAllWindows()
    except:
        print("(Display not available - check the saved image file)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: python add_bank.py <bank_id> <template_image_path>")
        print("Example: python add_bank.py zenith ~/Downloads/zenith_statement.jpeg")
        sys.exit(1)
    
    bank_id = sys.argv[1]
    template_path = sys.argv[2]
    
    success = add_bank_template(bank_id, template_path)
    sys.exit(0 if success else 1)
