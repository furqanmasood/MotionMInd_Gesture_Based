# MotionMInd_Gesture_Based

Gesture-controlled web app built with Flask, OpenCV, MediaPipe, and Firebase Authentication. Use hand gestures to draw on a whiteboard, play mini-games, and navigate presentations.

The app uses a local webcam and MediaPipe hand tracking. Flask serves the interface and APIs, while Firebase Authentication provides account registration and login.

## Features

- Real-time hand tracking and gesture recognition
- Gesture-controlled whiteboard for drawing, changing colors, erasing, and clearing
- Gesture-controlled Snake, Fruit Ninja, Dino Run, and Pong games
- Presentation upload and gesture-based slide navigation
- Firebase email/password registration and login

## Requirements

- Windows 10 or 11 (recommended; this is the primary tested setup)
- Python 3.10, 64-bit
- A webcam connected to the computer running the Flask server
- Internet access for Firebase and the frontend's hosted libraries
- A Firebase project configured as described below
- Microsoft PowerPoint installed for the PowerPoint automation features

The hand-tracking model (`hand_landmarker.task`) is included in the project. The camera is opened by the Python server, so run the app on the same computer as the webcam. PowerPoint automation uses Windows COM; macOS and Linux setup and PowerPoint automation are not currently verified.

## Download the Project

Clone the GitHub repository, then enter the application folder. Replace the repository URL with the URL of your fork or copy of this project:

```powershell
git clone <repository-url> motionmind
cd "motionmind\Frontend v6 firebase"
```

## Configure Firebase

Each person running the project should use their own Firebase project and credentials.

1. Create a project in the [Firebase Console](https://console.firebase.google.com/).
2. In **Authentication > Sign-in method**, enable **Email/Password**.
3. Register a Firebase web app. Copy its configuration into the `firebaseConfig` block in `index.html`.
4. In **Project settings > Service accounts**, generate a new private key.
5. Save the downloaded file as `firebase-service-account.json` in `Frontend v6 firebase`, beside `app.py`.

The service-account JSON grants administrative access. Keep it private and never commit or upload it. The repository's `.gitignore` excludes this file. More detail is in [FIREBASE_SETUP.md](Frontend%20v6%20firebase/FIREBASE_SETUP.md).

## Install and Run (Windows PowerShell)

Run these commands from the `Frontend v6 firebase` directory:

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000) in your browser. Sign in or create an account with the Firebase project configured above. Press `Ctrl+C` in the terminal to stop the server.

If PowerShell prevents virtual-environment activation, allow it for the current terminal only, then activate again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

## Project Layout

```text
Frontend v6 firebase/
  app.py                       Flask server and API routes
  index.html                   Main web interface and Firebase web config
  script.js                    Frontend interactions and API calls
  style.css                    Main application styles
  gesture-controls.css         Gesture interface styles
  mediapipe_compat.py          MediaPipe compatibility and model setup
  hand_landmarker.task         Hand-tracking model
  games/                       Gesture-controlled games
  models/                      Application state models
  requirements.txt             Python dependencies
  FIREBASE_SETUP.md            Firebase configuration details
```

The root `.gitignore` excludes local environments, Firebase service-account credentials, uploads, and generated presentation previews. Those files are not needed in a public source upload; users create their own Firebase credentials locally.

## Troubleshooting

- **Firebase Admin initialization failed:** Check that your private key is valid JSON and named `firebase-service-account.json` in the same folder as `app.py`.
- **Login or registration fails:** Confirm Email/Password sign-in is enabled and the web configuration in `index.html` belongs to the same Firebase project as the service-account key.
- **Camera is not detected:** Connect and close other applications using the webcam, then restart the Flask server.
- **A Python module is missing:** Make sure the virtual environment is activated and install dependencies with `python -m pip install -r requirements.txt` from `Frontend v6 firebase`.
- **Presentation automation is unavailable:** The PowerPoint automation feature requires Windows and Microsoft PowerPoint installed on the computer running the server.

## Notes

This repository contains the source code and application assets. GitHub stores the project but does not run the Flask server; to use MotionMind, install and start it on a computer as described above. For the gesture controls to access a camera, that computer must have the webcam attached.
