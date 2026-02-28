# MediSchedule — Doctor-Only Appointment Management

A production-style Flask + SQLite web app with REST API,
JWT auth, and ElevenLabs Voice Agent integration.

---

## 📁 Folder Structure

```
doctor-app/
├── app.py                  # Flask app: routes, models, seed data
├── requirements.txt
├── elevenlabs_tools.json   # Paste into ElevenLabs Agent > Tools
├── README.md
├── templates/
│   ├── login.html
│   └── dashboard.html
└── static/
    ├── css/style.css
    └── js/
        ├── login.js
        └── dashboard.js
```

---

## ⚙️ Setup

```bash
# 1. Create and activate virtual environment
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Run the app (DB created + seeded automatically on first run)
python app.py
```

Open → http://localhost:5000  
Login → Doctor ID: **DR001** | PIN: **1234**

---

## 🔑 Seed Data

- **Doctor:** DR001 / Dr. Meena / PIN 1234
- **8 appointments:** 5 today, 3 tomorrow, various patients and statuses

---

## 📡 API Reference & curl Examples

### 1. Login
```bash
curl -s -X POST http://localhost:5000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"doctor_id":"DR001","pin":"1234"}'
```
Response: `{ "token": "...", "doctor_name": "Dr. Meena", "doctor_id": "DR001" }`

> **Copy the token** and set: `TOKEN=<paste_here>`

---

### 2. Today's Schedule
```bash
curl -s http://localhost:5000/api/appointments/today \
  -H "Authorization: Bearer $TOKEN"
```

---

### 3. Search Appointments
```bash
# By patient name
curl -s "http://localhost:5000/api/appointments/search?patient_name=Priya" \
  -H "Authorization: Bearer $TOKEN"

# By date
curl -s "http://localhost:5000/api/appointments/search?time=2025-01-15" \
  -H "Authorization: Bearer $TOKEN"
```

---

### 4. Cancel Appointment
```bash
curl -s -X POST http://localhost:5000/api/appointments/cancel \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"appointment_id": 2, "reason": "Patient requested cancellation"}'
```

---

### 5. Reschedule Appointment
```bash
curl -s -X POST http://localhost:5000/api/appointments/reschedule \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "appointment_id": 3,
    "new_start_time": "2025-01-16T11:00:00",
    "new_end_time":   "2025-01-16T11:30:00"
  }'
```

---

### 6. Mark No-Show
```bash
curl -s -X POST http://localhost:5000/api/appointments/no_show \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"appointment_id": 1}'
```

---

### 7. Block a Slot
```bash
curl -s -X POST http://localhost:5000/api/slots/block \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "start_time": "2025-01-15T13:00:00",
    "end_time":   "2025-01-15T14:00:00",
    "reason":     "Lunch break"
  }'
```

---

### 8. Voice Command (ElevenLabs)
```bash
# Today's schedule via voice endpoint
curl -s -X POST http://localhost:5000/api/voice/command \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"intent":"TODAY_SCHEDULE","parameters":{}}'

# Cancel via voice endpoint
curl -s -X POST http://localhost:5000/api/voice/command \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"intent":"CANCEL","parameters":{"appointment_id":2,"reason":"Doctor unavailable"}}'

# Search via voice endpoint
curl -s -X POST http://localhost:5000/api/voice/command \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"intent":"SEARCH","parameters":{"patient_name":"Arjun"}}'

# Block a slot via voice endpoint
curl -s -X POST http://localhost:5000/api/voice/command \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "intent":"BLOCK",
    "parameters":{
      "start_time":"2025-01-15T13:00:00",
      "end_time":"2025-01-15T14:00:00",
      "reason":"Conference call"
    }
  }'
```

---

## 🎤 ElevenLabs Integration

1. Open `elevenlabs_tools.json`
2. Get your token via POST /api/auth/login
3. Replace `YOUR_DOCTOR_TOKEN` in the JSON with the real token
4. In ElevenLabs Agent → Tools → Add Tool (custom) → paste each tool object
5. The `speech` field in every response is the voice-ready output

**Available Intents for /api/voice/command:**
| Intent | Parameters |
|--------|-----------|
| `TODAY_SCHEDULE` | _(none)_ |
| `SEARCH` | `patient_name`, `time` |
| `CANCEL` | `appointment_id`, `reason` |
| `RESCHEDULE` | `appointment_id`, `new_start_time`, `new_end_time` |
| `NO_SHOW` | `appointment_id` |
| `BLOCK` | `start_time`, `end_time`, `reason` |

---

## 🔒 Security Notes (for production)

- Move `SECRET_KEY` to an environment variable
- Hash PINs with `bcrypt` instead of plain text
- Use HTTPS + proper CORS origins
- Set token expiry to a shorter window
- Add rate limiting on /api/auth/login
