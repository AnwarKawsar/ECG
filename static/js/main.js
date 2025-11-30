const socket = io();
const ctx = document.getElementById('ecgChart').getContext('2d');

// --- CHART CONFIG ---
const MAX_POINTS = 500;
const initialData = Array(MAX_POINTS).fill(0);
const labels = Array(MAX_POINTS).fill('');

const chart = new Chart(ctx, {
    type: 'line',
    data: {
        labels: labels,
        datasets: [{
            label: 'ECG Signal',
            data: initialData,
            borderColor: '#10b981',
            borderWidth: 2,
            pointRadius: 0,
            tension: 0.1,
            fill: false
        }]
    },
    options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: false, // Critical for real-time performance
        scales: {
            x: { display: false },
            y: {
                grid: { color: '#334155' },
                ticks: { color: '#94a3b8' },
                suggestedMin: 0,
                suggestedMax: 1024
            }
        },
        plugins: {
            legend: { display: false }
        }
    }
});

// --- STATE ---
let patients = [];
let currentPatient = null;
let startTime = null;

// --- SOCKET EVENTS ---
socket.on('connect', () => {
    console.log('Connected to server');
});

socket.on('status', (data) => {
    const el = document.getElementById('connection-status');
    el.textContent = data.status;
    if (data.status === 'Connected') {
        el.classList.add('connected');
        if (!startTime) startTime = Date.now();
    } else {
        el.classList.remove('connected');
        startTime = null;
    }
});

socket.on('ecg_data', (data) => {
    // Shift and push
    const currentData = chart.data.datasets[0].data;
    currentData.shift();
    currentData.push(data.value);
    chart.update('none'); // 'none' mode for performance
});

socket.on('prediction', (data) => {
    document.getElementById('prediction-result').textContent = data.result;
    // Simple BPM simulation based on prediction for demo
    document.getElementById('bpm-value').textContent = Math.floor(60 + Math.random() * 40);
});

socket.on('patient_update', (data) => {
    currentPatient = data.patient;
    renderCurrentPatient();
});

// --- UI LOGIC ---
async function loadPatients() {
    const res = await fetch('/api/patients');
    patients = await res.json();
    const select = document.getElementById('patient-select');
    select.innerHTML = '<option value="">-- Select --</option>';
    patients.forEach(p => {
        const opt = document.createElement('option');
        opt.value = p.id;
        opt.textContent = p.name;
        select.appendChild(opt);
    });
}

function renderCurrentPatient() {
    const card = document.getElementById('current-patient-card');
    if (currentPatient) {
        card.classList.remove('empty');
        card.innerHTML = `
            <h4>${currentPatient.name}</h4>
            <p>Age: ${currentPatient.age} | ${currentPatient.gender}</p>
            <p>ID: #${currentPatient.id}</p>
        `;
    } else {
        card.classList.add('empty');
        card.innerHTML = '<p>No Patient Selected</p>';
    }
}

document.getElementById('patient-select').addEventListener('change', async (e) => {
    const id = parseInt(e.target.value);
    if (id) {
        await fetch('/api/set_patient', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ id })
        });
    }
});

// Modal Logic
const modal = document.getElementById('modal-new-patient');
document.getElementById('btn-new-patient').addEventListener('click', () => {
    modal.classList.remove('hidden');
});
document.getElementById('btn-cancel').addEventListener('click', () => {
    modal.classList.add('hidden');
});
document.getElementById('btn-save').addEventListener('click', async () => {
    const name = document.getElementById('inp-name').value;
    const age = document.getElementById('inp-age').value;
    const gender = document.getElementById('inp-gender').value;

    if (name && age) {
        await fetch('/api/patients', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name, age, gender })
        });
        modal.classList.add('hidden');
        loadPatients();
    }
});

// Clock
setInterval(() => {
    const now = new Date();
    document.getElementById('clock').textContent = now.toLocaleTimeString();

    if (startTime) {
        const diff = Math.floor((Date.now() - startTime) / 1000);
        const m = Math.floor(diff / 60).toString().padStart(2, '0');
        const s = (diff % 60).toString().padStart(2, '0');
        document.getElementById('recording-time').textContent = `${m}:${s}`;
    }
}, 1000);

// Init
loadPatients();

// --- DEMO MODE ---
const demoToggle = document.getElementById('demo-toggle');
const waveSelector = document.getElementById('wave-selector');
const waveType = document.getElementById('wave-type');

demoToggle.addEventListener('change', (e) => {
    socket.emit('toggle_demo', { active: e.target.checked });
});

waveType.addEventListener('change', (e) => {
    socket.emit('set_wave_type', { type: e.target.value });
});

socket.on('demo_status', (data) => {
    demoToggle.checked = data.active;
    if (data.active) {
        waveSelector.classList.remove('hidden');
    } else {
        waveSelector.classList.add('hidden');
    }
});
