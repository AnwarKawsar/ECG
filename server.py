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
data_buffer = deque(maxlen=500) # Keep last 500 points for initial load if needed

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
                        # Emit data immediately to frontend
                        asyncio.create_task(sio.emit('ecg_data', {'value': val}))
                        
                        # Dummy prediction logic (every 100th sample roughly)
                        if random.random() < 0.01:
                            pred = random.choice(["Normal", "Atrial Fibrillation", "Arrhythmia"])
                            asyncio.create_task(sio.emit('prediction', {'result': pred}))
                            
                except ValueError:
                    pass

    def connection_lost(self, exc):
        global connection_status
        connection_status = "Disconnected"
        print("Serial connection lost")
        asyncio.create_task(sio.emit('status', {'status': 'Disconnected'}))

async def connection_loop():
    while True:
        global connection_status
        if connection_status == "Disconnected":
            print("Attempting connection...")
            try:
                await serial_asyncio.create_serial_connection(
                    asyncio.get_running_loop(),
                    SerialReader,
                    CONFIG['COM_PORT'],
                    baudrate=CONFIG['BAUD_RATE']
                )
                while connection_status == "Connected":
                    await asyncio.sleep(1)
            except Exception as e:
                # print(f"Connection failed: {e}")
                pass
        await asyncio.sleep(2)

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
