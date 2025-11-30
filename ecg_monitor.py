import asyncio
import serial_asyncio
import matplotlib.pyplot as plt
import matplotlib.animation as animation
from collections import deque
import threading
import json
import os
import datetime
import random # For dummy prediction
import sys

# --- CONFIGURATION ---
CONFIG = {
    'COM_PORT': 'COM3',  # Change this to your device's port
    'BAUD_RATE': 115200,
    'PLOT_WINDOW': 500,  # Number of points to display
    'PATIENT_DB': 'patients.json',
    'MODEL_PATH': 'best_model.pth'
}

# --- GLOBAL STATE ---
data_buffer = deque([0] * CONFIG['PLOT_WINDOW'], maxlen=CONFIG['PLOT_WINDOW'])
connection_status = "Disconnected"
current_patient = None
prediction_result = "N/A"

# --- WINDOWS FIX ---
if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

# --- PATIENT MANAGEMENT ---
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

    def get_patient_names(self):
        return [p['name'] for p in self.patients]

    def get_patient_by_name(self, name):
        for p in self.patients:
            if p['name'] == name:
                return p
        return None

    def add_reading(self, patient_id, reading_summary):
        for p in self.patients:
            if p['id'] == patient_id:
                p['history'].append({
                    'timestamp': datetime.datetime.now().isoformat(),
                    'summary': reading_summary
                })
                self.save_patients()
                break

# --- SERIAL COMMUNICATION ---
class SerialReader(asyncio.Protocol):
    def connection_made(self, transport):
        global connection_status
        self.transport = transport
        connection_status = "Connected"
        print(f"Port {CONFIG['COM_PORT']} opened")
        self.buffer = b''

    def data_received(self, data):
        self.buffer += data
        if b'\n' in self.buffer:
            lines = self.buffer.split(b'\n')
            self.buffer = lines[-1]  # Keep the incomplete line
            for line in lines[:-1]:
                try:
                    line_str = line.decode('utf-8').strip()
                    if line_str:
                        val = int(float(line_str)) # Handle potential floats
                        data_buffer.append(val)
                        # print(f"Data: {val}") # Optional: Print every value
                except ValueError:
                    pass # Ignore parse errors

    def connection_lost(self, exc):
        global connection_status
        connection_status = "Disconnected"
        print("Serial connection lost")

async def connection_loop():
    while True:
        global connection_status
        if connection_status == "Disconnected":
            print("Waiting for device...")
            try:
                await serial_asyncio.create_serial_connection(
                    asyncio.get_event_loop(),
                    SerialReader,
                    CONFIG['COM_PORT'],
                    baudrate=CONFIG['BAUD_RATE']
                )
                # If successful, the protocol handles the rest. 
                # We just wait until it disconnects to try again.
                while connection_status == "Connected":
                    await asyncio.sleep(1)
            except Exception as e:
                # print(f"Connection failed: {e}") # Verbose
                pass
        
        await asyncio.sleep(2)

def start_async_loop(loop):
    asyncio.set_event_loop(loop)
    loop.run_until_complete(connection_loop())

# --- DUMMY PREDICTION MODEL ---
def predict_ecg_segment(data_segment):
    # Placeholder for actual model inference
    # In a real scenario, you would load 'best_model.pth' and run inference here.
    # e.g. model(torch.tensor(data_segment))
    conditions = ["Normal Sinus Rhythm", "Atrial Fibrillation", "Arrhythmia"]
    return random.choice(conditions)

# --- VISUALIZATION ---
def update_plot(frame, line, ax, patient_info_text):
    line.set_ydata(data_buffer)
    
    # Dynamic Y-axis scaling
    current_data = list(data_buffer)
    if current_data:
        min_y = min(current_data)
        max_y = max(current_data)
        margin = (max_y - min_y) * 0.1 if max_y != min_y else 10
        ax.set_ylim(min_y - margin, max_y + margin)

    # Update status text
    status = f"Status: {connection_status}"
    if current_patient:
        status += f"\nPatient: {current_patient['name']} ({current_patient['age']})"
    
    # Run prediction occasionally (e.g., every 50 frames)
    global prediction_result
    if frame % 50 == 0 and len(current_data) == CONFIG['PLOT_WINDOW']:
        prediction_result = predict_ecg_segment(current_data)
    
    status += f"\nPrediction: {prediction_result}"
    patient_info_text.set_text(status)
    
    return line, patient_info_text

def main():
    global current_patient
    
    # 1. Setup Patient Manager
    pm = PatientManager(CONFIG['PATIENT_DB'])
    
    # Simple CLI for patient selection
    print("--- ECG Monitor ---")
    print("1. Select Existing Patient")
    print("2. Create New Patient")
    print("3. Continue as Guest")
    choice = input("Enter choice (1/2/3): ")
    
    if choice == '1':
        names = pm.get_patient_names()
        if names:
            print("Available Patients:")
            for i, name in enumerate(names):
                print(f"{i+1}. {name}")
            try:
                idx = int(input("Select number: ")) - 1
                if 0 <= idx < len(names):
                    current_patient = pm.get_patient_by_name(names[idx])
            except ValueError:
                print("Invalid selection.")
        else:
            print("No patients found.")
            
    elif choice == '2':
        name = input("Name: ")
        age = input("Age: ")
        gender = input("Gender: ")
        current_patient = pm.add_patient(name, age, gender)
        
    if current_patient:
        print(f"Monitoring for: {current_patient['name']}")
    else:
        print("Monitoring as Guest")

    # 2. Start Asyncio Loop in Background Thread
    loop = asyncio.new_event_loop()
    t = threading.Thread(target=start_async_loop, args=(loop,), daemon=True)
    t.start()

    # 3. Setup Plot
    fig, ax = plt.subplots()
    ax.set_title("Real-time ECG Monitor")
    ax.set_xlabel("Time (samples)")
    ax.set_ylabel("Amplitude")
    
    line, = ax.plot(range(CONFIG['PLOT_WINDOW']), data_buffer, 'g-')
    ax.set_xlim(0, CONFIG['PLOT_WINDOW'])
    ax.grid(True, alpha=0.3)
    
    patient_info_text = ax.text(0.02, 0.95, "", transform=ax.transAxes, verticalalignment='top')

    ani = animation.FuncAnimation(fig, update_plot, fargs=(line, ax, patient_info_text), interval=50, blit=False)
    
    print("Starting Plot... Close window to exit.")
    plt.show()

if __name__ == "__main__":
    main()
