# Retail Audit — Depth + Shelf Plane + 3DGS Export + Web Heatmap

This version adds:
- **Frame & pose export** (Instant-NGP style `transforms.json`) for NeRF/3D Gaussian Splatting pipelines
- **Lightweight web viewer** (`web/index.html`) to visualize planogram heatmap from `export/report.json`

## 1) Install
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 2) Run (stereo or OAK-D)
```bash
# Stereo / side-by-side video source
python app.py --source 0 --camera data/camera.json --model yolov8n.pt --planogram data/sample_planogram.json --export_dir export

# OAK-D
python app.py --depthai 1 --model yolov8n.pt --planogram data/sample_planogram.json --export_dir export
```

On exit (close the window), the app writes:
- `export/transforms.json` (camera intrinsics & per-frame poses)
- `export/images/*.png` (captured frames)
- `export/report.json` (bin-level audit report)

## 3) Web heatmap
Open `web/index.html` in a browser. It loads `../export/report.json` and `../data/sample_planogram.json` to render a bay heatmap (OK, MISSING, FOREIGN).

## Notes
- Pose estimation is **frame-to-frame visual odometry** using LK flow + depth-backed PnP. It’s a simple baseline and may drift; good enough for short aisle passes and for NeRF/3DGS training bootstrap.
- For best results, use a rectified stereo pair or OAK-D with stable motion and good texture.
