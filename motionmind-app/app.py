# ==============================================================================
# MOTIONMIND - GESTURE-CONTROLLED WEB APPLICATION
# ==============================================================================
# Project: Final Year Project - Hand Gesture Recognition System
# Purpose: Enable touchless interaction with games, presentations, and whiteboard
#          using computer vision and machine learning
# 
# SYSTEM ARCHITECTURE:
# -------------------
# 1. BACKEND (Flask): Handles video streaming, gesture detection, game logic
# 2. FRONTEND (HTML/JS): User interface, Firebase authentication, real-time updates
# 3. ML MODEL (MediaPipe): Google's hand tracking neural network
# 4. COMPUTER VISION (OpenCV): Camera access and image processing
# 5. AUTHENTICATION (Firebase): Secure user login and session management
#
# KEY FEATURES:
# ------------
# - Real-time hand tracking using MediaPipe ML model
# - Gesture recognition (7 different gestures)
# - Interactive games (Snake, Fruit Ninja, Dino Run, Pong)
# - Presentation mode with gesture navigation
# - Whiteboard mode with gesture drawing
# - Multi-threaded architecture for optimal performance
# - Firebase authentication for security
#
# TECHNICAL STACK:
# ---------------
# - Flask: Python web framework for backend API
# - MediaPipe: Machine learning framework for hand tracking
# - OpenCV: Computer vision library for camera and image processing
# - Firebase Admin SDK: Authentication and user management
# - Threading: Concurrent processing for camera and ML inference
# ==============================================================================

# --------------------------------------------------
# SECTION 1: LIBRARY IMPORTS
# Purpose: Import all required dependencies
# --------------------------------------------------

from flask import Flask, Response, render_template_string, jsonify, send_from_directory, request, session, make_response
import cv2  # OpenCV - Computer vision library for camera access and image processing
# Import compatibility shim first to add mp.solutions to MediaPipe 0.10.x
import mediapipe_compat  # Custom compatibility layer for MediaPipe 0.10.x
import mediapipe as mp  # MediaPipe - Google's ML framework for hand tracking
import numpy as np  # NumPy - Numerical computing library for array operations
import math  # Math library - For distance calculations (e.g., pinch detection)
import time  # Time module - For timestamps, FPS control, and cooldown timers
import os  # OS module - For file path operations and system interactions
import threading  # Threading - For concurrent camera capture and ML processing
from werkzeug.security import generate_password_hash, check_password_hash  # Password hashing for security
from flask_cors import CORS  # Cross-Origin Resource Sharing - Allows frontend to communicate with backend

# Game module imports - Each game is a separate class with its own logic
from games.snake_game import SnakeGame  # Classic snake game controlled by hand gestures
from games.fruit_ninja import FruitNinjaGame  # Fruit slicing game with hand tracking
from games.dino_run import DinoRunGame  # Chrome dinosaur inspired jumping game
from games.pong_game import PongGame  # Classic pong game with hand paddle control

# --- PRESENTATION MODULE IMPORTS ---
import uuid  # UUID - Generate unique IDs for presentation sessions
from werkzeug.utils import secure_filename  # Secure filename handling - Prevents path traversal attacks
from pptx import Presentation  # Python-pptx - Read PowerPoint files
from PIL import Image  # Pillow - Image processing library
import shutil  # Shutil - High-level file operations (copy, move, delete)

# --- FIREBASE ADMIN SDK ---
import firebase_admin  # Firebase Admin SDK - Server-side Firebase integration
from firebase_admin import credentials, auth  # Firebase authentication and credential management
from functools import wraps  # Functools - For creating decorator functions

# ==================================================
# SECTION 2: FLASK APPLICATION INITIALIZATION
# Purpose: Configure Flask web server and security
# ==================================================

app = Flask(__name__, static_folder='.', static_url_path='')  # Create Flask app instance
app.secret_key = 'motion-mind-secret-key-change-in-production'  # Secret key for session encryption (CHANGE IN PRODUCTION!)
CORS(app)  # Enable Cross-Origin Resource Sharing - Allows requests from different domains

# ==================================================
# SECTION 3: FIREBASE AUTHENTICATION SETUP
# Purpose: Initialize Firebase Admin SDK for secure user authentication
# How it works:
# 1. Load service account credentials from JSON file
# 2. Initialize Firebase Admin SDK
# 3. Enable token verification for protected routes
# ==================================================

# Initialize Firebase Admin SDK - REQUIRED for authentication to work
try:
    # Use absolute path to ensure the file is found regardless of working directory
    firebase_json_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'firebase-service-account.json')
    cred = credentials.Certificate(firebase_json_path)  # Load service account credentials from JSON
    firebase_admin.initialize_app(cred)  # Initialize Firebase Admin SDK with credentials
    print("✅ Firebase Admin initialized successfully")
except Exception as e:
    print("\n" + "="*80)
    print("❌ ERROR: Firebase Admin initialization FAILED")
    print("="*80)
    print(f"Reason: {e}\n")
    print("📋 TO FIX THIS:")
    print("1. Go to: https://console.firebase.google.com/project/motionmind-1d875/settings/serviceaccounts/adminsdk")
    print("2. Click 'Generate new private key'")
    print("3. Download the JSON file")
    print("4. Save it as: firebase-service-account.json (in this folder)")
    print("5. Restart the server\n")
    print("="*80)
    print("⚠️  APP CANNOT START WITHOUT FIREBASE AUTHENTICATION")
    print("="*80 + "\n")
    raise SystemExit(1)  # Exit application if Firebase initialization fails - authentication is critical

# --------------------------------------------------
# FUNCTION: firebase_auth_required (Decorator)
# Purpose: Protect API routes - ensure user is authenticated before access
# Input: Flask route function
# Output: Wrapped function with authentication check
# How it works:
# 1. Extract JWT token from Authorization header ("Bearer <token>")
# 2. Verify token with Firebase using verify_id_token()
# 3. If valid: attach user info to request object and allow access
# 4. If invalid/missing: return 401 Unauthorized error
# Usage: Add @firebase_auth_required decorator above protected routes
# --------------------------------------------------
def firebase_auth_required(f):
    @wraps(f)  # Preserve function metadata
    def decorated_function(*args, **kwargs):
        # Extract Authorization header from HTTP request
        auth_header = request.headers.get('Authorization')
        
        # Check if token exists and has correct format
        if not auth_header or not auth_header.startswith('Bearer '):
            return jsonify({'error': 'Unauthorized - No token provided'}), 401
        
        # Extract token from "Bearer <token>" format
        id_token = auth_header.split('Bearer ')[1]
        
        try:
            # Verify token with Firebase and decode user information
            decoded_token = auth.verify_id_token(id_token)
            request.user = decoded_token  # Attach user info to request for use in route
            return f(*args, **kwargs)  # Call the actual route function
        except Exception as e:
            # Token is invalid or expired
            print(f"❌ Token verification failed: {e}")
            return jsonify({'error': 'Invalid or expired token'}), 401
    
    return decorated_function

# ==================================================
# SECTION 4: PRESENTATION SLIDE SERVING ROUTE
# Purpose: Serve presentation slide images to frontend
# Note: No authentication required for image serving
# (HTML <img> tags cannot send Authorization headers)
# Security provided by UUID session IDs
# ==================================================

# --------------------------------------------------
# ROUTE: /presentation_slide_url/<session_id>/<filename>
# Purpose: Serve individual presentation slide images
# Input: session_id (UUID), filename (slide image name)
# Output: PNG image file
# Security: Validates filename to prevent directory traversal attacks
# --------------------------------------------------
@app.route('/presentation_slide_url/<session_id>/<filename>')
def serve_presentation_slide_url(session_id, filename):
    # Use absolute path to ensure Flask finds the files
    # Note: No @firebase_auth_required because <img> tags can't send auth headers
    # Security: UUID session_id provides sufficient protection against guessing
    static_dir = os.path.join(os.getcwd(), 'static', 'presentation_slides', session_id)
    print(f"[Presentation] Serving slide: {filename} from {static_dir}")
    
    # Validate filename to prevent directory traversal attacks (e.g., "../../../etc/passwd")
    if '..' in filename or '/' in filename or '\\' in filename:
        return "Invalid filename", 400
    
    # Check if file exists before serving
    if not os.path.exists(os.path.join(static_dir, filename)):
        print(f"[Presentation] Slide not found: {filename}")
        return "Slide not found", 404
    
    return send_from_directory(static_dir, filename)


# ==================================================
# SECTION 5: MEDIAPIPE MACHINE LEARNING SETUP
# Purpose: Initialize MediaPipe hand tracking model
# MediaPipe: Google ML model for hand landmark detection
# Detects 21 3D landmarks per hand in real-time
# ==================================================

# Initialize MediaPipe hand tracking solutions
mp_hands = mp.solutions.hands  # Hand tracking model
mp_drawing = mp.solutions.drawing_utils  # Drawing utilities for visualization


# --------------------------------------------------
# FUNCTION: _hands_is_compat_impl
# Purpose: Check if using compatibility shim for MediaPipe 0.10.x
# Output: True if using mediapipe_compat, False otherwise
# This determines whether to convert BGR to RGB before processing
# --------------------------------------------------
def _hands_is_compat_impl() -> bool:
    """True when mp.solutions.hands.Hands comes from mediapipe_compat."""
    try:
        return "mediapipe_compat" in (getattr(mp_hands.Hands, "__module__", "") or "")
    except Exception:
        return False

# ==================================================
# SECTION 6: MEDIAPIPE CONFIDENCE CONFIGURATION
# Purpose: Set ML model confidence thresholds
# --------------------------------------------------
# Detection Confidence: Minimum confidence for initial hand detection (0.0-1.0)
# Tracking Confidence: Minimum confidence for tracking hands across frames (0.0-1.0)
# Default: 0.5 provides a good balance between accuracy and speed
# Lower values = more sensitive but more false positives
# Higher values = more accurate but might miss some detections
# ==================================================

