# ==============================================================================
# SNAKE GAME MODULE
# ==============================================================================
# Purpose: Classic Snake game controlled by hand gestures
# How it works:
# 1. Snake head follows index finger tip position
# 2. Snake body grows when eating food (donuts)
# 3. Game ends on self-collision
# 4. All game logic runs on server side (backend)
# 5. Rendered directly on OpenCV video frames
#
# GAME MECHANICS:
# - Head position: Tracks index finger tip in real-time
# - Body: Series of connected points forming a continuous line
# - Food: Random position, collision detected by distance
# - Scoring: +1 point per food eaten, body grows longer
# - Game Over: When snake head collides with its own body
#
# TECHNICAL APPROACH:
# - Uses segment-based rendering (not grid-based)
# - Continuous movement (not step-based like classic Snake)
# - Collision detection using Euclidean distance
# - Dynamic body length management with trim algorithm
# ==============================================================================

import cv2  # OpenCV - For drawing game graphics on video frames
import numpy as np  # NumPy - For array operations
import random  # Random - For food position generation
from typing import Optional, Tuple  # Type hints for better code documentation


# --------------------------------------------------
# CLASS: SnakeGame
# Purpose: Server-side snake game logic and rendering
# Architecture: Game state is maintained on backend, rendering happens on video frames
# Input: Index finger tip pixel coordinates from MediaPipe
# Output: Video frame with game overlay (snake, food, HUD)
# --------------------------------------------------
class SnakeGame:
    """
    Server-side snake game drawn on OpenCV frames.
    
    The snake head follows the provided (x, y) pixel coordinate from index fingertip.
    Game state (snake body, score, food position) is independent of camera.
    We draw overlays on the incoming frame in the update() method.
    
    Design Philosophy:
    - No frontend JavaScript game logic - all runs on backend
    - Smooth continuous movement (not grid-based)
    - Real-time hand tracking for natural control
    """

    # --------------------------------------------------
    # METHOD: __init__
    # Purpose: Initialize game state and load assets
    # Input: food_image_path (optional) - path to donut image
    # --------------------------------------------------
    def __init__(self, food_image_path: Optional[str] = None):
        # Snake body representation
        self.points = []  # List of (x, y) points forming snake body (head is last element)
        self.lengths = []  # Length of each segment between consecutive points
        self.current_length = 0.0  # Total snake body length in pixels
        self.allowed_length = 200.0  # Maximum allowed length (grows when eating food)
        self.previous_head: Optional[Tuple[int, int]] = None  # Previous head position for movement calculation

        # Food state
        self.food_point: Tuple[int, int] = (0, 0)  # Food position (x, y) in pixels
        self.food_size = 40  # Food collision radius in pixels
        self.food_image = None  # Loaded food image (donut)

        # Game state variables
        self.score = 0  # Player score (increments on food consumption)
        self.game_over = False  # Game over flag

        # Load food image if provided (donut graphic for visual appeal)
        if food_image_path:
            try:
                img = cv2.imread(food_image_path, cv2.IMREAD_UNCHANGED)  # Load with alpha channel
                if img is not None and img.size > 0:
                    self.food_image = img
            except Exception:
                self.food_image = None  # Fallback to circle if image fails to load

    # --- Public API ---
    
    # --------------------------------------------------
    # METHOD: reset
    # Purpose: Reset game to initial state (for restart functionality)
    # Called by: /restart_game API endpoint
    # --------------------------------------------------
    def reset(self):
        """Reset all game state to initial values for a new game."""
        self.points.clear()  # Clear snake body points
        self.lengths.clear()  # Clear segment lengths
        self.current_length = 0.0  # Reset total length
        self.allowed_length = 200.0  # Reset to starting length
        self.previous_head = None  # Clear previous position
        self.score = 0  # Reset score
        self.game_over = False  # Clear game over flag
        # food_point will be re-randomized on next update when we know frame size

    # --------------------------------------------------
    # METHOD: get_state
    # Purpose: Return current game state as JSON-serializable dict
    # Output: Dictionary with score and gameOver status
    # Used by: /snake_state API endpoint
    # --------------------------------------------------
    def get_state(self):
        """Return current game state for API response."""
        return {"score": int(self.score), "gameOver": bool(self.game_over)}

    # --------------------------------------------------
    # METHOD: update
    # Purpose: Main game loop - update state and render on frame
    # Input: 
    #   - frame: OpenCV video frame (numpy array)
    #   - head_pos: (x, y) pixel coordinates of index finger tip, or None
    # Output: Modified frame with game graphics overlaid
    # Called by: generate_snake_frames() at 30 FPS
    # Algorithm:
    # 1. Initialize food position if needed
    # 2. If game over: only render current state
    # 3. If hand detected: update snake head position
    # 4. Add new point to snake body
    # 5. Trim tail to maintain allowed length
    # 6. Check for self-collision
    # 7. Check for food collision
    # 8. Render all game elements
    # --------------------------------------------------
    def update(self, frame: np.ndarray, head_pos: Optional[Tuple[int, int]]):
        """
        Update snake state from current head_pos and draw on frame.
        
        head_pos: (x, y) pixel coordinates of index fingertip in the same
        coordinate space as the frame. If None, we only draw current state.
        """
        if frame is None:
            return frame

        h, w, _ = frame.shape  # Get frame dimensions

        # Initialize food position on first call (when we know frame size)
        if self.food_point == (0, 0):
            self._randomize_food(w, h)

        # If game over, only render game over screen
        if self.game_over:
            # Just draw existing snake/food and game over text
            self._draw_snake(frame)
            self._draw_food(frame)
            self._draw_hud(frame)
            self._draw_game_over(frame)
            return frame

        # Update game state if hand is detected
        if head_pos is not None:
            x, y = head_pos
            # Clamp coordinates to frame bounds (prevent out of bounds)
            x = max(0, min(w - 1, x))
            y = max(0, min(h - 1, y))
            current_head = (x, y)

            # Initialize snake on first detection
            if self.previous_head is None:
                self.previous_head = current_head
                self.points = [current_head]
                self.lengths = []
                self.current_length = 0.0
            else:
                # Calculate movement since last frame
                px, py = self.previous_head
                dx, dy = x - px, y - py
                segment_length = (dx ** 2 + dy ** 2) ** 0.5  # Euclidean distance

                # Only add new point if movement is significant (> 1 pixel)
                # This prevents adding too many points for small movements
                if segment_length > 1.0:
                    self.points.append(current_head)  # Add new head position
                    self.lengths.append(segment_length)  # Store segment length
                    self.current_length += segment_length  # Update total length
                    self.previous_head = current_head  # Update previous position

                    # Trim tail to maintain allowed length (keep snake from growing infinitely)
                    while self.lengths and self.current_length > self.allowed_length:
                        self.current_length -= self.lengths[0]  # Subtract oldest segment
                        self.lengths.pop(0)  # Remove oldest segment length
                        self.points.pop(0)  # Remove oldest point

                    # Self-collision detection (check if head touches body)
                    # Ignore last 10 points to prevent false positives near head
                    if len(self.points) > 10:
                        head_x, head_y = current_head
                        # Check distance to body points except the last 10
                        for pt in self.points[:-10]:
                            bx, by = pt
                            dist = ((head_x - bx) ** 2 + (head_y - by) ** 2) ** 0.5
                            if dist < 10:  # Collision threshold: 10 pixels
                                self.game_over = True
                                break

                    # Food collision detection (check if snake head touches food)
                    fx, fy = self.food_point
                    food_dist = ((x - fx) ** 2 + (y - fy) ** 2) ** 0.5  # Distance to food center
                    if food_dist < self.food_size:  # Within food radius
                        self.score += 1  # Increment score
                        self.allowed_length += 40  # Grow snake length
                        self._randomize_food(w, h)  # Spawn new food
        else:
            # No hand detected; just draw current snake/food without updating
            pass

        # Render all game elements on the frame
        self._draw_snake(frame)
        self._draw_food(frame)
        self._draw_hud(frame)

        return frame

    # --- Internal helper methods ---
    
    # --------------------------------------------------
    # METHOD: _randomize_food
    # Purpose: Generate new random food position
    # Input: frame_w, frame_h - frame dimensions
    # Algorithm: Random position with margin from edges
    # --------------------------------------------------
    def _randomize_food(self, frame_w: int, frame_h: int):
        """Generate new food position with margin from edges."""
        margin = 60  # Keep food away from edges (60 pixels)
        x_min, x_max = margin, max(margin + 1, frame_w - margin)
        y_min, y_max = margin, max(margin + 1, frame_h - margin)
        self.food_point = (
            random.randint(x_min, x_max - 1),  # Random X within bounds
            random.randint(y_min, y_max - 1),  # Random Y within bounds
        )

    # --------------------------------------------------
    # METHOD: _draw_snake
    # Purpose: Render snake body on frame
    # Algorithm: Draw lines between consecutive points
    # --------------------------------------------------
    def _draw_snake(self, frame: np.ndarray):
        """Draw snake body as connected line segments."""
        if len(self.points) < 2:
            # Only one point (head) - draw as circle
            if self.points:
                cv2.circle(frame, self.points[-1], 8, (0, 255, 0), cv2.FILLED)
            return

        # Draw body
        for i in range(1, len(self.points)):
            cv2.line(frame, self.points[i - 1], self.points[i], (0, 255, 0), 10)

        # Draw head
        head = self.points[-1]
        cv2.circle(frame, head, 12, (0, 0, 255), cv2.FILLED)

    def _draw_food(self, frame: np.ndarray):
        x, y = self.food_point
        size = self.food_size

        if self.food_image is not None and self.food_image.shape[2] == 4:
            fh, fw, _ = self.food_image.shape
            scale = size * 2 / max(fw, fh)
            new_w = int(fw * scale)
            new_h = int(fh * scale)
            food_resized = cv2.resize(self.food_image, (new_w, new_h), interpolation=cv2.INTER_AREA)
            fx = max(0, x - new_w // 2)
            fy = max(0, y - new_h // 2)
            fh, fw, _ = food_resized.shape
            h, w, _ = frame.shape
            if fx + fw > w:
                fx = max(0, w - fw)
            if fy + fh > h:
                fy = max(0, h - fh)

            roi = frame[fy:fy + fh, fx:fx + fw]
            alpha = food_resized[:, :, 3] / 255.0
            alpha = alpha[:, :, np.newaxis]
            rgb_food = food_resized[:, :, :3]
            roi[:] = (alpha * rgb_food + (1 - alpha) * roi).astype(np.uint8)
        else:
            # Fallback: draw a simple circle
            cv2.circle(frame, (x, y), size, (255, 255, 0), cv2.FILLED)

    def _draw_hud(self, frame: np.ndarray):
        cv2.rectangle(frame, (10, 10), (230, 60), (0, 0, 0), cv2.FILLED)
        cv2.putText(
            frame,
            f"Score: {self.score}",
            (20, 45),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 255, 255),
            2,
            cv2.LINE_AA,
        )

    def _draw_game_over(self, frame: np.ndarray):
        h, w, _ = frame.shape
        text = "Game Over - Raise hand & Reset"
        size, _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.8, 2)
        text_w, text_h = size
        x = (w - text_w) // 2
        y = h // 2
        cv2.rectangle(
            frame,
            (x - 20, y - text_h - 20),
            (x + text_w + 20, y + 20),
            (0, 0, 0),
            cv2.FILLED,
        )
        cv2.putText(
            frame,
            text,
            (x, y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 0, 255),
            2,
            cv2.LINE_AA,
        )
