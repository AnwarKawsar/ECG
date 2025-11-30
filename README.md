# NeuroPulse ECG Web Monitor - Setup & Run Guide

## 1. Prerequisites
- **Python 3.10+**: Ensure Python is installed and added to your PATH.
- **Microcontroller**: An Arduino/ESP32 sending ECG data over Serial (USB).
  - **Data Format**: The device should send a single integer value per line (e.g., `512\n`).
  - **Baud Rate**: Default is `115200`.

## 2. Installation
Open a terminal (Command Prompt or PowerShell) in this folder (`D:\ECG`) and run:

```powershell
pip install fastapi uvicorn python-socketio jinja2 pyserial-asyncio
```

## 3. Configuration
Open `server.py` in a text editor and check the `CONFIG` section at the top:

```python
CONFIG = {
    'COM_PORT': 'COM3',  # <--- UPDATE THIS to your device's port (e.g., COM4, COM5)
    'BAUD_RATE': 115200,
    # ...
}
```
*Tip: You can find your COM port in Windows Device Manager under "Ports (COM & LPT)".*

## 4. Running the Application
Run the server using the following command:

```powershell
py server.py
```
*Or `python server.py` depending on your system.*

You should see output indicating the server has started:
```
INFO:     Uvicorn running on http://0.0.0.0:8000 (Press CTRL+C to quit)
```

## 5. Accessing the Dashboard
1.  Open your web browser (Chrome, Edge, Firefox).
2.  Go to: **[http://localhost:8000](http://localhost:8000)**
3.  You should see the NeuroPulse dashboard.

## 6. Usage
- **Connection**: The status indicator in the top-left will show "Connected" if your device is found. If it says "Disconnected", check your USB cable and COM port setting.
- **Patient**: Use the sidebar to "Select Patient" or create a "New Patient".
- **Graph**: The ECG data will plot in real-time.

## 7. Troubleshooting
- **"Waiting for device..." / Disconnected**:
    - Unplug and replug your microcontroller.
    - Verify the `COM_PORT` in `server.py`.
    - Close any other software (like Arduino Serial Monitor) that might be using the port.
- **Graph not moving**:
    - Ensure your device is actually sending data.
    - Check the browser console (F12) for errors.