MIN_DETECTION_CONFIDENCE = float(os.environ.get('MIN_DETECTION_CONFIDENCE', 0.5))  # Get from environment or use 0.5
MIN_TRACKING_CONFIDENCE = float(os.environ.get('MIN_TRACKING_CONFIDENCE', 0.5))  # Get from environment or use 0.5

# ==================================================
# SECTION 7: CAMERA STREAM CLASS (Multi-threaded Architecture)
# Purpose: Manage camera capture in a dedicated thread
# Why threading: Prevents buffering lag and blocking
# Architecture:
# - Main thread: Serves web pages and API requests
# - Camera thread: Continuously reads frames from webcam
# - MediaPipe thread: Processes frames for hand detection
# ==================================================

# --------------------------------------------------
# CLASS: CameraStream
# Purpose: Dedicated background thread for reading camera frames
# Problem Solved: Without threading, old frames accumulate in buffer causing lag
# Solution: Continuously read and discard old frames, always get latest frame
# --------------------------------------------------
class CameraStream:
    """
    Manages webcam capture in a dedicated thread to prevent lag.
    Continuously reads frames and keeps only the latest one.
    """
    
    # --------------------------------------------------
    # METHOD: __init__
    # Purpose: Initialize camera stream variables
    # --------------------------------------------------
    def __init__(self):
        self.frame = None  # Latest captured frame
        self.lock = threading.Lock()  # Thread safety for frame access
        self.camera = None  # OpenCV VideoCapture object
        self.active = False  # True when camera is running
        self.requested = False  # True when start has been requested
        self.error = None  # Error message if initialization fails
        self.initializing = False  # True during initialization
        self.thread = None  # Background thread for capture loop
        
    # --------------------------------------------------
    # METHOD: start
    # Purpose: Initialize camera and start capture thread
    # Input: max_retries (int) - number of retry attempts
    # How it works:
    # 1. Try multiple camera backends (DirectShow, MSMF, default)
    # 2. Set optimal camera properties (640x480, 30 FPS)
    # 3. Test camera with a test frame
    # 4. Start background thread for continuous capture
    # --------------------------------------------------
    def start(self, max_retries=3):
        """Initialize camera in background thread with multiple fallback methods."""
        # Check if already running or initializing
        if self.initializing or self.active:
            return True
            
        self.initializing = True  # Set initialization flag
        self.requested = True  # Mark as requested
        self.error = None  # Clear any previous errors
        
        # Inner function to initialize camera (runs in separate thread)
        def init_camera():
            # Try multiple camera backends for maximum compatibility
            # Different systems/cameras work better with different backends
            methods_to_try = [
                ("DirectShow, Index 0", lambda: cv2.VideoCapture(0, cv2.CAP_DSHOW)),  # Windows DirectShow
                ("Default, Index 0", lambda: cv2.VideoCapture(0)),  # Default backend
                ("MSMF, Index 0", lambda: cv2.VideoCapture(0, cv2.CAP_MSMF)),  # Windows Media Foundation
                ("Default, Index 1", lambda: cv2.VideoCapture(1)),  # Try second camera
            ]
            
            # Retry loop - try each method multiple times
            for attempt in range(max_retries):
                for name, cap_factory in methods_to_try:
                    cap = None
                    try:
                        cap = cap_factory()  # Create VideoCapture object
                        
                        # Check if camera opened successfully
                        if cap.isOpened():
                            # Set camera properties for optimal performance
                            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)  # Width: 640 pixels
                            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)  # Height: 480 pixels
                            cap.set(cv2.CAP_PROP_FPS, 30)  # Frame rate: 30 FPS
                            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # Reduce buffer lag (keep only 1 frame)
                            
                            # Test if we can actually read a frame
                            ret, test_frame = cap.read()
                            if ret:
                                print(f"✅ Camera initialized: {name}")
                                # Update instance variables in thread-safe manner
                                with self.lock:
                                    self.camera = cap
                                    self.active = True
                                    self.error = None
                                    self.initializing = False
                                # Start capture thread for continuous frame reading
                                self.thread = threading.Thread(target=self._capture_loop, daemon=True)
                                self.thread.start()
                                return  # Success! Exit initialization
                            else:
                                cap.release()
                        else:
                            cap.release()
                    except Exception as e:
                        print(f"Camera init error with {name}: {e}")
                        if cap:
                            try:
                                cap.release()
                            except:
                                pass
                time.sleep(1)
            
            print("❌ Camera initialization failed")
            self.active = False
            self.error = "Camera initialization failed"
            self.initializing = False
        
        threading.Thread(target=init_camera, daemon=True).start()
        return True
    
    def _capture_loop(self):
        """Continuously read frames (drops old frames to prevent lag)."""
        print("[CameraStream] Capture loop started")
        while self.active:
            if self.camera and self.camera.isOpened():
                ret, frame = self.camera.read()
                if ret:
                    with self.lock:
                        self.frame = frame
                else:
                    print("[CameraStream] Frame read failed")
                    time.sleep(0.01)
            else:
                time.sleep(0.1)
    
    def read(self):
        """Get latest frame (non-blocking)."""
        with self.lock:
            if self.frame is not None:
                return True, self.frame.copy()
            return False, None
    
    def stop(self):
        """Release camera resources."""
        print("[CameraStream] Stopping...")
        self.active = False
        self.requested = False
        if self.thread:
            self.thread.join(timeout=2)
        with self.lock:
            if self.camera:
                try:
                    self.camera.release()
                except Exception as e:
                    print(f"Camera release error: {e}")
            self.camera = None
            self.frame = None
        print("✅ CameraStream stopped")

# ==================================================
# SECTION 8: MEDIAPIPE WORKER CLASS (ML Processing Thread)
# Purpose: Run hand tracking inference in dedicated thread
# Why separate thread: ML inference is computationally expensive
# Running in separate thread prevents blocking the web server
# Architecture: Camera Thread → MediaPipe Thread → Shared State → API Endpoints
# ==================================================

# --------------------------------------------------
# CLASS: MediaPipeWorker
# Purpose: Dedicated thread for running MediaPipe ML inference
# Input: Camera frames from CameraStream
# Output: Hand landmarks and gesture predictions
# Performance: Runs at controlled 20 FPS for stability
# --------------------------------------------------
class MediaPipeWorker:
    """
    Manages MediaPipe hand tracking in a dedicated processing thread.
    Prevents ML inference from blocking the web server.
    """
    
    # --------------------------------------------------
    # METHOD: __init__
    # Purpose: Initialize MediaPipe worker with camera stream reference
    # Input: camera_stream - CameraStream instance to read frames from
    # --------------------------------------------------
    def __init__(self, camera_stream):
        self.camera_stream = camera_stream  # Reference to camera for frame access
        self.hands = self._create_hands()  # MediaPipe Hands model instance
        self.results = None  # Latest ML inference results
        self.processed_frame = None  # Latest processed frame
        self.lock = threading.Lock()  # Thread safety for result access
        self.active = False  # True when processing loop is running
        self.thread = None  # Background thread for processing

    # --------------------------------------------------
    # METHOD: _create_hands
    # Purpose: Create and configure MediaPipe Hands model instance
    # Output: Configured Hands object
    # Configuration:
    # - static_image_mode=False: Optimized for video (faster tracking)
    # - min_detection_confidence: Threshold for initial detection
    # - min_tracking_confidence: Threshold for frame-to-frame tracking
    # - max_num_hands=1: Track only one hand for better performance
    # --------------------------------------------------
    def _create_hands(self):
        """
        Create a new Hands instance with optimized settings.
        
        Important: After stop/start cycles, previous instance may be closed.
        This method recreates the model for camera restarts.
        """
        return mp_hands.Hands(
            static_image_mode=False,  # Video mode (faster than image mode)
            min_detection_confidence=MIN_DETECTION_CONFIDENCE,  # Detection threshold (0.5)
            min_tracking_confidence=MIN_TRACKING_CONFIDENCE,  # Tracking threshold (0.5)
            max_num_hands=1,  # Detect only one hand (improves performance)
        )
        
    # --------------------------------------------------
    # METHOD: start
    # Purpose: Start the MediaPipe processing thread
    # Creates background thread that continuously processes frames
    # --------------------------------------------------
    def start(self):
        """Start MediaPipe processing thread for hand detection."""
        if self.active:
            return  # Already running

        # If the worker was previously stopped, self.hands may have been closed.
        # Recreate it so detection works after a camera restart.
        if self.hands is None:
            self.hands = self._create_hands()

        self.active = True  # Set active flag
        # Create daemon thread (automatically terminates when main program exits)
        self.thread = threading.Thread(target=self._process_loop, daemon=True)
        self.thread.start()  # Start the background thread
        print("✅ MediaPipe worker started")
    
    # --------------------------------------------------
    # METHOD: _process_loop
    # Purpose: Main processing loop - runs continuously in background thread
    # How it works:
    # 1. Read frame from camera stream
    # 2. Resize for performance (640px width)
    # 3. Flip horizontally for mirror effect (natural interaction)
    # 4. Run MediaPipe inference to detect hand landmarks
    # 5. Update shared state for API access
    # 6. Maintain 20 FPS for stable performance
    # --------------------------------------------------
    def _process_loop(self):
        """Process frames at 20 FPS max (balanced performance and responsiveness)."""
        print("[MediaPipe] Processing loop started")
        target_interval = 1.0 / 20.0  # 20 FPS - balanced speed and stability
        
        while self.active:
            start_time = time.time()
            
            success, frame = self.camera_stream.read()
            if success and frame is not None:
                # Resize for faster processing
                h, w = frame.shape[:2]
                if w > 640:
                    scale = 640.0 / w
                    frame = cv2.resize(frame, (640, int(h * scale)))
                
                # Flip for natural interaction
                frame = cv2.flip(frame, 1)
                
                # MediaPipe inference
                # mediapipe_compat.Hands expects a BGR OpenCV frame and converts internally.
                # Real mp.solutions.hands.Hands expects RGB.
                if _hands_is_compat_impl():
                    results = self.hands.process(frame)
                else:
                    rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    results = self.hands.process(rgb_frame)
                
                with self.lock:
                    self.results = results
                    self.processed_frame = frame

                # Update gesture + hand state continuously so /get_gesture works
                # even if the MJPEG video feed isn't being viewed.
                update_shared_state_from_results(results)
            
            # Maintain target FPS
            elapsed = time.time() - start_time
            sleep_time = max(0, target_interval - elapsed)
            time.sleep(sleep_time)
    
    def get_results(self):
        """Get latest MediaPipe results and frame."""
        with self.lock:
            return self.results, self.processed_frame
    
    def stop(self):
        """Stop MediaPipe processing."""
        print("[MediaPipe] Stopping...")
        self.active = False
        if self.thread:
            self.thread.join(timeout=2)
        if self.hands:
            try:
                self.hands.close()
            except:
                pass  # Ignore close errors
            # Ensure we don't reuse a closed instance on the next start.
            self.hands = None
        print("✅ MediaPipe stopped")

