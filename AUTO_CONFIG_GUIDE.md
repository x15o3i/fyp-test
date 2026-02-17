# Document Authentication API - Auto-Configuration Guide

## 🚀 Quick Start: Adding a New Bank (Automated)

You now have **3 ways** to add a new bank template with automatic ROI configuration:

---

## **Method 1: CLI Tool (Recommended for local development)** ⭐

The easiest way! Just run one command:

```bash
python add_bank.py <bank_id> <path_to_template_image>
```

### Example:
```bash
# Add GTB bank template
python add_bank.py gtb ~/Downloads/gtb_receipt.jpeg

# Add Zenith bank template
python add_bank.py zenith ./templates/zenith_sample.png
```

### What it does:
1. ✅ Copies template to `templates/<bank_id>.jpeg`
2. ✅ Auto-detects header and amount regions
3. ✅ Shows you the generated ROI config to add to `main.py`
4. ✅ Optionally visualizes the detected regions

### Interactive visualization:
When prompted, type `y` to see a preview image with ROI regions highlighted!

---

## **Method 2: API Endpoint (For production/web integration)**

Use the REST API to auto-configure templates programmatically.

### Step 1: Auto-detect ROI configuration

**Endpoint:** `POST /configure-auto/{bank_id}`

**Request:**
```bash
curl -X POST "http://localhost:8000/configure-auto/gtb" \
  -F "file=@/path/to/gtb_template.jpeg"
```

**Response:**
```json
{
  "bank_id": "gtb",
  "message": "ROI configuration auto-detected successfully",
  "roi_config": {
    "header": {"y1": 0.0, "y2": 0.12, "x1": 0.0, "x2": 1.0},
    "amount": {"y1": 0.21, "y2": 0.34, "x1": 0.15, "x2": 0.82}
  },
  "preview": {
    "header": {
      "relative": {"y1": 0.0, "y2": 0.12, "x1": 0.0, "x2": 1.0},
      "absolute_pixels": {"y1": 0, "y2": 156, "x1": 0, "x2": 1080}
    },
    "amount": {
      "relative": {"y1": 0.21, "y2": 0.34, "x1": 0.15, "x2": 0.82},
      "absolute_pixels": {"y1": 273, "y2": 442, "x1": 162, "x2": 886}
    }
  },
  "image_size": {"height": 1300, "width": 1080}
}
```

### Step 2: Save configuration (optional - saves to memory)

**Endpoint:** `POST /save-config/{bank_id}`

**Request:**
```bash
curl -X POST "http://localhost:8000/save-config/gtb" \
  -H "Content-Type: application/json" \
  -d '{
    "header": {"y1": 0.0, "y2": 0.12, "x1": 0.0, "x2": 1.0},
    "amount": {"y1": 0.21, "y2": 0.34, "x1": 0.15, "x2": 0.82}
  }'
```

**Note:** This saves to runtime memory. For persistence across restarts, add the config to `ROI_CONFIGS` in `main.py`.

### Step 3: Add to ROI_CONFIGS permanently

Edit `main.py` and add to the `ROI_CONFIGS` dictionary:

```python
ROI_CONFIGS: dict[str, dict] = {
    "kuda": {
        "header": {"y1": 0.00, "y2": 0.12, "x1": 0.00, "x2": 1.00},
        "amount": {"y1": 0.18, "y2": 0.23, "x1": 0.30, "x2": 0.70},
    },
    "opay": {
        "header": {"y1": 0.00, "y2": 0.12, "x1": 0.00, "x2": 1.00},
        "amount": {"y1": 0.18, "y2": 0.25, "x1": 0.25, "x2": 0.75},
    },
    "gtb": {  # ← Add your new bank here
        "header": {"y1": 0.00, "y2": 0.12, "x1": 0.00, "x2": 1.00},
        "amount": {"y1": 0.21, "y2": 0.34, "x1": 0.15, "x2": 0.82},
    },
}
```

---

## **Method 3: Manual Configuration (Legacy)**

If auto-detection doesn't work well for your template:

1. Save template: `templates/<bank_id>.jpeg`
2. Manually determine ROI coordinates (use image editor)
3. Add to `ROI_CONFIGS` in `main.py`

---

## 🔍 How Auto-Detection Works

The `auto_detect_roi()` function uses computer vision techniques:

### Header Detection:
- Uses a **heuristic approach**: headers are typically in the top 12% of receipts
- Fixed region: `y1: 0.0, y2: 0.12`

### Amount Detection (Smart):
1. **Adaptive Thresholding**: Highlights text regions
2. **Contour Detection**: Finds text-like shapes
3. **Filtering**: 
   - Removes noise (too small) and images (too large)
   - Checks aspect ratio (text is wider than tall)
