import math
import threading
import time
from typing import Optional

# 判定参数（按实际使用场景微调即可）
EAR_THRESHOLD = 0.21        # 眼睛开合比低于该值视为闭眼
FATIGUE_SECONDS = 2.5       # 连续闭眼超过该时长判定为疲劳
FATIGUE_HOLD_SECONDS = 2.0  # 判定疲劳后保持该时长，避免阈值抖动导致状态反复跳变
NO_FACE_SECONDS = 3.0       # 连续未检测到人脸超过该时长判定为无脸
LOOP_INTERVAL = 0.08        # 每帧处理后的休眠，控制 CPU 占用
CAMERA_INDEX = 0

# mediapipe FaceMesh 眼部关键点（每只眼 6 点，顺序用于计算开合比）
_LEFT_EYE = (33, 160, 158, 133, 153, 144)
_RIGHT_EYE = (362, 385, 387, 263, 373, 380)


class FatigueDetector:
    """疲劳检测状态机：后台线程读取摄像头，输出三种状态

    使用：
        detector = FatigueDetector()
        detector.start()
        status = detector.get_status()  # STATUS_NORMAL / STATUS_FATIGUE / STATUS_NO_FACE
        detector.stop()

    降级策略：缺少 mediapipe/opencv-python、摄像头不可用或初始化失败时，
    不抛异常、不阻塞调用方，状态恒为 STATUS_NORMAL，原因记录在 disabled_reason。
    """

    STATUS_NORMAL = "normal"
    STATUS_FATIGUE = "fatigue"
    STATUS_NO_FACE = "no_face"

    def __init__(self, camera_index: int = CAMERA_INDEX) -> None:
        self.camera_index = camera_index
        self.disabled_reason: Optional[str] = None
        self._status = self.STATUS_NORMAL
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        """启动检测线程（幂等，不抛异常）"""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._set_status(self.STATUS_NORMAL)
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """停止检测线程并释放摄像头（幂等，可重复调用）"""
        self._stop.set()
        thread = self._thread
        self._thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)
        self._set_status(self.STATUS_NORMAL)

    def get_status(self) -> str:
        """返回当前状态（线程安全，调用开销恒定）"""
        with self._lock:
            return self._status

    def _set_status(self, status: str) -> None:
        with self._lock:
            self._status = status

    def _loop(self) -> None:
        """检测主循环：所有异常在内部消化，绝不外抛"""
        capture = None
        face_mesh = None
        try:
            cv2, mp = self._load_dependencies()
            if cv2 is None:
                return
            capture = cv2.VideoCapture(self.camera_index)
            if not capture.isOpened():
                self.disabled_reason = "摄像头不可用"
                return
            capture.set(cv2.CAP_PROP_FRAME_WIDTH, 320)
            capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 240)
            face_mesh = mp.solutions.face_mesh.FaceMesh(
                max_num_faces=1,
                refine_landmarks=False,
                min_detection_confidence=0.5,
                min_tracking_confidence=0.5,
            )
            self._track(cv2, capture, face_mesh)
        except Exception as exc:
            self.disabled_reason = f"{type(exc).__name__}: {exc}"
        finally:
            if face_mesh is not None:
                try:
                    face_mesh.close()
                except Exception:
                    pass
            if capture is not None:
                try:
                    capture.release()
                except Exception:
                    pass

    def _track(self, cv2, capture, face_mesh) -> None:
        no_face_since: Optional[float] = None
        closed_since: Optional[float] = None
        fatigue_hold_until = 0.0
        while not self._stop.is_set():
            ok, frame = capture.read()
            if not ok or frame is None:
                time.sleep(0.2)
                continue
            ear = self._eye_aspect_ratio(cv2, face_mesh, frame)
            now = time.time()
            if ear is None:
                closed_since = None
                if no_face_since is None:
                    no_face_since = now
                if now - no_face_since >= NO_FACE_SECONDS:
                    self._set_status(self.STATUS_NO_FACE)
                else:
                    self._set_status(self.STATUS_NORMAL)
            else:
                no_face_since = None
                if ear < EAR_THRESHOLD:
                    if closed_since is None:
                        closed_since = now
                    if now - closed_since >= FATIGUE_SECONDS:
                        fatigue_hold_until = now + FATIGUE_HOLD_SECONDS
                else:
                    closed_since = None
                if now < fatigue_hold_until:
                    self._set_status(self.STATUS_FATIGUE)
                else:
                    self._set_status(self.STATUS_NORMAL)
            time.sleep(LOOP_INTERVAL)

    def _eye_aspect_ratio(self, cv2, face_mesh, frame) -> Optional[float]:
        """返回左右眼开合比均值；未检测到人脸或无法计算时返回 None"""
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = face_mesh.process(rgb)
        if not results.multi_face_landmarks:
            return None
        landmarks = results.multi_face_landmarks[0].landmark
        height, width = frame.shape[:2]
        left = self._ear_of_eye(landmarks, _LEFT_EYE, width, height)
        right = self._ear_of_eye(landmarks, _RIGHT_EYE, width, height)
        if left is None or right is None:
            return None
        return (left + right) / 2

    @staticmethod
    def _ear_of_eye(landmarks, indices, width: int, height: int) -> Optional[float]:
        """按 6 个关键点计算单眼开合比：(|p1-p5| + |p2-p4|) / (2 * |p0-p3|)"""
        points = [(landmarks[i].x * width, landmarks[i].y * height) for i in indices]
        horizontal = math.dist(points[0], points[3])
        if horizontal <= 0:
            return None
        vertical = math.dist(points[1], points[5]) + math.dist(points[2], points[4])
        return vertical / (2 * horizontal)

    def _load_dependencies(self):
        """按需导入 cv2/mediapipe；缺失时记录原因并返回 (None, None)"""
        try:
            import cv2  # type: ignore
            import mediapipe as mp  # type: ignore
            return cv2, mp
        except Exception as exc:
            self.disabled_reason = f"缺少疲劳检测依赖: {exc}"
            return None, None
