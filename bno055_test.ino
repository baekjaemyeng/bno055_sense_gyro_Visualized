// =====================================================
// GY-BNO055 + 서보 2축 (XIAO ESP32 S3)
// 배선: SDA->D4(GPIO5), SCL->D5(GPIO6), BNO VIN->5V, GND->GND
// 서보: PITCH->D7(GPIO8), ROLL->D8(GPIO9), 서보전원->XIAO 5V, GND공통
// 기준: BNO 퓨전 Euler pitch/roll, ±45도 -> 서보 0~180도
// 시리얼 115200, DATA,... 파서 유지
// 라이브러리: Adafruit_BNO055 + ESP32Servo 필요
// =====================================================
#include <Wire.h>
#include <Adafruit_BNO055.h>
#include <utility/imumaths.h>
#include <ESP32Servo.h>

#define SDA_PIN 5
#define SCL_PIN 6

// 서보 핀 (XIAO 표기 D7/D8, 실체 GPIO8/GPIO9)
#ifndef D7
#define D7 8
#endif
#ifndef D8
#define D8 9
#endif
#define SERVO_PITCH_PIN D7
#define SERVO_ROLL_PIN  D8
#define SERVO_MIN_US 500
#define SERVO_MAX_US 2400
#define SERVO_ALPHA 0.30f  // 서보 LPF, 클수록 빠름/떨림

Adafruit_BNO055 bno(55, 0x29);
uint8_t bnoAddr = 0x29;
bool bnoOK = false;

// 튜닝 파라미터
#define CALIB_SAMPLES 200   // 영점 보정 샘플 수 (가만히 둘 것)
#define FILTER_ALPHA  0.35f // 0~1, 클수록 반응 빠름/노이즈 많음
#define DEADBAND_RAD  0.015f// 이하 무시 (rad/s, 약 0.86 deg/s)

class GyroFilter {
public:
  float bias[3] = {0, 0, 0};
  float y[3] = {0, 0, 0};
  bool init = false;

  void calibrate(Adafruit_BNO055 &bno) {
    Serial.println("영점 보정 중... 센서 가만히 두세요");
    double sx = 0, sy = 0, sz = 0;
    for (int i = 0; i < CALIB_SAMPLES; i++) {
      imu::Vector<3> g = bno.getVector(Adafruit_BNO055::VECTOR_GYROSCOPE);
      sx += g.x(); sy += g.y(); sz += g.z();
      delay(5);
    }
    bias[0] = sx / CALIB_SAMPLES;
    bias[1] = sy / CALIB_SAMPLES;
    bias[2] = sz / CALIB_SAMPLES;
    y[0] = y[1] = y[2] = 0;
    init = true;
    Serial.printf("bias: %+.4f %+.4f %+.4f rad/s\n", bias[0], bias[1], bias[2]);
  }

  void update(float ix, float iy, float iz, float &ox, float &oy, float &oz) {
    float in[3] = {ix - bias[0], iy - bias[1], iz - bias[2]};
    for (int i = 0; i < 3; i++) {
      if (fabsf(in[i]) < DEADBAND_RAD) in[i] = 0; // 데드밴드
      y[i] = FILTER_ALPHA * in[i] + (1.0f - FILTER_ALPHA) * y[i]; // LPF
      if (fabsf(y[i]) < DEADBAND_RAD * 0.5f) y[i] = 0;
    }
    ox = y[0]; oy = y[1]; oz = y[2];
  }
};

GyroFilter gfilter;

Servo servoPitch, servoRoll;
float servoPitchF = 90, servoRollF = 90;

static float eulerToServo(float deg) {
  float c = constrain(deg, -45.0f, 45.0f);
  return (c + 45.0f) / 90.0f * 180.0f;
}