# --- GESTURE DEBOUNCING (Prevents flickering) ---
class GestureDebouncer:
    """Stabilize gestures - require 150ms stability before changing."""
    def __init__(self, stability_time=0.15):
        self.stability_time = stability_time
        self.candidate_gesture = None
        self.candidate_start_time = None
        self.stable_gesture = None
        self.last_update_time = 0
    
    def update(self, raw_gesture):
        """Update with new gesture detection."""
        current_time = time.time()
        
        if raw_gesture == self.candidate_gesture:
            # Same candidate - check if stable enough
            if self.candidate_start_time:
                elapsed = current_time - self.candidate_start_time
                if elapsed >= self.stability_time:
                    self.stable_gesture = raw_gesture
                    self.last_update_time = current_time
        else:
            # New candidate gesture
            self.candidate_gesture = raw_gesture
            self.candidate_start_time = current_time
        
        # Clear gesture if no hand detected for 1 second (faster reset)
        if raw_gesture is None and (current_time - self.last_update_time) > 1.0:
            self.stable_gesture = None
        
        return self.stable_gesture

# --- GESTURE TRANSITION DETECTOR (For Dino Run Jump) ---
class GestureTransitionDetector:
    """Detects specific gesture transitions (e.g., fist→open_palm for jump)."""
    def __init__(self, cooldown_time=0.4):
        self.previous_gesture = None
        self.cooldown_time = cooldown_time
        self.last_trigger_time = 0
    
    def detect_jump(self, current_gesture):
        """Detect fist→open_palm transition for jump (with cooldown)."""
        current_time = time.time()
        jump_triggered = False
        
        # Check for fist→open_palm transition
        if (self.previous_gesture == "fist" and 
            current_gesture == "open_palm" and
            (current_time - self.last_trigger_time) > self.cooldown_time):
            jump_triggered = True
            self.last_trigger_time = current_time
        
        self.previous_gesture = current_gesture
        return jump_triggered

# --- WHITEBOARD MODE MANAGER ---
class WhiteboardMode:
    """Manages stroke size for the whiteboard (manual control only)."""
    def __init__(self):
        self.stroke_sizes = [3, 8, 15]  # Three stroke sizes
        self.current_size_index = 0
    
    def set_stroke_size(self, size):
        """Set stroke size directly (from dropdown)."""
        if size in self.stroke_sizes:
            self.current_size_index = self.stroke_sizes.index(size)
            print(f"[Whiteboard] Stroke size set to: {size}")
            return True
        return False
    
    def get_stroke_size(self):
        """Get current stroke size."""
        return self.stroke_sizes[self.current_size_index]
    
    def reset(self):
        """Reset to default stroke size."""
        self.current_size_index = 0

# --- MODE GESTURE FILTER ---
class ModeGestureFilter:
    """Filters gestures for whiteboard actions with debouncing."""
    def __init__(self, debounce_time=0.3):
        self.last_color_change = 0
        self.last_clear = 0
        self.debounce_time = debounce_time
    
    def filter(self, gesture):
        """Filter gesture and return action."""
        current_time = time.time()
        
        # Ignore open palm and fist completely
        if gesture in ["open_palm", "fist"]:
            return None
        
        if gesture == "one_finger_up":
            return "draw"
        elif gesture == "two_fingers_up":
            return "erase"
        elif gesture == "three_fingers_up":
            # Debounce color change
            if (current_time - self.last_color_change) > self.debounce_time:
                self.last_color_change = current_time
                return "color_change"
        elif gesture == "pinky_finger_up":
            # Pinky finger = clear canvas (with short debounce)
            if (current_time - self.last_clear) > 0.3:  # 0.3 second cooldown
                self.last_clear = current_time
                print("[Whiteboard] PINKY FINGER DETECTED - Clearing canvas")
                return "clear_canvas"
            else:
                print(f"[Whiteboard] Pinky finger on cooldown ({current_time - self.last_clear:.2f}s since last clear)")
                return None
        
        return None

# --- PINCH DETECTOR (For Dino Run Jump) ---
class PinchDetector:
    """Detects pinch gesture between thumb and index finger."""
    def __init__(self, pinch_threshold=0.05, cooldown_time=0.3):
        self.pinch_threshold = pinch_threshold  # Distance threshold for pinch
        self.cooldown_time = cooldown_time
        self.last_pinch_time = 0
        self.was_pinched = False
    
    def detect_pinch(self, hand_landmarks):
        """Detect if thumb and index finger are pinched together."""
        if not hand_landmarks:
            self.was_pinched = False
            return False
        
        # Get thumb tip and index finger tip positions
        thumb_tip = hand_landmarks.landmark[mp_hands.HandLandmark.THUMB_TIP]
        index_tip = hand_landmarks.landmark[mp_hands.HandLandmark.INDEX_FINGER_TIP]
        
        # Calculate Euclidean distance between thumb and index finger tips
        distance = math.sqrt(
            (thumb_tip.x - index_tip.x)**2 +
            (thumb_tip.y - index_tip.y)**2 +
            (thumb_tip.z - index_tip.z)**2
        )
        
        current_time = time.time()
        is_pinched = distance < self.pinch_threshold
        
        # Detect pinch trigger (transition from not pinched to pinched)
        pinch_triggered = False
        if is_pinched and not self.was_pinched:
            if (current_time - self.last_pinch_time) > self.cooldown_time:
                pinch_triggered = True
                self.last_pinch_time = current_time
                print(f"[Pinch] JUMP! Distance: {distance:.4f}")
        
        self.was_pinched = is_pinched
        return pinch_triggered

# --- PEN STABILIZER (For Whiteboard) ---
class PenStabilizer:
    """Smooth pen coordinates using EMA and velocity limiting."""
    def __init__(self, alpha=0.3, min_movement=0.002, max_velocity=0.15):
        self.alpha = alpha  # EMA smoothing factor (lower = smoother)
        self.min_movement = min_movement  # Minimum movement threshold (normalized)
        self.max_velocity = max_velocity  # Maximum velocity (normalized)
        self.smoothed_x = None
        self.smoothed_y = None
        self.last_x = None
        self.last_y = None
        self.pen_down = False
    
    def update(self, x, y, action):
        """Update pen position with smoothing and filtering.
        
        Args:
            x, y: Normalized coordinates (0-1)
            action: Filtered action from ModeGestureFilter ('draw', 'erase', etc.)
        """
        # Determine pen state based on action
        self.pen_down = (action == "draw")
        
        if not self.pen_down:
            # Pen up - reset smoothing
            self.smoothed_x = None
            self.smoothed_y = None
            self.last_x = None
            self.last_y = None
            return None, None, False
        
        # Initialize on first pen-down
        if self.smoothed_x is None:
            self.smoothed_x = x
            self.smoothed_y = y
            self.last_x = x
            self.last_y = y
            return x, y, True
        
        # Apply EMA smoothing
        self.smoothed_x = self.alpha * x + (1 - self.alpha) * self.smoothed_x
        self.smoothed_y = self.alpha * y + (1 - self.alpha) * self.smoothed_y
        
        # Calculate movement
        dx = abs(self.smoothed_x - self.last_x)
        dy = abs(self.smoothed_y - self.last_y)
        distance = (dx**2 + dy**2)**0.5
        
        # Ignore tiny tremors (minimum movement threshold)
        if distance < self.min_movement:
            return self.last_x, self.last_y, True
        
        # Velocity limiting (reject sudden jumps)
        if distance > self.max_velocity:
            # Interpolate to max velocity
            scale = self.max_velocity / distance
            self.smoothed_x = self.last_x + (self.smoothed_x - self.last_x) * scale
            self.smoothed_y = self.last_y + (self.smoothed_y - self.last_y) * scale
        
        # Update last position
        self.last_x = self.smoothed_x
        self.last_y = self.smoothed_y
        
        return self.smoothed_x, self.smoothed_y, True

# --- GLOBAL INSTANCES ---
camera_stream = CameraStream()
mediapipe_worker = MediaPipeWorker(camera_stream)
gesture_debouncer = GestureDebouncer(stability_time=0.15)  # Stable gesture response (150ms)
gesture_transition_detector = GestureTransitionDetector(cooldown_time=0.4)
pinch_detector = PinchDetector(pinch_threshold=0.05, cooldown_time=0.5)  # For Dino Run jump
# Improved pen stabilizer: lower alpha = smoother, higher min_movement = less jitter, lower max_velocity = more controlled
pen_stabilizer = PenStabilizer(alpha=0.3, min_movement=0.005, max_velocity=0.08)
# Whiteboard mode management
whiteboard_mode = WhiteboardMode()
mode_gesture_filter = ModeGestureFilter(debounce_time=0.3)