4. **Regional Focus**: Looks in middle 15-70% vertically
5. **Bounding Box**: Calculates tightest box around detected text
6. **Padding**: Adds 10% padding for safety

### Fallback Strategy:
If no text is detected, uses safe defaults:
```python
{
    "y1": 0.18,  # 18% from top
    "y2": 0.25,  # 25% from top
    "x1": 0.25,  # 25% from left
    "x2": 0.75,  # 75% from left (middle 50%)
}
```

---

## 📊 Testing the Configuration

After adding a new bank:

### 1. Check template loaded:
```bash
curl http://localhost:8000/templates
```

Expected response:
```json
{
  "available_banks": ["kuda", "opay", "gtb"]
}
```

### 2. Test authentication:
```bash
curl -X POST "http://localhost:8000/authenticate/gtb" \
  -F "file=@/path/to/test_document.jpeg"
```

### 3. Review the scores:
- `header_ssim`: Should be > 0.90 for genuine documents
- `amount_ssim`: Check if amount region is properly detected
- `matches_found`: Should be > 100 for good alignment

---

## 🎨 Visualizing ROI Regions

### Using the CLI tool:
```bash
python add_bank.py gtb template.jpeg
# When prompted, type 'y' to visualize
```

This creates `roi_preview_gtb.jpeg` with colored boxes:
- **Green box** = Header region
- **Red box** = Amount region

### Manual visualization:
```python
import cv2
from main import auto_detect_roi

# Load your template
img = cv2.imread("templates/gtb.jpeg")
roi = auto_detect_roi(img)

h, w = img.shape[:2]

# Draw header (green)
y1, y2 = int(h * roi['header']['y1']), int(h * roi['header']['y2'])
x1, x2 = int(w * roi['header']['x1']), int(w * roi['header']['x2'])
cv2.rectangle(img, (x1, y1), (x2, y2), (0, 255, 0), 3)

# Draw amount (red)
y1, y2 = int(h * roi['amount']['y1']), int(h * roi['amount']['y2'])
x1, x2 = int(w * roi['amount']['x1']), int(w * roi['amount']['x2'])
cv2.rectangle(img, (x1, y1), (x2, y2), (0, 0, 255), 3)

cv2.imwrite("preview.jpeg", img)
```

---

## ⚙️ Fine-Tuning ROI Regions

If auto-detection is slightly off:

### Adjust coordinates manually:
```python
"bank_id": {
    "header": {
        "y1": 0.00,  # Top edge (0 = very top)
        "y2": 0.15,  # Bottom edge (increase to capture more)
        "x1": 0.00,  # Left edge
        "x2": 1.00,  # Right edge (full width)
    },
    "amount": {
        "y1": 0.20,  # Shift up/down
        "y2": 0.30,  # Expand/shrink vertically
        "x1": 0.30,  # Move left/right
        "x2": 0.70,  # Adjust width
    },
}
```

### Coordinate guide:
- Values are **relative** (0.0 to 1.0)
- `y1=0.0` = top of image, `y1=1.0` = bottom
- `x1=0.0` = left of image, `x1=1.0` = right
- `0.25` = 25% from edge
- `0.50` = middle

---

## 🛠️ Troubleshooting

### "No ROI configuration defined"
- ✅ Check template file exists: `templates/<bank_id>.jpeg`
- ✅ Check `ROI_CONFIGS` has entry for that bank
- ✅ Restart server after editing `main.py`

### Auto-detection finds wrong region
- Try visualizing to see what was detected
- Manually adjust coordinates in `ROI_CONFIGS`
- Ensure template image is clear and high-quality

### Amount region too small/large
- Check the `absolute_pixels` in the API response
- Adjust `y2` and `x2` to expand
- Adjust `y1` and `x1` to shift position

---

## 📝 Summary

**Workflow for adding a new bank:**

```bash
# One command!
python add_bank.py firstbank ~/Downloads/firstbank_receipt.jpeg

# Copy the generated config into main.py ROI_CONFIGS

# Restart server (auto-reload should handle this)

# Test!
curl -X POST "http://localhost:8000/authenticate/firstbank" \
  -F "file=@test_doc.jpeg"
```

**That's it!** 🎉

No more manual coordinate calculation or guesswork. The system detects everything automatically!

---

## 🔗 API Reference

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/templates` | GET | List available banks |
| `/configure-auto/{bank_id}` | POST | Auto-detect ROI from template |
| `/save-config/{bank_id}` | POST | Save ROI config to memory |
| `/authenticate/{bank_id}` | POST | Authenticate a document |

---

## 📚 Next Steps

1. Try adding a new bank with the CLI tool
2. Test authentication with genuine and forged documents
3. Review detection scores and tune thresholds if needed
4. (Optional) Build a web UI for the configuration process

Happy authenticating! 🚀
