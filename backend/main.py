from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from skimage.metrics import structural_similarity as ssim
import numpy as np
import cv2
import os
import json
import contextlib
from pathlib import Path
from typing import Optional

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

# Allowed origins — tighten this list for production
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "http://localhost:3000").split(",")

# Directory that holds all bank templates.
# Each file should be named <bank-id>.jpeg  (e.g. kuda.jpeg, gtb.jpeg)
TEMPLATE_DIR = Path(os.getenv("TEMPLATE_DIR", "templates"))

# Path to ROI configuration file
ROI_CONFIG_FILE = Path("roi_configs.json")

def load_roi_configs() -> dict[str, dict]:
    """Load ROI configurations from the JSON file."""
    if not ROI_CONFIG_FILE.exists():
        print(f"Warning: ROI config file '{ROI_CONFIG_FILE}' not found. Starting with empty config.")
        return {}
    try:
        with open(ROI_CONFIG_FILE, "r") as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        print(f"Error decoding '{ROI_CONFIG_FILE}': {e}. Starting with empty config.")
        return {}
    except Exception as e:
        print(f"Error reading '{ROI_CONFIG_FILE}': {e}. Starting with empty config.")
        return {}

def save_roi_configs_to_file(configs: dict[str, dict]) -> None:
    """Save ROI configurations to the JSON file."""
    try:
        with open(ROI_CONFIG_FILE, "w") as f:
            json.dump(configs, f, indent=4)
        print(f"ROI configs saved to '{ROI_CONFIG_FILE}'")
    except Exception as e:
        print(f"Error saving to '{ROI_CONFIG_FILE}': {e}")

# Regions of Interest — relative coordinates (0.0–1.0) per bank template.
# Loaded from external file.
ROI_CONFIGS: dict[str, dict] = load_roi_configs()

# Detection thresholds
HEADER_SSIM_THRESHOLD = 0.90       # below → header tampered
PIXEL_CHANGE_THRESHOLD = 15.0      # above → amount region edited
TEXT_WIDTH_DIFF_THRESHOLD = 30     # above → text width mismatch
MIN_MATCHES = 10                   # minimum ORB matches for homography

# ---------------------------------------------------------------------------
# Template Registry
# ---------------------------------------------------------------------------

class TemplateRegistry:
    """Loads and caches all bank templates from TEMPLATE_DIR at startup."""

    def __init__(self, template_dir: Path):
        self._dir = template_dir
        self._templates: dict[str, np.ndarray] = {}

    def load_all(self) -> None:
        if not self._dir.exists():
            print(f"Warning: Template directory '{self._dir}' not found.")
            return
        for path in self._dir.glob("*.jpeg"):
            bank_id = path.stem           # e.g. "kuda" from "kuda.jpeg"
            img = cv2.imread(str(path))
            if img is not None:
                self._templates[bank_id] = img
                print(f"Loaded template: {bank_id}")
            else:
                print(f"Warning: Could not read template '{path}'")
        if not self._templates:
            print("Warning: No templates loaded.")

    def get(self, bank_id: str) -> Optional[np.ndarray]:
        return self._templates.get(bank_id)

    def available(self) -> list[str]:
        return list(self._templates.keys())


registry = TemplateRegistry(TEMPLATE_DIR)

# ---------------------------------------------------------------------------
# App lifecycle
# ---------------------------------------------------------------------------

@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    registry.load_all()
    yield
    # Nothing to explicitly clean up (OpenCV images are just NumPy arrays)

