import asyncio
import sys
import json
import os
import random
import datetime
from collections import deque

import serial_asyncio
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
import socketio
import uvicorn
import torch
from model import ECGModel

# --- CONFIGURATION ---
CONFIG = {
    'COM_PORT': 'COM6',
    'BAUD_RATE': 115200,
    'PATIENT_DB': 'patients.json',
    'MODEL_PATH': 'best_model.pth'
}

# --- WINDOWS FIX ---
if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

# --- SETUP ---
sio = socketio.AsyncServer(async_mode='asgi', cors_allowed_origins='*')
app = FastAPI()
app_sio = socketio.ASGIApp(sio, app)

app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="static")

# --- GLOBAL STATE ---
connection_status = "Disconnected"
current_patient = None
prediction_result = "N/A"
data_buffer = deque(maxlen=1000) # Keep last 1000 points for model input

# --- PATIENT MANAGER ---
class PatientManager:
    def __init__(self, db_path):
        self.db_path = db_path
        self.patients = self.load_patients()

    def load_patients(self):
        if not os.path.exists(self.db_path):
            return []
        try:
            with open(self.db_path, 'r') as f:
                data = json.load(f)
                return data.get('patients', [])
        except Exception as e:
            print(f"Error loading patients: {e}")
            return []

    def save_patients(self):
        try:
            with open(self.db_path, 'w') as f:
                json.dump({'patients': self.patients}, f, indent=4)
        except Exception as e:
            print(f"Error saving patients: {e}")

    def add_patient(self, name, age, gender):
        patient = {
            'id': len(self.patients) + 1,
            'name': name,
            'age': age,
            'gender': gender,
            'history': []
        }
        self.patients.append(patient)
        self.save_patients()
        return patient

pm = PatientManager(CONFIG['PATIENT_DB'])

# --- SIMULATION ---
class ECGSimulator:
    def __init__(self):
        self.t = 0
        self.wave_type = "Normal"
        self.phase = 0
        self.rr_interval = 1.0 # Seconds per beat (60 BPM)

    def get_next_value(self):
        import math
        dt = 0.01 # Time step (100Hz)
        self.t += dt
        
        # Determine Heart Rate (RR Interval)
        target_rr = 1.0 # Default 60 BPM
        
        if self.wave_type == "Tachycardia":
            target_rr = 0.5 # 120 BPM
        elif self.wave_type == "Bradycardia":
            target_rr = 1.5 # 40 BPM
        elif self.wave_type == "AFib":
            # Irregularly irregular: Random RR between 0.4s (150 BPM) and 1.2s (50 BPM)
            if self.phase >= self.rr_interval:
                self.rr_interval = random.uniform(0.4, 1.2)
        else:
            self.rr_interval = target_rr

        # Advance Phase
        self.phase += dt
        if self.phase >= self.rr_interval:
            self.phase = 0 # Beat reset
            
        # --- GENERATE WAVEFORM ---
        val = 512 # Baseline
        
        # Normalized time within beat (0.0 to 1.0)
        p = self.phase / self.rr_interval
        
        if self.wave_type == "Noise":
             return int(val + random.uniform(-150, 150))

        # 1. P-Wave (Atrial Depolarization)
        # Absent in AFib
        if self.wave_type != "AFib":
            if 0.1 < p < 0.3:
                # Smoother, lower P-wave
                val += 25 * math.exp(-((p - 0.2)**2) / 0.003)

        # 2. QRS Complex (Ventricular Depolarization)
        if self.wave_type == "PVC" and random.random() < 0.05:
             # Occasional PVC: Wide, weird QRS
             val += 300 * math.exp(-((p - 0.5)**2) / 0.02)
             val -= 100 * math.exp(-((p - 0.6)**2) / 0.02)
        else:
            # Normal QRS - Sharper and more defined
            if 0.35 < p < 0.55:
                # Q - small dip
                val -= 40 * math.exp(-((p - 0.38)**2) / 0.0003)
                # R - high peak
                val += 500 * math.exp(-((p - 0.40)**2) / 0.0008)
                # S - deeper dip
                val -= 80 * math.exp(-((p - 0.42)**2) / 0.0003)

        # 3. T-Wave (Ventricular Repolarization)
        if 0.5 < p < 0.8:
            # Broader, slightly asymmetric T-wave (approximated)
            val += 60 * math.exp(-((p - 0.65)**2) / 0.008)

        # 4. AFib Noise (F-waves)
        if self.wave_type == "AFib":
            val += 15 * math.sin(self.t * 20) + random.uniform(-5, 5)

        # Baseline Wander (Slower breathing artifact)
        val += 15 * math.sin(self.t * 0.8)
        
        # High frequency noise (muscle artifact)
        val += random.uniform(-2, 2)
        
        return int(val)

# --- LOAD MODEL ---
device = torch.device('cpu')
model = ECGModel()
try:
    state_dict = torch.load(CONFIG['MODEL_PATH'], map_location=device)
    model.load_state_dict(state_dict)
    model.to(device)
    model.eval()
    print("Model loaded successfully.")
except Exception as e:
    print(f"Failed to load model: {e}")
    model = None

