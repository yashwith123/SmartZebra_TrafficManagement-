#include <Servo.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>

// LEDs and buzzer
#define redLED    A0
#define yellowLED A1
#define greenLED  A2
#define buzzer    9

// Motor driver pins
#define IN1 5
#define IN2 6
#define IN3 7
#define IN4 8

// Ultrasonic sensor1
#define trigPin 10
#define echoPin 11

// Ultrasonic sensor 2 (NEW)
#define trigPin2 12
#define echoPin2 13

Servo servoLeft;
Servo servoRight;

LiquidCrystal_I2C lcd(0x27, 16, 2);

bool lastVehicleState = false;

char lastState = 'N';
const int carDangerDistance = 10; // cm, adjust if needed


// -------------------- SETUP -------------------------
void setup() {
  Serial.begin(9600);

  pinMode(redLED, OUTPUT);
  pinMode(yellowLED, OUTPUT);
  pinMode(greenLED, OUTPUT);
  pinMode(buzzer, OUTPUT);

  pinMode(IN1, OUTPUT);
  pinMode(IN2, OUTPUT);
  pinMode(IN3, OUTPUT);
  pinMode(IN4, OUTPUT);

  pinMode(trigPin, OUTPUT);
  pinMode(echoPin, INPUT);

  pinMode(trigPin2, OUTPUT);
  pinMode(echoPin2, INPUT);


  servoLeft.attach(3);
  servoRight.attach(4);

  openBarriers();

  lcd.init();
  lcd.backlight();
  lcd.clear();
  lcd.print("Road Open");

  digitalWrite(greenLED, HIGH);
}


// -------------------- HARDWARE FUNCTIONS -------------------------
void closeBarriers() {
  servoLeft.write(90);
  servoRight.write(90);
}

void openBarriers() {
  servoLeft.write(0);
  servoRight.write(0);
}

void motorON() {
  digitalWrite(IN1, HIGH);
  digitalWrite(IN2, LOW);
  digitalWrite(IN3, LOW);
  digitalWrite(IN4, HIGH);
}

void motorOFF() {
  digitalWrite(IN1, LOW);
  digitalWrite(IN2, LOW);
  digitalWrite(IN3, LOW);
  digitalWrite(IN4, LOW);
}


// -------------------- ULTRASONIC SMOOTH READING -------------------
int getVehicleDistance() {
  digitalWrite(trigPin, LOW);
  delayMicroseconds(2);
  digitalWrite(trigPin, HIGH);
  delayMicroseconds(10);
  digitalWrite(trigPin, LOW);

  long duration = pulseIn(echoPin, HIGH, 30000);
  if (duration == 0) return 999;

  return duration * 0.034 / 2;
}
int getVehicleDistance2() {
  digitalWrite(trigPin2, LOW);
  delayMicroseconds(2);
  digitalWrite(trigPin2, HIGH);
  delayMicroseconds(10);
  digitalWrite(trigPin2, LOW);

  long duration = pulseIn(echoPin2, HIGH, 30000);
  if (duration == 0) return 999;

  return duration * 0.034 / 2;
}


// Filtered detection → avoids false reads
bool vehicleNear() {
  int closeCount1 = 0;
  int closeCount2 = 0;

  for (int i = 0; i < 5; i++) {
    int d1 = getVehicleDistance();
    int d2 = getVehicleDistance2();

    if (d1 < carDangerDistance && d1 > 0) closeCount1++;
    if (d2 < carDangerDistance && d2 > 0) closeCount2++;

    delay(60);
  }

  // Vehicle present if ANY sensor confirms
  return (closeCount1 >= 3 || closeCount2 >= 3);
}



// -------------------- MAIN LOOP -------------------------
void loop() {

  if (Serial.available()) {
    char data = Serial.read();

    if (data == 'P' && lastState != 'P') {
      lastState = 'P';

      // 🔍 CHECK VEHICLE ONLY NOW
      if (vehicleNear()) {

        // 🔔 Local alert
        showVehicleWarning();
        roadOpenState();

        // 📡 Inform Python UI
        Serial.println("VEHICLE_ON_ZEBRA");

        return;  // ❌ Block pedestrian crossing
      }

      // ✅ Road clear → inform UI & allow crossing
      Serial.println("ZEBRA_CLEAR");
      runPedestrianCycle();
    }

    if (data == 'N' && lastState != 'N') {
      lastState = 'N';
      roadOpenState();
    }
  }
}


// ------------------ STATES ----------------------------
void roadOpenState() {
  digitalWrite(redLED, LOW);
  digitalWrite(greenLED, HIGH);
  digitalWrite(yellowLED, LOW);
  digitalWrite(buzzer, LOW);

  lcd.clear();
  lcd.print("Road Open");
}


// -------------------- VEHICLE WARNING -------------------------
void showVehicleWarning() {
  lcd.clear();
  lcd.print("Vehicle Present");
  lcd.setCursor(0, 1);
  lcd.print("Move Vehicle!");

  // blink yellow + buzzer together
  for (int i = 0; i < 10; i++) {
    digitalWrite(yellowLED, HIGH);
    digitalWrite(buzzer, HIGH);
    delay(300);

    digitalWrite(yellowLED, LOW);
    digitalWrite(buzzer, LOW);
    delay(300);
  }
}


// -------------------- PEDESTRIAN CYCLE -------------------------
void runPedestrianCycle() {
  digitalWrite(redLED, HIGH);
  digitalWrite(greenLED, LOW);
  lcd.clear();
  lcd.print("Pedestrian Found");
  delay(2000);

  closeBarriers();
  delay(800);
  motorON();

  for (int i = 10; i >= 1; i--) {
    lcd.clear();
    lcd.print("Crossing Time:");
    lcd.setCursor(6, 1);
    lcd.print(i);

    if (i <= 3) {
      digitalWrite(yellowLED, HIGH);
      digitalWrite(buzzer, HIGH);
      delay(250);
      digitalWrite(yellowLED, LOW);
      digitalWrite(buzzer, LOW);
    }
    delay(1000);
  }

  motorOFF();
  openBarriers();
  roadOpenState();
}
