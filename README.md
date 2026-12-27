<p align="center">
  <img src="Frontend%20v6%20firebase/static/images/motionmind-logo.png" alt="MotionMind logo" width="132">
</p>

<h1 align="center">MotionMind</h1>
<p align="center"><strong>Gesture-Based Human-Computer Interaction</strong><br>Applied computer-vision research prototype</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10-3776AB?logo=python&logoColor=white" alt="Python 3.10">
  <img src="https://img.shields.io/badge/Flask-3.1-000000?logo=flask&logoColor=white" alt="Flask 3.1">
  <img src="https://img.shields.io/badge/MediaPipe-Hand%20Landmarker-4285F4?logo=google&logoColor=white" alt="MediaPipe Hand Landmarker">
  <img src="https://img.shields.io/badge/Stage-Academic%20Prototype-168B83" alt="Academic prototype">
</p>

MotionMind explores webcam-based, hands-free interaction by mapping hand movements to actions in a whiteboard, mini-games, and presentation controls. The prototype combines OpenCV camera capture, MediaPipe hand-landmark tracking, a Flask application, and Firebase Authentication.

## 🎓 Research Overview

The project investigates an applied human-computer interaction question: how can hand landmarks from an ordinary webcam be connected to useful, low-friction controls for everyday digital tasks?

The implementation focuses on integrating an existing hand-landmark model with gesture-to-action behavior across several interactive modules. It is an academic prototype, not a newly trained recognition model. This repository does not claim formal user-study results or validated accuracy and latency benchmarks; recognition quality depends on camera position, lighting, and hardware.

## 🧭 System Workflow

```mermaid
flowchart LR
    A[Local webcam] --> B[OpenCV frame capture]
    B --> C[MediaPipe hand landmarks]
    C --> D[Gesture and action mapping]
    D --> E[Flask routes and application state]
    E --> F[Whiteboard]
    E --> G[Gesture-controlled games]
    E --> H[Presentation controls]
    I[Firebase Authentication] --> J[ID token]
    J --> E
    E --> K[Firebase Admin token verification]
```

## ✨ Capabilities

| Area | What it does |
| --- | --- |
| Hand tracking | Captures frames from the host computer's webcam and processes hand landmarks with MediaPipe. |
| Whiteboard | Supports gesture-based drawing, color changes, erasing, and clearing. |
| Mini-games | Includes Snake, Fruit Ninja, Dino Run, and Pong. |
| Presentations | Supports presentation upload and gesture-based slide navigation. PowerPoint automation requires Windows and Microsoft PowerPoint. |
| Authentication | Uses Firebase email/password sign-in and Firebase Admin token verification. |

## 🧰 Technology

| Component | Technology |
| --- | --- |
| Web server and API | Python, Flask, Flask-CORS |
| Camera and image processing | OpenCV |
| Hand landmarks | MediaPipe Hand Landmarker |
| User authentication | Firebase Authentication and Firebase Admin SDK |
| Interface | HTML, CSS, JavaScript |

## 🚀 Run Locally

### Prerequisites

- Windows 10 or 11, recommended and used as the primary development environment
- 64-bit Python 3.10
- A webcam connected to the computer running Flask
- Internet access for Firebase and frontend libraries
- Your own Firebase project and credentials, configured below
- Microsoft PowerPoint for the PowerPoint automation feature

The model file `hand_landmarker.task` is included. The server accesses the webcam attached to the computer running Flask, so this project is intended to be run locally. macOS and Linux support has not been verified; PowerPoint automation is Windows-specific.

### 1. Clone the repository

```powershell
git clone https://github.com/furqanmasood/MotionMInd_Gesture_Based.git
cd ".\MotionMInd_Gesture_Based\Frontend v6 firebase"
```

### 2. Configure Firebase

Use your own Firebase project:

1. Create a project in the [Firebase Console](https://console.firebase.google.com/).
2. In **Authentication > Sign-in method**, enable **Email/Password**.
3. Register a web app and copy its configuration into the `firebaseConfig` block in `index.html`.
4. In **Project settings > Service accounts**, generate a private key.
5. Save it as `firebase-service-account.json` in this application folder, beside `app.py`.

The service-account file grants administrative access. Never commit or share it; `.gitignore` excludes it. See the [detailed Firebase setup guide](Frontend%20v6%20firebase/FIREBASE_SETUP.md).

### 3. Create an environment and install dependencies

Run these commands from `Frontend v6 firebase` in PowerShell:

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If PowerShell blocks activation, allow it for this terminal session and activate again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

### 4. Start MotionMind

```powershell
python app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000), then register or sign in with the Firebase project configured above. Use `Ctrl+C` in the terminal to stop the server.

## 🖐️ Gesture Quick Reference

| Gesture | Example action |
| --- | --- |
| One finger | Draw on the whiteboard or move to the next presentation slide. |
| Two fingers | Erase on the whiteboard or move to the previous slide. |
| Three fingers | Cycle whiteboard colors. |
| Fist | Rock in Rock-Paper-Scissors or move the Pong paddle. |
| Open palm | Clear the whiteboard, control presentation playback, or select a game action. |
| Pinky | Clear the whiteboard. |

Actions vary by application mode; the in-app Help screen lists the available controls.

## 🗂️ Repository Map

```text
.
├── README.md
├── DEFENSE_GUIDE.md
└── Frontend v6 firebase/
    ├── app.py                    Flask server and API routes
    ├── index.html                Main interface and Firebase web config
    ├── script.js                 Frontend behavior and API calls
    ├── style.css                 Application styling
    ├── gesture-controls.css      Gesture interface styling
    ├── mediapipe_compat.py       MediaPipe compatibility and model setup
    ├── hand_landmarker.task      Hand-tracking model asset
    ├── games/                    Gesture-controlled games
    ├── models/                   Application state models
    ├── functions/                Firebase Functions source
    ├── dataconnect/              Firebase Data Connect schema and examples
    ├── web-app/                  Separate Vite/React scaffold
    ├── requirements.txt          Main Flask application dependencies
    └── FIREBASE_SETUP.md         Firebase configuration guide
```

## 🔒 Security and Privacy

- Create your own Firebase project and local service-account key.
- Never commit `firebase-service-account.json`; it is ignored by Git.
- The root `.gitignore` also excludes virtual environments, Node dependencies, user uploads, and generated presentation previews.
- Run the Flask server on the same computer as the webcam for gesture input.

## 👤 Project Attribution

**Project owner, developer, and researcher:** Muhammad Furqan Masood

**Contact:** [furqanmasoodskps@gmail.com](mailto:furqanmasoodskps@gmail.com)

Copyright © 2026 Muhammad Furqan Masood. All rights reserved for the original MotionMind source code and project documentation. Third-party libraries, model assets, and trademarks remain subject to their respective owners and licenses. This notice does not grant a separate license to reuse the original project materials.

## 📚 Foundations

- [MediaPipe Hand Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker)
- [OpenCV documentation](https://docs.opencv.org/)
- [Flask documentation](https://flask.palletsprojects.com/)
- [Firebase Authentication documentation](https://firebase.google.com/docs/auth)