app = FastAPI(
    title="Document Authentication API",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,   # ✅ no longer wildcard
    allow_methods=["POST"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def file_to_bgr(contents: bytes, filename: str) -> np.ndarray:
    """Convert raw uploaded bytes to a BGR OpenCV image."""
    if filename.endswith(".pdf"):
        from pdf2image import convert_from_bytes
        pages = convert_from_bytes(contents)
        if not pages:
            raise ValueError("Empty PDF")
        return cv2.cvtColor(np.array(pages[0]), cv2.COLOR_RGB2BGR)

    nparr = np.frombuffer(contents, np.uint8)
    img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Invalid or unreadable image")
    return img


def align_to_template(
    suspect: np.ndarray,
    template: np.ndarray,
) -> np.ndarray:
    """
    Use ORB feature matching + RANSAC homography to warp `suspect`
    into the same perspective as `template`.
    Raises ValueError if alignment fails.
    """
    suspect_gray = cv2.cvtColor(suspect, cv2.COLOR_BGR2GRAY)
    template_gray = cv2.cvtColor(template, cv2.COLOR_BGR2GRAY)

    orb = cv2.ORB_create(5000)
    kp1, des1 = orb.detectAndCompute(suspect_gray, None)
    kp2, des2 = orb.detectAndCompute(template_gray, None)

    if des1 is None or des2 is None:
        raise ValueError("Not enough features detected in one or both images")

    bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
    matches = sorted(bf.match(des1, des2), key=lambda m: m.distance)

    if len(matches) < MIN_MATCHES:
        raise ValueError(
            f"Only {len(matches)} feature matches found (need {MIN_MATCHES}). "
            "Document may be from a different bank or too degraded to verify."
        )

    src_pts = np.float32([kp1[m.queryIdx].pt for m in matches]).reshape(-1, 1, 2)
    dst_pts = np.float32([kp2[m.trainIdx].pt for m in matches]).reshape(-1, 1, 2)

    H, _ = cv2.findHomography(src_pts, dst_pts, cv2.RANSAC, 5.0)
    if H is None:
        raise ValueError("Homography estimation failed — document may be heavily altered")

    aligned = cv2.warpPerspective(
        suspect,
        H,
        (template.shape[1], template.shape[0]),
    )
    return aligned, len(matches)


def extract_roi(gray: np.ndarray, conf: dict) -> np.ndarray:
    """Crop a region from a grayscale image using relative coordinates."""
    h, w = gray.shape
    y1 = int(h * conf["y1"])
    y2 = int(h * conf["y2"])
    x1 = int(w * conf["x1"])
    x2 = int(w * conf["x2"])
    return gray[y1:y2, x1:x2]


def get_text_width(contours: list) -> int:
    """Return the pixel span (left-to-right) of all contour bounding boxes."""
    if not contours:
        return 0
    rects = [cv2.boundingRect(c) for c in contours]
    x_min = min(r[0] for r in rects)
    x_max = max(r[0] + r[2] for r in rects)
    return x_max - x_min


def analyse_region(
    region_template: np.ndarray,
    region_aligned: np.ndarray,
) -> dict:
    """
    Run all three amount-region checks:
      - SSIM score
      - Mean absolute pixel difference
      - Contour-based text-width difference
    """
    region_ssim, _ = ssim(region_template, region_aligned, full=True)

    abs_diff = cv2.absdiff(region_template, region_aligned)
    pixel_change = float(np.mean(abs_diff))

    def threshold(img):
        _, th = cv2.threshold(img, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        return th

    contours_t, _ = cv2.findContours(threshold(region_template), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    contours_a, _ = cv2.findContours(threshold(region_aligned),  cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    width_diff = abs(get_text_width(contours_t) - get_text_width(contours_a))

    return {
        "ssim": float(region_ssim),
        "pixel_change": pixel_change,
        "width_diff": width_diff,
    }


def auto_detect_roi(template: np.ndarray) -> dict:
    """
    Automatically detect ROI regions (header and amount) from a template image.
    
    Strategy:
    1. Header: Top 10-15% of image (where logos/branding typically are)
    2. Amount: Detect text-heavy regions in the middle-right area
    
    Returns ROI config dict compatible with ROI_CONFIGS format.
    """
    gray = cv2.cvtColor(template, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape
    
    # ── Header Detection ──────────────────────────────────────────────
    # Header is typically in the top 8-15% of the document
    header_config = {
        "y1": 0.00,
        "y2": 0.12,  # top 12%
        "x1": 0.00,
        "x2": 1.00,
    }
    
    # ── Amount Detection ──────────────────────────────────────────────
    # Use text detection to find number-heavy regions
    
    # Apply adaptive thresholding to highlight text
    thresh = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 11, 2
    )
    
    # Find contours (potential text regions)
    contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    
    # Filter contours by size (remove noise, keep text-like shapes)
    text_contours = []
    min_area = (h * w) * 0.00005  # 0.005% of image
    max_area = (h * w) * 0.05      # 5% of image
    
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if min_area < area < max_area:
            x, y, cw, ch = cv2.boundingRect(cnt)
            # Filter by aspect ratio (text is usually wider than tall)
            aspect = cw / float(ch) if ch > 0 else 0
            if 0.3 < aspect < 10:
                text_contours.append(cnt)
    
    if text_contours:
        # Find clusters of text in middle region (likely amount area)
        # Focus on middle 40-70% vertically, middle 20-80% horizontally
        middle_contours = []
        for cnt in text_contours:
            x, y, cw, ch = cv2.boundingRect(cnt)
            rel_y = y / h
            rel_x = x / w
            if 0.15 < rel_y < 0.70 and 0.15 < rel_x < 0.85:
                middle_contours.append(cnt)
        
        if middle_contours:
            # Get bounding box of all middle text regions
            all_x = []
            all_y = []
            for cnt in middle_contours:
                x, y, cw, ch = cv2.boundingRect(cnt)
                all_x.extend([x, x + cw])
                all_y.extend([y, y + ch])
            
            # Calculate amount region with some padding
            x_min, x_max = min(all_x), max(all_x)
            y_min, y_max = min(all_y), max(all_y)
            
            # Add padding (10% of region size)
            x_padding = int((x_max - x_min) * 0.1)
            y_padding = int((y_max - y_min) * 0.1)
            
            amount_config = {
                "y1": max(0.0, (y_min - y_padding) / h),
                "y2": min(1.0, (y_max + y_padding) / h),
                "x1": max(0.0, (x_min - x_padding) / w),
                "x2": min(1.0, (x_max + x_padding) / w),
            }
        else:
            # Fallback to default middle region
            amount_config = {
                "y1": 0.18,
                "y2": 0.25,
                "x1": 0.25,
                "x2": 0.75,
            }
    else:
        # No text detected, use safe defaults
        amount_config = {
            "y1": 0.18,
            "y2": 0.25,
            "x1": 0.25,
            "x2": 0.75,
        }
    
    # Round to 2 decimal places for cleaner configs
    for key in amount_config:
        amount_config[key] = round(amount_config[key], 2)
    
    return {
        "header": header_config,
        "amount": amount_config,
    }


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/templates")
def list_templates():
    """Return the list of bank IDs that have templates loaded."""
    return {"available_banks": registry.available()}


@app.post("/configure-auto/{bank_id}")
async def auto_configure_template(bank_id: str, file: UploadFile = File(...)):
    """
    Automatically detect and return ROI configuration for a new bank template.
    
    Workflow:
    1. Upload a genuine receipt/statement as the template
    2. System auto-detects header and amount regions
    3. Returns the detected ROI configuration
    4. Optionally call /save-config to persist it
    
    Parameters
    ----------
    bank_id : str
        Bank identifier (e.g., "gtb", "zenith")
    file : UploadFile
        Template image/PDF file
    
    Returns
    -------
    JSON with detected ROI configuration and preview coordinates
    """
    # Decode uploaded file
    contents = await file.read()
    filename = (file.filename or "").lower()
    
    try:
        template = file_to_bgr(contents, filename)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    
    # Auto-detect ROI regions
    roi_config = auto_detect_roi(template)
    
    # Calculate absolute pixel coordinates for preview
    h, w = template.shape[:2]
    preview = {}
    for region_name, config in roi_config.items():
        preview[region_name] = {
            "relative": config,
            "absolute_pixels": {
                "y1": int(h * config["y1"]),
                "y2": int(h * config["y2"]),
                "x1": int(w * config["x1"]),
                "x2": int(w * config["x2"]),
            }
        }
    
    return {
        "bank_id": bank_id,
        "message": "ROI configuration auto-detected successfully",
        "roi_config": roi_config,
        "preview": preview,
        "image_size": {"height": h, "width": w},
        "next_steps": [
            f"1. Review the detected regions",
            f"2. Test with POST /authenticate/{bank_id} using a sample document",
            f"3. If good, save the template to templates/{bank_id}.jpeg",
            f"4. Add the ROI config to roi_configs.json (or use /save-config endpoint)"
        ]
    }


@app.post("/save-config/{bank_id}")
async def save_roi_config(bank_id: str, roi_config: dict):
    """
    Save ROI configuration for a bank to the ROI_CONFIGS dictionary and roi_configs.json file.
    
    Parameters
    ----------
    bank_id : str
        Bank identifier
    roi_config : dict
        ROI configuration with 'header' and 'amount' keys
        
    Example body:
    {
        "header": {"y1": 0.00, "y2": 0.12, "x1": 0.00, "x2": 1.00},
        "amount": {"y1": 0.18, "y2": 0.25, "x1": 0.25, "x2": 0.75}
    }
    """
    # Validate config structure
    required_keys = {"header", "amount"}
    if not all(key in roi_config for key in required_keys):
        raise HTTPException(
            status_code=422,
            detail=f"ROI config must have keys: {required_keys}"
        )
    
    for region in ["header", "amount"]:
        region_config = roi_config[region]
        required_coords = {"y1", "y2", "x1", "x2"}
        if not all(coord in region_config for coord in required_coords):
            raise HTTPException(
                status_code=422,
                detail=f"Region '{region}' must have coordinates: {required_coords}"
            )
    
    # Add to runtime registry
    ROI_CONFIGS[bank_id] = roi_config
    
    # Persist to file
    save_roi_configs_to_file(ROI_CONFIGS)
    
    return {
        "bank_id": bank_id,
        "message": f"ROI configuration saved successfully for '{bank_id}'",
        "config": roi_config,
        "note": "✅ Config saved to roi_configs.json",
        "all_configs": {k: v for k, v in ROI_CONFIGS.items()}
    }


@app.post("/authenticate/{bank_id}")
async def authenticate_document(bank_id: str, file: UploadFile = File(...)):  # ✅ async
    """
    Authenticate a bank document against the template for `bank_id`.

    Path parameter
    --------------
    bank_id : str
        Bank identifier matching a template file (e.g. "kuda").

    Returns
    -------
    JSON with GENUINE / FORGED verdict and supporting scores.
    """

    # ── 1. Resolve template & ROI config ─────────────────────────────────
    template = registry.get(bank_id)
    if template is None:
        raise HTTPException(
            status_code=404,
            detail=f"No template found for bank '{bank_id}'. "
                   f"Available: {registry.available()}",
        )

    roi_config = ROI_CONFIGS.get(bank_id)
    if roi_config is None:
        raise HTTPException(
            status_code=422,
            detail=f"No ROI configuration defined for bank '{bank_id}'.",
        )

    # ── 2. Decode uploaded file ───────────────────────────────────────────
    contents = await file.read()                   # ✅ async read
    filename = (file.filename or "").lower()

    try:
        suspect = file_to_bgr(contents, filename)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

    # ── 3. Align suspect to template ──────────────────────────────────────
    try:
        aligned, matches_found = align_to_template(suspect, template)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

    # ── 4. Convert everything to grayscale ────────────────────────────────
    template_gray = cv2.cvtColor(template, cv2.COLOR_BGR2GRAY)
    aligned_gray  = cv2.cvtColor(aligned,  cv2.COLOR_BGR2GRAY)

    # Safety resize (should never be needed after warpPerspective, but guards against float rounding)
    if aligned_gray.shape != template_gray.shape:
        aligned_gray = cv2.resize(
            aligned_gray,
            (template_gray.shape[1], template_gray.shape[0]),
        )

    # ── 5. Global SSIM ───────────────────────────────────────────────────
    global_score, _ = ssim(template_gray, aligned_gray, full=True)

    # ── 6. Header region check ────────────────────────────────────────────
    header_t = extract_roi(template_gray, roi_config["header"])
    header_a = extract_roi(aligned_gray,  roi_config["header"])
    header_score, _ = ssim(header_t, header_a, full=True)

    # ── 7. Amount region checks ───────────────────────────────────────────
    amount_t = extract_roi(template_gray, roi_config["amount"])
    amount_a = extract_roi(aligned_gray,  roi_config["amount"])
    amount_metrics = analyse_region(amount_t, amount_a)

    # Anomaly detection inside amount region
    h, w = template_gray.shape
    amt_conf = roi_config["amount"]

    y1 = int(h * amt_conf["y1"])
    y2 = int(h * amt_conf["y2"])
    x1 = int(w * amt_conf["x1"])
    x2 = int(w * amt_conf["x2"])

    _, full_diff_map = ssim(template_gray, aligned_gray, full=True)
    amount_diff_region = full_diff_map[y1:y2, x1:x2]

    anomaly_score = 1 - float(np.mean(amount_diff_region))

    # ── 8. Decision logic ─────────────────────────────────────────────────
    reasons: list[str] = []

    if matches_found < 1000:
        reasons.append("Document structure deviates significantly from official template")


    if header_score < HEADER_SSIM_THRESHOLD:
        reasons.append(
            f"Header layout mismatch (SSIM {header_score:.3f} < {HEADER_SSIM_THRESHOLD})"
        )

    if amount_metrics["pixel_change"] > PIXEL_CHANGE_THRESHOLD:
        reasons.append(
            f"High pixel alteration in amount region "
            f"(mean diff {amount_metrics['pixel_change']:.2f} > {PIXEL_CHANGE_THRESHOLD})"
        )

    if anomaly_score > 0.04:
        reasons.append(
            f"Localized structural anomaly detected in amount region (score {anomaly_score:.4f})"
        )




    # ── 9. Response ───────────────────────────────────────────────────────
    return {
        "bank_id": bank_id,
        "decision": "FORGED" if reasons else "GENUINE",
        "reasons": reasons,
        "scores": {
            "matches_found": matches_found,
            "global_ssim": round(float(global_score), 4),
            "header_ssim": round(float(header_score), 4),
            "amount_ssim": round(amount_metrics["ssim"], 4),
            "amount_pixel_change": round(amount_metrics["pixel_change"], 4),
            "text_width_diff_px": amount_metrics["width_diff"],
        },
    }