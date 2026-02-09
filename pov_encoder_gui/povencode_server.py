"""
Flask REST server + Control Panel for remote POV encoding.
- UI at "/"
- API:
    POST /api/encode
    GET  /api/status/<jobid>
    GET  /api/download/<jobid>
    GET  /api/jobs
"""
from __future__ import annotations
import os, threading, uuid, argparse, json
from flask import Flask, request, jsonify, send_file, render_template, send_from_directory
from povencode import POVEncoder, EncodeConfig

app = Flask(__name__, static_folder="static", template_folder="templates")
JOBS = {}  # jobid -> dict(status, out_path, log, params)
WORKDIR = "./jobs"

def ensure_dir(p): os.makedirs(p, exist_ok=True)

def start_job(video_path: str, params: dict) -> str:
    jobid = uuid.uuid4().hex[:12]
    jobdir = os.path.join(WORKDIR, jobid)
    ensure_dir(jobdir)
    out_path = os.path.join(jobdir, "output.povbin")
    cfg = EncodeConfig(
        input_path=video_path,
        output_path=out_path,
        radial_leds=int(params.get("rows",48)),
        bins_per_rev=int(params.get("bins",1024)),
        target_fps=int(params.get("fps",30)),
        square_size=int(params.get("size",400)),
        rgb=bool(params.get("rgb", True)),
        outer_equalization=float(params.get("eq",1.0)),
        temporal_dither=bool(params.get("dither", False))
    )
    JOBS[jobid] = {"status":"queued", "out_path": out_path, "log": [], "params": params}
    def run():
        JOBS[jobid]["status"] = "running"
        try:
            def cb(cur, tot):
                if cur==1 or cur%10==0 or cur==tot:
                    JOBS[jobid]["log"].append(f"{cur}/{tot}")
            POVEncoder(cfg).encode(progress_cb=cb)
            JOBS[jobid]["status"] = "done"
        except Exception as e:
            JOBS[jobid]["status"] = "error"
            JOBS[jobid]["log"].append(str(e))
    threading.Thread(target=run, daemon=True).start()
    return jobid

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/jobs")
def api_jobs():
    lst = []
    for jid, j in JOBS.items():
        lst.append({"job": jid, "status": j["status"], "params": j.get("params", {}), "has_file": os.path.exists(j["out_path"])})
    return jsonify(lst)

@app.route("/api/encode", methods=["POST"])
def api_encode():
    ensure_dir(WORKDIR)
    params = dict(request.form) or (request.json or {})
    # Accept file upload
    if "video" in request.files:
        f = request.files["video"]
        jobid = uuid.uuid4().hex[:12]
        jobdir = os.path.join(WORKDIR, jobid)
        ensure_dir(jobdir)
        in_path = os.path.join(jobdir, f.filename or "input.mp4")
        f.save(in_path)
        jid = start_job(in_path, params)
        return jsonify({"job": jid}), 202
    else:
        video_path = params.get("video_path")
        if not video_path or not os.path.exists(video_path):
            return jsonify({"error":"Provide 'video' file or 'video_path' that exists on server."}), 400
        jid = start_job(video_path, params)
        return jsonify({"job": jid}), 202

@app.route("/api/status/<jobid>")
def api_status(jobid):
    if jobid not in JOBS:
        return jsonify({"error":"unknown job"}), 404
    return jsonify({"job": jobid, "status": JOBS[jobid]["status"], "log": JOBS[jobid]["log"]})

@app.route("/api/download/<jobid>")
def api_download(jobid):
    if jobid not in JOBS:
        return jsonify({"error":"unknown job"}), 404
    out = JOBS[jobid]["out_path"]
    if not os.path.exists(out):
        return jsonify({"error":"no file"}), 404
    return send_file(out, as_attachment=True, download_name=f"{jobid}.povbin")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--work", default="./jobs")
    args = parser.parse_args()
    global WORKDIR
    WORKDIR = args.work
    ensure_dir(WORKDIR)
    app.run(host=args.host, port=args.port, debug=False)
