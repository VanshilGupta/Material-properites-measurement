

import pyvisa
import time 

sens_map = {
    "1 uV": 8,
    "2 uV": 9,
    "5 uV": 10,
    "10 uV": 11,
    "20 uV": 12,
    "50 uV": 13,
    "100 uV": 14,
    "200 uV": 15,
    "500 uV": 16,

    "1 mV": 17,
    "2 mV": 18,
    "5 mV": 19,
    "10 mV": 20,
    "20 mV": 21,
    "50 mV": 22,
    "100 mV": 23,
    "200 mV": 24,
    "500 mV": 25,

    "1 V": 26
}

tau_map = {
    "1 ms": 4,
    "3 ms": 5,
    "10 ms": 6,
    "30 ms": 7,
    "100 ms": 8,
    "300 ms": 9,
    "1 s": 10,
    "3 s": 11,
    "10 s": 12,
    "30 s": 13,
    "100 s": 14,
    "300 s": 15,
}


def start_measurement():
    print("Measurement Started")

def change_time_constant(value):
    print(f"Time constant changed to {value}")

def change_sensitivity(value):
    print(f"Sensitivity changed to {value}")


params = {
    "X": 1,
    "Y": 2,
    "R": 3,
    "theta": 4
}

class LockinAmplifier:
    

    def __init__(self):
        rm = pyvisa.ResourceManager()
        lockin_key = rm.list_resources()[0]
        try:
            self.lockin = rm.open_resource(lockin_key)
        except:
            print("Unable to detect lockin amplifier")
            self.lockin = None

    def query(self,cmd):
        return self.lockin.query(cmd)

    def write(self,cmd):
        return self.lockin.write(cmd)

    def ping(self):
        try:
            id = self.query("*IDN?")
            print(f"Working correctly at {id}")
            return True
        except:
            print("Unable to detect")
            return False
    
    def getValue(self,*args):
        indices = [str(params[i]) for i in args ]
        n = len(indices)
        match n:
            case 0:
                return None
            case 1:
                return self.query(f"OUTP? {indices[0]}")
            case _:
                return dict(zip(args,self.query(f"SNAP? {','.join(indices)}").strip().split(",")))

    def changeTau(self, val):
        self.write(f"OFLT {tau_map[val]}")

    def changeSens(self, val):
        self.write(f"SENS {sens_map[val]}")

class DAQ6510:

    def __init__(self):
        rm = pyvisa.ResourceManager()
        try:
            self.daq = rm.open_resource('USB0::0x05E6::0x6510::04619779::INSTR')
            print("Instrument connected sucessfully")
        except:
            print("Unable to connect to multimeter")

    def ping(self):
        try:
         response = self.daq.query("*IDN?")
        except:
            return False
        print("Instrument Active")
        return response

    def query(self,cmd):
        try:
            response = self.daq.query(cmd)
        except Exception as e:
            print(str(e))
            return False
        return response

    def write(self,cmd,channel=None):
        try:
            repsonse = self.daq.write(cmd,channel)
        except Exception as e:
            print(e)
            return False
        return repsonse

    def measureT(self):
        self.daq.write("*RST")
        self.daq.write("FUNC 'TEMP', (@101:110)")
        self.daq.write("SENS:TEMP:TRANS TCouple, (@101:110)")
        self.daq.write("SENS:TEMP:TCouple:TYPE K, (@101:110)")
        self.daq.write("SENS:TEMP:TCouple:RJUNction:RSEL INT, (@101:110)")
        self.daq.write("SENSe:TEMPerature:ODETector ON, (@101:110)")
        self.daq.write("ROUTe:SCAN:CREate (@101:110)")
        self.daq.write("ROUTe:SCAN:COUNt:SCAN 1000")
        self.daq.write("ROUTe:SCAN:INTerval 1")
        self.daq.write("ROUTe:SCAN:RESTart ON")
        self.daq.write("INIT")
        self.daq.write("DISPlay:SCReen SWIPE_SCAN")
        

rm = pyvisa.ResourceManager()

daq = DAQ6510()
print(daq.write("*RST"))
print(daq.ping())
print(daq.query("READ?"))
# print(daq.measureT())










    
