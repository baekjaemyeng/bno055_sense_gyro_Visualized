# BNO055 기울기 시각화 (VPython 스타일 네모판)
# 설치: pip install vpython pyserial
# 실행: python bno055_visual.py [COM포트]  (예: python bno055_visual.py COM5)
# 아두이노는 bno055_test.ino 업로드 상태여야 함 (115200, DATA,... 라인 출력)
import math
import sys
import serial
import serial.tools.list_ports

BAUD = 115200
PORT = sys.argv[1] if len(sys.argv) > 1 else None

def pick_port():
    if PORT:
        return PORT
    ports = list(serial.tools.list_ports.comports())
    if not ports:
        raise SystemExit("시리얼 포트 없음. USB 연결 확인")
    print("포트 목록:")
    for i, p in enumerate(ports):
        print(f"  [{i}] {p.device} - {p.description}")
    # XIAO/ESP32 (CH340/CP210x/USB Serial) 우선 자동선택
    for p in ports:
        d = (p.description + p.device).lower()
        if any(k in d for k in ("usb", "ch340", "cp210", "xiao", "esp", "serial")):
            print(f"자동선택: {p.device}")
            return p.device
    sel = input(f"번호 선택 (기본 0): ").strip()
    return ports[int(sel or 0)].device

port = pick_port()
ser = serial.Serial(port, BAUD, timeout=1)
print(f"{port} @ {BAUD} 연결됨. 센서를 기울여보세요.")

from vpython import box, vector, canvas, label, rate, radians, color, arrow

scene = canvas(title="BNO055 기울기 - 네모판", width=800, height=600,
               background=vector(0.1, 0.1, 0.12))
scene.forward = vector(0.6, -0.5, -1)

# 바닥 그리드 (기준면)
floor = box(pos=vector(0, -1.5, 0), size=vector(8, 0.05, 8),
            color=vector(0.2, 0.2, 0.22), opacity=0.6)

# 가속도 기반 네모판 (파랑) — 요청한 시각화 본체
plate_acc = box(pos=vector(-1.6, 0, 0), size=vector(2.6, 0.15, 2.6),
                color=color.blue, opacity=0.9)
lbl_acc = label(pos=vector(-1.6, 1.6, 0), text="ACC", height=14,
                color=color.white, background=color.blue)

# BNO 퓨전 Euler 네모판 (초록) — 안정 기준용 비교
plate_eul = box(pos=vector(1.6, 0, 0), size=vector(2.6, 0.15, 2.6),
                color=color.green, opacity=0.9)
lbl_eul = label(pos=vector(1.6, 1.6, 0), text="EULER", height=14,
                color=color.white, background=color.green)

# 각 판 위에 붙은 법선 화살표 (기울기 방향 확인용)
arr_acc = arrow(pos=vector(-1.6, 0, 0), axis=vector(0, 1, 0),
                color=color.yellow, shaftwidth=0.08)
arr_eul = arrow(pos=vector(1.6, 0, 0), axis=vector(0, 1, 0),
                color=color.yellow, shaftwidth=0.08)

AX0, UP0 = vector(1, 0, 0), vector(0, 1, 0)

def pose(plate, arr, yaw_d, pitch_d, roll_d):
    plate.axis = AX0
    plate.up = UP0
    plate.rotate(angle=radians(yaw_d), axis=vector(0, 1, 0))
    plate.rotate(angle=radians(pitch_d), axis=vector(0, 0, 1))
    plate.rotate(angle=radians(roll_d), axis=vector(1, 0, 0))
    arr.pos = plate.pos
    arr.axis = plate.up * 1.2

txt = label(pos=vector(0, -2.2, 0), height=13, color=color.white,
            background=vector(0.15, 0.15, 0.15), text="대기 중...")

print("수신 중... (종료: 창 닫기)")
while True:
    rate(60)
    try:
        raw = ser.readline().decode("utf-8", "ignore").strip()
    except Exception:
        continue
    if not raw.startswith("DATA,"):
        continue
    try:
        # DATA,ax,ay,az,pitchAcc,rollAcc,yaw,pitchE,rollE
        _, ax, ay, az, p_acc, r_acc, yaw, p_e, r_e = raw.split(",")[:9]
        ax, ay, az = float(ax), float(ay), float(az)
        p_acc, r_acc = float(p_acc), float(r_acc)
        yaw, p_e, r_e = float(yaw), float(p_e), float(r_e)
    except ValueError:
        continue

    # 왼쪽 파랑판 = 가속도만으로 계산한 기울기 (요청사항)
    pose(plate_acc, arr_acc, 0, p_acc, r_acc)
    # 오른쪽 초록판 = BNO055 내부퓨전 Euler (자이로+가속+지자계)
    pose(plate_eul, arr_eul, 0, p_e, r_e)

    lbl_acc.pos = plate_acc.pos + vector(0, 1.4, 0)
    lbl_eul.pos = plate_eul.pos + vector(0, 1.4, 0)
    txt.text = (f"ACC {ax:+.1f} {ay:+.1f} {az:+.1f} m/s2\n"
                f"파랑(가속기반) P={p_acc:+.1f} R={r_acc:+.1f}   "
                f"초록(퓨전) YAW={yaw:.0f} P={p_e:+.1f} R={r_e:+.1f}")