# --- SHARED STATE (Thread-safe) ---
state_lock = threading.Lock()
shared_state = {
    "gesture": None,
    "gesture_time": 0,
    "hand_position": {"x": 0, "y": 0, "z": 0, "visible": False},
    "smoothed_pen": {"x": 0, "y": 0, "pen_down": False},  # For whiteboard
    "jump_trigger": False,  # For Dino Run
    "landmarks": None,
    "results": None,
    "whiteboard": {  # Whiteboard state
        "action": None,
        "stroke_size": 3
    }
}

# --- LEGACY COMPATIBILITY ---
camera_lock = threading.Lock()
camera = None
camera_active = False
camera_requested = False
camera_error = None
camera_initializing = False

# --- SNAKE GAME STATE ---
snake_game = SnakeGame(food_image_path="static/assets/Donut.png")
snake_lock = threading.Lock()

# --- FRUIT NINJA GAME STATE ---
fruit_game = FruitNinjaGame()
fruit_lock = threading.Lock()

# --- DINO RUN GAME STATE ---
dino_game = DinoRunGame()
dino_lock = threading.Lock()

# --- PONG GAME STATE ---
pong_game = PongGame()
pong_lock = threading.Lock()

# --- PRESENTATION STATE ---
presentation_state = {
    "active": False,
    "total_slides": 0,
    "session_id": None
}



def release_camera():
    """Release camera resources safely."""
    global camera_active, camera_requested, camera_initializing
    print("[Camera] Releasing camera resources...")
    mediapipe_worker.stop()
    camera_stream.stop()
    camera_active = False
    camera_requested = False
    camera_initializing = False
    print("✅ Camera released successfully")

def initialize_camera(max_retries=3):
    """Initialize camera and MediaPipe worker."""
    global camera_active, camera_requested, camera_error, camera_initializing
    
    print("[Camera] Initializing camera stream...")
    camera_initializing = True
    
    try:
        camera_stream.start(max_retries)
        
        # Wait for camera to initialize (with timeout)
        max_wait = 3  # 3 seconds max to prevent blocking
        wait_time = 0
        while wait_time < max_wait and camera_stream.initializing and not camera_stream.active:
            time.sleep(0.1)
            wait_time += 0.1
        
        # Start MediaPipe worker if camera is active
        if camera_stream.active:
            print("[Camera] Camera is active, starting MediaPipe worker...")
            mediapipe_worker.start()
            time.sleep(0.2)  # Give MediaPipe a moment to start
        else:
            print(f"[Camera] Camera failed to activate within timeout. Initializing: {camera_stream.initializing}, Error: {camera_stream.error}")
    except Exception as e:
        print(f"[Camera] Exception during initialization: {e}")
        camera_stream.error = str(e)
    
    # Update legacy flags
    camera_requested = camera_stream.requested
    camera_initializing = camera_stream.initializing
    camera_active = camera_stream.active
    camera_error = camera_stream.error
    
    if camera_active:
        print("✅ Camera initialized successfully")
    else:
        print(f"❌ Camera initialization failed: {camera_error}")
    
    return camera_stream.camera
# In production, use a real database
users = {
    "user@example.com": {
        "password": generate_password_hash("password"),
        "id": "1"
    }
}

# --- LEGACY STATE (for compatibility) ---
gesture_state = {"last_gesture": None, "last_gesture_time": 0}
hand_position = {"x": 0, "y": 0, "z": 0, "visible": False}

# --- STATE UPDATE FROM MEDIAPIPE ---
def update_shared_state_from_results(results):
    """Update shared_state + legacy gesture_state/hand_position from MediaPipe results.

    This is called from the MediaPipe worker thread so gesture polling is reliable.
    """
    if results and results.multi_hand_landmarks:
        hand_landmarks = results.multi_hand_landmarks[0]

        index_tip = hand_landmarks.landmark[mp_hands.HandLandmark.INDEX_FINGER_TIP]

        raw_gesture = detect_gesture(hand_landmarks)
        # Reduce flicker: treat "unknown" as no-gesture
        if raw_gesture == "unknown":
            raw_gesture = None

        stable_gesture = gesture_debouncer.update(raw_gesture)
        
        # Filter gesture for whiteboard action
        filtered_action = mode_gesture_filter.filter(stable_gesture)
        
        # Get current stroke size (controlled only by dropdown now)
        current_stroke_size = whiteboard_mode.get_stroke_size()

        smoothed_x, smoothed_y, pen_is_down = pen_stabilizer.update(
            index_tip.x, index_tip.y, filtered_action
        )

        # Detect jump triggers for Dino Run (pinch gesture)
        pinch_triggered = pinch_detector.detect_pinch(hand_landmarks)
        jump_triggered = pinch_triggered  # Use pinch for jump instead of gesture transition

        with state_lock:
            shared_state["hand_position"] = {
                "x": index_tip.x,
                "y": index_tip.y,
                "z": index_tip.z,
                "visible": True
            }
            shared_state["smoothed_pen"] = {
                "x": smoothed_x if smoothed_x is not None else index_tip.x,
                "y": smoothed_y if smoothed_y is not None else index_tip.y,
                "pen_down": pen_is_down
            }
            shared_state["jump_trigger"] = jump_triggered
            shared_state["gesture"] = stable_gesture
            shared_state["gesture_time"] = time.time()
            shared_state["landmarks"] = hand_landmarks
            shared_state["results"] = results
            
            # Update whiteboard state
            shared_state["whiteboard"] = {
                "action": filtered_action,
                "stroke_size": current_stroke_size
            }
            
            # Debug logging for clear action
            if filtered_action == "clear_canvas":
                print(f"[Whiteboard State] Clear canvas action sent to frontend")

            hand_position["x"] = index_tip.x
            hand_position["y"] = index_tip.y
            hand_position["z"] = index_tip.z
            hand_position["visible"] = True
            gesture_state["last_gesture"] = stable_gesture
            gesture_state["last_gesture_time"] = time.time()
    else:
        gesture_debouncer.update(None)
        pen_stabilizer.update(0, 0, None)

        with state_lock:
            shared_state["hand_position"]["visible"] = False
            shared_state["smoothed_pen"]["pen_down"] = False
            shared_state["jump_trigger"] = False
            shared_state["whiteboard"]["action"] = None
            hand_position["visible"] = False

            if time.time() - shared_state["gesture_time"] > 1.0:
                shared_state["gesture"] = None
                gesture_state["last_gesture"] = None

def update_shared_state():
    """Update shared state from MediaPipe worker results."""
    results, _ = mediapipe_worker.get_results()

    update_shared_state_from_results(results)

# ==================================================
# SECTION 9: GESTURE DETECTION ALGORITHM
# Purpose: Classify hand gestures from MediaPipe landmarks
# How it works:
# 1. Extract 21 hand landmarks from MediaPipe (3D coordinates)
# 2. Analyze finger positions (extended vs folded)
# 3. Compare landmark Y-coordinates (lower Y = higher position)
# 4. Use margins to prevent false detections
# 5. Return gesture name string
# ==================================================