CLASSES = ["Normal", "AFib", "PVC", "Noise", "Other"]

def get_prediction(data_buffer):
    if model is None or len(data_buffer) < 1000:
        return "Insufficient Data"
    
    try:
        # Prepare input: [1, 12, 1000]
        # Take last 1000 points
        data = list(data_buffer)[-1000:]
        tensor = torch.tensor(data, dtype=torch.float32)
        
        # Normalize? (Simple standardization)
        mean = tensor.mean()
        std = tensor.std()
        if std > 0:
            tensor = (tensor - mean) / std
            
        # Duplicate to 12 leads: [12, 1000]
        tensor = tensor.unsqueeze(0).repeat(12, 1)
        
        # Add batch dim: [1, 12, 1000]
        input_tensor = tensor.unsqueeze(0).to(device)
        
        with torch.no_grad():
            print("Running model inference...") # Proof of execution
            output = model(input_tensor)
            probs = torch.softmax(output, dim=1)
            pred_idx = torch.argmax(probs, dim=1).item()
            return CLASSES[pred_idx]
            
    except Exception as e:
        print(f"Prediction error: {e}")
        return "Error"

simulator = ECGSimulator()
demo_mode_active = False

# --- SERIAL READER ---
class SerialReader(asyncio.Protocol):
    def connection_made(self, transport):
        global connection_status
        self.transport = transport
        connection_status = "Connected"
        print(f"Port {CONFIG['COM_PORT']} opened")
        self.buffer = b''
        asyncio.create_task(sio.emit('status', {'status': 'Connected'}))

    def data_received(self, data):
        self.buffer += data
        if b'\n' in self.buffer:
            lines = self.buffer.split(b'\n')
            self.buffer = lines[-1]
            for line in lines[:-1]:
                try:
                    line_str = line.decode('utf-8').strip()
                    if line_str:
                        val = int(float(line_str))
                        asyncio.create_task(sio.emit('ecg_data', {'value': val}))
                        data_buffer.append(val)
                        
                        # Real prediction logic (every 100th sample roughly)
                        if random.random() < 0.01:
                            pred = get_prediction(data_buffer)
                            asyncio.create_task(sio.emit('prediction', {'result': pred}))
                            
                except ValueError:
                    pass

    def connection_lost(self, exc):
        global connection_status
        connection_status = "Disconnected"
        print("Serial connection lost")
        asyncio.create_task(sio.emit('status', {'status': 'Disconnected'}))

async def connection_loop():
    global connection_status, demo_mode_active
    while True:
        if demo_mode_active:
            if connection_status != "Demo Mode":
                connection_status = "Demo Mode"
                await sio.emit('status', {'status': 'Demo Mode'})
            
            # Simulation Loop
            val = simulator.get_next_value()
            await sio.emit('ecg_data', {'value': val})
            data_buffer.append(val)
            
            # Simulated Prediction
            if random.random() < 0.02:
                 # Use the real model on simulated data!
                 pred = get_prediction(data_buffer)
                 await sio.emit('prediction', {'result': pred})

            await asyncio.sleep(0.01) # 100Hz
        
        else:
            # Real Hardware Logic
            if connection_status == "Demo Mode":
                 connection_status = "Disconnected"
                 await sio.emit('status', {'status': 'Disconnected'})

            if connection_status == "Disconnected":
                print("Attempting connection...")
                try:
                    await serial_asyncio.create_serial_connection(
                        asyncio.get_running_loop(),
                        SerialReader,
                        CONFIG['COM_PORT'],
                        baudrate=CONFIG['BAUD_RATE']
                    )
                    while connection_status == "Connected" and not demo_mode_active:
                        await asyncio.sleep(1)
                except Exception as e:
                    pass
            await asyncio.sleep(2)

# --- SOCKET EVENTS ---
@sio.on('toggle_demo')
async def on_toggle_demo(sid, data):
    global demo_mode_active
    demo_mode_active = data['active']
    print(f"Demo Mode: {demo_mode_active}")
    await sio.emit('demo_status', {'active': demo_mode_active})

@sio.on('set_wave_type')
async def on_set_wave_type(sid, data):
    simulator.wave_type = data['type']
    print(f"Wave Type: {simulator.wave_type}")


# --- API ENDPOINTS ---
@app.get("/")
async def get_home(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

@app.get("/api/patients")
async def get_patients():
    return pm.patients

@app.post("/api/patients")
async def create_patient(patient: dict):
    new_p = pm.add_patient(patient['name'], patient['age'], patient['gender'])
    return new_p

@app.post("/api/set_patient")
async def set_patient(data: dict):
    global current_patient
    for p in pm.patients:
        if p['id'] == data['id']:
            current_patient = p
            await sio.emit('patient_update', {'patient': p})
            return {"status": "ok", "patient": p}
    return {"status": "error", "message": "Patient not found"}

# --- STARTUP ---
@app.on_event("startup")
async def startup_event():
    # Start the serial connection loop in the background
    asyncio.create_task(connection_loop())

if __name__ == "__main__":
    uvicorn.run("server:app_sio", host="0.0.0.0", port=8000, reload=True)
