import ctypes
from multiprocessing import Array
from multiprocessing.synchronize import Event as EventClass
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from loguru import logger

from robots.sim_replay import resolve_sim_video_path
from schemas.project_camera import Camera
from utils.camera_factory import build_shared_camera
from workers.base import BaseThreadWorker, run_at_frequency


class CameraWorker(BaseThreadWorker):
    """Orchestrates camera streaming over configurable transport."""

    def __init__(
        self,
        config: Camera,
        stop_event: EventClass,
        is_locked: bool = False,
        datasets_dir: Path | None = None,
    ) -> None:
        super().__init__(stop_event=stop_event)

        # TODO explicitly add width, height to ip camera
        self._width = config.payload.width or 640
        self._height = config.payload.height or 480
        self._sim_video_path = (
            resolve_sim_video_path(config.fingerprint, datasets_dir) if datasets_dir is not None else None
        )
        if self._sim_video_path is None and (config.fingerprint or {}).get("simulated_video"):
            raise ValueError("Simulated camera video must be an MP4 inside the datasets directory")
        self._sim_cap: cv2.VideoCapture | None = None
        self.camera = (
            None
            if self._sim_video_path is not None
            else build_shared_camera(
                config=config,
                validate_on_connect=False,
                overwrite_settings=not is_locked,
            )
        )
        self._frame_data = Array(ctypes.c_uint8, self._width * self._height * 3)
        self.config = config

    def get_frame(self) -> np.ndarray:
        with self._frame_data.get_lock():
            return self.frame_from_buffer(self._frame_data.get_obj(), self._width, self._height)

    @staticmethod
    def frame_from_buffer(buffer: Any, width: int, height: int) -> np.ndarray:
        return np.frombuffer(buffer, dtype=np.uint8).reshape(height, width, 3).copy()

    def _set_frame(self, data: np.ndarray) -> None:
        if data.shape[:2] != (self._height, self._width):
            data = cv2.resize(data, (self._width, self._height))
        with self._frame_data.get_lock():
            np.frombuffer(self._frame_data.get_obj(), dtype=np.uint8)[:] = data.reshape(-1)

    def setup(self) -> None:
        if self._sim_video_path is not None:
            self._sim_cap = cv2.VideoCapture(str(self._sim_video_path))
            if not self._sim_cap.isOpened():
                raise RuntimeError(f"Failed to open simulated camera video: {self._sim_video_path}")
            return
        if self.camera is not None:
            self.camera.connect()

    async def run_loop(self) -> None:
        """Main worker loop."""
        try:
            while not self.should_stop():
                async with run_at_frequency(self.config.payload.fps):
                    if self._sim_cap is not None:
                        ok, bgr = self._sim_cap.read()
                        if not ok or bgr is None:
                            self._sim_cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                            ok, bgr = self._sim_cap.read()
                        if ok and bgr is not None:
                            self._set_frame(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
                    elif self.camera is not None:
                        frame = self.camera.read_latest()
                        self._set_frame(frame.data)
        except Exception as e:
            logger.error(e)
        finally:
            logger.info("Camera run loop stopped. Disconnecting")
            if self._sim_cap is not None:
                self._sim_cap.release()
                self._sim_cap = None
            if self.camera is not None and self.camera.is_connected:
                self.camera.disconnect()

    async def teardown(self) -> None:
        await super().teardown()
