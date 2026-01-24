//////// Version 1.1 ////////////
#define waittorestart 20 //number in frames
#define interruptPin 2 // triggerpin
#define pulseduration 1 //[us] duration of the pulse for delay measurement between 
// measured with 3.69us if pulseduration=1
#define analogPinforPoti A0
#define switchpinpattern 9
#define switchpindelay 8

bool pattern[5][9] = {1, 0, 1, 1, 1, 0, 0, 0, 0, 1, 0, 0, 0, 1, 0, 1, 1, 0, 0, 0, 0, 0, 1, 1, 1, 0, 1, 0, 1, 1, 0, 1, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0};
char pat_sel = 0;
int waitctr = 0;
bool modesel = 1;
int potival = 0;
unsigned int delaytime = 0;
bool led_stat = 1;

bool digi = 0;

void setup()
{
  // put your setup code here, to run once:
  pinMode(interruptPin, INPUT_PULLUP); //set inputpin as interrupt pin
  pinMode(switchpindelay, INPUT_PULLUP); // pullup switch pin
  pinMode(switchpinpattern, INPUT_PULLUP); //pullup switch pin
  attachInterrupt(digitalPinToInterrupt(interruptPin), InterruptSR, RISING); //Interrupt on Rising Edge
  Serial.begin(9600);           //  setup serial
  for ( int ii = 3; ii < 7; ii++)
  {
    pinMode(ii, OUTPUT);
  }
}

void loop()
{
  if (digitalRead(switchpinpattern) == 1) // switch is set to patternmode
  {
    modesel = 1;
    attachInterrupt(digitalPinToInterrupt(interruptPin), InterruptSR, RISING); //Interrupt on Rising Edge
  }

  else if (digitalRead(switchpindelay) == 1) // switch is set to delaymode
  {
    modesel = 0;
    attachInterrupt(digitalPinToInterrupt(interruptPin), InterruptSR, RISING); //Interrupt on Rising Edge
  }
  else // switch is off
  {
    detachInterrupt(digitalPinToInterrupt(interruptPin));
    for (char i = 0; i < 4; i++)
    {
      digitalWrite(i + 3, 0); //use Pin-Outputs 2-5
    }
    digi = digitalRead(interruptPin);
    //Serial.println(digi);
  }
}


void InterruptSR()
{
  //Serial.println("interrupt");
  if (modesel)                          //mode frame matching
  {
    for (char i = 0; i < 4; i++)
    {
      digitalWrite(i  + 3, led_stat); //use Pin-Outputs 2-5
    }
    waitctr++;
    led_stat = 1;
    if (waitctr > waittorestart)
    {
      waitctr = 0;
      pat_sel = 0;
      led_stat = 1;
    }
  }
  else                                    // mode delay measurement
  {

    delayMicroseconds(delaytime);
    digitalWrite(6, 1);
    delayMicroseconds(pulseduration);
    digitalWrite(6, 0);
    //Serial.println(delaytime + 10); // +10 for system delay if+delaymicroseconds..
    potival = analogRead(analogPinforPoti);  // read the poti_val -> value from 0-1023
    potival= abs(potival-1024); //invert poti_val
    Serial.println(potival);
    delaytime = (unsigned int) potival * 2;

    for (char ii = 3; ii < 7; ii++)
    {
      digitalWrite(ii, 0);
    }
  }
}