# --------------------------------------------------
# FUNCTION: detect_gesture
# Purpose: Detect and classify hand gestures from landmark coordinates
# Input: hand_landmarks - MediaPipe hand landmark object (21 points)
# Output: String - gesture name or "unknown"
# 
# SUPPORTED GESTURES:
# - "one_finger_up": Index finger extended, others folded → Drawing/Next Slide
# - "two_fingers_up": Index + Middle extended → Erase/Previous Slide
# - "three_fingers_up": Index + Middle + Ring extended → Color Change
# - "pinky_finger_up": Only pinky extended → Clear Canvas
# - "thumbs_up": Thumb pointing up → Reserved for future use
# - "fist": All fingers folded → No action (ignored)
# - "open_palm": All fingers extended → Jump action in games
# - "unknown": Unrecognized gesture
# 
# ALGORITHM DETAILS:
# - Uses Y-coordinate comparison (tip vs PIP joint)
# - Adds 0.02 margin to prevent jitter/false positives
# - Checks both extended AND folded states for accuracy
# - Order matters: Check thumbs_up before fist to avoid conflicts
# --------------------------------------------------
def detect_gesture(hand_landmarks):
    """
    Detect hand gestures with improved reliability using margins and joint comparison.
    
    Technical Approach:
    - MediaPipe provides 21 3D hand landmarks per hand
    - Each landmark has X, Y, Z coordinates (normalized 0-1)
    - Y-axis: 0 = top of image, 1 = bottom
    - Compare fingertip Y-position vs PIP joint (middle joint)
    - Extended: tip.y < pip.y (finger pointing up)
    - Folded: tip.y > pip.y (finger curled down)
    """
    
    # --------------------------------------------------
    # Step 1: Extract landmark positions from MediaPipe results
    # Landmarks are numbered 0-20 (see MediaPipe hand landmark model)
    # --------------------------------------------------
    wrist = hand_landmarks.landmark[mp_hands.HandLandmark.WRIST]  # Landmark 0
    thumb_tip = hand_landmarks.landmark[mp_hands.HandLandmark.THUMB_TIP]  # Landmark 4
    thumb_ip = hand_landmarks.landmark[mp_hands.HandLandmark.THUMB_IP]  # Landmark 3
    index_finger_tip = hand_landmarks.landmark[mp_hands.HandLandmark.INDEX_FINGER_TIP]  # Landmark 8
    index_finger_pip = hand_landmarks.landmark[mp_hands.HandLandmark.INDEX_FINGER_PIP]  # Landmark 6
    index_finger_mcp = hand_landmarks.landmark[mp_hands.HandLandmark.INDEX_FINGER_MCP]  # Landmark 5
    middle_finger_tip = hand_landmarks.landmark[mp_hands.HandLandmark.MIDDLE_FINGER_TIP]  # Landmark 12
    middle_finger_pip = hand_landmarks.landmark[mp_hands.HandLandmark.MIDDLE_FINGER_PIP]  # Landmark 10
    middle_finger_mcp = hand_landmarks.landmark[mp_hands.HandLandmark.MIDDLE_FINGER_MCP]  # Landmark 9
    ring_finger_tip = hand_landmarks.landmark[mp_hands.HandLandmark.RING_FINGER_TIP]  # Landmark 16
    ring_finger_pip = hand_landmarks.landmark[mp_hands.HandLandmark.RING_FINGER_PIP]  # Landmark 14
    pinky_tip = hand_landmarks.landmark[mp_hands.HandLandmark.PINKY_TIP]  # Landmark 20
    pinky_pip = hand_landmarks.landmark[mp_hands.HandLandmark.PINKY_PIP]  # Landmark 18
    
    # --------------------------------------------------
    # Step 2: Set detection margin to prevent jitter
    # Margin = 0.02 (2% of image height)
    # Without margin: Small hand movements cause flickering
    # With margin: Gesture must be clear and deliberate
    # --------------------------------------------------
    margin = 0.02
    
    # --------------------------------------------------
    # Step 3: Define helper functions for finger state detection
    # --------------------------------------------------
    
    # Helper function to check if finger is extended (pointing up)
    # Logic: Fingertip Y < PIP joint Y (tip is higher than joint)
    def is_finger_extended(tip, pip, margin=0.02):
        return tip.y < (pip.y - margin)
    
    # Helper function to check if finger is folded (curled down)
    # Logic: Fingertip Y > PIP joint Y (tip is lower than joint)
    def is_finger_folded(tip, pip, margin=0.02):
        return tip.y > (pip.y + margin)
    
    # --------------------------------------------------
    # Step 4: Analyze each finger's state (extended or folded)
    # --------------------------------------------------
    index_extended = is_finger_extended(index_finger_tip, index_finger_pip, margin)
    middle_extended = is_finger_extended(middle_finger_tip, middle_finger_pip, margin)
    ring_extended = is_finger_extended(ring_finger_tip, ring_finger_pip, margin)
    pinky_extended = is_finger_extended(pinky_tip, pinky_pip, margin)
    
    index_folded = is_finger_folded(index_finger_tip, index_finger_pip, margin)
    middle_folded = is_finger_folded(middle_finger_tip, middle_finger_pip, margin)
    ring_folded = is_finger_folded(ring_finger_tip, ring_finger_pip, margin)
    pinky_folded = is_finger_folded(pinky_tip, pinky_pip, margin)
    
    # --------------------------------------------------
    # Step 5: Classify gesture based on finger combination
    # Order matters! Check specific gestures before generic ones
    # --------------------------------------------------
    
    # GESTURE 1: One Finger Up (Index finger only) - Drawing / Next Slide
    if index_extended and middle_folded and ring_folded and pinky_folded:
        return "one_finger_up"
    
    # GESTURE 2: Two Fingers Up (Index and Middle) - Erase / Previous Slide
    if index_extended and middle_extended and ring_folded and pinky_folded:
        return "two_fingers_up"
    
    # GESTURE 3: Three Fingers Up (Index, Middle, Ring) - Color change
    if index_extended and middle_extended and ring_extended and pinky_folded:
        return "three_fingers_up"
    
    # GESTURE 4: Pinky Finger Only - Clear canvas
    # Must check folded states explicitly to avoid confusion
    if index_folded and middle_folded and ring_folded and pinky_extended:
        return "pinky_finger_up"
    
    # GESTURE 5: Thumbs Up - Reserved for future features
    # Check BEFORE fist to avoid classification conflict
    thumb_up = thumb_tip.y < index_finger_mcp.y and thumb_tip.y < middle_finger_mcp.y
    if thumb_up and index_folded and middle_folded and ring_folded and pinky_folded:
        return "thumbs_up"
    
    # GESTURE 6: Fist - No action (ignored in most modes)
    if index_folded and middle_folded and ring_folded and pinky_folded:
        return "fist"
    
    # GESTURE 7: Open Palm - Jump action in games / No action in whiteboard
    thumb_extended = thumb_tip.y < thumb_ip.y
    if index_extended and middle_extended and ring_extended and pinky_extended and thumb_extended:
        return "open_palm"
    
    # Default: Unknown gesture (ambiguous finger positions)
    return "unknown"

def update_hand_position(hand_landmarks):
    if hand_landmarks:
        # Use the index finger tip for game control
        index_tip = hand_landmarks.landmark[mp_hands.HandLandmark.INDEX_FINGER_TIP]
        hand_position["x"] = index_tip.x
        hand_position["y"] = index_tip.y
        hand_position["z"] = index_tip.z
        hand_position["visible"] = True
    else:
        hand_position["visible"] = False

# --- FRAME GENERATION ---
frame_skip = 0  # Skip every other frame to reduce processing

# --- PRESENTATION UTILS ---

def allowed_presentation_file(filename):
    """Check if the uploaded file has an allowed extension."""
    ALLOWED_EXTENSIONS = {'ppt', 'pptx'}
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def convert_pptx_to_images(pptx_path, output_dir):
    # Last-resort fallback: use python-pptx to count slides and generate placeholder PNGs.
    # NOTE: python-pptx does not render slide contents.
    from pptx import Presentation
    from PIL import ImageDraw
    prs = Presentation(pptx_path)
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
    slide_imgs = []
    for idx, slide in enumerate(prs.slides, 1):
        # Render slide to image using PIL (blank white background)
        width = prs.slide_width // 9525  # EMU to px
        height = prs.slide_height // 9525
        img = Image.new("RGB", (width, height), "white")
        draw = ImageDraw.Draw(img)
        msg1 = f"Slide {idx}"
        msg2 = "(Preview placeholder - install PowerPoint or LibreOffice to render slide content)"
        draw.text((40, 40), msg1, fill=(0, 0, 0))
        draw.text((40, 90), msg2, fill=(0, 0, 0))
        img_path = os.path.join(output_dir, f"slide_{idx}.png")
        img.save(img_path)
        slide_imgs.append(img_path)
    return len(slide_imgs)

def find_libreoffice():
    """Find LibreOffice executable path."""
    # Common LibreOffice paths on Windows
    possible_paths = [
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
        r"C:\Program Files\LibreOffice 7\program\soffice.exe",
        r"C:\Program Files\LibreOffice 6\program\soffice.exe",
        r"C:\Program Files\LibreOffice 24\program\soffice.exe",
        r"C:\Program Files\LibreOffice 25\program\soffice.exe",
    ]
    
    for path in possible_paths:
        if os.path.exists(path):
            return path
    
    # Try to find via PATH
    import shutil as sh
    lo_path = sh.which("soffice")
    if lo_path:
        return lo_path
    
    return None

def convert_ppt_to_images_powerpoint(ppt_path, output_dir):
    """Use PowerPoint COM automation to convert PPT/PPTX to PNG images (Windows only)."""
    try:
        import comtypes.client
    except ImportError as e:
        import sys
        raise ImportError(
            "comtypes is not available in the Python environment running the server. "
            f"Python executable: {sys.executable}. "
            "Install with: pip install comtypes (in that same environment)."
        ) from e
    
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
    
    print(f"[Presentation] Using PowerPoint COM automation")
    
    # Convert to absolute path
    ppt_path = os.path.abspath(ppt_path)
    output_dir = os.path.abspath(output_dir)
    
    try:
        powerpoint = comtypes.client.CreateObject("PowerPoint.Application")
    except Exception as e:
        # Common root cause: Microsoft PowerPoint is not installed (or COM registration is broken).
        raise RuntimeError(
            "Failed to start PowerPoint COM automation. Make sure Microsoft PowerPoint (desktop) is installed. "
            f"Original error: {e}"
        ) from e
    powerpoint.Visible = 1
    
    try:
        presentation = powerpoint.Presentations.Open(ppt_path, WithWindow=False)
        
        # Export each slide as PNG
        slide_count = presentation.Slides.Count
        print(f"[Presentation] Found {slide_count} slides")
        
        for i in range(1, slide_count + 1):
            slide = presentation.Slides(i)
            output_path = os.path.join(output_dir, f"slide_{i}.png")
            slide.Export(output_path, "PNG", 1920, 1080)  # Export at HD resolution
            print(f"[Presentation] Exported slide {i}")
        
        presentation.Close()
        return slide_count
        
    finally:
        powerpoint.Quit()

def convert_ppt_to_images_libreoffice(ppt_path, output_dir):
    """Use LibreOffice headless to convert PPT/PPTX to PNG images."""
    import subprocess
    
    # Find LibreOffice
    libreoffice_path = find_libreoffice()
    if not libreoffice_path:
        raise FileNotFoundError("LibreOffice not found. Please install LibreOffice.")
    
    print(f"[Presentation] Using LibreOffice: {libreoffice_path}")
    
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
    
    # Convert PPTX to PDF first (more reliable)
    pdf_output = os.path.join(output_dir, "temp.pdf")
    cmd_pdf = [
        libreoffice_path,
        "--headless",
        "--convert-to", "pdf",
        "--outdir", output_dir,
        ppt_path
    ]
    
    print(f"[Presentation] Converting to PDF: {' '.join(cmd_pdf)}")
    result = subprocess.run(cmd_pdf, capture_output=True, text=True, timeout=60)
    
    if result.returncode != 0:
        print(f"[Presentation] PDF conversion failed: {result.stderr}")
        raise RuntimeError(f"LibreOffice conversion failed: {result.stderr}")
    
    # Find generated PDF
    pdf_files = [f for f in os.listdir(output_dir) if f.endswith(".pdf")]
    if not pdf_files:
        raise RuntimeError("No PDF generated by LibreOffice")
    
    pdf_path = os.path.join(output_dir, pdf_files[0])
    
    # Convert PDF to PNG using LibreOffice or ImageMagick
    try:
        # Try using pdf2image (if available)
        from pdf2image import convert_from_path
        images = convert_from_path(pdf_path, dpi=150)
        
        for idx, image in enumerate(images, 1):
            img_path = os.path.join(output_dir, f"slide_{idx}.png")
            image.save(img_path, "PNG")
        
        # Cleanup PDF
        os.remove(pdf_path)
        
        print(f"[Presentation] Generated {len(images)} slides")
        return len(images)
    except ImportError:
        print("[Presentation] pdf2image not available, using alternative method")
        # Fallback: use PIL to convert PDF pages
        # This is a simplified fallback - for production, install pdf2image
        os.remove(pdf_path)
        raise ImportError("pdf2image required for PDF conversion. Install: pip install pdf2image")