void setup() {
  Serial.begin(115200);
  delay(1000);

  pinMode(SDA_PIN, INPUT_PULLUP);
  pinMode(SCL_PIN, INPUT_PULLUP);
  Wire.begin(SDA_PIN, SCL_PIN);
  Wire.setClock(100000);
  Wire.setTimeOut(500);

  Serial.println("--- I2C scan ---");
  for (uint8_t addr = 1; addr < 127; addr++) {
    Wire.beginTransmission(addr);
    if (Wire.endTransmission(true) == 0) {
      Serial.printf("Found: 0x%02X\n", addr);
    }
  }

  // 0x29 -> 0x28 순서로 자동 탐색
  const uint8_t addrs[] = {0x29, 0x28};
  for (uint8_t i = 0; i < 2; i++) {
    bno = Adafruit_BNO055(55, addrs[i]);
    if (bno.begin()) {
      bnoAddr = addrs[i];
      bnoOK = true;
      break;
    }
    delay(300);
  }

  if (!bnoOK) {
    Serial.println("FAIL: BNO055 없음. 배선/전원(5V)/점퍼선 확인");
    return;
  }

  Serial.printf("OK: BNO055 at 0x%02X\n", bnoAddr);
  delay(500);
  bno.setExtCrystalUse(true);
  gfilter.calibrate(bno);

  ESP32PWM::allocateTimer(0);
  ESP32PWM::allocateTimer(1);
  servoPitch.setPeriodHertz(50);
  servoRoll.setPeriodHertz(50);
  servoPitch.attach(SERVO_PITCH_PIN, SERVO_MIN_US, SERVO_MAX_US);
  servoRoll.attach(SERVO_ROLL_PIN, SERVO_MIN_US, SERVO_MAX_US);
  servoPitch.write(90);
  servoRoll.write(90);
  Serial.println("SERVO D7(pitch) D8(roll) center 90");
  Serial.println("GYRO raw -> filt (rad/s) + deg/s + GCAL");
}

void loop() {
  if (!bnoOK) {
    delay(2000);
    return;
  }

  imu::Vector<3> g = bno.getVector(Adafruit_BNO055::VECTOR_GYROSCOPE);

  float fx, fy, fz;
  gfilter.update(g.x(), g.y(), g.z(), fx, fy, fz);

  // --- 시각화용: 가속도 기반 pitch/roll + BNO 퓨전 Euler (10Hz) ---
  imu::Vector<3> acc = bno.getVector(Adafruit_BNO055::VECTOR_ACCELEROMETER);
  float ax = acc.x(), ay = acc.y(), az = acc.z();
  float pitchAcc = atan2f(-ax, sqrtf(ay * ay + az * az)) * 57.2958f;
  float rollAcc  = atan2f(ay, az) * 57.2958f;
  sensors_event_t ev;
  bno.getEvent(&ev); // x=yaw, y=pitch, z=roll (BNO 퓨전)

  // 실시간 서보 제어 (20Hz, LPF로 떨림 방지)
  float targetP = eulerToServo(ev.orientation.y);
  float targetR = eulerToServo(ev.orientation.z);
  servoPitchF = SERVO_ALPHA * targetP + (1.0f - SERVO_ALPHA) * servoPitchF;
  servoRollF  = SERVO_ALPHA * targetR + (1.0f - SERVO_ALPHA) * servoRollF;
  servoPitch.write((int)roundf(servoPitchF));
  servoRoll.write((int)roundf(servoRollF));

  // Python 파서용 머신 라인 (DATA로 시작, 뒤 2개 서보각 추가 — 구 파서 호환)
  Serial.printf("DATA,%.3f,%.3f,%.3f,%.2f,%.2f,%.2f,%.2f,%.2f,%.0f,%.0f\n",
                ax, ay, az, pitchAcc, rollAcc,
                ev.orientation.x, ev.orientation.y, ev.orientation.z,
                servoPitchF, servoRollF);

  static unsigned long lastHuman = 0;
  if (millis() - lastHuman >= 500) {
    lastHuman = millis();
    uint8_t sys, gyroCal, accelCal, magCal;
    bno.getCalibration(&sys, &gyroCal, &accelCal, &magCal);

    Serial.printf("raw %+.3f %+.3f %+.3f -> filt %+.3f %+.3f %+.3f | deg %+6.1f %+6.1f %+6.1f | G=%d\n",
                  g.x(), g.y(), g.z(), fx, fy, fz,
                  fx * 57.2958, fy * 57.2958, fz * 57.2958, gyroCal);
    Serial.printf("ACC %+.2f %+.2f %+.2f m/s2 | tilt_acc P=%+6.1f R=%+6.1f | euler YAW=%+6.1f P=%+6.1f R=%+6.1f | servo P=%.0f R=%.0f\n",
                  ax, ay, az, pitchAcc, rollAcc,
                  ev.orientation.x, ev.orientation.y, ev.orientation.z,
                  servoPitchF, servoRollF);
  }

  delay(50);
}
