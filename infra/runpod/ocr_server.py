"""Loopback OCR worker behind the Pod's authenticated /v1/ocr gateway."""
import json
import logging
from http.server import BaseHTTPRequestHandler, HTTPServer

import onnxruntime
from ppocr import engine


class OCRHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/v1/ocr":
            self.send_error(404)
            return
        size = int(self.headers.get("Content-Length", 0))
        if not 0 < size <= 80 * 1024 * 1024:
            self.send_error(413)
            return
        data = self.rfile.read(size)
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            self.send_error(400, "Expected PNG")
            return
        try:
            prediction = engine(True)(data)
            lines = []
            if prediction.txts:
                lines = [(text, float(score), box.tolist()) for text, score, box
                         in zip(prediction.txts, prediction.scores, prediction.boxes, strict=True)]
            payload = json.dumps({"lines": lines}, ensure_ascii=False).encode()
        except Exception:
            logging.exception("PP-OCRv5 inference failed")
            self.send_error(500, "OCR inference failed")
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


if __name__ == "__main__":
    onnxruntime.preload_dlls()
    ocr = engine(True)
    for model in (ocr._load_det_model(), ocr._load_rec_model()):
        providers = model.session.session.get_providers()
        if providers[0] != "CUDAExecutionProvider":
            raise RuntimeError(f"GPU OCR requires CUDA, got {providers}")
        print(type(model).__name__, providers[0], flush=True)
    HTTPServer(("127.0.0.1", 8001), OCRHandler).serve_forever()
