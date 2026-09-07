# bno055_sense_gyro_Visualized

GY-BNO055 + 서보 2축 테스트 (XIAO ESP32 S3)

## 조건
Visualizer을 사용하기위해 vpython이 설치되어있어야함

## 구성
- `bno055_test.ino` — BNO055 읽기 + pitch/roll 서보 제어 + 시리얼 `DATA,...` 출력
- `bno055_visual.py` — 시리얼 수신 기울기 시각화 (VPython)

## 배선
- BNO SDA → D4 (GPIO5), SCL → D5 (GPIO6), VIN → 5V, GND → GND
- 서보 PITCH → D7 (GPIO8), ROLL → D8 (GPIO9), 서보전원 → XIAO 5V, GND 공통

## Arduino
- 보드: XIAO ESP32 S3
- 라이브러리: Adafruit_BNO055, ESP32Servo
- 시리얼: 115200

## Visualizer
```bash
pip install vpython pyserial
python bno055_visual.py [COM포트]
```
