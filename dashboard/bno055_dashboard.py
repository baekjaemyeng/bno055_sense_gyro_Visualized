# -*- coding: utf-8 -*-
"""
BNO055 대시보드 서버 (테스트용)
- 시리얼(COM)에서 DATA,... 라인을 읽어 최신 값을 HTTP(/data)로 제공
- dashboard.html 을 같은 폴더에서 서빙
- 외부 라이브러리는 pyserial 만 사용

실행:
    ..\\venv\\Scripts\\python.exe bno055_dashboard.py COM3
    ..\\venv\\Scripts\\python.exe bno055_dashboard.py            (포트 자동 선택)
    ..\\venv\\Scripts\\python.exe bno055_dashboard.py --demo     (센서 없이 데모 데이터)

종료: Ctrl+C (또는 창 닫기)
"""
import argparse
import json
import math
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
BAUD = 115200
DEFAULT_HTTP_PORT = 2410

state_lock = threading.Lock()
state = {
    "ok": False,
    "port": None,
    "msg": "연결 대기",
    "ax": 0.0, "ay": 0.0, "az": 9.81,
    "pitch_acc": 0.0, "roll_acc": 0.0,
    "yaw": 0.0, "pitch_e": 0.0, "roll_e": 0.0,
    "servo_p": 0.0, "servo_r": 0.0,
    "ts": 0.0,
    "count": 0,
}


def publish(**kw):
    with state_lock:
        state.update(kw)
        state["ts"] = time.time()


def pick_port(explicit=None):
    if explicit:
        return explicit
    import serial.tools.list_ports
    ports = list(serial.tools.list_ports.comports())
    if not ports:
        return None
    for p in ports:
        d = (p.description + " " + p.device).lower()
        if any(k in d for k in ("usb", "ch340", "cp210", "xiao", "esp", "serial")):
            return p.device
    return ports[0].device


def serial_reader(port, baud):
    """시리얼을 계속 읽고, 끊기면 2초 후 재연결."""
    import serial
    while True:
        try:
            ser = serial.Serial(port, baud, timeout=1)
            publish(ok=True, port=port, msg="연결됨")
            while True:
                raw = ser.readline().decode("utf-8", "ignore").strip()
                if not raw.startswith("DATA,"):
                    continue
                parts = raw.split(",")
                if len(parts) < 10:
                    continue
                try:
                    vals = [float(v) for v in parts[1:11]]
                except ValueError:
                    continue
                    # DATA,ax,ay,az,pitchAcc,rollAcc,yaw,pitchE,rollE,servoP,servoR
                ax, ay, az, pa, ra, yaw, pe, re, sp, sr = vals
                with state_lock:
                    n = state["count"] + 1
                publish(ok=True, port=port, msg="연결됨",
                        ax=ax, ay=ay, az=az,
                        pitch_acc=pa, roll_acc=ra,
                        yaw=yaw, pitch_e=pe, roll_e=re,
                        servo_p=sp, servo_r=sr, count=n)
        except Exception as exc:  # noqa: BLE001
            publish(ok=False, port=port, msg=f"재연결 대기: {exc}")
            time.sleep(2.0)


def demo_writer():
    """센서 없이 화면 확인용 데모 데이터 (자세 + 가속도 성분이 천천히 변함)."""
    t0 = time.time()
    publish(ok=True, port="DEMO", msg="데모 모드")
    while True:
        t = time.time() - t0
        ax = 3.2 * math.sin(t * 0.55)
        ay = 2.4 * math.sin(t * 0.83 + 1.1)
        az = 9.81 * math.cos(0.05 * math.sin(t * 0.9))
        mag = math.sqrt(ax * ax + ay * ay + az * az)
        scale = 9.81 / max(mag, 1e-6) * min(1.0, mag / 9.81 + 0.15)
        pitch = 14.6 * math.sin(t * 0.55)
        roll = 23.4 * math.sin(t * 0.83 + 1.1)
        publish(ax=ax, ay=ay, az=az,
                pitch_acc=pitch, roll_acc=roll,
                yaw=(34 + 30 * math.sin(t * 0.15)) % 360,
                pitch_e=pitch * 0.92, roll_e=roll * 0.96,
                servo_p=pitch * 0.5, servo_r=roll * 0.5)
        time.sleep(0.05)


class Handler(BaseHTTPRequestHandler):
    server_version = "BnoDash/1.0"

    def _send(self, status, body, ctype="application/json; charset=utf-8"):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html", "/dashboard.html"):
            try:
                html = (BASE_DIR / "dashboard.html").read_text(encoding="utf-8")
            except OSError as exc:
                self._send(500, f"dashboard.html 없음: {exc}", "text/plain; charset=utf-8")
                return
            self._send(200, html, "text/html; charset=utf-8")
            return
        if path == "/data":
            with state_lock:
                payload = dict(state)
            payload["age"] = round(time.time() - payload.get("ts", 0.0), 3)
            self._send(200, json.dumps(payload, ensure_ascii=False))
            return
        if path == "/favicon.ico":
            self._send(204, b"", "image/x-icon")
            return
        self._send(404, '{"error":"not found"}')

    def log_message(self, fmt, *args):  # 콘솔 시끄럽게 하지 않음
        return


def main():
    ap = argparse.ArgumentParser(description="BNO055 dashboard server")
    ap.add_argument("port", nargs="?", help="시리얼 포트 (예: COM3). 생략 시 자동")
    ap.add_argument("--http-port", type=int, default=DEFAULT_HTTP_PORT)
    ap.add_argument("--baud", type=int, default=BAUD)
    ap.add_argument("--demo", action="store_true", help="센서 없이 데모 데이터")
    ap.add_argument("--no-open", action="store_true", help="브라우저 자동 열기 안 함")
    args = ap.parse_args()

    if args.demo:
        threading.Thread(target=demo_writer, daemon=True).start()
        print("데모 모드로 실행 중")
    else:
        port = pick_port(args.port)
        if not port:
            print("시리얼 포트를 찾지 못했습니다. USB 연결을 확인하거나 --demo 를 사용하세요.")
            return
        print(f"{port} @ {args.baud} 열기 시도")
        threading.Thread(target=serial_reader, args=(port, args.baud), daemon=True).start()

    httpd = ThreadingHTTPServer(("0.0.0.0", args.http_port), Handler)
    url = f"http://localhost:{args.http_port}/"
    print(f"대시보드: {url}  (종료: Ctrl+C)")
    if not args.no_open:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n종료합니다.")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