def generate_frames():
    """MJPEG stream with MediaPipe visualization (reads from shared state)."""
    while True:
        try:
            # Update shared state from MediaPipe worker
            update_shared_state()
            
            # Get processed frame from MediaPipe worker
            results, frame = mediapipe_worker.get_results()
            
            if frame is None or not camera_stream.active:
                frame = np.zeros((480, 640, 3), dtype=np.uint8)
                if camera_stream.initializing:
                    cv2.putText(frame, "INITIALIZING CAMERA...", (120, 200), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 255), 2)
                    cv2.putText(frame, "Please wait...", (200, 240), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
                elif camera_stream.error:
                    cv2.putText(frame, "CAMERA ERROR", (180, 200), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
                    cv2.putText(frame, str(camera_stream.error)[:50], (50, 240), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
                else:
                    cv2.putText(frame, "CAMERA IS OFF", (150, 200), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
                    cv2.putText(frame, "Click 'Start Camera' to begin", (100, 240), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
            else:
                # Draw hand landmarks from shared results
                if results and results.multi_hand_landmarks:
                    for hand_landmarks in results.multi_hand_landmarks:
                        mp_drawing.draw_landmarks(frame, hand_landmarks, mp_hands.HAND_CONNECTIONS)
                    
                    # Display gesture
                    with state_lock:
                        current_gesture = shared_state["gesture"]
                    
                    gesture_names = {
                        "one_finger_up": "One Finger Up",
                        "two_fingers_up": "Two Fingers Up",
                        "three_fingers_up": "Three Fingers Up",
                        "pinky_finger_up": "Pinky Finger Up",
                        "thumbs_up": "Thumbs Up",
                        "fist": "Fist",
                        "open_palm": "Open Palm",
                        "unknown": "Unknown"
                    }
                    
                    display_text = gesture_names.get(current_gesture, "Unknown") if current_gesture else "Unknown"
                    cv2.putText(frame, f"Gesture: {display_text}", (10, 70), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 0, 0), 2)
                    cv2.putText(frame, "MediaPipe: HAND DETECTED", (10, 110), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 0, 0), 2)
                else:
                    cv2.putText(frame, "No Hands Detected", (10, 70), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
                    cv2.putText(frame, "MediaPipe: NO HANDS", (10, 110), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
        except Exception as e:
            print(f"[generate_frames] Error: {e}")
            frame = np.zeros((480, 640, 3), dtype=np.uint8)
            cv2.putText(frame, "STREAM ERROR", (180, 240), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
        
        # Add timestamp
        cv2.putText(frame, f"Time: {time.strftime('%H:%M:%S')}", (10, 460), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        
        # Encode and yield
        try:
            ret, buffer = cv2.imencode('.jpg', frame, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
            if ret:
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
        except Exception as e:
            print(f"Encoding error: {e}")
        
        time.sleep(0.033)  # 30 FPS


def generate_snake_frames():
    """MJPEG stream for Snake game (uses shared camera and MediaPipe state)."""
    while True:
        success, frame = camera_stream.read()
        
        if not success or frame is None or not camera_stream.active:
            frame = np.zeros((480, 640, 3), dtype=np.uint8)
            cv2.putText(frame, "CAMERA IS OFF", (150, 220), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
            cv2.putText(frame, "Start camera to play Snake", (80, 260), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        else:
            frame = cv2.flip(frame, 1)
            
            # Get hand position from shared state
            index_tip_pixel = None
            with state_lock:
                if shared_state["hand_position"]["visible"]:
                    h, w, _ = frame.shape
                    cx = int(shared_state["hand_position"]["x"] * w)
                    cy = int(shared_state["hand_position"]["y"] * h)
                    index_tip_pixel = (cx, cy)
            
            # Update snake game
            with snake_lock:
                frame = snake_game.update(frame, index_tip_pixel)
        
        cv2.putText(frame, "Snake Game", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2)
        
        try:
            ret, buffer = cv2.imencode('.jpg', frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
            if ret:
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
        except Exception as e:
            print(f"Snake encoding error: {e}")
        
        time.sleep(0.033)  # 30 FPS


def generate_fruit_frames():
    """MJPEG stream for Fruit Ninja (uses shared camera and MediaPipe state)."""
    while True:
        success, frame = camera_stream.read()
        
        if not success or frame is None or not camera_stream.active:
            frame = np.zeros((480, 640, 3), dtype=np.uint8)
            cv2.putText(frame, "CAMERA IS OFF", (150, 220), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
            cv2.putText(frame, "Start camera to play Fruit Ninja", (40, 260), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        else:
            frame = cv2.flip(frame, 1)
            
            # Get hand position from shared state
            index_tip_pixel = None
            with state_lock:
                if shared_state["hand_position"]["visible"]:
                    h, w, _ = frame.shape
                    cx = int(shared_state["hand_position"]["x"] * w)
                    cy = int(shared_state["hand_position"]["y"] * h)
                    index_tip_pixel = (cx, cy)
            
            # Update fruit game
            with fruit_lock:
                frame = fruit_game.update(frame, index_tip_pixel, time.time())
        
        cv2.putText(frame, "Fruit Ninja", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2)
        
        try:
            ret, buffer = cv2.imencode('.jpg', frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
            if ret:
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
        except Exception as e:
            print(f"Fruit encoding error: {e}")
        
        time.sleep(0.033)  # 30 FPS

def generate_dino_frames():
    """MJPEG stream for Dino Run (uses shared camera and MediaPipe state)."""
    while True:
        success, frame = camera_stream.read()
        
        if not success or frame is None or not camera_stream.active:
            frame = np.zeros((480, 640, 3), dtype=np.uint8)
            cv2.putText(frame, "CAMERA IS OFF", (150, 220), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
            cv2.putText(frame, "Start camera to play Dino Run", (60, 260), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        else:
            frame = cv2.flip(frame, 1)
            
            # Get jump from open_palm gesture
            jump_trigger = False
            with state_lock:
                jump_trigger = (shared_state["gesture"] == "open_palm")
            
            # Update dino game
            with dino_lock:
                frame = dino_game.update(frame, jump_trigger, time.time())
        
        cv2.putText(frame, "Dino Run - Open Palm to Jump", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        
        try:
            ret, buffer = cv2.imencode('.jpg', frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
            if ret:
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
        except Exception as e:
            print(f"Dino encoding error: {e}")
        
        time.sleep(0.033)  # 30 FPS

def generate_pong_frames():
    """MJPEG stream for Pong Game (uses shared camera and MediaPipe state)."""
    while True:
        success, frame = camera_stream.read()
        
        if not success or frame is None or not camera_stream.active:
            frame = np.zeros((480, 640, 3), dtype=np.uint8)
            cv2.putText(frame, "CAMERA IS OFF", (150, 220), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
            cv2.putText(frame, "Start camera to play Pong", (80, 260), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        else:
            frame = cv2.flip(frame, 1)
            
            # Get hand Y position for paddle control
            hand_y_normalized = None
            with state_lock:
                if shared_state["hand_position"]["visible"]:
                    hand_y_normalized = shared_state["hand_position"]["y"]
            
            # Update Pong game
            with pong_lock:
                frame = pong_game.update(frame, hand_y_normalized)
        
        cv2.putText(frame, "Alone Forever Pong", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        
        try:
            ret, buffer = cv2.imencode('.jpg', frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
            if ret:
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
        except Exception as e:
            print(f"Pong encoding error: {e}")
        
        time.sleep(0.033)  # 30 FPS

# --- FLASK ROUTES ---

# --- PRESENTATION UPLOAD & STATE ---
@app.route('/upload_presentation', methods=['POST'])
@firebase_auth_required
def upload_presentation():
    if 'presentation' not in request.files:
        return jsonify(success=False, error="No file part"), 400
    file = request.files['presentation']
    if file.filename == '':
        return jsonify(success=False, error="No selected file"), 400
    if not allowed_presentation_file(file.filename):
        return jsonify(success=False, error="Invalid file type"), 400

    session_id = str(uuid.uuid4())
    upload_dir = os.path.join('uploads', 'presentations')
    static_dir = os.path.join('static', 'presentation_slides', session_id)
    if not os.path.exists(upload_dir):
        os.makedirs(upload_dir)
    if not os.path.exists(static_dir):
        os.makedirs(static_dir)

    filename = secure_filename(file.filename)
    upload_path = os.path.join(upload_dir, f"{session_id}_{filename}")
    file.save(upload_path)

    # Try PowerPoint COM automation first (Windows), then LibreOffice
    conversion_error = None
    total_slides = 0
    
    # Method 1: Try PowerPoint COM (best quality, Windows only)
    try:
        print("[Presentation] Attempting PowerPoint COM conversion...")
        total_slides = convert_ppt_to_images_powerpoint(upload_path, static_dir)
        
        # Validate that slides were actually generated
        slide_files = [f for f in os.listdir(static_dir) if f.startswith("slide_") and f.endswith(".png")]
        if len(slide_files) > 0:
            print(f"✅ [Presentation] PowerPoint COM: Successfully converted {total_slides} slides")
            conversion_method = "powerpoint_com"
        else:
            raise RuntimeError("No slides generated by PowerPoint COM")
            
    except Exception as e:
        print(f"⚠ PowerPoint COM failed: {e}")
        conversion_error = str(e)
        
        # Method 2: Try LibreOffice conversion
        try:
            print("[Presentation] Attempting LibreOffice conversion...")
            total_slides = convert_ppt_to_images_libreoffice(upload_path, static_dir)
            
            # Validate that slides were actually generated
            slide_files = [f for f in os.listdir(static_dir) if f.startswith("slide_") and f.endswith(".png")]
            if len(slide_files) == 0:
                raise RuntimeError("No slides generated by LibreOffice")
            
            print(f"✅ [Presentation] LibreOffice: Successfully converted {total_slides} slides")
            conversion_method = "libreoffice"
            
        except Exception as e2:
            print(f"❌ LibreOffice conversion also failed: {e2}")
            print("📌 To fix: Install one of the following:")
            print("   Option 1 - PowerPoint (Windows): Install Microsoft PowerPoint and run: pip install comtypes")
            print("   Option 2 - LibreOffice: https://www.libreoffice.org/download/ + pip install pdf2image")
            print("   - Poppler (for pdf2image): Download from https://github.com/oschwartz10612/poppler-windows/releases/")

            # Last resort (PPTX only): generate placeholder slides so the app can still run a demo.
            ext = os.path.splitext(upload_path)[1].lower()
            if ext == ".pptx":
                try:
                    print("[Presentation] Falling back to PPTX placeholder preview...")
                    total_slides = convert_pptx_to_images(upload_path, static_dir)
                    if total_slides <= 0:
                        raise RuntimeError("Placeholder conversion produced no slides")
                    slide_urls = [f"/presentation_slide_url/{session_id}/slide_{i}.png" for i in range(1, total_slides + 1)]
                    return jsonify(
                        success=True,
                        total_slides=total_slides,
                        session_id=session_id,
                        slide_urls=slide_urls,
                        warning="Using placeholder slide previews because no converter is installed. Install PowerPoint or LibreOffice for real slide rendering.",
                        details={
                            "powerpoint_error": conversion_error,
                            "libreoffice_error": str(e2),
                        },
                    )
                except Exception as e3:
                    print(f"❌ Placeholder PPTX fallback failed: {e3}")
            
            # Return error with both failure reasons
            return jsonify(
                success=False, 
                error="Presentation conversion failed. No compatible converter found.",
                details={
                    "powerpoint_error": conversion_error,
                    "libreoffice_error": str(e2),
                    "solution": "Install Microsoft PowerPoint OR LibreOffice with pdf2image and Poppler"
                }
            ), 500

    # Build slide URLs using the new route
    slide_urls = [f"/presentation_slide_url/{session_id}/slide_{i}.png" for i in range(1, total_slides + 1)]

    # Clean up old session if any
    if presentation_state.get("session_id"):
        old_dir = os.path.join('static', 'presentation_slides', presentation_state["session_id"])
        if os.path.exists(old_dir):
            shutil.rmtree(old_dir)

    presentation_state["active"] = False
    presentation_state["current_slide"] = 1
    presentation_state["total_slides"] = total_slides
    presentation_state["session_id"] = session_id

    return jsonify(success=True, total_slides=total_slides, session_id=session_id, slide_urls=slide_urls)

@app.route('/presentation_state')
@firebase_auth_required
def get_presentation_state():
    return jsonify(presentation_state)

@app.route('/presentation_slide/<session_id>/<int:slide_num>')
def get_presentation_slide(session_id, slide_num):
    # No auth required - <img> tags can't send headers, UUID provides security
    static_dir = os.path.join('static', 'presentation_slides', session_id)
    img_path = os.path.join(static_dir, f"slide_{slide_num}.png")
    if not os.path.exists(img_path):
        print(f"[Presentation] Slide {slide_num} not found in {static_dir}")
        return "Not found", 404
    return send_from_directory(static_dir, f"slide_{slide_num}.png")

@app.route('/presentation_action', methods=['POST'])
@firebase_auth_required
def presentation_action():
    data = request.get_json(force=True)
    action = data.get('action')
    if not presentation_state["session_id"]:
        return jsonify(success=False, error="No presentation loaded")
    if action == "toggle":
        presentation_state["active"] = not presentation_state["active"]
    elif action == "next" and presentation_state["active"]:
        presentation_state["current_slide"] = min(presentation_state["current_slide"] + 1, presentation_state["total_slides"])
    elif action == "prev" and presentation_state["active"]:
        presentation_state["current_slide"] = max(1, presentation_state["current_slide"] - 1)
    # Clamp slide
    presentation_state["current_slide"] = max(1, min(presentation_state["current_slide"], presentation_state["total_slides"]))
    return jsonify(success=True, state=presentation_state)
@app.route('/')
def index():
    try:
        index_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'index.html')
        with open(index_path, 'r', encoding='utf-8') as f:
            return f.read()
    except FileNotFoundError:
        return "index.html not found", 404

@app.route('/video_feed')
def video_feed():
    """MJPEG video stream - no auth required as img tags can't send headers."""
    return Response(generate_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')


@app.route('/snake_feed')
def snake_feed():
    """MJPEG stream of camera frames with snake overlay - no auth required."""
    return Response(generate_snake_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')


@app.route('/fruit_feed')
def fruit_feed():
    """MJPEG stream of camera frames with Fruit Ninja overlay - no auth required."""
    return Response(generate_fruit_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')


@app.route('/dino_feed')
def dino_feed():
    """MJPEG stream of camera frames with Dino Run overlay - no auth required."""
    return Response(generate_dino_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/pong_feed')
def pong_feed():
    """MJPEG stream of camera frames with Pong Game overlay - no auth required."""
    return Response(generate_pong_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')


@firebase_auth_required
def dino_state():
    try:
        with dino_lock:
            state = dino_game.get_state()
        return jsonify(state)
    except Exception as e:
        print(f"Dino state error: {str(e)}")
        return jsonify(score=0, gameOver=False), 500

# ==================================================
# SECTION 10: GESTURE & STATE API ENDPOINTS
# Purpose:Provide real-time gesture and hand tracking data to frontend
# How frontend uses this:
# 1. JavaScript polls these endpoints every 50-100ms
# 2. Receives latest gesture and hand position
# 3. Updates UI and game logic accordingly
# Data flow: MediaPipe → Shared State → API → Frontend
# ==================================================

# --------------------------------------------------
# ROUTE: /get_gesture
# Purpose: Return current detected gesture
# Output: JSON with gesture name ("one_finger_up", "fist", etc.)
# Used by: Games and presentation mode for control
# --------------------------------------------------
@app.route('/get_gesture')
@firebase_auth_required
def get_gesture():
    """Return the last detected gesture from shared state."""
    return jsonify(gesture=gesture_state["last_gesture"])

# --------------------------------------------------
# ROUTE: /gesture_debug
# Purpose: Diagnostic endpoint for debugging gesture detection
# Output: Complete system status (camera, MediaPipe, gesture, timing)
# Used by: Developers for troubleshooting
# --------------------------------------------------
@app.route('/gesture_debug')
@firebase_auth_required
def gesture_debug():
    """Debug endpoint to check camera and gesture detection status."""
    with state_lock:  # Thread-safe access to shared state
        debug_info = {
            "camera_active": camera_stream.active,  # Is camera running?
            "mediapipe_active": mediapipe_worker.active,  # Is ML processing active?
            "last_gesture": gesture_state["last_gesture"],  # Last detected gesture
            "hand_visible": hand_position["visible"],  # Is hand detected?
            "gesture_time_ago": time.time() - gesture_state.get("last_gesture_time", 0),  # Time since last gesture
            "camera_error": camera_stream.error,  # Any camera errors?
            "results_available": mediapipe_worker.results is not None  # ML results available?
        }
    return jsonify(debug_info)

# --------------------------------------------------
# ROUTE: /get_hand_position
# Purpose: Return raw hand position coordinates (index finger tip)
# Output: JSON with x, y, z coordinates (normalized 0-1) and visibility flag
# Used by: Games for hand tracking (Snake, Fruit Ninja, Pong)
# --------------------------------------------------
@app.route('/get_hand_position')
@firebase_auth_required
def get_hand_position():
    """Return index finger tip position for game control."""
    return jsonify(hand_position)

# --------------------------------------------------
# ROUTE: /get_pen_position
# Purpose: Return smoothed/stabilized pen position for whiteboard
# Output: JSON with smoothed x, y coordinates and pen_down state
# Used by: Whiteboard mode for drawing
# Note: Position is stabilized using EMA filter to reduce jitter
# --------------------------------------------------
@app.route('/get_pen_position')
@firebase_auth_required
def get_pen_position():
    """Get stabilized pen position for whiteboard drawing."""
    with state_lock:
        return jsonify(shared_state["smoothed_pen"])

# --------------------------------------------------
# ROUTE: /get_whiteboard_state
# Purpose: Return complete whiteboard state (action + stroke size + pen position)
# Output: JSON with action, stroke_size, pen coordinates, hand position
# Used by: Whiteboard mode for real-time drawing and control
# Actions: "draw", "erase", "color_change", "clear_canvas", None
# --------------------------------------------------
@app.route('/get_whiteboard_state')
@firebase_auth_required
def get_whiteboard_state():
    """Get complete whiteboard state including action, stroke size, and pen position."""
    with state_lock:  # Thread-safe access
        return jsonify({
            "action": shared_state["whiteboard"]["action"],  # Current action (draw/erase/etc)
            "stroke_size": shared_state["whiteboard"]["stroke_size"],  # Brush size (3, 8, or 15)
            "pen": shared_state["smoothed_pen"],  # Smoothed pen coordinates
            "hand_position": shared_state["hand_position"]  # Raw hand position
        })

# --------------------------------------------------
# ROUTE: /set_stroke_size/<size>
# Purpose: Manually set whiteboard stroke size
# Input: size (int) - must be 3, 8, or 15
# Method: POST
# Used by: Whiteboard UI dropdown for user-controlled brush size
# --------------------------------------------------
@app.route('/set_stroke_size/<int:size>', methods=['POST'])
@firebase_auth_required
def set_stroke_size(size):
    """Set stroke size manually from dropdown selection."""
    if whiteboard_mode.set_stroke_size(size):  # Validate size is allowed (3, 8, 15)
        with state_lock:
            shared_state["whiteboard"]["stroke_size"] = size
        return jsonify({"success": True, "stroke_size": size})
    return jsonify({"success": False, "error": "Invalid stroke size"}), 400

# --------------------------------------------------
# ROUTE: /game_action/<game_name>
# Purpose: Generic endpoint for game gesture control
# Input: game_name (string) - name of the game
# Output: Current gesture and hand position
# Note: Legacy endpoint - Games now use specific endpoints
# --------------------------------------------------
@app.route('/game_action/<game_name>')
@firebase_auth_required
def game_action(game_name):
    """Return current gesture and position for game control."""
    gesture = gesture_state["last_gesture"]
    return jsonify(game=game_name, gesture=gesture, position=hand_position)

# ==================================================
# SECTION 11: AUTHENTICATION ENDPOINTS
# Purpose: Handle user login/logout (legacy - now using Firebase)
# Note: These are backup endpoints, Firebase handles main auth
# ==================================================

# --------------------------------------------------
# ROUTE: /login
# Purpose: Legacy login endpoint (for fallback authentication)
# Method: POST
# Input: email, password (form or JSON)
# Output: success/failure with message
# Note: Uses in-memory user dict (not for production)
# --------------------------------------------------
@app.route('/login', methods=['POST'])
def login():
    """Legacy login endpoint for fallback authentication."""
    try:
        # Get JSON data if sent as JSON
        if request.is_json:
            data = request.get_json()
            email = data.get('email')
            password = data.get('password')
        else:
            # Get form data
            email = request.form.get('email')
            password = request.form.get('password')
        
        if not email or not password:
            return jsonify(success=False, message="Email and password are required"), 400
        
        # Find user by email
        user = users.get(email)
        
        if user and check_password_hash(user['password'], password):
            session['user_id'] = user['id']
            session['email'] = email
            # Make session permanent
            session.permanent = True
            return jsonify(success=True, message="Login successful")
        else:
            return jsonify(success=False, message="Invalid credentials"), 401
    except Exception as e:
        print(f"Login error: {str(e)}")
        return jsonify(success=False, message="An error occurred during login"), 500

@app.route('/register', methods=['POST'])
def register():
    try:
        # Get JSON data if sent as JSON
        if request.is_json:
            data = request.get_json()
            email = data.get('email')
            password = data.get('password')
        else:
            # Get form data
            email = request.form.get('email')
            password = request.form.get('password')
        
        if not email or not password:
            return jsonify(success=False, message="Email and password are required"), 400
        
        if email in users:
            return jsonify(success=False, message="Email already exists"), 400
        
        if len(password) < 6:
            return jsonify(success=False, message="Password must be at least 6 characters"), 400
        
        # Create new user
        users[email] = {
            "password": generate_password_hash(password),
            "id": str(len(users) + 1)
        }
        
        session['user_id'] = users[email]['id']
        session['email'] = email
        # Make session permanent
        session.permanent = True
        return jsonify(success=True, message="Registration successful")
    except Exception as e:
        print(f"Registration error: {str(e)}")
        return jsonify(success=False, message="An error occurred during registration"), 500

@app.route('/logout', methods=['POST'])
def logout():
    try:
        session.clear()
        return jsonify(success=True, message="Logged out successfully")
    except Exception as e:
        print(f"Logout error: {str(e)}")
        return jsonify(success=False, message="An error occurred during logout"), 500

@app.route('/check_auth')
def check_auth():
    try:
        if 'user_id' in session:
            return jsonify(authenticated=True, email=session.get('email'))
        return jsonify(authenticated=False)
    except Exception as e:
        print(f"Auth check error: {str(e)}")
        return jsonify(authenticated=False)

# --- GAME RESTART ROUTES ---
@app.route('/restart_game/<game_name>', methods=['POST'])
@firebase_auth_required
def restart_game(game_name):
    """Restart a game by name."""
    try:
        if game_name == 'snake':
            with snake_lock:
                snake_game.reset()
            return jsonify(success=True, message="Snake game restarted")
        elif game_name == 'fruit':
            with fruit_lock:
                fruit_game.reset()
            return jsonify(success=True, message="Fruit Ninja restarted")
        elif game_name == 'dino':
            with dino_lock:
                dino_game.reset()
            return jsonify(success=True, message="Dino Run restarted")
        else:
            return jsonify(success=False, error="Unknown game"), 400
    except Exception as e:
        print(f"Game restart error: {e}")
        return jsonify(success=False, error=str(e)), 500

# Legacy endpoints for backward compatibility
@app.route('/snake_reset', methods=['POST'])
@firebase_auth_required
def snake_reset():
    """Reset Snake game (legacy endpoint)."""
    try:
        with snake_lock:
            snake_game.reset()
        return jsonify(success=True, message="Snake game reset")
    except Exception as e:
        print(f"Snake reset error: {e}")
        return jsonify(success=False, error=str(e)), 500

@app.route('/snake_state')
@firebase_auth_required
def snake_state():
    """Get current Snake game state."""
    try:
        with snake_lock:
            state = {
                'score': snake_game.score,
                'game_over': snake_game.game_over,
                'snake_length': len(snake_game.snake)
            }
        return jsonify(state)
    except Exception as e:
        print(f"Snake state error: {e}")
        return jsonify(success=False, error=str(e)), 500

@app.route('/dino_state')
@firebase_auth_required
def dino_state():
    """Get current Dino Run game state."""
    try:
        with dino_lock:
            state = {
                'score': dino_game.score,
                'game_over': dino_game.game_over
            }
        return jsonify(state)
    except Exception as e:
        print(f"Dino state error: {e}")
        return jsonify(success=False, error=str(e)), 500

@app.route('/fruit_state')
@firebase_auth_required
def fruit_state():
    """Get current Fruit Ninja game state."""
    try:
        with fruit_lock:
            state = {
                'score': fruit_game.score,
                'game_over': fruit_game.game_over,
                'lives': fruit_game.lives
            }
        return jsonify(state)
    except Exception as e:
        print(f"Fruit state error: {e}")
        return jsonify(success=False, error=str(e)), 500

@app.route('/fruit_reset', methods=['POST'])
@firebase_auth_required
def fruit_reset():
    """Reset Fruit Ninja game (legacy endpoint)."""
    try:
        with fruit_lock:
            fruit_game.reset()
        return jsonify(success=True, message="Fruit Ninja reset")
    except Exception as e:
        print(f"Fruit reset error: {e}")
        return jsonify(success=False, error=str(e)), 500

@app.route('/dino_reset', methods=['POST'])
@firebase_auth_required
def dino_reset():
    """Reset Dino Run game (legacy endpoint)."""
    try:
        with dino_lock:
            dino_game.reset()
        return jsonify(success=True, message="Dino Run reset")
    except Exception as e:
        print(f"Dino reset error: {e}")
        return jsonify(success=False, error=str(e)), 500

@app.route('/pong_reset', methods=['POST'])
@firebase_auth_required
def pong_reset():
    """Reset Pong game."""
    try:
        with pong_lock:
            pong_game.reset()
        return jsonify(success=True, message="Pong game reset")
    except Exception as e:
        print(f"Pong reset error: {e}")
        return jsonify(success=False, error=str(e)), 500

@app.route('/pong_state')
@firebase_auth_required
def pong_state():
    """Get current Pong game state."""
    try:
        with pong_lock:
            state = pong_game.get_state()
        return jsonify(state)
    except Exception as e:
        print(f"Pong state error: {str(e)}")
        return jsonify(score=0, gameOver=False), 500

# --- CAMERA CONTROL ROUTES ---
@app.route('/camera_status')
@firebase_auth_required
def camera_status():
    status = {
        'active': camera_stream.active, 
        'requested': camera_stream.requested, 
        'error': camera_stream.error,
        'initializing': camera_stream.initializing
    }
    # Only log when there are changes or errors
    if camera_stream.error or camera_stream.initializing:
        print(f"[Camera Status] {status}")
    return jsonify(**status)

@app.route('/start_camera', methods=['POST'])
@firebase_auth_required
def start_camera():
    global camera_initializing, camera_active, camera_error
    
    # Check if camera is already initializing
    if camera_stream.initializing or camera_initializing:
        return jsonify(success=False, error="Camera is already initializing")
    
    # Check if camera is already active
    if camera_stream.active:
        camera_active = True
        return jsonify(success=True, message="Camera is already active")
    
    # Start camera initialization
    print("[Camera] Starting camera initialization...")
    init_thread = threading.Thread(target=initialize_camera)
    init_thread.daemon = True
    init_thread.start()
    return jsonify(success=True, message="Camera initialization started")

@app.route('/stop_camera', methods=['POST'])
@firebase_auth_required
def stop_camera():
    release_camera()
    return jsonify(success=True, message="Camera stopped successfully")

@app.route('/restart_camera', methods=['POST'])
@firebase_auth_required
def restart_camera():
    release_camera()
    time.sleep(1)  # Give time for resources to be released
    # Start camera initialization in a separate thread
    init_thread = threading.Thread(target=initialize_camera)
    init_thread.daemon = True
    init_thread.start()
    return jsonify(success=True, message="Camera restart started")

# --- CLEANUP ON APP SHUTDOWN ---
@app.teardown_appcontext
def cleanup(error):
    if error:
        app.logger.error(f"Error: {error}")

# Don't initialize camera on startup
# initialize_camera()  # REMOVED

if __name__ == '__main__':
    # Log mediapipe package location for verification
    try:
        import mediapipe
        print(f"[MediaPipe] mediapipe.__file__ = {mediapipe.__file__}")
    except Exception as e:
        print(f"[MediaPipe] Could not log mediapipe.__file__: {e}")
    try:
        app.run(debug=True, use_reloader=False, host='0.0.0.0', port=5000)
    finally:
        release_camera()